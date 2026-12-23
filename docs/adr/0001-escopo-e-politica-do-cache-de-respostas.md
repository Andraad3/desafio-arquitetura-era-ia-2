# 0001. Guardar no cache só o que depende da empresa, e pôr a empresa na chave

- Status: aceita
- Data: 2026-12-23
- Nível: solução
- Incidentes: [INC-01](../incidents/INC-01.md), [INC-02](../incidents/INC-02.md)

## Contexto

No INC-01, a Boreal recebeu do cache o vale-refeição da Estrela: a chave do cache exato e a busca do semântico só consideravam a pergunta. No INC-02, Carlos recebeu o saldo da Ana, e a própria Ana continuou recebendo o saldo antigo depois de uma mudança no sistema de RH.

Uma resposta sobre política depende da pergunta, da empresa e da versão da base. Uma resposta pessoal depende também de quem pergunta e do estado do sistema de RH naquele instante, e esse sistema não avisa quando muda.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo.
2. Empresa e colaborador na chave de tudo. Um colega deixa de aproveitar a resposta de política, e o saldo continua desatualizado.
3. Empresa e colaborador na chave das respostas pessoais, com validade curta. O saldo ainda fica errado até vencer.
4. Empresa na chave, e resposta pessoal fora do cache.

## Decisão

Opção 4.

- `cache.py`: empresa e versão da base ([ADR-0002](0002-versionar-respostas-pela-base.md)) entram no hash do cache exato e no `WHERE` do semântico. No semântico isso é um filtro, não um critério de similaridade: a resposta de outra empresa nem é candidata.
- `main.py`: `hr.is_personal` decide uma vez, antes dos caches. Pergunta pessoal não lê nem grava (`app.cache.result=bypass` no trace). A mesma decisão controla a consulta ao sistema de RH, então os dados do colaborador só entram no contexto de respostas que não vão para o cache.

## Consequências

- Toda pergunta pessoal custa uma chamada ao modelo. Com o prefixo no cache do provider ([ADR-0003](0003-ordenar-o-prompt-por-estabilidade.md)), são cerca de US$ 0,0013.
- Perguntas de política em primeira pessoa ("eu posso vender férias?") também ficam fora do cache. O erro da detecção por palavras-chave cai para o lado seguro.
- Uma consulta nova às tabelas de cache que esqueça a empresa reabre o INC-01. É o que os itens abaixo vigiam.

## Evidência

- INC-01: `inc01-exato-estrela-para-boreal`, `inc01-exato-boreal-para-estrela`, `inc01-semantico-entre-empresas`
- INC-02: `inc02-saldo-de-cada-um`, `inc02-saldo-atualizado`
- O cache continua servindo colegas, sem chamada nova em `/admin/calls`: `reg-cache-exato-mesma-empresa`, `reg-cache-semantico-mesma-empresa`
