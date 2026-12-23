# 0003. Ordenar o prompt do mais estável para o mais volátil

- Status: aceita
- Data: 2026-12-23
- Nível: corporativa
- Incidente: [INC-04](../incidents/INC-04.md)

## Contexto

O provider cobra 10% do preço pela entrada que repete o prefixo de uma chamada recente, a partir de 1.024 tokens. A feature de 12/08 pôs a data e a hora, com microssegundos, na primeira linha do system prompt. O prefixo passou a mudar em toda chamada, e o custo triplicou sem nenhum erro.

O modelo precisa continuar recebendo a data e a hora.

## Opções consideradas

1. Remover a data. Desfaz uma feature pedida pelo produto.
2. Arredondar a data (dia ou hora) no mesmo lugar. O cache ainda quebra a cada virada, e o modelo perde a hora atual.
3. Pôr a data no fim do system prompt. Funciona, mas o system prompt deixa de ser constante, e a próxima mudança volta a quebrá-lo com facilidade.
4. System prompt constante e tudo o que varia na mensagem do usuário.

## Decisão

Opção 4. O system prompt é a constante `MANUAL`. A data vai na linha `DATA E HORA ATUAL` da mensagem do usuário, junto da pergunta e do contexto.

A decisão é corporativa porque vale para qualquer sistema que chame um modelo com cache por prefixo: o que é estável vem primeiro, e nada volátil entra no system prompt.

## Consequências

Medido em duas perguntas seguidas, em `/admin/calls`:

| | `cached_tokens` | Custo da chamada | Duração |
|---|---|---|---|
| Sem prefixo em cache | 0 | US$ 0,00446 | 1.308 ms |
| Com prefixo em cache | 1.408 | US$ 0,00134 | 804 ms |

- São 70% a menos por chamada, de volta ao patamar de antes de 12/08.
- O ganho depende de haver outra chamada nos últimos 5 minutos.
- Editar o `MANUAL` esfria o cache uma vez, na implantação.

## Evidência

- `inc04-prefixo-no-cache-do-provider`: a segunda chamada lê ao menos 1.024 tokens do cache.
- `inc04-modelo-recebe-data-e-hora`: a mensagem enviada ao modelo traz a data e a hora atuais. Sem este item, apagar a feature também "resolveria" o incidente.
