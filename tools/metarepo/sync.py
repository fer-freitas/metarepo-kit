"""Clona/atualiza os repos do manifesto em .repos e a documentação em .specs.

Os clones ficam sempre na branch principal (limpos). Trabalho acontece em worktrees.
core.hooksPath aponta para hooks/git do metarepo: nada é commitado nos repos do time.
"""
from __future__ import annotations

from pathlib import Path

from . import config
from .util import git_sha, gravar_json, rodar, estado_dir


def _hooks_path(cfg) -> str:
    return str((Path(cfg["_root"]) / "hooks" / "git").resolve()).replace("\\", "/")


def configurar_hooks(cfg, pasta: Path) -> None:
    rodar(["git", "config", "core.hooksPath", _hooks_path(cfg)], cwd=pasta)


def _sync_um(cfg, nome: str, url: str, branch: str, destino: Path, ref: str | None = None) -> str:
    if not (destino / ".git").exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        r = rodar(["git", "clone", "--branch", branch, url, str(destino)], timeout=900)
        if r.returncode != 0:
            return f"ERRO  {nome}: clone falhou: {r.stderr.strip().splitlines()[-1:]}"
        acao = "clonado"
    else:
        sujo = rodar(["git", "status", "--porcelain"], cwd=destino).stdout.strip()
        if sujo:
            return f"AVISO {nome}: clone com alterações locais; trabalhe em worktree (metarepo worktree). Não atualizado."
        if ref:
            r = rodar(["git", "fetch", "--tags", "origin"], cwd=destino, timeout=600)
        else:
            r = rodar(["git", "pull", "--ff-only", "origin", branch], cwd=destino, timeout=600)
        if r.returncode != 0:
            return f"ERRO  {nome}: atualização falhou: {r.stderr.strip().splitlines()[-1:]}"
        acao = "atualizado"
    if ref:
        r = rodar(["git", "checkout", "-q", "--detach", ref], cwd=destino)
        if r.returncode != 0:
            return f"ERRO  {nome}: versão {ref} não encontrada"
        acao += f" (fixo em {ref})"
    configurar_hooks(cfg, destino)
    return f"OK    {nome}: {acao} @ {git_sha(destino)[:8]}"


def sincronizar(cfg, apenas: list[str] | None = None) -> list[str]:
    linhas, shas = [], {}
    for r in cfg["repos"]:
        if apenas and r["nome"] not in apenas:
            continue
        destino = config.pasta_repo(cfg, r["nome"])
        linhas.append(_sync_um(cfg, r["nome"], r["url"], r.get("branch", "main"), destino, r.get("ref")))
        shas[r["nome"]] = git_sha(destino)
    sp = cfg.get("specs")
    if sp and (not apenas or "specs" in apenas):
        destino = config.pasta_specs(cfg)
        linhas.append(_sync_um(cfg, "specs", sp["url"], sp.get("branch", "main"), destino))
        shas["specs"] = git_sha(destino)
    gravar_json(estado_dir() / "shas.json", shas)
    return linhas
