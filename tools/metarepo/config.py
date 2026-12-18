"""Carrega metarepo.toml (do time) + metarepo.local.toml (pessoal, fora do git)."""
from __future__ import annotations

import tomllib
from pathlib import Path

from .util import raiz


def _merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        if k == "repos" and isinstance(v, list):
            por_nome = {r["nome"]: dict(r) for r in out.get("repos", [])}
            for r in v:
                por_nome.setdefault(r["nome"], {}).update(r)
            out["repos"] = list(por_nome.values())
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def carregar(root: Path | None = None) -> dict:
    root = root or raiz()
    base = root / "metarepo.toml"
    if not base.exists():
        raise SystemExit(f"metarepo.toml não encontrado em {root}")
    cfg = tomllib.loads(base.read_text(encoding="utf-8"))
    local = root / "metarepo.local.toml"
    if local.exists():
        cfg = _merge(cfg, tomllib.loads(local.read_text(encoding="utf-8")))
    cfg.setdefault("workspace", {})
    cfg["workspace"].setdefault("pasta_repos", ".repos")
    cfg["workspace"].setdefault("pasta_specs", ".specs")
    cfg["workspace"].setdefault("pasta_worktrees", ".worktrees")
    cfg.setdefault("repos", [])
    cfg.setdefault("ambientes", {})
    cfg.setdefault("versoes", {})
    cfg.setdefault("contexto", {})
    cfg.setdefault("agentes", {})
    cfg.setdefault("github", {})
    cfg.setdefault("servicenow", {})
    cfg.setdefault("testes", {})
    cfg["_root"] = str(root)
    return cfg


def repo(cfg: dict, nome: str) -> dict:
    for r in cfg["repos"]:
        if r["nome"] == nome:
            return r
    raise SystemExit(f"repo '{nome}' não está no manifesto (metarepo.toml)")


def pasta_repo(cfg: dict, nome: str) -> Path:
    return Path(cfg["_root"]) / cfg["workspace"]["pasta_repos"] / nome


def pasta_specs(cfg: dict) -> Path:
    return Path(cfg["_root"]) / cfg["workspace"]["pasta_specs"]
