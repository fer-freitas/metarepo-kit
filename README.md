# Metarepo da squad

Workspace único para Claude Code e Devin Desktop trabalharem nos repos do time com **pouco contexto**,
**roteamento por grafo** e **gates determinísticos**. O motor é uma CLI em Python 3.11+ (só biblioteca padrão),
pensada para Windows sem PowerShell.

## Jeito fácil: já tenho metarepo (e pipflow) na empresa

1. Extraia este kit numa pasta qualquer, fora do metarepo.
2. Dê dois cliques em **`adotar.cmd`** e responda: a pasta do metarepo, a URL do pipflow e a subpasta das skills.
   Ele faz tudo numa branch `unificacao`, sem enviar nada:
   - guarda o `AGENTS.md` e o `.claude/settings.json` antigos em `docs/antigo/`;
   - move as skills de `.claude/skills` para `.agents/skills` mantendo o histórico;
   - copia o kit e junta o `.gitignore`;
   - traz o pipflow com histórico e instala o comando `metarepo`.
3. Abra o Claude Code ou o Devin no metarepo e diga: **"rode o onboarding do metarepo"**.
   O agente junta as skills repetidas, traz as regras antigas que ainda valem, preenche o `metarepo.toml`
   com você numa rodada só de perguntas e clona os repos.
4. Confira e suba a branch pelo fluxo normal. Para desistir: `git checkout <sua-branch> && git branch -D unificacao`.

## Instalação do zero (Windows)

Pré-requisitos: Git for Windows, Python 3.11+, Docker Desktop. Recomendados: .NET SDK, Terraform, AWS CLI, GitHub CLI (`gh`).

1. Traga o pacote `metarepo-kit.zip` para dentro e extraia.
2. **Primeira vez (criando o metarepo do time):** copie o conteúdo para o seu clone do metarepo, ou crie um repo novo com ele, e faça commit.
   **Demais pessoas:** `git clone <metarepo>`.
3. Dê dois cliques em `install.cmd`, ou rode `install.cmd` no cmd. Ele:
   - confere as ferramentas;
   - cria o `metarepo.local.toml` (configuração pessoal, fora do git);
   - gera as configs do Claude (`.claude/`) e do Devin (`.devin/`) e liga `.claude/skills` a `.agents/skills` por junction (sem admin);
   - instala o comando `metarepo` no PATH do usuário;
   - clona os repos em `.repos/` e as specs em `.specs/`, com o hook de push via `core.hooksPath` (sem alterar os repos do time);
   - constrói os grafos.
4. Abra o Claude Code ou o Devin Desktop na pasta e peça: **"rode o onboarding do metarepo"**.
   O onboarding completa o `metarepo.toml` (contas, versões, repos), revisa as suas skills, cards e specs, configura o ServiceNow
   e mapeia as etapas da pipdocs/pipdev. Tudo é feito localmente.

Rodar o `install.cmd` de novo é seguro (idempotente). Sem o comando no PATH, use `python tools/run.py <comando>`.

## Um projeto só: trazer o pipflow para cá

As skills do pipflow (pipdocs, pipdev...) passam a viver em `.agents/skills/` do metarepo. Assim acaba a divisão do fluxo
entre dois repos. Com o metarepo commitado e limpo:
```
metarepo unificar https://github.com/<org>/pipflow.git --pasta-skills <subpasta das skills>
```
- O histórico do pipflow é preservado (subtree merge), e cada passo vira um commit local, sem push automático.
- Pastas com `SKILL.md` vão para `.agents/skills/<nome>`. O resto fica em `pipflow-legado/` para triagem.
- O comando aponta referências a caminhos antigos e roda o gate de skills (`metarepo skills validar`).
- Skill com o mesmo nome nos dois lados não é sobrescrita: é listada como CONFLITO para unir à mão (ou use `--sobrescrever`).
- Depois, arquive o repo pipflow com um README apontando para o metarepo.

Em seguida, **uma skill por etapa do fluxo**: `metarepo skills sobreposicao` aponta pares como
`metarepo-refinamento` + `pipdocs` e `metarepo-desenvolvimento` + `pipdev`. O `metarepo skills unir` junta a estrutura
(histórico preservado, nomes antigos trocados no AGENTS.md, nos subagentes e nas outras skills), e o agente reescreve
o SKILL.md final seguindo `.agents/skills/metarepo-onboarding/references/unir-skills.md`. O `metarepo skills validar`
reprova enquanto a união estiver pendente.

## Dia a dia

```
/metarepo-esteira DEM-123 refino   "descrição"   → só refinamento: spec + Feature + uma história por repo
/metarepo-esteira DEM-123 completo "descrição"   → refino → sua aprovação → desenvolvimento
/metarepo-esteira dev STRY-456                   → só desenvolvimento de uma história ou spec
```
Toda esteira começa pelo **pré-voo**: chamados abertos primeiro (pelo maior prazo), todas as dúvidas numa rodada só,
e depois roda até o fim sem perguntar. Dúvida nova vira decisão registrada; história bloqueada por chamado espera
e o resto segue. Para continuar: `metarepo esteira retomar DEM-123`.

## Comandos principais

