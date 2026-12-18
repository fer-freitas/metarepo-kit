# Unir skills que fazem a mesma coisa

Objetivo: **uma skill por etapa do fluxo**. Duas skills para a mesma etapa (ex.: `metarepo-refinamento` + `pipdocs`)
confundem o agente, duplicam contexto e fazem cada pessoa seguir um caminho diferente.

## Quando unir
- As duas atuam na MESMA etapa (refino, desenvolvimento, investigação, operação de banco...).
- Uma é "versão nova" da outra, ou foram criadas por pessoas diferentes para o mesmo fim.
- Uma chama a outra sempre, sem que nada mais use a chamada (são de fato uma só).

## Quando manter separadas
- Pré-requisito usado por várias (`metarepo-aws-login`, `metarepo-worktree`).
- Etapas diferentes, mesmo que no mesmo assunto (refinar ≠ desenvolver).
- Orquestrador × executor: `metarepo-esteira` só orquestra; quem faz o refino é a skill de refino.

## Mapa-alvo sugerido (ajuste aos nomes reais)
| Etapa | Skill final | Normalmente absorve |
|---|---|---|
| orquestração (modos, pré-voo) | `metarepo-esteira` | qualquer "pipeline", "fluxo", "orquestrador" |
| refinamento, spec, Feature/histórias | `metarepo-refinamento` | `pipdocs`, skills de spec, de quebra de histórias |
| desenvolvimento de história | `metarepo-desenvolvimento` | `pipdev`, skills de implementar/codar/testar |
| investigação | `metarepo-investigacao` | skills de debug, logs, incidente |
| ServiceNow e board | `metarepo-servicenow` | iuclick, board, chamado |
| KaaS | `metarepo-kaas` | deploy, cluster |
| banco | `metarepo-bancodados` | conexão, consulta, migração |
| pré-requisitos | `metarepo-aws-login`, `metarepo-worktree` | — |

## Como unir (passo a passo)
1. `metarepo skills sobreposicao` → grupos candidatos. Confirme cada grupo com o critério acima.
2. `metarepo skills unir <a> <b> [...] --nome metarepo-<assunto>`
   - move tudo com `git mv` (histórico preservado); os SKILL.md originais ficam em `references/<nome>-original.md`
   - troca os nomes antigos pelo novo no AGENTS.md, nos subagentes, nas outras skills e nos docs
3. Reescreva o `SKILL.md` novo:
   - **descrição**: uma frase + "Use quando ..." com os gatilhos das duas + "Não use para ...".
   - **corpo**: UMA lista de etapas. Etapa repetida = fica a versão mais completa. Etapa que só uma tinha = entra.
     Conflito de regra entre as duas → registre a escolha em "Decisões" no fim do SKILL.md e pergunte ao usuário
     só se as duas forem razoáveis e a escolha mudar o resultado.
   - detalhe de cada etapa → `references/<etapa>.md`; o SKILL.md só roteia (meta: < 2.500 tokens).
   - scripts: um só por função; se havia dois para a mesma coisa, mantenha o mais completo e anote o descarte.
4. Apague os `references/<nome>-original.md` depois que todo o conteúdo útil foi absorvido.
5. `metarepo skills validar` (reprova enquanto houver "UNIÃO PENDENTE"), `metarepo agentes gerar`, `metarepo contexto`.
6. Commit: "une <a> e <b> em <novo>".
