---
name: metarepo-esteira
description: Orquestra uma demanda de ponta a ponta no metarepo. Modos refino (só pipdocs), completo (pipdocs, aprovação, pipdev) e dev (só pipdev a partir de história ou spec). Use quando o usuário chamar /metarepo-esteira ou pedir para refinar e/ou desenvolver uma demanda. Não use para dúvidas pontuais de código, investigação de incidente (metarepo-investigacao) ou operações isoladas no ServiceNow.
disable-model-invocation: true
---

# Esteira do metarepo

Argumentos: `<id-demanda> <modo> "<descrição>"` (ou `dev <id-historia|id-spec>`).
O estado fica em `.metarepo/esteira/<id>/`, então qualquer agente retoma com `metarepo esteira status <id>`.

## Etapa 0 — Pré-voo (sempre, em todos os modos)
Leia `references/preflight.md` e siga. Resumo:
1. `metarepo esteira iniciar <id> --modo <modo> --titulo "<...>"`
2. Subagente `analista` → repos impactados, contratos, chamados e dúvidas prováveis (o detalhe fica em
   `.metarepo/esteira/<id>/analise.md`) → `metarepo esteira preflight <id> --repos a,b`
3. Classifique tudo em: **chamados** (abrir primeiro, pelo maior prazo) → **dúvidas** (todas numa rodada só) → **premissas** (registrar com o valor adotado).
4. Faça UMA pergunta consolidada ao usuário, incluindo a aprovação dos chamados. Depois disso, não pergunte mais nada até o fim.

## Modo refino
Chame a `pipdocs` com o contrato de `references/contrato-pipdocs.md`. Ela termina com:
- spec em `.specs/` com o frontmatter do template (`templates/spec.md`), validada por `metarepo specs validar`
- `metarepo esteira historias <id> --plano <plano.json> --impactados a,b`, que cria a Feature e uma história por repo (gate)
- commit no repo de specs e `metarepo graph build`

## Modo completo
Refino → **checkpoint**: mostre a Feature, as histórias e as premissas e peça aprovação → `metarepo esteira fase <id> dev`
→ **limpe o contexto** (`/clear` no Claude Code, sessão nova no Devin): o estado está em arquivo.
   Retome com `metarepo esteira status <id>`, que já traz a linha de retomada.
→ siga o modo dev **em contexto novo** (subagente ou sessão nova), passando só `<id>`.

## Modo dev — uma história = um subagente
O contexto principal só orquestra e guarda as linhas de resultado. Nada de código ou spec inteira aqui.
Para cada história de `metarepo esteira proxima <id>` (já vem na ordem de dependência):
1. `metarepo esteira avancar <id> <historia> em_dev` e `metarepo esteira pacote <id> <historia>`
   → `.metarepo/esteira/<id>/pacotes/<historia>.md` (seção da spec, critérios, padrões do repo, premissas, decisões, brain)
2. Subagente `executor` com SÓ o caminho do pacote. Ele cria a worktree e implementa com a `pipdev`
   (`references/contrato-pipdev.md`); se for legado, segue `references/brownfield.md`.
3. Subagente `validador` (contexto limpo) confere os gates e os critérios.
4. Guarde só o resumo de 5 linhas do executor e do validador. Retro: `references/retro.md`.
Histórias sem dependência entre si podem rodar em executores paralelos.
Se o contexto principal passar de ~50% (veja `/context`), rode `/compact` entre histórias; nunca no meio de uma.
No fim de cada fase: anote o `/cost` com `metarepo metricas fase <id> <fase> <tokens>`.

História bloqueada por chamado: pule para a próxima liberada. No fim, `metarepo esteira status <id>`.
Quando o chamado for resolvido: `metarepo esteira retomar <id>`.

## Mapa de contexto (quem lê o quê)
| Fase | Quem faz o trabalho pesado | O que volta ao contexto principal |
|---|---|---|
| pré-voo / análise | subagente `analista` (grafo, impacto, as-is) | resumo de ~30 linhas; detalhe em `analise.md` |
| refino | `pipdocs` no principal, lendo só o resumo da análise + specs por seção | spec, plano de histórias |
| desenvolvimento | subagente `executor` por história, a partir do pacote | ~5 linhas por história |
| localização | subagente `localizador` (chamado só pela esteira); dentro de outro subagente, `metarepo graph` direto | arquivos:linha + plano |
| validação | subagente `validador` | veredito + evidência |
| investigação | subagente `investigador` | diagnóstico de ~30 linhas |
No modo completo, o desenvolvimento começa em contexto novo (sessão nova ou subagente), passando só `<id>`.

## Regras
- Dúvida nova durante a execução: escolha o padrão mais seguro e registre com `metarepo esteira decisao <id> "<...>"`.
- Ação irreversível (apply em prod, dado de produção): não execute. Liste no relatório final para aprovação.
- Relatório final: histórias × status, evidências, decisões tomadas, chamados pendentes.
