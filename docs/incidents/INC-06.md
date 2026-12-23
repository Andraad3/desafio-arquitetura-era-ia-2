# INC-06: CPF e salário na telemetria

Relato original: [INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md).

## Reprodução

Num ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), na tag `v1-baseline`:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 2
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" |
  grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00' | sort | uniq -c
```

## O que foi observado

- Com `APP_ENV=production`, a busca encontra o CPF e o salário da Ana, uma vez cada, no atributo `app.prompt`.
- `app.question` e `app.answer` também levam o conteúdo da conversa.
- O trace tem um único span, `ask`: expõe dado pessoal e, ao mesmo tempo, não diz em que etapa (cache, busca ou modelo) algo deu errado.

## Causa

- `app/assistant/main.py:59` e `91-92`: pergunta, prompt e resposta viram atributos em qualquer ambiente. `APP_ENV` só é usado como rótulo em `telemetry.py`.
- `app/assistant/prompt.py:75-76`, `employee_block`: CPF e salário entram no prompt de toda pergunta pessoal, mesmo quando ela é sobre férias.
- `app/assistant/telemetry.py:16`: a aplicação exporta direto para o Jaeger, sem um ponto intermediário que redija o que escapar.

## Correção

Conteúdo só é capturado em `development`, e o Collector redige CPF e salário em qualquer ambiente. Decisão: [ADR-0005](../adr/0005-capturar-por-ambiente-e-redigir-no-collector.md).

## Itens da suíte

- `inc06-sem-cpf-nem-salario`
- `inc06-sem-conteudo-em-production`
- `inc06-um-span-por-etapa`
- `inc06-development-mostra-mensagens` (criado depois da baseline)
- `inc06-collector-redige-vazamento` (criado depois da baseline)
