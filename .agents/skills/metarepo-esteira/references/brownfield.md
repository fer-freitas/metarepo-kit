# Brownfield — mexer em legado com segurança

1. **Spec as-is primeiro.** Gere pela pipdocs (modo brownfield) a spec do comportamento atual a partir do código
   (`status: as-is`), só com o que o código faz HOJE. A spec da mudança referencia a as-is.
2. **Impacto:** `metarepo graph impacto <repo> [recurso]` + `metarepo graph local <repo> "<classe>"`
   (veja "usado por" e os hotspots: arquivo que muda muito tem dono, então consulte o card).
3. **Testes de caracterização ANTES de alterar.** Eles fixam o comportamento atual (golden master):
   - xUnit: `[Trait("Category","Caracterizacao")]` | NUnit/MSTest: `[Category("Caracterizacao")]`
   - registram a saída atual, incluindo comportamentos estranhos (não é para "corrigir" aqui)
   - `metarepo validate <repo> --pasta <wt> --gates caracterizacao` precisa passar ANTES da mudança
4. **Mude pouco:** siga os padrões locais do card (versão do .NET, ORM, DI). Nada de modernizar junto.
5. **Depois:** caracterização + testes novos passando. Comportamento que mudou fora do escopo = bug.
6. **.NET Framework 4.x:** o grafo funciona sem compilar. Se build ou teste exigirem Windows/MSBuild,
   registre como premissa e rode os gates na máquina Windows.
