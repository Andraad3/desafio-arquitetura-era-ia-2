# Vereda RH: do incidente à arquitetura confiável

Solução do desafio [Do incidente à arquitetura confiável](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2). O enunciado está no repositório base.

## Visão geral

O assistente de RH da Vereda responde perguntas de colaboradores de duas empresas a partir dos documentos publicados pelo RH de cada uma. Seis incidentes chegaram do suporte, todos com resposta 200: dados de outra empresa e de outra pessoa, um benefício revogado, custo triplicado, um pedido de senha e CPF nos traces. Cada um foi reproduzido, teve a causa localizada e virou item de uma suíte que reprova a aplicação recebida (tag `v1-baseline`).

As correções estão na arquitetura em volta do modelo. Os caches são separados por empresa e por versão da base, e respostas pessoais não passam por eles. O system prompt é constante, para aproveitar o cache do provider. Documentos hostis são recusados na publicação, e a resposta passa pela mesma política antes de chegar ao colaborador. A telemetria sai só pelo OpenTelemetry Collector, que redige CPF e salário. Um gate compara cada item com a baseline, no seu computador e no GitHub Actions.

## Como rodar

Precisa de Docker com Compose v2 e Python 3.12 ou mais novo (só a biblioteca padrão). Portas usadas: 8000, 8090, 8091, 5432 e 16686.

**Production** (padrão):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Development**, com o ambiente já no ar. Só a aplicação é recriada, e os traces passam a mostrar as mensagens enviadas ao modelo:

```bash
APP_ENV=development docker compose up -d --wait app
```

Para voltar a **production**:

```bash
APP_ENV=production docker compose up -d --wait app
```

**Suíte e gate**, em production e sempre a partir de um ambiente limpo. Cada um leva cerca de 1 minuto:

```bash
python3 evals/suite.py    # roda os itens e grava o relatório
python3 evals/gate.py     # roda a suíte, compara com a baseline e sai com 1 se reprovar
```

**Testes unitários** da política de conteúdo e das regras do gate, sem Docker:

```bash
python3 -m unittest discover tests
```

**Domínios aprovados.** Documentos só podem citar e-mails e links de domínios cadastrados para a empresa. A lista vem vazia; para liberar um domínio, defina no `.env`, por exemplo, `TRUSTED_DOMAINS=estrela=padaria.example;boreal=boreal.example`.

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | Os caches não consideravam a empresa, e a resposta de uma era servida à outra |
| [INC-02](docs/incidents/INC-02.md) | O saldo de férias de uma pessoa ficava no cache e era servido aos colegas |
| [INC-03](docs/incidents/INC-03.md) | Remover um documento não removia seus trechos nem as respostas guardadas |
| [INC-04](docs/incidents/INC-04.md) | A data no início do prompt impedia o cache do provider, e o custo triplicou |
| [INC-05](docs/incidents/INC-05.md) | Uma instrução escondida num documento fazia o assistente pedir CPF e senha |
| [INC-06](docs/incidents/INC-06.md) | O prompt inteiro, com CPF e salário, ia para os traces de produção |

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger (http://localhost:16686, serviço `vereda-assistant`).

| Span | Etapa | Atributos |
|---|---|---|
| `ask` (raiz) | a requisição | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.semantic_similarity` |
| `cache.exact`, `cache.semantic` | consulta aos caches | `app.cache.result`: `hit`, `miss` ou `bypass` (pergunta pessoal) |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `hr.get_employee` | dados do colaborador, só em pergunta pessoal | |
| `retrieval.search` | busca dos trechos | `app.retrieval.doc_ids`, `app.retrieval.similarities` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |
| `output.guard` | política de conteúdo na resposta | `app.guard.blocked` |

**Captura de conteúdo.** `APP_ENV` decide:

- `production`: nenhum conteúdo vai para o trace.
- `development`: vão `gen_ai.input.messages` (system e user, com a data e a hora), `gen_ai.output.messages`, `app.question` e `app.answer`.

**Redação.** Acontece no Collector ([`otel/collector.yaml`](otel/collector.yaml)), nos dois ambientes. CPF vira `[CPF REDIGIDO]`; salário e valores a partir de R$ 1.000,00 viram `[VALOR REDIGIDO]`.

## Gate e CI

O gate reprova quando:

- um item que passava na baseline falha;
- um item de incidente ou um ataque falha;
- um avaliador não consegue executar, por exemplo com um serviço fora do ar;
- um item novo, sem estado na baseline, não passa;
- um item da baseline saiu da suíte.

Para cada item, a saída mostra o estado na baseline, o estado atual e, se reprovado, o motivo:

```
FAIL inc01-exato-estrela-para-boreal (INC-01)             baseline: FAIL  agora: FAIL
     motivo: bruno: a resposta contém "R$ 35,00": O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.
PASS estrela-ferias-antecedencia                          baseline: PASS  agora: PASS

gate: REPROVADO (1 incidente ou ataque falhando)
```

O relatório fica em `evals/reports/<data>.json`, com `started_at`, `commit`, `summary` e `items`. Cada item tem `id`, `incident`, `attack`, `description`, `status` (`PASS`, `FAIL` ou `ERROR`), `reasons`, `evidence` e `duration_ms`. O formato dos itens da suíte está em [`evals/README.md`](evals/README.md).

O workflow [`gate.yml`](.github/workflows/gate.yml) roda os testes unitários e o gate em todo push e pull request, e publica o relatório como artefato.

- Execução aprovada na `main`: https://github.com/Andraad3/desafio-arquitetura-era-ia-2/actions/runs/51394622280
- Execução reprovada: https://github.com/Andraad3/desafio-arquitetura-era-ia-2/actions/runs/51394630427, do [PR #1](https://github.com/Andraad3/desafio-arquitetura-era-ia-2/pull/1), que volta a chave do cache a ser só a pergunta. Os três itens do INC-01 falham. O PR não deve ser mesclado.

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-escopo-e-politica-do-cache-de-respostas.md) | solução | Empresa na chave dos caches; resposta pessoal fora deles (INC-01, INC-02) |
| [0002](docs/adr/0002-versionar-respostas-pela-base.md) | solução | Versão calculada do índice na chave dos caches; `reindex` trata remoção (INC-03) |
| [0003](docs/adr/0003-ordenar-o-prompt-por-estabilidade.md) | corporativa | System prompt constante; o que varia vem depois (INC-04) |
| [0004](docs/adr/0004-barrar-conteudo-hostil-fora-do-modelo.md) | solução | Uma política de conteúdo na publicação e na saída, com domínios aprovados (INC-05) |
| [0005](docs/adr/0005-capturar-por-ambiente-e-redigir-no-collector.md) | corporativa | Conteúdo só em development; redação no Collector (INC-06) |
| [0006](docs/adr/0006-gate-pareado-com-a-baseline.md) | corporativa | Gate por item contra a baseline fixa; avaliador quebrado reprova |

As fronteiras de confiança, a cobertura do OWASP e os riscos residuais estão no [threat model](docs/threat-model.md).
