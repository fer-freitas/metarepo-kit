# Contrato do script da metarepo-servicenow

O metarepo chama: `<comando> <acao> --json <arquivo.json>`
O script lê o JSON, executa no ServiceNow e imprime **uma linha JSON** no stdout. O código de saída é ≠ 0 em caso de erro.

| ação | entrada (JSON) | saída mínima |
|---|---|---|
| `criar-feature` | `titulo, descricao, demanda, spec` | `{"id": "FTR..."}` |
| `criar-historia` | `feature, repo, titulo, criterios[], secao_spec, depende_de[], ordem, spec` | `{"id": "STRY..."}` |
| `atualizar-historia` | `id, status, comentario` | `{"id": "..."}` |
| `comentar` | `id, texto` | `{"id": "..."}` |
| `abrir-chamado` | `tipo, descricao, prazo_dias, demanda, historias[]` | `{"id": "RITM/INC..."}` |
| `consultar` | `id` | `{"id": "...", "status": "aberto|resolvido|..."}` |

Mapeie os campos para o template da empresa DENTRO do script (título, área, tags, sprint, formato dos critérios).
Se a empresa exige campos que o metarepo não manda, o script completa com padrões do time.

Status da história usados pela esteira: `pendente, em_dev, bloqueada, validada, enviada, concluida`.
Mapeie para os estados do board no script.

Teste: deixe `[servicenow] comando` vazio → os payloads vão para `.metarepo/outbox/`. Confira e só então configure o comando.
