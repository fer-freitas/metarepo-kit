---
name: metarepo-onboarding
description: Configura o metarepo dentro da empresa a partir do ambiente real — skills, cards dos repos, specs, MCPs, contrato do ServiceNow e mapa de etapas da pipdocs/pipdev. Use quando o usuário pedir para instalar, configurar, revisar ou ajustar o metarepo, ou depois de adicionar repo ou skill nova. Não use no dia a dia de demandas (use /metarepo-esteira).
disable-model-invocation: true
---

# Onboarding do metarepo

Tudo roda localmente. Não envie código nem dados da empresa para fora.

## Passo 0 — linha de base
`metarepo contexto` → anote o total. No Claude Code, rode também `/context`.

## Passo 0.4 — regras antigas
Se existir `docs/antigo/` (criado pelo `metarepo adotar`): traga para o `AGENTS.md` só as regras do antigo que ainda
valem e não repetem as do kit, sempre curtas e sem nada dinâmico. Passe permissões e MCPs de
`docs/antigo/claude-settings.json` para a seção `[agentes]` do `metarepo.toml`. Depois apague `docs/antigo/` e faça commit.

## Passo 0.5 — um projeto só (pipflow → metarepo)
Se as skills ainda estão no repo pipflow: com o metarepo commitado e limpo, rode
`metarepo unificar <url-do-pipflow> --pasta-skills <subpasta das skills>`.
O histórico do pipflow é preservado. Skill em CONFLITO (mesmo nome nos dois lados): mova a versão do pipflow
com `git mv pipflow-legado/<caminho>/<skill> .agents/skills/<skill>-pipflow` e una as duas com
`metarepo skills unir <skill> <skill>-pipflow --nome <skill>`. Depois: faça a triagem do que sobrou em `pipflow-legado/`, ajuste as referências
apontadas, corrija o que o `metarepo skills validar` reprovar e arquive o repo pipflow com um README apontando para cá.

## Passo 0.6 — uma skill por etapa
`metarepo skills sobreposicao` → para cada grupo confirmado, `metarepo skills unir ... --nome ...` e reescreva o
SKILL.md seguindo `references/unir-skills.md` (ex.: `metarepo-refinamento` + `pipdocs` → `metarepo-refinamento`).

## Passo 1 — varredura
`metarepo onboard` → leia `.metarepo/onboarding/relatorio.md` (seções 1 a 7).

## Passo 2 — manifesto
Complete os `PREENCHER` do `metarepo.toml` com o usuário, numa rodada só de perguntas:
repos e URLs, tipo, `pr` (só o KaaS é `manual`), contas AWS e perfis por ambiente, política de versões,
cobertura mínima, `datadog_service` de cada repo. Depois: `metarepo sync` e `metarepo graph build`.

## Passo 3 — skills (assertividade)
Para cada skill com problema no relatório, siga `references/descricoes-skills.md`.

## Passo 4 — MCP
Peça ao usuário a lista de ferramentas de cada servidor (`/mcp`), grave em `.metarepo/mcp-tools.json`
e rode `metarepo agentes gerar`. Só ficam liberadas as que batem com `[agentes.mcp_permitidas]`.

## Passo 5 — cards
Para cada `cards/<repo>.md` com `revisado: false`: complete resumo, depende_de, publica, consome e padroes
usando `metarepo graph local <repo> "<termo>"` (nunca varrer o repo). Marque `revisado: true`.

## Passo 6 — ServiceNow
Adapte o script da `metarepo-servicenow` ao contrato de `references/contrato-servicenow.md` e configure
`[servicenow] comando`. Teste com `metarepo esteira` em modo rascunho primeiro (comando vazio).

## Passo 7 — pipdocs e pipdev
Siga `references/mapa-etapas.md`: mapeie as etapas (~14) para gates, referências e subagentes.

## Passo 8 — specs
Specs sem frontmatter: adicione SÓ o frontmatter de `templates/spec.md` (não reescreva o conteúdo).
`metarepo specs validar`.

## Passo 9 — Devin Desktop
Siga `references/devin.md`.

## Passo 10 — prova
`metarepo contexto` (compare com o passo 0), e depois uma demanda pequena em modo `refino`, ponta a ponta.
