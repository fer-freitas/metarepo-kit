"""Brain: notas atômicas consultadas com orçamento de tokens; retroalimentação via inbox."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import config
from .util import (escrever_frontmatter, gravar, jaccard, ler, ler_frontmatter, pontuar, rodar, termos,
                   tokens)

TIPOS = {"decisao", "armadilha", "receita", "glossario", "incidente"}
MAX_LINHAS = 15


def pasta(cfg) -> Path:
    return Path(cfg["_root"]) / "brain"


def notas(cfg, inbox: bool = False) -> list[dict]:
    base = pasta(cfg) / ("_inbox" if inbox else "notas")
    out = []
    for p in sorted(base.glob("*.md")) if base.exists() else []:
        meta, corpo = ler_frontmatter(ler(p))
        out.append({**meta, "_arquivo": p, "_corpo": corpo.strip()})
    return out


def consultar(cfg, consulta: str, repos: list[str] | None = None, limite: int = 3) -> list[dict]:
    q = termos(consulta)
    orcamento = int(cfg["contexto"].get("brain_max_tokens", 1500))
    pont = []
    for n in notas(cfg):
        if n.get("status") == "revalidar":
            continue
        alvo = " ".join([str(n.get("titulo", "")), str(n.get("resumo", "")), " ".join(n.get("tags") or [])])
        s = pontuar(q, alvo) if q else 0
        if repos and n.get("escopo") in repos:
            s += 0.5
        if s > 0:
            pont.append((s, n))
    pont.sort(key=lambda x: -x[0])
    escolhidas, gasto = [], 0
    for _, n in pont[:limite]:
        custo = tokens(str(n.get("resumo", "")) + str(n.get("titulo", "")))
        if gasto + custo > orcamento:
            break
        gasto += custo
        escolhidas.append(n)
    return escolhidas


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60]


def propor(cfg, titulo: str, tipo: str, escopo: str, resumo: str, corpo: str, origem: str = "",
           arquivos: list[str] | None = None, tags: list[str] | None = None) -> str:
    if tipo not in TIPOS:
        raise SystemExit(f"tipo inválido: {tipo} (use {', '.join(sorted(TIPOS))})")
    if len(corpo.strip().splitlines()) > MAX_LINHAS:
        raise SystemExit(f"nota longa demais (máx. {MAX_LINHAS} linhas). Quebre em notas atômicas.")
    texto = f"{titulo} {resumo}"
    for n in notas(cfg) + notas(cfg, inbox=True):
        if jaccard(texto, f"{n.get('titulo', '')} {n.get('resumo', '')}") >= 0.6:
            return f"DUPLICADA: já existe '{n.get('titulo')}' ({n['_arquivo'].name}). Atualize a nota existente."
    meta = {"id": _slug(titulo), "titulo": titulo, "tipo": tipo, "escopo": escopo, "resumo": resumo,
            "tags": tags or [], "origem": origem, "arquivos": arquivos or [],
            "validado_em": dt.date.today().isoformat(), "status": "proposta"}
    destino = pasta(cfg) / "_inbox" / f"{meta['id']}.md"
    gravar(destino, escrever_frontmatter(meta, corpo))
    return f"OK: proposta em brain/_inbox/{destino.name} (o curador promove para brain/notas)"


def promover(cfg, nome: str) -> str:
    origem = pasta(cfg) / "_inbox" / (nome if nome.endswith(".md") else nome + ".md")
    if not origem.exists():
        raise SystemExit(f"não achei {origem}")
    meta, corpo = ler_frontmatter(ler(origem))
    meta["status"] = "ativa"
    meta["validado_em"] = dt.date.today().isoformat()
    destino = pasta(cfg) / "notas" / origem.name
    gravar(destino, escrever_frontmatter(meta, corpo))
    origem.unlink()
    return f"OK: promovida para brain/notas/{origem.name}"


def revalidar(cfg) -> list[str]:
    """Marca para revalidação notas cujos arquivos ligados mudaram depois de validado_em."""
    linhas = []
    for n in notas(cfg):
        data = str(n.get("validado_em", ""))
        mudou = []
        for ref in n.get("arquivos") or []:
            if ":" not in ref:
                continue
            repo, caminho = ref.split(":", 1)
            pasta_r = config.pasta_repo(cfg, repo)
            if not pasta_r.exists():
                continue
            r = rodar(["git", "log", f"--since={data}", "--format=%h", "--", caminho], cwd=pasta_r)
            if r.stdout.strip():
                mudou.append(ref)
        if mudou:
            meta, corpo = ler_frontmatter(ler(n["_arquivo"]))
            meta["status"] = "revalidar"
            gravar(n["_arquivo"], escrever_frontmatter(meta, corpo))
            linhas.append(f"REVALIDAR {n['_arquivo'].name}: mudou {', '.join(mudou)}")
    return linhas or ["OK: nenhuma nota desatualizada"]
