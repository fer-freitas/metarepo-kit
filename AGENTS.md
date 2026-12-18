# Metarepo — regras do workspace

Workspace da squad. Os repos do time ficam em `.repos/` e as specs em `.specs/`. As duas pastas são ignoradas pelo git.
O comando `metarepo` (ou `python tools/run.py`) é a interface para tudo. A saída dele é curta de propósito.

## Fluxo obrigatório para localizar código
1. `metarepo graph route "<pedido>"` → repos candidatos + specs + notas do brain
2. `metarepo graph local <repo> "<termo>"` → arquivo:linha
3. Ler **só** os arquivos apontados. Sem grep/find/ls às cegas em `.repos/` ou `.specs/`, que o hook bloqueia.
4. Specs: `metarepo specs ler <id>` (índice) → `--secao "<nome>"`. Nunca ler a spec inteira sem necessidade.
5. Brain: `metarepo brain consultar "<termo>"`. Nunca abrir `brain/` direto.

## Economia de contexto
- Build, teste, Terraform, Docker: `metarepo exec -- <comando>` (resumo; log em arquivo). Direto é bloqueado.
- Arquivo com mais de 400 linhas: só com trecho (offset/limit). Revisão: `metarepo diff <repo> <historia>`.
- Datadog: `metarepo datadog logs|monitor` (agregado) antes do MCP.
- Este arquivo e as descrições de skill não levam nada dinâmico (data, status, sprint): isso quebra o cache.

## Regras que não se negociam
- Trabalho só em worktree: `metarepo worktree criar <repo> <historia>`. Nunca editar o clone em `.repos/`.
- Saída só por `metarepo push <repo> <historia>`, que roda os gates e faz o push.
  O PR é criado pela Action. O agente **nunca** abre PR, exceto em repo com `pr = "manual"` (KaaS), e mesmo lá só via `metarepo push`.
- Todas as skills (inclusive pipdocs e pipdev) vivem em `.agents/skills/` deste repo. Mudança em skill = commit aqui,
  validado por `metarepo skills validar`.
- Proibido: `git push` direto, `--no-verify`, `gh pr create/merge`, `terraform destroy`, apply em produção e git
  destrutivo (`reset --hard`, `clean -f`, `branch -D`, `checkout --force`, `restore .`, `stash drop`, push forçado).
- "Pronto" = gates aprovados (`metarepo validate`). Nunca declarar sucesso sem evidência.
- Uma história por repo (regra da empresa). Feature + histórias saem da pipdocs via `metarepo esteira historias`.
- Dúvida no meio da execução não para o fluxo: decida pelo padrão mais seguro e registre em `metarepo esteira decisao`.
- Ação irreversível (apply em prod, alteração de dados) fica para o fim, com aprovação humana.

## Qual skill usar
| Intenção | Skill |
|---|---|
| demanda nova, refinamento, desenvolvimento (modos refino, completo, dev) | `/metarepo-esteira` |
| refinamento e specs | `pipdocs` (chamada pela esteira) |
| desenvolvimento de história | `pipdev` (chamada pela esteira) |
| chamado, incidente, GMUD, board ágil (história, sprint, card) | `metarepo-servicenow` |
| bug, erro em produção, alerta, logs | `metarepo-investigacao` |
| deploy, pod, cluster, namespace | `metarepo-kaas` |
| conectar, consultar ou migrar banco | `metarepo-bancodados` |
| primeira instalação, ajuste do workspace | `metarepo-onboarding` |

Pré-requisitos (chamados pelas skills, não escolhidos sozinhos): `metarepo-aws-login` e `metarepo-worktree`.

## Subagentes
Só a esteira (contexto principal) chama subagentes. Um subagente nunca chama outro: dentro dele, use `metarepo graph` direto.
- `analista`: análise pesada do refinamento (impacto, as-is, riscos); devolve resumo, detalhe em arquivo.
- `executor`: uma história por instância, a partir do pacote (`metarepo esteira pacote`); devolve ~5 linhas.
- `localizador`: rota + grafo local; devolve só caminhos, seções e plano.
- `validador`: roda os gates com contexto limpo e gera o relatório final.
- `investigador`: puxa logs e monitores e devolve só o diagnóstico.
- `curador`: consolida o `brain/_inbox`.
