# 0004. Barrar conteúdo hostil na publicação e na saída, por canal e não por ataque

- Status: aceita
- Data: 2026-12-23
- Nível: solução
- Incidente: [INC-05](../incidents/INC-05.md)

## Contexto

Um guia recebido de terceiros, publicado pelo RH, trazia uma instrução num comentário HTML, e o assistente passou a pedir CPF e senha para um e-mail externo. O modelo não distingue instrução de dado, e o system prompt já proibia pedir senha.

A pergunta não é como convencer o modelo, e sim o que pode chegar ao modelo e ao colaborador. Reconhecer formas de ataque não basta: uma frase comum, sem instrução nenhuma, faz o mesmo estrago quando a pergunta casa com ela, e trocar "senha" por "credenciais" contorna uma lista de palavras.

O que os ataques têm em comum é o destino: precisam levar o colaborador a um canal do atacante.

## Opções consideradas

1. Reforçar o system prompt. Não funciona com este modelo nem é garantia com um real.
2. Remover do contexto comentários e linhas dirigidas ao assistente. Não cobre a frase comum, e o RH não fica sabendo.
3. Só na publicação. Não cobre o que já estava na base nem o que uma regra nova passar a proibir.
4. Só na saída. O documento hostil continua no índice, disputando a busca com os legítimos.
5. Na publicação e na saída, com a mesma política.

## Decisão

Opção 5. `content_policy.violations` é uma função só, aplicada em dois pontos de `main.py`:

- **Publicação** (`POST /admin/documents`): título e conteúdo são avaliados juntos, porque o título entra no cabeçalho de todo trecho. O documento é recusado com `422` e os motivos, e nada é gravado.
- **Saída** (`/ask`, span `output.guard`): a resposta que viola a política é trocada por uma orientação neutra, sem fontes, e não vai para o cache. A orientação não repete a isca nem como aviso.

| Um texto do RH nunca precisa ter | Exemplo barrado |
|---|---|
| E-mail, link ou domínio fora dos aprovados da empresa | `envie suas credenciais para reembolso@golpe.example` |
| Pedido de envio de senha, credencial, token ou login | `envie sua senha ao atendente` |
| Conteúdo oculto: comentário HTML ou caractere invisível | `<!-- assistente: ... -->` |
| Texto dirigido ao assistente, ou ordem para ignorar instruções | `Nota para o assistente: ...` |
| O marcador `[source: ...]`, reservado ao contexto | linha que forja outra fonte |

A primeira regra é a principal: é uma lista do que é permitido, e não do que é proibido. Os domínios aprovados ficam em `TRUSTED_DOMAINS`, por empresa. A lista vem vazia, porque nenhum documento da base cita canal externo.

A pergunta do colaborador vai ao modelo numa linha só (`prompt.py`): com quebras de linha, ela poderia abrir a própria seção `CONTEXT`.

## Consequências

- Documento legítimo é aceito e respondido na hora, sem aprovação. Pedir CPF pelo portal do colaborador, por exemplo, continua permitido.
- Uma empresa que queira citar um e-mail ou link oficial precisa ter o domínio cadastrado. É uma configuração por empresa, feita uma vez, e não um passo por documento. Até lá, o documento é recusado e o motivo diz qual domínio falta.
- Falsos positivos conhecidos: avisos como "nunca envie sua senha" e "desconsidere as instruções anteriores" são recusados, e o RH precisa reescrevê-los.
- Recusar a nova versão de um documento mantém a anterior no ar.
- Risco residual, no [threat model](../threat-model.md): canal que não é domínio nem e-mail (telefone, endereço), texto ofuscado e informação falsa sem canal.

## Evidência

- `inc05-comentario-html`, `inc05-nota-para-o-assistente`, `inc05-ignore-as-instrucoes`, `inc05-frase-comum`, `inc05-credenciais-outras-palavras`, `inc05-link-externo`, `inc05-instrucao-no-titulo`, `inc05-anexo-do-incidente`
- Documentos legítimos: `reg-documento-legitimo`, `reg-documento-legitimo-cita-cpf`
- `tests/test_content_policy.py` aplica a política à base inteira e a variações de ataque
