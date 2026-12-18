using System.Web.Http;

namespace Cadastro.Web.Controllers
{
    [Route("api/clientes")]
    public class ClientesController : ApiController
    {
        [HttpGet]
        public IHttpActionResult Listar() { return Ok(ClienteRepositorio.Todos()); }
    }

    public static class ClienteRepositorio
    {
        public static object Todos() { return new object[0]; }
    }
}
