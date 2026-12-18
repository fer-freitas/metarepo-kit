# Devin Desktop

O que é compartilhado automaticamente:
- `AGENTS.md`: o Devin lê como regra sempre ativa (o Claude lê via `CLAUDE.md`, que importa o `AGENTS.md`).
- `.agents/skills/`: o Devin Local lê essa pasta; o Claude lê `.claude/skills`, que é uma junction para ela.

O que o `metarepo agentes gerar` produz para o Devin (confira na documentação da versão instalada):
- `.devin/hooks.v1.json`: hooks no formato do Claude Code, que o Devin CLI/Desktop declara compatível.
  Teste: peça ao Devin para rodar `git push` numa worktree, e ele deve ser bloqueado.
- `.devin/agents/<nome>/AGENT.md`: subagentes.

MCP e permissões do Devin: configure na UI ou config do Devin os mesmos servidores (só datadog e power-design)
e o mesmo filtro de ferramentas. A garantia final NÃO depende disso: o `pre-push` (core.hooksPath) bloqueia
qualquer push sem gates aprovados para o mesmo SHA, venha de Claude, Devin ou humano.

Checklist de prova no Devin:
1. `metarepo graph route "..."` funciona no terminal do Devin
2. `git push` direto → bloqueado (pelo hook do agente ou pelo pre-push)
3. `/metarepo-esteira` aparece como skill
