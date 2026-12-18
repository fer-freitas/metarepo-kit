"""Índice das specs em .specs: só o frontmatter entra no índice; leitura por seção."""
from __future__ import annotations

import re
from pathlib import Path

from . import config
from .util import ler, ler_frontmatter, tokens

OBRIGATORIOS = ["id", "titulo", "status", "repos", "resumo"]
STATUS = {"rascunho", "ativa", "as-is", "obsoleta"}


def indexar(cfg) -> list[dict]:
    base = config.pasta_specs(cfg)
    itens = []
    if not base.exists():
        return itens
    for p in sorted(base.rglob("*.md")):
        if ".git" in p.parts or p.name.lower() == "readme.md":
            continue
        meta, corpo = ler_frontmatter(ler(p))
        if not meta.get("id"):
            continue
        secoes = [m.group(2).strip() for m in re.finditer(r"^(#{2,3})\s+(.+)$", corpo, re.M)]
        itens.append({**meta, "arquivo": str(p.relative_to(base)).replace("\\", "/"), "secoes": secoes,
                      "tokens": tokens(corpo)})
    return itens


def ativas(indice: list[dict]) -> list[dict]:
    return [s for s in indice if s.get("status") != "obsoleta"]


def por_repo(indice, repo: str) -> list[dict]:
    return [s for s in ativas(indice) if repo in (s.get("repos") or [])]


def achar(indice, sid: str) -> dict:
    for s in indice:
        if str(s["id"]).lower() == sid.lower():
            return s
    raise SystemExit(f"spec '{sid}' não encontrada no índice")


def secao(cfg, spec: dict, nome: str | None) -> str:
    _, corpo = ler_frontmatter(ler(config.pasta_specs(cfg) / spec["arquivo"]))
    if not nome:
        return corpo
    linhas = corpo.splitlines()
    saida, dentro, nivel = [], False, 0
    for l in linhas:
        m = re.match(r"^(#{1,6})\s+(.+)$", l)
        if m:
            if dentro and len(m.group(1)) <= nivel:
                break
            if nome.lower() in m.group(2).lower() and not dentro:
                dentro, nivel = True, len(m.group(1))
        if dentro:
            saida.append(l)
    if not saida:
        raise SystemExit(f"seção '{nome}' não existe. Seções: {', '.join(spec['secoes'])}")
    return "\n".join(saida)


def validar(spec: dict) -> list[str]:
    erros = [f"campo obrigatório ausente: {c}" for c in OBRIGATORIOS if not spec.get(c)]
    if spec.get("status") and spec["status"] not in STATUS:
        erros.append(f"status inválido: {spec['status']} (use {', '.join(sorted(STATUS))})")
    if spec.get("resumo") and len(str(spec["resumo"])) > 400:
        erros.append("resumo longo demais (máx. 400 caracteres)")
    return erros
