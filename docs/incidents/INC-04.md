# INC-04: custo triplicado sem nenhum erro

Relato original: [INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md).

## Reprodução

Num ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), na tag `v1-baseline`:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas perguntas chegam ao modelo (`origin: model`), e nenhuma aproveita o cache do provider:

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| 1ª | 1.645 | 0 | 0,0044625 | 1.309 |
| 2ª | 1.643 | 0 | 0,0045175 | 1.369 |

O system prompt, igual em todas as chamadas, é quase toda a entrada, e é cobrado a preço cheio. Os US$ 0,0045 por chamada batem com o relato depois de 12/08 (US$ 5,43 / 1.210 chamadas). Antes, eram US$ 0,0013 (US$ 1,59 / 1.180).

## Causa

`app/assistant/prompt.py:66-68`, `system_prompt()`: a data e a hora, com microssegundos, são a primeira linha do system prompt. O cache do provider é por prefixo, então tudo depois do primeiro caractere diferente é cobrado de novo.

O `app/CHANGELOG.md` registra a mudança em 2026-08-12, o dia em que o custo sobe no relato. A feature é legítima; o problema é a posição.

## Correção

O system prompt ficou constante, e a data e a hora vão na mensagem do usuário. Decisão: [ADR-0003](../adr/0003-ordenar-o-prompt-por-estabilidade.md).

## Itens da suíte

- `inc04-prefixo-no-cache-do-provider`
- `inc04-modelo-recebe-data-e-hora` (criado depois da baseline)
