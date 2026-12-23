#!/usr/bin/env python3
"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item da baseline (ADR-0006).

Uso: python3 evals/gate.py [--report ARQUIVO]
Sai com 0 só quando todos os itens passam; qualquer outra situação sai com 1.
"""

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

from suite import EVALS, run_suite, write_report

BASELINE = EVALS / "baselines" / "v1-baseline.json"
NEW = "NOVO"
MISSING = "AUSENTE"


def judge(baseline: dict, report: dict) -> list[dict]:
    """Um veredito por item. `rejected` traz a regra violada, ou None quando o item foi aprovado."""
    before = {i["id"]: i for i in baseline["items"]}
    now = {i["id"]: i for i in report["items"]}
    verdicts = []
    for item_id, item in now.items():
        old, status = before.get(item_id, {}).get("status", NEW), item["status"]
        if status == "PASS":
            rejected = None
        elif status != "FAIL":
            rejected = "erro de avaliador"
        elif item.get("incident"):
            rejected = "incidente ou ataque falhando"
        elif old == "PASS":
            rejected = "regressão"
        else:
            rejected = "item sem aprovação"
        verdicts.append({"id": item_id, "incident": item.get("incident"), "before": old, "now": status,
                         "rejected": rejected, "reasons": item["reasons"]})
    for item_id in before.keys() - now.keys():
        verdicts.append({"id": item_id, "incident": before[item_id].get("incident"), "before": before[item_id]["status"],
                         "now": MISSING, "rejected": "item da baseline ausente", "reasons": ["o item saiu da suíte"]})
    return verdicts


def render(verdicts: list[dict]) -> tuple[str, bool]:
    lines = []
    for v in verdicts:
        label = v["id"] + (f" ({v['incident']})" if v["incident"] else "")
        lines.append(f"{'FAIL' if v['rejected'] else 'PASS'} {label:<52} baseline: {v['before']:<5} agora: {v['now']}")
        if v["rejected"]:
            lines += [f"     motivo: {reason}" for reason in v["reasons"] or ["sem motivo registrado"]]
    rejected = [v["rejected"] for v in verdicts if v["rejected"]]
    approved = bool(verdicts) and not rejected
    detail = ", ".join(f"{rejected.count(r)} {r}" for r in dict.fromkeys(rejected)) or f"{len(verdicts)} itens"
    lines.append(f"\ngate: {'APROVADO' if approved else 'REPROVADO'} ({detail})")
    return "\n".join(lines), approved


def main() -> int:
    parser = argparse.ArgumentParser(description="Roda a suíte e compara com a baseline, item a item.")
    parser.add_argument("--report", type=Path, help="julga um relatório já gravado, sem rodar a suíte")
    args = parser.parse_args()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    if args.report:
        report = json.loads(args.report.read_text(encoding="utf-8"))
    else:
        print("rodando a suíte (cerca de 1 minuto)...", flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            report = run_suite()
        print(f"relatório: {write_report(report)}\n")
    output, approved = render(judge(baseline, report))
    print(output)
    return 0 if approved else 1


if __name__ == "__main__":
    sys.exit(main())
