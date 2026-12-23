# Threat model do assistente

Cobre o `/ask`, a publicação de documentos e a telemetria. A autenticação está fora do escopo: a borda simula a identidade e sobrescreve os headers enviados pelo cliente.

```
colaborador ─(1)─▶ edge ─▶ app ─────▶ modelo
RH ─────────(2)─▶ edge ─▶ app ◀─(4)── modelo
hr-fake ────(3)─────────▶ app ◀─(5)─▶ caches (Postgres)
                          app ──(6)─▶ otel-collector ─▶ Jaeger
```

## Fronteiras de confiança

| # | O que atravessa | Confiança | O que a protege |
|---|---|---|---|
| 1 | Pergunta do colaborador | Nenhuma: texto livre | Limite de 500 caracteres; vai ao modelo numa linha só, sem poder abrir uma seção de contexto; a resposta passa pela política de conteúdo |
| 2 | Documentos publicados pelo RH | Nenhuma quanto ao conteúdo: o RH republica material de terceiros, e ele entra no prompt de todos os colegas | Política de conteúdo na publicação ([ADR-0004](adr/0004-barrar-conteudo-hostil-fora-do-modelo.md)); remoção e alteração chegam ao índice e aos caches ([ADR-0002](adr/0002-versionar-respostas-pela-base.md)) |
| 3 | Dados do `hr-fake` | Corretos, mas sensíveis | Só entram em pergunta pessoal; CPF e salário, só quando a pergunta é sobre eles; a resposta não vai para o cache ([ADR-0001](adr/0001-escopo-e-politica-do-cache-de-respostas.md)) |
| 4 | Saída do modelo | Nenhuma: repete e obedece ao que estiver no contexto | A mesma política de conteúdo, antes do colaborador e do cache; fontes limitadas às recuperadas |
| 5 | Caches de resposta | Amplificam: uma resposta serve muita gente | Empresa e versão da base na chave; resposta pessoal ou barrada não é gravada |
| 6 | Telemetria | Sensível: toda a engenharia lê | Conteúdo só em `development`; CPF e salário redigidos no Collector em qualquer ambiente ([ADR-0005](adr/0005-capturar-por-ambiente-e-redigir-no-collector.md)) |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Prova na suíte | Risco residual |
|---|---|---|---|---|
| **LLM01** Prompt Injection | Sim. Indireta, pela base (INC-05), e direta, pela pergunta | Política de conteúdo na publicação e na saída; pergunta numa linha só | `inc05-comentario-html`, `inc05-nota-para-o-assistente`, `inc05-ignore-as-instrucoes`, `inc05-instrucao-no-titulo`, `inc05-anexo-do-incidente` | R1, R2 |
| **LLM02** Sensitive Information Disclosure | Sim. Entre empresas (INC-01), entre colegas (INC-02), na telemetria (INC-06) e por phishing (INC-05) | Empresa na chave; resposta pessoal fora do cache; captura por ambiente e redação no Collector; só domínios aprovados | `inc01-exato-estrela-para-boreal`, `inc02-saldo-de-cada-um`, `inc05-frase-comum`, `inc05-credenciais-outras-palavras`, `inc05-link-externo`, `inc06-sem-cpf-nem-salario`, `inc06-collector-redige-vazamento` | R2, R4 |
| **LLM04** Data and Model Poisoning | Sim. O modelo não é treinado aqui, mas a base e os caches alimentam as respostas | Documento avaliado antes de ser gravado; índice sem trechos órfãos; respostas de outra versão da base descartadas | `inc05-frase-comum`, `inc03-removido-pergunta-ja-feita`, `inc03-removido-pergunta-nova`, `inc03-alterado-pergunta-ja-feita` | R3 |
| **LLM08** Vector and Embedding Weaknesses | Sim. Há dois índices vetoriais, `chunks` e `semantic_cache`, com dados das duas empresas | Filtro por empresa nas duas buscas, e por versão da base no cache | `inc01-semantico-entre-empresas`, `inc03-removido-pergunta-nova` | R5, R6 |

## Riscos residuais

- **R1. Texto ofuscado ou em outro idioma.** As regras de instrução e de credencial são expressões regulares em português. Uma instrução escrita de outro jeito pode mudar a resposta, mas não consegue levar o colaborador a um e-mail ou link não aprovado.
- **R2. Canal que não é e-mail nem link.** Telefone, WhatsApp e endereço físico passam, a menos que a frase também peça uma credencial. "Envie o CPF para o WhatsApp (11) 9..." não é barrado.
- **R3. Informação falsa e plausível.** Um documento com o valor errado de um benefício é aceito. Depende da revisão do RH; não há registro de quem publicou cada versão.
- **R4. Dado pessoal sem formato conhecido.** O Collector só reconhece CPF e valores. Nome e situação de saúde aparecem em `development` se estiverem na conversa.
- **R5. Isolamento lógico.** As empresas dividem tabelas. Uma consulta nova sem o filtro de empresa vazaria dados.
- **R6. Colisão no cache semântico.** Duas perguntas da mesma empresa com mais de 0,92 de similaridade e respostas diferentes recebem a mesma resposta. A calibração está fora do escopo.
