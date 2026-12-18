"""Catálogo de repositórios do time como fonte do grafo global.

Lê a pasta do catálogo (JSON, YAML ou Markdown com frontmatter), mapeia os campos para os do card
(resumo, depende_de, publica, consome, filas, tópicos, tabelas, serviços, dono, url) e entrega ao grafo.
Assim existe UM grafo só: o catálogo descreve os relacionamentos, o código (Terraform, .NET) completa.
"""
from __future__ import annotations

import json
from pathlib import Path

from .util import ler, ler_frontmatter, yaml

PADRAO = {
    "nome": ["nome", "name", "repo", "repositorio", "id"],
    "resumo": ["resumo", "descricao", "description", "summary", "proposito"],
    "depende_de": ["depende_de", "dependencias", "dependencies", "depends_on"],
    "publica": ["publica", "produz", "publishes", "produces", "eventos_publicados"],
    "consome": ["consome", "consumes", "eventos_consumidos"],
    "servicos": ["servicos", "services", "datadog_service", "service"],
    "filas": ["filas", "queues", "sqs"],
    "topicos": ["topicos", "topics", "sns"],
    "buckets": ["buckets", "s3"],
    "tabelas": ["tabelas", "tables", "banco", "database"],
    "dono": ["dono", "owner", "squad", "time"],
    "url": ["url", "repo_url", "git", "clone_url"],
    "tipo": ["tipo", "type", "kind"],
}
LISTAS = {"depende_de", "publica", "consome", "servicos", "filas", "topicos", "buckets", "tabelas"}


def _pegar(d: dict, caminho: str):
    atual = d
    for parte in caminho.split("."):
        if not isinstance(atual, dict) or parte not in atual:
            return None
        atual = atual[parte]
    return atual


def _como_lista(v) -> list[str]:
    if v is None or v == "":
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.replace(";", ",").split(",") if x.strip()]
    if isinstance(v, dict):
        return [str(k) for k in v]
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, dict):
                x = next((x[k] for k in ("nome", "name", "repo", "id") if k in x), None)
            if x not in (None, ""):
                out.append(str(x))
        return out
    return [str(v)]


def _entradas_brutas(pasta: Path) -> list[dict]:
    itens = []
    for p in sorted(pasta.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        try:
            if p.suffix.lower() == ".json":
                dados = json.loads(p.read_text(encoding="utf-8-sig"))
            elif p.suffix.lower() in (".yml", ".yaml"):
                dados = yaml.safe_load(p.read_text(encoding="utf-8"))
            elif p.suffix.lower() == ".md":
                dados, _ = ler_frontmatter(ler(p))
                if dados and not any(k in dados for k in PADRAO["nome"]):
                    dados["nome"] = p.stem
            else:
                continue
        except (json.JSONDecodeError, yaml.YAMLError):
            continue
        if isinstance(dados, dict):
            lista = next((dados[k] for k in ("repos", "repositorios", "items", "itens", "componentes")
                          if isinstance(dados.get(k), list)), None)
            if lista is not None:
                itens += [x for x in lista if isinstance(x, dict)]
            elif any(k in dados for k in PADRAO["nome"]):
                itens.append(dados)
            else:  # {"repo-a": {...}, "repo-b": {...}}
                itens += [{"nome": k, **v} for k, v in dados.items() if isinstance(v, dict)]
        elif isinstance(dados, list):
            itens += [x for x in dados if isinstance(x, dict)]
    return itens


def carregar(cfg) -> dict[str, dict]:
    """{repo: campos no formato do card} a partir do catálogo."""
    ccfg = cfg.get("catalogo", {})
    pasta = Path(cfg["_root"]) / ccfg.get("pasta", "catalog")
    if not pasta.exists():
        return {}
    mapa = {k: ([ccfg["campos"][k]] if k in ccfg.get("campos", {}) else v) for k, v in PADRAO.items()}
    out = {}
    for bruto in _entradas_brutas(pasta):
        nome = next((str(_pegar(bruto, c)) for c in mapa["nome"] if _pegar(bruto, c)), None)
        if not nome:
            continue
        nome = nome.rstrip("/").split("/")[-1].removesuffix(".git")
        item = {}
        for campo, origens in mapa.items():
            if campo == "nome":
                continue
            v = next((_pegar(bruto, c) for c in origens if _pegar(bruto, c) not in (None, "", [])), None)
            if v is None:
                continue
            item[campo] = _como_lista(v) if campo in LISTAS else str(v)
        out[nome] = item
    return out


def mesclar(card: dict, cat: dict) -> dict:
    """Card manual tem prioridade nos textos; listas viram a união das duas fontes."""
    m = dict(card)
    for k, v in cat.items():
        if k in LISTAS:
            m[k] = sorted(set(m.get(k) or []) | set(v))
        elif not m.get(k) or str(m.get(k)).startswith("PREENCHER"):
            m[k] = v
    return m


def resumo(cfg) -> list[str]:
    cat = carregar(cfg)
    if not cat:
        pasta = cfg.get("catalogo", {}).get("pasta", "catalog")
        return [f"nenhuma entrada lida em {pasta}/ (formatos: JSON, YAML, Markdown com frontmatter)"]
    manifesto = {r["nome"] for r in cfg["repos"]}
    linhas = [f"CATÁLOGO: {len(cat)} repo(s)"]
    for campo in [c for c in PADRAO if c != "nome"]:
        n = sum(1 for v in cat.values() if v.get(campo))
        linhas.append(f"  {campo:<11} preenchido em {n}/{len(cat)}")
    fora = sorted(set(cat) - manifesto)
    if fora:
        linhas.append(f"  {len(fora)} no catálogo e fora do manifesto (entram no grafo como 'não clonado'): "
                      f"{', '.join(fora[:10])}{'...' if len(fora) > 10 else ''}")
    sem = sorted(manifesto - set(cat))
    if sem:
        linhas.append(f"  {len(sem)} no manifesto e fora do catálogo: {', '.join(sem[:10])}")
    linhas.append("  Campo com outro nome no catálogo? Mapeie em [catalogo.campos] do metarepo.toml.")
    return linhas
