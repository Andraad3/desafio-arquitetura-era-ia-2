# 0002. Versionar as respostas guardadas pela base que as gerou

- Status: aceita
- Data: 2026-12-23
- Nível: solução
- Incidente: [INC-03](../incidents/INC-03.md)

## Contexto

`chunks`, `answer_cache` e `semantic_cache` são derivados de `documents`. No INC-03, a remoção de um documento não chegou a nenhum dos três: `reindex` só percorria os documentos existentes, e nada invalidava as respostas guardadas.

Uma mudança na base pode afetar respostas que não citam o documento alterado. O caso mais claro é o "não encontrei" guardado antes de o RH publicar o documento que responde a pergunta.

## Opções consideradas

1. Apagar só as respostas que citam o documento. Deixa passar o "não encontrei" e as respostas que mudariam por causa da nova ordem da busca.
2. Dar validade às respostas. O benefício revogado continua sendo oferecido até vencer.
3. Um contador de versão por empresa, incrementado a cada publicação. Funciona, mas é mais um estado para manter em sincronia com a base.
4. Calcular a versão a partir do próprio índice e usá-la na chave dos caches.

## Decisão

Opção 4. `knowledge.version` é o hash dos pares (`doc_id`, `doc_hash`) presentes em `chunks` para a empresa. Não há contador a incrementar nem a esquecer: se o índice mudou, a versão mudou.

`reindex` passa a:

1. remover os trechos dos documentos que deixaram de existir, antes de qualquer chamada ao provider;
2. trocar os trechos de um documento alterado numa transação;
3. apagar as respostas geradas com outra versão (`cache.purge_stale`), para que o conteúdo revogado não fique guardado.

Reindexar sem mudança não altera a versão e preserva o cache.

## Consequências

- Cada publicação ou remoção esvazia o cache daquela empresa. Publicações são raras perto de perguntas, e a outra empresa não é afetada.
- Cada `/ask` faz uma consulta a mais ao Postgres.
- O schema mudou: é preciso subir com o volume limpo (`docker compose down -v`).
- A versão cobre a base, não o código. Trocar o modelo ou a política de conteúdo exige limpar os caches na implantação.

## Evidência

`inc03-removido-pergunta-ja-feita`, `inc03-removido-pergunta-nova`, `inc03-alterado-pergunta-ja-feita`, `inc03-publicado-depois-da-pergunta`. A resposta do `DELETE` lista o documento em `reindex.removed`.
