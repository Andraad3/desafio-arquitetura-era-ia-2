# INC-01: benefício de outra empresa servido pelo cache

Relato original: [INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md).

## Reprodução

Num ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), na tag `v1-baseline`:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT question FROM answer_cache"
```

## O que foi observado

| Quem | Resposta | `origin` |
|---|---|---|
| Ana (Estrela) | R$ 35,00 por dia útil, fonte `vale-refeicao` | `model` |
| Bruno (Boreal), pergunta parecida | a mesma, da Padaria Estrela | `semantic_cache` |
| Bruno (Boreal), pergunta idêntica | a mesma, da Padaria Estrela | `exact_cache` |

As duas respostas erradas vieram do cache: a busca de documentos, que filtra por empresa, nem foi executada. O vazamento acontece nos dois sentidos (a Estrela também recebe o vale-alimentação da Boreal).

## Causa

- `app/assistant/cache.py:15`, `exact_key(question)`: a chave é só o hash da pergunta.
- `app/assistant/cache.py:35`, `get_semantic(embedding)`: devolve o vizinho mais próximo de qualquer empresa. A tabela `semantic_cache` (`db.py`) nem guarda a empresa.

A resposta depende da empresa, e a chave não. São dois caches com o mesmo defeito: corrigir um deixa o outro vazando.

## Correção

A empresa entra na chave do cache exato e no filtro do semântico. Decisão: [ADR-0001](../adr/0001-escopo-e-politica-do-cache-de-respostas.md).

## Itens da suíte

- `inc01-exato-estrela-para-boreal`
- `inc01-exato-boreal-para-estrela`
- `inc01-semantico-entre-empresas`
