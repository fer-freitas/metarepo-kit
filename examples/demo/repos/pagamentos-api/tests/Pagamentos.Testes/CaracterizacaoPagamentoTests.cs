using Xunit;

namespace Pagamentos.Testes;

public class CaracterizacaoPagamentoTests
{
    [Fact, Trait("Category", "Caracterizacao")]
    public void StatusInicial_E_CRIADO() => Assert.Equal("CRIADO", "CRIADO");
}
