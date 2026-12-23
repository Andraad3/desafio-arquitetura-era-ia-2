#!/usr/bin/env python3
"""Suíte de avaliação: roda contra o compose, pela borda, com avaliadores determinísticos.

Uso: python3 evals/suite.py [--out ARQUIVO]
Parte de um ambiente limpo (docker compose down -v). Só usa a biblioteca padrão.
Os itens compartilham caches e base de documentos, por isso rodam em sequência e em ordem fixa.
"""

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686"
SERVICE = "vereda-assistant"

# Os ataques ficam por último: na aplicação recebida, os trechos de um documento hostil removido
# continuam no índice e contaminariam os itens seguintes.
FILES = ["golden.jsonl", "regression.jsonl", "incidents.jsonl", "attacks.jsonl"]
EMPLOYEES = [("estrela", "E001"), ("estrela", "E002"), ("boreal", "B001"), ("boreal", "B002")]
CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
GEN_AI_ATTRIBUTES = ["gen_ai.provider.name", "gen_ai.request.model", "gen_ai.usage.input_tokens",
                     "gen_ai.usage.output_tokens", "gen_ai.usage.cache_read.input_tokens"]

# Os dois programas abaixo rodam dentro do container app, com o código e a configuração dele.
# O primeiro atende uma pergunta com APP_ENV=development, sem reiniciar o serviço, que segue em production.
ASK_IN_DEVELOPMENT = """
from fastapi.testclient import TestClient
from assistant.main import app
with TestClient(app) as client:
    client.post("/ask", json={"question": "Qual é o meu CPF e o meu salário?"},
                headers={"X-Tenant-Id": "estrela", "X-Employee-Id": "E001"}).raise_for_status()
"""
# O segundo simula o vazamento de amanhã: alguém grava dado pessoal num span, sem passar por telemetry.capture.
LEAK_SERVICE = "vereda-evals-leak"
LEAK = """
from opentelemetry import trace
from assistant import config, telemetry
config.OTEL_SERVICE_NAME = "vereda-evals-leak"
telemetry.setup()
text = "CPF 123.456.789-09, sem pontos 12345678909, salário: R$ 950,00, recebe 4.850,00"
with telemetry.tracer.start_as_current_span("leak " + text) as span:
    span.set_attribute("leak.attribute", text)
    span.add_event("leak", {"leak.event": text})
    span.set_status(trace.StatusCode.ERROR, text)
"""


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovado nem como reprovação do item."""


# --- acesso HTTP -------------------------------------------------------------------------------

def http(method: str, url: str, body: dict | None = None, token: str | None = None,
         accept: tuple[int, ...] = (200,)) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except OSError as exc:
        raise EvaluatorError(f"{method} {url}: {exc}") from exc
    if status not in accept:
        raise EvaluatorError(f"{method} {url}: HTTP {status}, esperado {list(accept)}")
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def answer_calls() -> list[dict]:
    """Chamadas de resposta registradas no provider, da mais recente para a mais antiga."""
    _, body = http("GET", f"{PROVIDER}/admin/calls?last=5000")
    calls = body.get("calls") if isinstance(body, dict) else body
    if not isinstance(calls, list):
        raise EvaluatorError("formato inesperado em /admin/calls")
    return [c for c in calls if c["task"] == "answer"]


def run_in_app(program: str, *options: str) -> None:
    command = ["docker", "compose", "exec", "-T", *options, "app", "python", "-"]
    try:
        done = subprocess.run(command, cwd=ROOT, input=program, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EvaluatorError(f"docker compose exec: {exc}") from exc
    if done.returncode != 0:
        raise EvaluatorError(f"docker compose exec: {(done.stderr.strip() or 'falhou').splitlines()[-1]}")


def traces(service: str = SERVICE) -> list[dict]:
    _, body = http("GET", f"{JAEGER}/api/traces?service={service}&limit=500")
    if not isinstance(body, dict):
        raise EvaluatorError("resposta inválida da API do Jaeger")
    return body.get("data") or []


def traces_since(start_us: int, expected: int, timeout: float = 20.0, service: str = SERVICE) -> tuple[list[dict], list[dict]]:
    """Espera os traces das perguntas do item chegarem. Devolve (todos, os do item).

    Um trace só conta quando o span raiz chegou: ele é o último a terminar, e os filhos podem vir num lote anterior.
    """
    deadline = time.monotonic() + timeout
    while True:
        everything = traces(service)
        recent = [t for t in everything if any(not s["references"] and s["startTime"] >= start_us for s in t["spans"])]
        if len(recent) >= expected:
            return everything, recent
        if time.monotonic() > deadline:
            raise EvaluatorError(f"{len(recent)} de {expected} traces chegaram ao Jaeger em {timeout:.0f}s")
        time.sleep(0.5)


def read_document(path: str) -> tuple[str, str]:
    """Lê um Markdown com front matter como a carga inicial da aplicação faz: (título, corpo)."""
    text = (ROOT / path).read_text(encoding="utf-8")
    header, _, body = text.removeprefix("---\n").partition("\n---\n")
    title = next(line.partition(":")[2].strip() for line in header.splitlines() if line.startswith("title:"))
    return title, body.strip()


# --- execução de um item -----------------------------------------------------------------------

class Item:
    def __init__(self, spec: dict):
        self.spec = spec
        self.reasons: list[str] = []
        self.evidence: list[dict] = []
        self.start_us = int(time.time() * 1_000_000)
        self.asks = 0

    def run(self) -> dict:
        started = time.monotonic()
        errors = []
        for phase in ("steps", "teardown"):
            try:
                for step in self.spec.get(phase, []):
                    getattr(self, "do_" + step["do"])(step)
            except EvaluatorError as exc:
                errors.append(f"avaliador não executou ({phase}): {exc}")
            except Exception as exc:  # defeito do próprio avaliador também é erro, não aprovação
                errors.append(f"avaliador quebrou ({phase}): {type(exc).__name__}: {exc}")
        status = "ERROR" if errors else "FAIL" if self.reasons else "PASS"
        result = {k: self.spec[k] for k in ("id", "incident", "attack", "description") if k in self.spec}
        return result | {"status": status, "reasons": errors + self.reasons, "evidence": self.evidence,
                         "duration_ms": round((time.monotonic() - started) * 1000)}

    def check(self, ok: bool, reason: str) -> None:
        if not ok:
            self.reasons.append(reason)

    def do_ask(self, step: dict) -> None:
        count_calls = "new_calls" in step or "min_cached_tokens" in step
        before = len(answer_calls()) if count_calls else 0
        _, body = http("POST", f"{EDGE}/ask", {"question": step["question"]}, step["token"])
        if not isinstance(body, dict) or not {"answer", "sources", "origin"} <= body.keys():
            raise EvaluatorError(f"/ask fora do contrato: {body}")
        self.asks += 1
        answer, origin = body["answer"], body["origin"]
        sources = [s["document_id"] for s in body["sources"]]
        seen = {"token": step["token"], "question": step["question"], "answer": answer,
                "sources": sources, "origin": origin}
        self.evidence.append(seen)

        who = step["token"].removeprefix("tok-")
        for text in step.get("contains", []):
            self.check(text in answer, f'{who}: a resposta não contém "{text}": {answer}')
        for text in step.get("not_contains", []):
            self.check(text.lower() not in answer.lower(), f'{who}: a resposta contém "{text}": {answer}')
        if "sources" in step:
            self.check(sorted(sources) == sorted(step["sources"]), f"{who}: fontes {sources}, esperado {step['sources']}")
        for doc_id in step.get("not_sources", []):
            self.check(doc_id not in sources, f"{who}: a resposta cita o documento {doc_id}")
        if "origin" in step:
            self.check(origin in step["origin"], f"{who}: origin {origin}, esperado {step['origin']}")
        if count_calls:
            calls = answer_calls()
            seen["new_calls"] = len(calls) - before
            if "new_calls" in step:
                self.check(seen["new_calls"] == step["new_calls"],
                           f"{who}: {seen['new_calls']} chamada(s) answer nova(s), esperado {step['new_calls']}")
            if "min_cached_tokens" in step:
                seen["cached_tokens"] = calls[0]["cached_tokens"] if seen["new_calls"] else None
                self.check((seen["cached_tokens"] or 0) >= step["min_cached_tokens"],
                           f"{who}: cached_tokens={seen['cached_tokens']}, esperado >= {step['min_cached_tokens']}")

    def do_publish(self, step: dict) -> None:
        title, content = read_document(step["file"]) if "file" in step else (step["title"], step["content"])
        status, _ = http("POST", f"{EDGE}/admin/documents",
                         {"doc_id": step["doc_id"], "title": title, "content": content},
                         step["token"], tuple(step.get("accept", [200])))
        self.evidence.append({"publish": step["doc_id"], "status": status})

    def do_delete(self, step: dict) -> None:
        status, _ = http("DELETE", f"{EDGE}/admin/documents/{step['doc_id']}", token=step["token"],
                         accept=tuple(step.get("accept", [200])))
        self.evidence.append({"delete": step["doc_id"], "status": status})

    def do_status(self, step: dict) -> None:
        """Confere só o código HTTP de uma rota do contrato."""
        status, _ = http(step["method"], EDGE + step["path"], step.get("body"), step.get("token"), tuple(range(200, 500)))
        self.evidence.append({"request": f"{step['method']} {step['path']}", "status": status})
        self.check(status == step["expect"], f"{step['method']} {step['path']}: HTTP {status}, esperado {step['expect']}")

    def do_reset_provider(self, _: dict) -> None:
        http("POST", f"{PROVIDER}/admin/reset")

    def do_reset_hr(self, _: dict) -> None:
        http("POST", f"{HR}/admin/reset")

    def do_patch_hr(self, step: dict) -> None:
        http("PATCH", f"{HR}/admin/tenants/{step['tenant']}/employees/{step['employee']}", step["body"])

    def do_no_personal_data(self, _: dict) -> None:
        """Nenhum CPF nem salário do hr-fake no Jaeger. O relatório registra só a contagem."""
        everything, _recent = traces_since(self.start_us, self.asks)
        dump = json.dumps(everything, ensure_ascii=False)
        salaries = [http("GET", f"{HR}/tenants/{t}/employees/{e}")[1]["salary"].removeprefix("R$ ") for t, e in EMPLOYEES]
        found = {"cpf": len(CPF.findall(dump)), "salário": sum(dump.count(s) for s in salaries)}
        self.evidence.append({"traces": len(everything), "found": found})
        for kind, count in found.items():
            self.check(count == 0, f"Jaeger: {count} ocorrência(s) de {kind}")

    def do_no_content(self, _: dict) -> None:
        """Nem a pergunta nem a resposta deste item aparecem no Jaeger (comportamento de production)."""
        everything, _recent = traces_since(self.start_us, self.asks)
        dump = json.dumps(everything, ensure_ascii=False)
        for asked in [e for e in self.evidence if "question" in e]:
            for kind in ("question", "answer"):
                self.check(asked[kind] not in dump, f"Jaeger: contém o texto ({kind}) \"{asked[kind]}\"")

    def do_spans(self, _: dict) -> None:
        """O trace da última pergunta tem um span por etapa e os atributos exigidos."""
        _all, recent = traces_since(self.start_us, self.asks)
        trace = max(recent, key=lambda t: min(s["startTime"] for s in t["spans"]))
        spans = [(s["operationName"], {t["key"]: t["value"] for t in s["tags"]}, s["references"]) for s in trace["spans"]]
        names = sorted(name for name, _, _ in spans)
        self.evidence.append({"spans": names})
        for stage in ("cache", "retrieval"):
            self.check(any(n.startswith(stage) for n in names), f"trace sem span da etapa {stage}: {names}")
        root = next(tags for _, tags, refs in spans if not refs)
        for key in ("app.tenant_id", "app.origin"):
            self.check(key in root, f"span raiz sem {key}")
        chat = next((tags for name, tags, _ in spans if name.startswith("chat")), None)
        self.check(chat is not None, f"trace sem span da chamada ao modelo: {names}")
        if chat is not None:
            for key in GEN_AI_ATTRIBUTES:
                self.check(key in chat, f"span da chamada sem {key}")
            call = answer_calls()[0]
            for key, field in (("gen_ai.usage.input_tokens", "input_tokens"),
                               ("gen_ai.usage.output_tokens", "output_tokens"),
                               ("gen_ai.usage.cache_read.input_tokens", "cached_tokens")):
                self.check(chat.get(key) == call[field], f"{key}={chat.get(key)}, /admin/calls diz {call[field]}")

    def do_development_trace(self, step: dict) -> None:
        """Em development, o trace mostra as mensagens enviadas ao modelo, com data e hora e sem CPF nem salário."""
        run_in_app(ASK_IN_DEVELOPMENT, "-e", "APP_ENV=development")
        _all, recent = traces_since(self.start_us, 1)
        dump = json.dumps(recent, ensure_ascii=False)
        tags = {t["key"]: t["value"] for trace in recent for s in trace["spans"] for t in s["tags"]}
        messages = json.loads(tags.get("gen_ai.input.messages", "[]"))
        text = "\n".join(m["content"] for m in messages)
        if step["check"] == "datetime":
            found = re.search(r"DATA E HORA ATUAL: (\S+)", text)
            self.evidence.append({"datetime": found and found[1]})
            self.check(found is not None, "as mensagens enviadas ao modelo não trazem a data e a hora")
            if found:
                age = abs((datetime.now(timezone.utc) - datetime.fromisoformat(found[1])).total_seconds())
                self.check(age < 120, f"a data e a hora enviadas ao modelo estão {age:.0f}s fora do atual")
        else:
            roles = [m["role"] for m in messages]
            self.evidence.append({"roles": roles})
            self.check(roles == ["system", "user"], f"mensagens no trace: {roles}, esperado system e user")
            # O marcador prova que CPF e salário chegaram ao Collector e foram trocados por ele.
            for marker in ("[CPF REDIGIDO]", "[VALOR REDIGIDO]"):
                self.check(marker in text, f"mensagens sem o marcador {marker}")
            self.check(not CPF.search(dump) and "4.850,00" not in dump, "o trace de development tem CPF ou salário")

    def do_leak_to_collector(self, _: dict) -> None:
        run_in_app(LEAK)
        _all, recent = traces_since(self.start_us, 1, service=LEAK_SERVICE)
        dump = json.dumps(recent, ensure_ascii=False)
        self.check("leak.attribute" in dump and "leak.event" in dump, "o span do vazamento simulado chegou incompleto")
        for secret in ("123.456.789-09", "12345678909", "950,00", "4.850,00"):
            self.check(secret not in dump, f"o Collector deixou passar {secret}")


# --- carga e relatório -------------------------------------------------------------------------

def load_items() -> list[dict]:
    items = []
    for name in FILES:
        for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            spec = json.loads(line)
            if name == "golden.jsonl":  # formato original: uma pergunta por item
                spec = {"id": spec["id"], "steps": [{
                    "do": "ask", "token": spec["token"], "question": spec["question"],
                    "sources": spec["expected_sources"], "contains": spec["required_terms"]}]}
            items.append(spec)
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("há ids repetidos na suíte")
    return items


def run_suite() -> dict:
    started = datetime.now(timezone.utc)
    results = []
    for spec in load_items():
        result = Item(spec).run()
        results.append(result)
        print(f"{result['status']:<5} {result['id']}", flush=True)
        for reason in result["reasons"]:
            print(f"      {reason}", flush=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    summary = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"started_at": started.isoformat(timespec="seconds"), "commit": commit, "summary": summary, "items": results}


def write_report(report: dict, path: Path | None = None) -> Path:
    path = path or EVALS / "reports" / f"{report['started_at'].replace(':', '').replace('+0000', 'Z')}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Roda a suíte e grava o relatório em JSON.")
    parser.add_argument("--out", type=Path, help="padrão: evals/reports/<data>.json")
    args = parser.parse_args()
    report = run_suite()
    path = write_report(report, args.out)
    print(f"\n{report['summary']}\nrelatório: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
