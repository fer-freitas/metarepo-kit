# Contrato da pipdev com o metarepo

## Entrada
Só o pacote `.metarepo/esteira/<id>/pacotes/<historia>.md` (gerado por `metarepo esteira pacote`), que já traz
a seção da spec, os critérios, os padrões do repo, as premissas e as decisões. NÃO carregar o histórico do refinamento.
Roda dentro do subagente `executor`, uma instância por história. Para arquivo:linha, use `metarepo graph local` direto: um subagente não chama outro (Claude Code e Devin).

## Durante
- Só na worktree `pasta de worktrees (`[workspace] pasta_worktrees`)`.
- Seguir os PADRÕES DO REPO (card em `cards/<repo>.md`), mesmo que não sejam o ideal.
- Diffs pequenos; commits com o id da história na mensagem.

## Saída obrigatória (por etapa)
Cada etapa da pipdev declara os gates que precisa (mapa em `metarepo-onboarding/references/mapa-etapas.md`):
- código → `config, versoes, testes, ci`
- infra/KaaS → `versoes, aws, terraform, ci`
- legado → + `caracterizacao`
Final: subagente `validador` APROVADO → `metarepo push <repo> <historia>`.
