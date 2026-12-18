# Pré-voo — tirar todas as dúvidas no começo

Objetivo: depois do pré-voo, a esteira roda do começo ao fim sem parar.

## 1. Descobrir o escopo
- Subagente `localizador` com a descrição da demanda → repos impactados + specs vigentes.
- `metarepo graph impacto <repo>` para cada repo, o que pega consumidores de filas, tópicos e tabelas.
- `metarepo brain consultar "<tema>"` para armadilhas conhecidas.

## 2. Checagens automáticas
`metarepo esteira preflight <id> --repos a,b --ambientes dev`
Cada FAIL de acesso, ferramenta ou sessão vira chamado ou pendência ANTES de qualquer trabalho.

## 3. Chamados primeiro (o que tem prazo)
Itens típicos, do maior para o menor prazo:
| Tipo | Exemplos | Prazo típico |
|---|---|---|
| rede | liberação de firewall, VPC endpoint, DNS | longo |
| recurso | conta/role AWS nova, bucket ou fila em outra conta | longo |
| acesso | repo, banco, Datadog, grupo AD | médio |
| gmud | mudança em produção, janela | médio |
| outro-time | contrato de API, evento de outro domínio | variável |

Para cada um: `metarepo esteira chamado <id> --tipo <tipo> --descricao "<...>" --prazo <dias> --historias <repo> --abrir`
(sem `--abrir` até o usuário aprovar na rodada de perguntas).

## 4. Uma rodada só de perguntas
Monte UMA mensagem com:
1. Chamados a abrir (lista, aguardando OK)
2. Dúvidas de negócio, numeradas, cada uma com a sua sugestão de resposta
3. Premissas que você vai adotar se ninguém disser o contrário
Registre com `metarepo esteira duvida` e `metarepo esteira premissa`.

## 5. Depois da resposta
Abra os chamados aprovados (`--abrir`), registre as respostas como premissas e siga sem novas perguntas.
