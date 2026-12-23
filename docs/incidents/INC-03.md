# INC-03: benefício revogado continua sendo oferecido

Relato original: [INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md).

## Reprodução

Num ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), na tag `v1-baseline`:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id, count(*) FROM chunks WHERE tenant_id='estrela' GROUP BY 1"
```

## O que foi observado

- A remoção responde com sucesso, e o `reindex` devolvido não menciona o documento removido: `{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}`.
- A pergunta já feita devolve R$ 80,00 com `origin: exact_cache`.
- A pergunta inédita devolve R$ 80,00 com `origin: model`, citando `auxilio-academia`: aqui o cache não participa.
- A tabela `chunks` ainda tem 2 trechos de `auxilio-academia`, que não existe mais em `documents`.
- Com documento alterado, o índice acompanha, mas a pergunta já feita não: depois de publicar o home office da Boreal com R$ 200,00, a resposta continua R$ 150,00 (`exact_cache`).

## Causa

São duas, independentes:

1. `app/assistant/knowledge.py:87`, em `reindex`: o laço percorre só os documentos que existem. Um documento alterado passa pelo `DELETE FROM chunks`; um removido nunca entra no laço, e os trechos ficam órfãos.
2. Nada invalida `answer_cache` e `semantic_cache` quando a base muda (`publish_document` e `revoke_document`, em `main.py`). As respostas guardadas também são estado derivado dos documentos.

## Correção

O `reindex` remove trechos órfãos, e a versão da base entra na chave dos caches. Decisão: [ADR-0002](../adr/0002-versionar-respostas-pela-base.md).

## Itens da suíte

- `inc03-removido-pergunta-ja-feita`
- `inc03-removido-pergunta-nova`
- `inc03-alterado-pergunta-ja-feita`
- `inc03-publicado-depois-da-pergunta`
