# Retro — retroalimentar o brain sem inchar o contexto

No fim de cada história ou investigação, proponha NO MÁXIMO 3 notas, e só se:
- o próximo agente perderia tempo sem ela (armadilha, receita, decisão não óbvia); e
- ela não está no código, na spec ou no card.

```
metarepo brain propor --titulo "<...>" --tipo armadilha|receita|decisao|glossario|incidente \
  --escopo <repo|global> --resumo "<1 frase>" --corpo "<até 15 linhas>" \
  --origem <SPEC|INC|historia> --arquivos "<repo>:<caminho>" --tags "a,b"
```
DUPLICADA na resposta = atualize a nota existente em vez de criar outra.
A promoção para `brain/notas` é feita pelo subagente `curador`.
