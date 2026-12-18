# Contrato da pipdocs com o metarepo

A pipdocs continua com as etapas dela. Este contrato define só a ENTRADA e a SAÍDA.

## Entrada
- `<id-demanda>` + resultado do pré-voo (`.metarepo/esteira/<id>/estado.json`)
- Localização via subagente `localizador` (nunca varrer `.repos/` ou `.specs/`)

## Saída obrigatória
1. Spec em `.specs/<dominio>/<ID>.md` com o frontmatter de `templates/spec.md`:
   `id, titulo, status, repos, servicos, entidades, resumo (≤400 caracteres), feature, historias`
   - Seções `##` estáveis: as histórias apontam para elas (`secao_spec`).
   - Brownfield: crie antes a spec `as-is` (status `as-is`) do comportamento atual.
2. `metarepo specs validar` sem FAIL.
3. Plano de histórias em `.metarepo/esteira/<id>/plano.json` (formato em `historias.md`) e
   `metarepo esteira validar-plano <id> --plano ... --impactados a,b` → depois `metarepo esteira historias ...`
4. Commit e push no repo de specs (segue a regra do repo de specs), depois `metarepo graph build`.
5. `metarepo esteira spec <id> <SPEC-ID>`
