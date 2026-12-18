"""Worktrees: cada história trabalha numa pasta própria; o clone em .repos fica limpo na branch principal."""
from __future__ import annotations

import re
from pathlib import Path

from . import config
from .util import rodar


def pasta(cfg, repo: str, historia: str) -> Path:
    return Path(cfg["_root"]) / cfg["workspace"].get("pasta_worktrees", ".worktrees") / f"{_slug(historia)}-{repo}"


def _slug(t: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", t).strip("-")


def branch_de(cfg, historia: str) -> str:
    prefixo = cfg.get("github", {}).get("prefixo_branch", "feature/")
    return f"{prefixo}{_slug(historia)}"


def criar(cfg, repo: str, historia: str) -> list[str]:
    r = config.repo(cfg, repo)
    clone = config.pasta_repo(cfg, repo)
    if not clone.exists():
        return [f"ERRO {repo} não clonado. Rode: metarepo sync {repo}"]
    destino = pasta(cfg, repo, historia)
    if destino.exists():
        return [f"OK   worktree já existe: {destino.relative_to(cfg['_root'])}"]
    principal = r.get("branch", "main")
    rodar(["git", "fetch", "origin", principal], cwd=clone, timeout=300)
    br = branch_de(cfg, historia)
    existe = rodar(["git", "rev-parse", "--verify", f"refs/heads/{br}"], cwd=clone).returncode == 0
    cmd = ["git", "worktree", "add", str(destino), br] if existe else \
        ["git", "worktree", "add", "-b", br, str(destino), f"origin/{principal}"]
    res = rodar(cmd, cwd=clone)
    if res.returncode != 0:
        return [f"ERRO worktree: {res.stderr.strip()[-400:]}"]
    return [f"OK   worktree {destino.relative_to(cfg['_root'])} na branch {br} (base origin/{principal})"]


def listar(cfg) -> list[str]:
    linhas = []
    for r in cfg["repos"]:
        clone = config.pasta_repo(cfg, r["nome"])
        if clone.exists():
            out = rodar(["git", "worktree", "list"], cwd=clone).stdout.strip().splitlines()[1:]
            linhas += [f"{r['nome']}: {l}" for l in out]
    return linhas or ["nenhuma worktree ativa"]


def remover(cfg, repo: str, historia: str) -> list[str]:
    destino = pasta(cfg, repo, historia)
    res = rodar(["git", "worktree", "remove", str(destino)], cwd=config.pasta_repo(cfg, repo))
    return [f"OK   removida {destino.name}" if res.returncode == 0 else f"ERRO {res.stderr.strip()[-300:]}"]
