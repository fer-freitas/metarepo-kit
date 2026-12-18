using Microsoft.AspNetCore.Mvc;
using Pagamentos.Api.Servicos;

namespace Pagamentos.Api.Controllers;

[ApiController]
[Route("api/pagamentos")]
public class PagamentosController : ControllerBase
{
    private readonly PagamentoService _servico;
    public PagamentosController(PagamentoService servico) => _servico = servico;

    [HttpPost]
    public async Task<IActionResult> Criar(NovoPagamento req) => Created("", await _servico.CriarAsync(req));

    [HttpGet("{id}")]
    public async Task<IActionResult> Obter(Guid id) => Ok(await _servico.ObterAsync(id));
}
