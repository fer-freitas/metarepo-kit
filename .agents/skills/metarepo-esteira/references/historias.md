# Feature e histórias por repo (regra da empresa)

Uma Feature por demanda. **Uma história por repo impactado.** Toda história tem exatamente um repo e uma seção de spec.

## plano.json
```json
{
  "feature": {"titulo": "Pagamento via Pix agendado", "descricao": "..."},
  "historias": [
    {"repo": "kaas", "titulo": "Fila e tópico do agendamento",
     "criterios": ["fila pix-agendado com DLQ", "assinatura no tópico pagamentos"],
     "secao_spec": "Infraestrutura", "depende_de": []},
    {"repo": "pagamentos-api", "titulo": "Endpoint de agendamento",
     "criterios": ["POST /pix/agendamentos retorna 201", "publica evento no tópico"],
     "secao_spec": "API", "depende_de": ["kaas"]}
  ]
}
```
O gate (`metarepo esteira validar-plano`) reprova se:
- algum repo impactado ficou sem história, ou se um repo tem mais de uma;
- a história não tem critérios ou aponta para uma seção que não existe na spec;
- há dependência para repo sem história ou dependência circular.

A ordem de execução vem de `depende_de` (infra/KaaS antes do serviço que usa).
