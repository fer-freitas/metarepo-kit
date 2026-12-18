using Amazon.SimpleNotificationService;
using Pagamentos.Api.Dados;

namespace Pagamentos.Api.Servicos;

public record NovoPagamento(decimal Valor);

public class PagamentoService
{
    private readonly PagamentosDbContext _db;
    private readonly IAmazonSimpleNotificationService _sns;
    public PagamentoService(PagamentosDbContext db, IAmazonSimpleNotificationService sns) { _db = db; _sns = sns; }

    public async Task<Pagamento> CriarAsync(NovoPagamento req)
    {
        var p = new Pagamento(Guid.NewGuid(), req.Valor, "CRIADO");
        _db.Pagamentos.Add(p);
        await _db.SaveChangesAsync();
        await _sns.PublishAsync("pagamentos", p.Id.ToString());
        return p;
    }

    public async Task<Pagamento?> ObterAsync(Guid id) => await _db.Pagamentos.FindAsync(id);
}
