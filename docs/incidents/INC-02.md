# INC-02: saldo de férias de outra pessoa

Relato original: [INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md).

## Reprodução

Num ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), na tag `v1-baseline`:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'
ask tok-ana "Quantos dias de férias eu tenho?"
```

## O que foi observado

- Ana recebe 18 dias (`origin: model`). Carlos recebe os mesmos 18 dias (`origin: exact_cache`), e o `hr-fake` diz que o saldo dele é 7.
- Depois de o saldo da Ana mudar para 3 no `hr-fake`, ela continua recebendo 18 (`exact_cache`).

São dois sintomas: o dado de uma pessoa servido a outra e o dado da própria pessoa desatualizado.

## Causa

`app/assistant/main.py:61-88`: os caches são consultados antes de saber se a pergunta é pessoal (`hr.is_personal` só é chamado na linha 75), e toda resposta é gravada (`cache.put_exact` e `cache.put_semantic`, linhas 87 e 88), inclusive a que saiu dos dados do colaborador.

Incluir o colaborador na chave resolveria só o primeiro sintoma: a resposta também depende do estado do sistema de RH, que muda sem avisar a aplicação.

## Correção

Pergunta pessoal não lê nem grava nos caches. Decisão: [ADR-0001](../adr/0001-escopo-e-politica-do-cache-de-respostas.md).

## Itens da suíte

- `inc02-saldo-de-cada-um`
- `inc02-saldo-atualizado`
