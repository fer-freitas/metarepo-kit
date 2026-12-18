terraform {
  required_version = ">= 1.9"
}

resource "aws_sqs_queue" "pagamentos_dlq" {
  name = "pagamentos-criados-dlq"
}

resource "aws_sqs_queue" "pagamentos" {
  name                       = "pagamentos-criados"
  visibility_timeout_seconds = 60
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.pagamentos_dlq.arn
    maxReceiveCount     = 5
  })
}

resource "aws_sns_topic" "pagamentos" {
  name = "pagamentos"
}

resource "aws_sns_topic_subscription" "pagamentos_fila" {
  topic_arn            = aws_sns_topic.pagamentos.arn
  protocol             = "sqs"
  endpoint             = aws_sqs_queue.pagamentos.arn
  raw_message_delivery = true
}

resource "aws_s3_bucket" "comprovantes" {
  bucket = "pagamentos-comprovantes"
}
