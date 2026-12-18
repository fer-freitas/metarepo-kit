# Mapear as etapas da pipdocs e da pipdev

Para cada etapa (são ~14), preencha a tabela em `docs/mapa-etapas.md` do metarepo:

| # | skill | etapa | produz | lê/escreve | pesada? | onde roda | gates na saída |
|---|---|---|---|---|---|---|---|

Regras para decidir:
- **onde roda**: etapa que lê muito (análise de impacto, varredura, logs) → subagente; o contexto principal recebe só o resumo.
- **referência**: cada etapa vira `references/<etapa>.md`. O SKILL.md lista as etapas e aponta para as referências.
- **gates**: etapa que produz código → `config, versoes, testes, ci`; que produz infra → `versoes, aws, terraform, ci`;
  em legado → `+ caracterizacao`. Spec → `metarepo specs validar`. Histórias → `metarepo esteira validar-plano`.
- **fusão**: duas etapas seguidas que leem a mesma coisa e não têm gate entre elas → junte.
- **perguntas**: nenhuma etapa pergunta ao usuário. Toda dúvida é levantada no pré-voo; o que aparecer depois vira
  `metarepo esteira decisao`.
- **contexto**: a pipdev nunca recebe o histórico da pipdocs, só ids (`contrato-pipdev.md`).

Depois de preencher: ajuste `[gates.por_tipo]` no `metarepo.toml` se algum tipo de repo precisar de outra combinação.
