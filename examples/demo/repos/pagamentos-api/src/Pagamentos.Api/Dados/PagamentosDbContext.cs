using Microsoft.EntityFrameworkCore;

namespace Pagamentos.Api.Dados;

public class PagamentosDbContext : DbContext
{
    public PagamentosDbContext(DbContextOptions<PagamentosDbContext> o) : base(o) { }
    public DbSet<Pagamento> Pagamentos { get; set; } = null!;
}

public record Pagamento(Guid Id, decimal Valor, string Status);
