"""Cria um workspace de demonstração completo (sem nada da empresa) para testar o kit.

Uso:  python examples/demo/criar_demo.py <pasta-destino>
Depois: cd <pasta-destino>/metarepo-demo && python tools/run.py setup
"""
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
REPOS = Path(__file__).resolve().parent / "repos"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def main(destino: Path):
    destino = destino.resolve()
    remotos = destino / "remotos"
    ws = destino / "metarepo-demo"
    if ws.exists():
        sys.exit(f"{ws} já existe")
    for repo in sorted(REPOS.iterdir()):
        trabalho = destino / "_tmp" / repo.name
        shutil.copytree(repo, trabalho)
        git("init", "-q", "-b", "main", cwd=trabalho)
        git("-c", "user.name=demo", "-c", "user.email=demo@local", "add", ".", cwd=trabalho)
        git("-c", "user.name=demo", "-c", "user.email=demo@local", "commit", "-qm", "inicial", cwd=trabalho)
        git("clone", "-q", "--bare", str(trabalho), str(remotos / f"{repo.name}.git"), cwd=destino)
    shutil.rmtree(destino / "_tmp")
    shutil.copytree(KIT, ws, ignore=shutil.ignore_patterns(
        "examples", ".repos", ".specs", ".graphs", ".worktrees", ".evidencias", ".metarepo", "__pycache__",
        "metarepo.local.toml", "dist", ".git"))
    url = lambda n: (remotos / f"{n}.git").as_posix()  # noqa: E731
    toml = (ws / "metarepo.toml").read_text(encoding="utf-8")
    inicio, fim = toml.index("[[repos]]"), toml.index("# ---------------------------------------------------------------- ambientes")
    repos = f'''[[repos]]
nome = "pagamentos-api"
url = "{url('pagamentos-api')}"
branch = "main"
dono = "squad"
tipo = "servico"
pr = "auto"
datadog_service = "pagamentos-api"

[[repos]]
nome = "notificacoes-lambda"
url = "{url('notificacoes-lambda')}"
branch = "main"
dono = "squad"
tipo = "lambda"
pr = "auto"

[[repos]]
nome = "cadastro-legado"
url = "{url('cadastro-legado')}"
branch = "main"
dono = "squad"
tipo = "servico"
pr = "auto"

[[repos]]
nome = "kaas"
url = "{url('kaas')}"
branch = "main"
dono = "squad"
tipo = "kaas"
pr = "manual"

[specs]
url = "{url('specs')}"
branch = "main"

'''
    toml = toml[:inicio] + repos + toml[fim:]
    toml = toml.replace('conta_aws = "PREENCHER"', 'conta_aws = "000000000000"').replace(
        'perfil_aws = "PREENCHER"', 'perfil_aws = "demo"')
    (ws / "metarepo.toml").write_text(toml, encoding="utf-8")
    git("init", "-q", "-b", "main", cwd=ws)
    print(f"Workspace de demonstração em {ws}\n  cd \"{ws}\"\n  python tools/run.py setup")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
