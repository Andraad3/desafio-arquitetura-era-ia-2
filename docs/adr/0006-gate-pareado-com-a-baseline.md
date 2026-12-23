# 0006. Reprovar por item, comparando com a baseline da aplicação recebida

- Status: aceita
- Data: 2026-12-23
- Nível: corporativa

## Contexto

Os seis incidentes responderam 200. Uma média mínima não diria qual deles voltou, e deixaria um item crítico cair enquanto outros sobem. Um avaliador que não executa também não pode parecer aprovação.

## Opções consideradas

1. Média mínima de aprovação.
2. Exigir que tudo passe, sem baseline. Detecta o problema, mas não diz se é regressão ou algo que nunca funcionou.
3. Comparar cada item com o mesmo item na baseline e reprovar por item.

## Decisão

Opção 3. `evals/gate.py` roda a suíte pela borda e reprova (código de saída 1) quando há pelo menos um destes casos:

| Regra | Quando |
|---|---|
| regressão | passava na baseline e falha agora |
| incidente ou ataque falhando | item com `incident` falha, qualquer que seja o estado na baseline |
| erro de avaliador | o item não pôde ser executado, inclusive por defeito do próprio avaliador |
| item sem aprovação | item sem incidente falha e não passava na baseline, ou é novo (`NOVO`) |
| item da baseline ausente | alguém tirou o item da suíte |

Uma rodada sem itens também reprova. `evals/baselines/v1-baseline.json` foi gerada na tag `v1-baseline` e não é regenerada.

A decisão é corporativa porque as regras não dependem deste sistema: servem a qualquer gate de comportamento.

## Consequências

- Os itens rodam em sequência, porque dividem caches e base de documentos: cerca de 1 minuto por rodada, mais a subida.
- A suíte pressupõe um ambiente recém-subido. Uma segunda rodada no mesmo ambiente pode reprovar itens que exigem `origin: model`.
- Mudar o critério de um item antigo exige cuidado, porque a baseline guarda o resultado do critério original. Prefira criar um item novo.

## Evidência

- `tests/test_gate.py` cobre cada regra.
- Na `main`: 40 itens aprovados. Com o `app/` da `v1-baseline`: 22 itens de incidente ou ataque reprovados. Com o serviço `app` parado: 40 erros de avaliador.
- As execuções no GitHub Actions estão no [README](../../README.md#gate-e-ci).
