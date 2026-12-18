"""metarepo diff: o que mudou na história, para revisar/validar sem reler os arquivos inteiros."""
from __future__ import annotations

from pathlib import Path

from . import config, worktree
from .util import gravar, rodar, tokens
from . import metricas

MAX_LINHAS_ARQUIVO = 60
MAX_TOTAL = 300


def diff(cfg, repo: str, historia: str, pasta: Path | None = None) -> list[str]:
    pasta = pasta or worktree.pasta(cfg, repo, historia)
    principal = config.repo(cfg, repo).get("branch", "main")
    base = f"origin/{principal}...HEAD"
    stat = rodar(["git", "diff", "--stat", base], cwd=pasta).stdout.strip().splitlines()
    nomes = rodar(["git", "diff", "--name-only", base], cwd=pasta).stdout.split()
    completo = rodar(["git", "diff", "-U3", base], cwd=pasta).stdout
    log = Path(cfg["_root"]) / ".metarepo" / "logs" / f"diff-{historia}-{repo}.patch"
    gravar(log, completo)
    linhas = [f"DIFF {repo} ({historia}) vs {principal}"] + stat[-1:] + stat[:-1][:20]
    total = 0
    for n in nomes:
        if total >= MAX_TOTAL:
            linhas.append(f"... demais arquivos no patch completo")
            break
        trecho = rodar(["git", "diff", "-U2", base, "--", n], cwd=pasta).stdout.splitlines()
        corpo = [l for l in trecho if l.startswith(("@@", "+", "-")) and not l.startswith(("+++", "---"))]
        linhas.append(f"### {n}")
        if len(corpo) > MAX_LINHAS_ARQUIVO:
            linhas += corpo[:MAX_LINHAS_ARQUIVO] + [f"    (+{len(corpo) - MAX_LINHAS_ARQUIVO} linhas no patch completo)"]
        else:
            linhas += corpo
        total += min(len(corpo), MAX_LINHAS_ARQUIVO)
    linhas.append(f"patch completo: {log.relative_to(cfg['_root']).as_posix()}")
    metricas.registrar(cfg, "diff", tokens("\n".join(linhas)), tokens(completo), repo)
    return linhas