| Comando | O que faz |
|---|---|
| `metarepo graph route "<pedido>"` | repos candidatos + specs + notas do brain (saída curta) |
| `metarepo graph local <repo> "<termo>"` | arquivo:linha dentro do repo, vizinhos e hotspots |
| `metarepo graph impacto <repo> [recurso]` | outros repos que compartilham fila, tópico, bucket ou tabela |
| `metarepo specs ler <id> [--secao X]` | índice da spec, ou só a seção pedida |
| `metarepo brain consultar "<termo>"` | top 3 notas, dentro do orçamento de tokens |
| `metarepo worktree criar <repo> <historia>` | pasta de trabalho da história (o clone fica limpo) |
| `metarepo validate <repo> [--gates ...]` | gates: config, versoes, aws, terraform, testes, caracterizacao, ci |
| `metarepo run <repo> [--perfil mock\|dev]` | sobe Postgres + LocalStack (SQS/SNS/S3/Lambda do Terraform) + app |
| `metarepo push <repo> <historia>` | gates → push → PR só no KaaS → evidência no PR → acompanha o Actions |
| `metarepo checks <repo> <historia>` | acompanha o Actions; reexecuta só falha de infra; mostra falha real |
| `metarepo esteira status <id>` | histórias, bloqueios, chamados, próxima |
| `metarepo contexto` | quanto o workspace carrega sempre no contexto (avisa conteúdo dinâmico que quebra o cache) |
| `metarepo catalogo` | o que o grafo lê do catálogo de repositórios (campos mapeados, repos fora do manifesto) |
| `metarepo exec -- <comando>` | build/teste/terraform/docker com saída resumida; log completo em arquivo |
| `metarepo diff <repo> <historia>` | o que mudou na história (stat + trechos), para revisar sem reler arquivos |
| `metarepo datadog logs\|monitor` | logs agregados (erro + contagem + exemplo) e estado do monitor |
| `metarepo metricas [ver\|fase]` | tokens devolvidos aos agentes, economia por tipo e custo por fase |
| `metarepo onboard` | relatório de onboarding (skills, MCP, repos, specs) |
| `metarepo skills validar` | frontmatter, descrição "Use quando" e tamanho das skills |
| `metarepo skills sobreposicao` | grupos de skills que fazem a mesma coisa (candidatas a unir) |
| `metarepo skills unir <a> <b> --nome <novo>` | une skills com `git mv`, sem perder arquivo, e atualiza as referências |
| `metarepo unificar <pipflow>` | traz o pipflow para dentro do metarepo, com histórico |

## O que fica onde

| Camada | Onde | Git |
|---|---|---|
| Motor | `tools/`, `hooks/`, `install.cmd` | sim, versão fixa (atualize trazendo um zip novo) |
| Conhecimento do time (inclui as skills que vieram do pipflow) | `metarepo.toml`, `AGENTS.md`, `.agents/skills/`, `agents/`, `cards/`, `brain/`, `templates/` | sim |
| Pessoal | `metarepo.local.toml`, `.claude/settings.local.json` | não |
| Gerado e estado | `.repos/`, `.specs/`, `.graphs/`, worktrees (`.worktrees/` ou o nome em `pasta_worktrees`), `.evidencias/`, `.metarepo/`, `.claude/settings.json`, `.devin/` | não |

## Economia de tokens

| Estratégia | Como |
|---|---|
| Modelo por subagente | `localizador`, `validador` e `investigador` em sonnet; `curador` em haiku; análise e desenvolvimento usam o modelo da sessão. Ajuste em `[agentes.modelos]`. |
| Saída filtrada | build, teste, Terraform e Docker só via `metarepo exec`; o comando direto é bloqueado pelo hook |
| Leitura com trecho | arquivo com mais de 400 linhas só com offset/limit (`[contexto] read_max_linhas`) |
| Revisão pelo diff | o `validador` usa `metarepo diff`, sem reler os arquivos |
| Datadog agregado | `metarepo datadog` (credenciais só por `DD_API_KEY`/`DD_APP_KEY`); o MCP fica de reserva |
| Prefixo estável | nada dinâmico no `AGENTS.md`, nos subagentes e nas descrições de skill; o `metarepo contexto` avisa |
| Limpeza entre fases | `/clear` entre refino e desenvolvimento; `/compact` só entre histórias; retomada pelo `esteira status` |
| Medição | `metarepo metricas`, mais o `/cost` de cada fase anotado com `metarepo metricas fase` |

## Garantias

- **Push só com gates aprovados para o mesmo SHA.** O `pre-push`, instalado via `core.hooksPath`, vale para Claude, Devin e humano.
- **PR:** criado pela Action. O agente abre PR só no repo com `pr = "manual"` (KaaS), e sempre via `metarepo push`.
- **Agentes bloqueados** (hook + deny): `git push` direto, `--no-verify`, `gh pr create/merge`, `terraform destroy`,
  apply em prod, busca cega em `.repos/`/`.specs/` sem consultar o grafo e edição direta nos clones
  (todo trabalho vai por worktree), comando verboso sem `metarepo exec` e leitura de arquivo grande sem trecho.
- **Stop:** o agente não encerra com gate reprovado.

## Atualizar o motor

Traga o zip novo, substitua `tools/`, `hooks/`, `install.cmd`, `install.sh` e `.agents/skills/metarepo-*`, faça commit
e rode o `install.cmd`. As configurações do time e as pessoais não são tocadas.

## Testar sem nada da empresa

```
python examples/demo/criar_demo.py C:\temp\demo
cd C:\temp\demo\metarepo-demo
python tools\run.py setup
python tools\run.py graph route "notificar cliente quando pagamento for criado"
```
Testes do kit: `python -m unittest discover -s tests -v`.

## Limites conhecidos

- O grafo local usa parser heurístico (regex) de C# e Terraform: ótimo para localizar e rotear, mas não é análise semântica (Roslyn).
- O formato de hooks e agentes do Devin segue a compatibilidade declarada com o Claude Code; confirme no onboarding (`references/devin.md`).
  A garantia final é o `pre-push`, que não depende do agente.
- O LocalStack Community cobre SQS, SNS, S3 e Lambda. ECS e RDS não vão para o LocalStack: o serviço roda em container e o banco é o Postgres local.
