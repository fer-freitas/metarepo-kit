# Arquitetura — onde está cada item do checklist

| # | Item | Implementação |
|---|---|---|
| 1 | Estrutura do repo pai | raiz, `.gitignore`, `README.md` |
| 2 | Manifesto + sync | `metarepo.toml`, `tools/metarepo/sync.py` |
| 3 | Grafo global + cards | `graph.py` (construir, route, impacto), `cards/`, `templates/card.md` |
| 4 | Grafo local | `localgraph.py` (.NET 4.x e 6+, Terraform, appsettings, churn), cache `.graphs/<repo>@<sha>` |
| 5 | Specs | `specs.py`, `templates/spec.md` |
| 6 | CLI de consulta | `cli.py` (`graph`, `specs`, `brain`) |
| 7 | AGENTS.md + hooks | `AGENTS.md`, `hooks.py` (pre/stop), `hooks/git/pre-push` |
| 8 | Subagentes | `agents/*.md` → gerados em `.claude/agents` e `.devin/agents` |
| 9 | Allowlist de skills/tools/MCP | `[agentes]` no toml, `agentsgen.py`, `metarepo-onboarding/references/descricoes-skills.md` |
| 10 | Medir contexto | `metarepo contexto`, `/context` |
| 11 | pipdocs/pipdev | `metarepo-esteira/references/contrato-*.md`, `metarepo-onboarding/references/mapa-etapas.md` |
| 12 | Gates | `gates.py` + evidências em `.evidencias/` |
| 13 | Claude + Devin | `AGENTS.md`, `.agents/skills` + junction, `agentsgen.py`, `push.py`, `pre-push` |
| 14 | CI local | `ci.py` (espelho dos workflows), `push.checks` (reexecução de falha de infra) |
| 15 | Investigação | `agents/investigador.md`, `metarepo-esteira/references/investigacao.md` |
| 16 | Brownfield | `references/brownfield.md`, gate `caracterizacao`, hotspots no grafo, spec `as-is` |
| 17 | Execução local | `runlocal.py` (`metarepo run/down`) |
| 18 | Brain | `brain.py`, `agents/curador.md`, `references/retro.md` |
| 19 | Modos + Feature/histórias | `esteira.py`, `metarepo-esteira/SKILL.md`, `references/historias.md` |
| 20 | Pré-voo | `esteira.preflight/chamado`, `references/preflight.md`, `templates/preflight.md` |
| 21 | Kit portável | `install.cmd`, `setup.py`, `onboard.py`, `examples/demo`, `tests/` |
| 22 | Unificação pipflow → metarepo | `unificar.py` (`metarepo unificar`), gate `skills` (`metarepo skills validar`) |
| 23 | Uma skill por etapa | `skillsmerge.py` (`skills sobreposicao`, `skills unir`), `references/unir-skills.md` |
| 24 | Contexto mínimo em todas as fases | subagentes `analista` e `executor`, `metarepo esteira pacote`, mapa de contexto na `metarepo-esteira` |
| 25 | Economia de tokens | `execsaida.py`, `diffresumo.py`, `datadog.py`, `metricas.py`, guardas de Read/comando verboso em `hooks.py`, `model` nos subagentes |
