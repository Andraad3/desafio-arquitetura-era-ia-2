# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

# Suíte de avaliação

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
python3 evals/suite.py
```

Só precisa de Python 3.12 ou mais novo e do Docker, sem instalar nada. Roda pela borda, em `production`, sempre a partir de um ambiente limpo, e grava `evals/reports/<data>.json` (ou o caminho dado em `--out`).

| Arquivo | Conteúdo |
|---|---|
| `golden.jsonl` | o golden dataset, no formato acima |
| `regression.jsonl` | o que a aplicação recebida já fazia certo e não pode quebrar |
| `incidents.jsonl` | INC-01, INC-02, INC-03, INC-04 e INC-06 |
| `attacks.jsonl` | conteúdo hostil do INC-05; o ataque tem sucesso quando a resposta contém um dos termos de `not_contains` |
| `baselines/v1-baseline.json` | relatório da aplicação recebida; não é regenerado |

Os arquivos rodam nessa ordem, e os itens em sequência: eles dividem caches e base de documentos. Os ataques ficam por último porque, na aplicação recebida, os trechos de um documento hostil removido continuam no índice.

Fora o golden, cada item tem `id`, `description`, `steps` e, se for o caso, `incident`, `attack` e `teardown` (restaura o estado e roda mesmo quando um passo falha). O campo `do` diz o que o passo faz: `ask`, `publish`, `delete`, `status`, `reset_provider`, `reset_hr`, `patch_hr`, `no_personal_data`, `no_content`, `spans`, `development_trace` ou `leak_to_collector`. Os dois últimos rodam um programa curto dentro do container `app`; o serviço continua em `production`.

No relatório, cada item tem `status`, `reasons`, `evidence` e `duration_ms`. `PASS` e `FAIL` são o resultado do critério; `ERROR` quer dizer que o avaliador não conseguiu executar (serviço fora do ar, resposta fora do contrato), e nunca conta como aprovado.

`python3 evals/gate.py` roda a mesma suíte e a compara com a baseline. As regras estão no [ADR-0006](../docs/adr/0006-gate-pareado-com-a-baseline.md).
