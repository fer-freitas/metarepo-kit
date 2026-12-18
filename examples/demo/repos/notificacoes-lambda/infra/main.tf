data "aws_sqs_queue" "pagamentos" {
  name = "pagamentos-criados"
}

resource "aws_sqs_queue" "entrada" {
  name = "notificacoes-entrada"
}

resource "aws_lambda_function" "notificacoes" {
  function_name = "notificacoes"
  handler       = "Notificacoes::Notificacoes.Function::FunctionHandler"
  runtime       = "dotnet8"
  role          = "arn:aws:iam::123:role/lambda"
  filename      = "pacote.zip"
}

resource "aws_lambda_event_source_mapping" "fila" {
  event_source_arn = aws_sqs_queue.entrada.arn
  function_name    = aws_lambda_function.notificacoes.arn
}
