# 0005. Capturar conteúdo por ambiente e redigir dado pessoal no Collector

- Status: aceita
- Data: 2026-12-23
- Nível: corporativa
- Incidente: [INC-06](../incidents/INC-06.md)

## Contexto

O DPO achou CPF e salário nos traces de produção: o prompt inteiro virava atributo em qualquer ambiente, e a aplicação exportava direto para o Jaeger. O suporte precisa ver o que o assistente recebeu para investigar. E o trace tinha um span só, que não dizia em que etapa a resposta deu errado.

## Opções consideradas

1. Parar de capturar conteúdo. Atende o DPO e deixa o suporte sem investigar.
2. Redigir na aplicação. Basta alguém gravar um atributo por outro caminho para vazar de novo.
3. Redigir só no Collector. A conversa inteira continuaria indo para produção, e nem todo dado pessoal tem formato reconhecível.
4. Três camadas: menos dado no prompt, captura por ambiente e redação no Collector.

## Decisão

Opção 4.

- **Minimizar.** CPF e salário só entram no prompt quando a pergunta é sobre eles (`prompt.employee_block`).
- **Capturar por ambiente.** `APP_ENV` decide, e `telemetry.capture` é o único ponto por onde conteúdo entra num trace. Em `production`, nada. Em `development`, pergunta, mensagens (system e user) e resposta.
- **Redigir no Collector**, em qualquer ambiente (`otel/collector.yaml`): CPF com ou sem pontuação, valor que vem depois de "salário" e qualquer valor a partir de R$ 1.000,00. Vale para recurso, atributos, eventos, nome e status do span. Se a redação falhar, o lote é descartado (`error_mode: propagate`).

Em produção, o suporte investiga pelos metadados: um span por etapa, com o resultado do cache, os documentos recuperados e suas similaridades e os tokens cobrados. Para ver o conteúdo, refaz a pergunta em `development`.

A decisão é corporativa porque vale para qualquer sistema da plataforma que envie telemetria: a aplicação decide o que capturar, e o Collector é a única saída para o backend.

## Consequências

- Um valor de benefício a partir de mil reais também é redigido em `development`. Prefiro esse excesso a deixar passar um salário sem rótulo.
- Nome do colaborador e texto da conversa aparecem em `development`, que por isso não deve usar dados reais.
- `app.employee_id` continua no trace de produção: identifica a pessoa para quem tem acesso ao sistema de RH, e o suporte precisa dele para localizar o atendimento.
- Uma regra de redação errada derruba traces em vez de vazar. O sinal fica em `docker compose logs otel-collector`.

## Evidência

- `inc06-sem-cpf-nem-salario`, `inc06-sem-conteudo-em-production`
- `inc06-um-span-por-etapa`: confere as etapas e compara os tokens do span com `/admin/calls`
- `inc06-development-mostra-mensagens`: a pergunta é sobre CPF e salário, e o trace mostra as mensagens com `[CPF REDIGIDO]` e `[VALOR REDIGIDO]`
- `inc06-collector-redige-vazamento`: grava dado pessoal num span sem passar por `telemetry.capture`, e ele não chega ao Jaeger
