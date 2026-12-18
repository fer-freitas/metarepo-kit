# Descrições de skill que disparam certo

O modelo escolhe a skill SÓ pela descrição, então ela precisa ser curta, ter o vocabulário do time e dizer quando NÃO usar.

## Formato
```yaml
---
name: metarepo-<nome>
description: <o que faz em 1 frase>. Use quando <gatilhos com as palavras do time>. Não use para <vizinhos que confundem> (use <outra skill>).
---
```
Regras:
- Prefixo `metarepo-` em todas as skills do time.
- `disable-model-invocation: true` em pipelines (pipdocs, pipdev, esteira, onboarding), que só rodam por comando.
- Pré-requisitos (`aws-login`, `worktree`): descreva como "chamada por outras skills"; não são escolhidas pelo pedido.
- SKILL.md com mais de ~2.500 tokens → mova o detalhe para `references/<assunto>.md` e deixe no SKILL.md só o roteamento.
- Scripts devolvem saída curta e filtrada, nunca o payload bruto de uma API.

## Sugestões para as skills atuais (ajuste ao que elas realmente fazem)
- **pipdocs** (veio do pipflow; manual): "Refina uma demanda e gera spec, Feature e uma história por repo. Chamada pela metarepo-esteira (modos refino e completo)." + `disable-model-invocation: true`
- **pipdev** (veio do pipflow; manual): "Desenvolve UMA história a partir do id da história/spec, na worktree, até os gates aprovarem. Chamada pela metarepo-esteira (modos completo e dev)." + `disable-model-invocation: true`
  Avalie renomear para `metarepo-pipdocs`/`metarepo-pipdev`; se renomear, atualize as referências na esteira e no AGENTS.md.
- **metarepo-servicenow**: "Opera o ServiceNow (via script) para chamados, incidentes, GMUD e o board ágil do time — Feature, história, tarefa, sprint, backlog, status de card. Use quando o pedido mencionar chamado, incidente, INC, GMUD, mudança, história, card, sprint ou board. Não use para investigar a causa de um incidente (metarepo-investigacao)."
  Referências: `references/board.md`, `references/incidentes.md`, `references/mudancas.md`.
- **metarepo-investigacao**: "Investiga erro em produção ou homologação: monitor/alerta do Datadog, logs, stack trace, incidente aberto. Use quando houver erro, alerta, lentidão, falha de fila ou incidente. Somente leitura; a correção segue pela esteira."
- **metarepo-kaas**: "Opera o KaaS: deploy, pod, namespace, cluster, réplicas e o repo de infraestrutura do KaaS (único repo em que o agente abre PR, via metarepo push). Use quando ... Não use para recursos AWS fora do KaaS."
- **metarepo-bancodados**: "Conecta e consulta o Postgres por ambiente (connection string, migrations, consultas read-only). Use quando ... Chama metarepo-aws-login antes. Em produção, só leitura."
- **metarepo-aws-login**: "Pré-requisito chamado por outras skills: renova a sessão AWS (SSO) do ambiente pedido e confirma a conta com o gate aws."
- **metarepo-worktree**: "Pré-requisito chamado pela pipdev e pela esteira: cria ou remove a worktree da história (metarepo worktree)."
