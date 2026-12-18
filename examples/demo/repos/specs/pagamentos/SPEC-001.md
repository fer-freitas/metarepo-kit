---
id: SPEC-001
titulo: Notificar cliente quando o pagamento é criado
status: ativa
repos: [pagamentos-api, notificacoes-lambda]
servicos: [pagamentos-api]
entidades: [pagamentos-criados, pagamentos]
resumo: Ao criar pagamento, a API publica no tópico pagamentos; a lambda de notificações consome e avisa o cliente.
feature: null
historias: []
---

# Notificar cliente

## Contexto
Clientes reclamam de não saber quando o pagamento foi criado.

## API
POST /api/pagamentos publica o evento no tópico `pagamentos`.

## Eventos e filas
Tópico `pagamentos` → fila `pagamentos-criados` → lambda `notificacoes`.

## Infraestrutura
Assinatura SNS→SQS com raw delivery e DLQ (maxReceiveCount 5).

## Critérios de aceite
- Pagamento criado gera exatamente 1 notificação.
- Falha na notificação vai para a DLQ após 5 tentativas.
