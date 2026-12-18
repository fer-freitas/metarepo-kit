using Amazon.Lambda.Core;
using Amazon.Lambda.SQSEvents;

namespace Notificacoes;

public class Function
{
    public async Task FunctionHandler(SQSEvent evento, ILambdaContext ctx)
    {
        foreach (var msg in evento.Records)
            await EnviarNotificacao(msg.Body);
    }

    private Task EnviarNotificacao(string pagamentoId) => Task.CompletedTask;
}
