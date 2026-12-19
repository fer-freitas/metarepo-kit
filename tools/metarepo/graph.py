"""Grafo global (roteamento entre repos) + grafos locais (localização dentro do repo).

O agente nunca lê os grafos: consulta pela CLI, que devolve só o recorte necessário.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import brain, config, localgraph, specs
from .util import (escrever_frontmatter, git_sha, gravar, gravar_json, ler, ler_frontmatter, ler_json,
                   pontuar, termos, estado_dir)

CAMPOS_CARD = ["resumo", "tipo", "servicos", "filas", "topicos", "buckets", "tabelas", "depende_de",
               "publica", "consome", "padroes", "entrada"]


def _graphs_dir(cfg) -> Path:
    d = Path(cfg["_root"]) / ".graphs"
    d.mkdir(exist_ok=True)
    return d


def marcar_consulta() -> None:
    gravar(estado_dir() / "grafo_consultado", str(time.time()))


# ---------------------------------------------------------------- grafo local
def local(cfg, repo: str, forcar: bool = False) -> dict:
    pasta = config.pasta_repo(cfg, repo)
    if not pasta.exists():
        raise SystemExit(f"repo '{repo}' não clonado. Rode: metarepo sync {repo}")
    sha = git_sha(pasta)
    cache = _graphs_dir(cfg) / f"{repo}@{sha[:12]}.json"
    if cache.exists() and not forcar:
        return ler_json(cache)
    for velho in _graphs_dir(cfg).glob(f"{repo}@*.json"):
        velho.unlink()
    g = localgraph.construir(pasta, repo)
    gravar_json(cache, g)
    return g


def local_de_pasta(pasta: Path, repo: str) -> dict:
    """Grafo de uma worktree (não usa cache)."""
    return localgraph.construir(pasta, repo)


# ---------------------------------------------------------------- cards
def _card_path(cfg, repo: str) -> Path:
    return Path(cfg["_root"]) / "cards" / f"{repo}.md"


_CATALOGO: dict | None = None


def _catalogo(cfg) -> dict:
    global _CATALOGO
    if _CATALOGO is None:
        from . import catalogo
        _CATALOGO = catalogo.carregar(cfg)
    return _CATALOGO


def card(cfg, repo: str) -> dict:
    """Card do repo (cards/<repo>.md) mesclado com o catálogo do time, se houver."""
    from . import catalogo
    p = _card_path(cfg, repo)
    meta = {}
    if p.exists():
        meta, corpo = ler_frontmatter(ler(p))
        meta["_corpo"] = corpo.strip()
    cat = _catalogo(cfg).get(repo)
    return catalogo.mesclar(meta, cat["campos"]) if cat else meta


def gerar_card(cfg, repo: str, g: dict) -> str:
    p = _card_path(cfg, repo)
    if p.exists():
        return f"mantido   cards/{repo}.md (já existe; edite à mão)"
    infra = g.get("infra", [])
    por = lambda t: sorted({i["nome"] for i in infra if i["tipo"] == t})  # noqa: E731
    r = config.repo(cfg, repo)
    meta = {
        "repo": repo, "revisado": False, "tipo": r.get("tipo", "servico"),
        "resumo": "PREENCHER: propósito do repo em 1-2 frases",
        "frameworks": g.get("frameworks", []),
        "servicos": [r.get("datadog_service")] if r.get("datadog_service") else [],
        "filas": sorted({i["nome"] for i in infra if i["tipo"] == "fila" and not i["extra"].get("externo")}),
        "consome": sorted({i["nome"] for i in infra if i["extra"].get("externo")}), "topicos": por("topico"), "buckets": por("bucket"),
        "tabelas": sorted({n["nome"] for n in g["nos"] if n["tipo"] == "tabela"}),
        "depende_de": [], "publica": [],
        "entrada": sorted({n["arquivo"] for n in g["nos"] if n["tipo"] in ("controller", "handler", "worker")})[:5],
        "padroes": {"orm": _orm(g), "di": "PREENCHER", "testes": _framework_teste(g)},
        "dono": r.get("dono", ""),
    }
    corpo = ("Notas livres curtas (máx. 15 linhas): pontos de atenção, convenções locais.\n"
             "Gerado automaticamente — revise e marque revisado: true.\n")
    gravar(p, escrever_frontmatter(meta, corpo))
    return f"criado    cards/{repo}.md (rascunho, revisar)"


def _orm(g):
    pk = {k.lower() for k in g.get("pacotes", {})}
    if any("entityframework" in k for k in pk):
        return "EF Core" if any("entityframeworkcore" in k for k in pk) else "EF6"
    if "dapper" in pk:
        return "Dapper"
    return "?"


def _framework_teste(g):
    pk = {k.lower() for k in g.get("pacotes", {})}
    for n in ("xunit", "nunit", "mstest.testframework"):
        if n in pk:
            return n.split(".")[0]
    return "?"


# ---------------------------------------------------------------- índice global
def construir(cfg, forcar: bool = False) -> list[str]:
    linhas, repos = [], {}
    for r in cfg["repos"]:
        nome = r["nome"]
        if r.get("tipo") == "skills":
            continue
        if not config.pasta_repo(cfg, nome).exists():
            linhas.append(f"pulado    {nome}: não clonado")
            continue
        g = local(cfg, nome, forcar)
        linhas.append(f"grafo     {nome}@{g['sha'][:8]}: {len(g['nos'])} nós, {len(g['arestas'])} arestas, "
                      f"frameworks={','.join(g['frameworks']) or '?'}")
        linhas.append(gerar_card(cfg, nome, g))
        c = card(cfg, nome)
        repos[nome] = {
            "sha": g["sha"], "frameworks": g["frameworks"], "card": {k: c.get(k) for k in CAMPOS_CARD},
            "datadog_service": r.get("datadog_service"), "pr": r.get("pr", "auto"),
            "infra": g["infra"],
            "vocab": " ".join([nome, str(c.get("resumo", "")), str(c.get("_corpo", ""))[:400],
                               " ".join(str(x) for k in CAMPOS_CARD for x in (c.get(k) or []) if isinstance(c.get(k), list)),
                               " ".join(n["nome"] for n in g["nos"] if n["tipo"] in
                                        ("controller", "endpoint", "tabela", "dbcontext", "worker", "handler")),
                               " ".join(i["nome"] for i in g["infra"])]),
        }
    cat = _catalogo(cfg)
    for nome, e in cat.items():  # repos só do catálogo: roteáveis e com infra, mas não clonados
        if nome in repos:
            repos[nome]["infra"] += [i for i in e["infra"] if i["nome"] not in {x["nome"] for x in repos[nome]["infra"]}]
            continue
        c = card(cfg, nome)
        repos[nome] = {"sha": "-", "frameworks": [], "card": {k: c.get(k) for k in CAMPOS_CARD},
                       "datadog_service": None, "pr": "auto", "infra": e["infra"], "nao_clonado": True,
                       "vocab": " ".join([nome, str(c.get("resumo", ""))] + [
                           str(x) for k in CAMPOS_CARD for x in (c.get(k) or []) if isinstance(c.get(k), list)]
                           + [i["nome"] for i in e["infra"]])}
    # relacionamentos: valores de config (iupipes, ENV, appsettings) que citam recursos de outro repo
    from . import catalogo as _cat
    recursos = {n: {i["nome"] for i in r["infra"] if not i.get("extra", {}).get("externo")}
                for n, r in repos.items()}
    valores = {n: {"valores": list(e["valores"])} for n, e in cat.items()}
    for n in repos:
        if not repos[n].get("nao_clonado"):
            g = ler_json(next(iter(sorted(_graphs_dir(cfg).glob(f"{n}@*.json"))), Path("-")), {}) or {}
            vs = [str(v) for chaves in (g.get("configs") or {}).values() for v in chaves.values() if isinstance(v, str)]
            valores.setdefault(n, {"valores": []})["valores"] += vs
    rel = _cat.cruzar(recursos, valores)
    n_rel = 0
    for repo, donos in rel.items():
        cc = repos[repo]["card"]
        cc["depende_de"] = sorted(set(cc.get("depende_de") or []) | set(donos))
        cc["consome"] = sorted(set(cc.get("consome") or []) | {r for rs in donos.values() for r in rs})
        repos[repo]["vocab"] += " " + " ".join(donos)
        n_rel += len(donos)
    if cat:
        linhas.append(f"catálogo  {len(cat)} repo(s) lidos; "
                      f"{sum(1 for r in repos.values() if r.get('nao_clonado'))} só no catálogo (não clonados); "
                      f"{n_rel} relacionamento(s) inferidos por nome de recurso")
    idx = specs.indexar(cfg)
    for sp in specs.ativas(idx):  # o vocabulário das specs ajuda a rotear pedidos de negócio
        for nome in sp.get("repos") or []:
            if nome in repos:
                repos[nome]["vocab"] += " " + " ".join(str(sp.get(k, "")) for k in ("titulo", "resumo"))
                repos[nome]["vocab"] += " " + " ".join(str(x) for x in sp.get("entidades") or [])
    for r in repos.values():
        r["vocab"] = r["vocab"].replace("PREENCHER: propósito do repo em 1-2 frases", "")
    gravar_json(_graphs_dir(cfg) / "global.json", {"repos": repos, "specs": [
        {k: s.get(k) for k in ("id", "titulo", "status", "repos", "resumo", "feature", "arquivo")} for s in idx]})
    linhas.append(f"global    {len(repos)} repos, {len(specs.ativas(idx))} specs ativas indexadas")
    return linhas


def _global(cfg) -> dict:
    g = ler_json(_graphs_dir(cfg) / "global.json")
    if not g:
        raise SystemExit("grafo global não existe. Rode: metarepo graph build")
    return g


# ---------------------------------------------------------------- consultas
def route(cfg, texto: str) -> list[str]:
    marcar_consulta()
    g = _global(cfg)
    q = termos(texto)
    maximo = int(cfg["contexto"].get("route_max_repos", 3))
    pont = []
    for nome, r in g["repos"].items():
        s = pontuar(q, r["vocab"])
        if s > 0:
            vt = set(termos(r["vocab"]))
            batidos = [t for t in q if t in vt or any(len(t) >= 5 and v[:5] == t[:5] for v in vt)]
            pont.append((s, nome, r, batidos))
    pont.sort(key=lambda x: -x[0])
    if pont:
        corte = max(0.15, pont[0][0] * 0.4)
        pont = [p for p in pont if p[0] >= corte]
    if not pont:
        return ["Nenhum repo bateu com a consulta. Reformule com nomes de serviço, fila, tabela ou endpoint.",
                f"Repos disponíveis: {', '.join(g['repos'])}"]
    linhas = [f"ROTA para: {texto}"]
    escolhidos = []
    for s, nome, r, batidos in pont[:maximo]:
        escolhidos.append(nome)
        c = r["card"]
        extra = "  [NÃO CLONADO: adicione ao metarepo.toml e rode metarepo sync]" if r.get("nao_clonado") else ""
        linhas.append(f"- {nome} (score {s:.2f}; termos: {', '.join(batidos[:6])}){extra}")
        linhas.append(f"    resumo: {c.get('resumo') or '-'} | tipo: {c.get('tipo') or '-'} | "
                      f"fw: {','.join(r['frameworks']) or '?'} | pr: {r['pr']}"
                      + (f" | depende de: {', '.join(c.get('depende_de') or [])}" if c.get("depende_de") else ""))
        sp = [x for x in g["specs"] if nome in (x.get("repos") or []) and x.get("status") != "obsoleta"]
        sp.sort(key=lambda x: -pontuar(q, f"{x.get('titulo')} {x.get('resumo')}"))
        for x in sp[:2]:
            linhas.append(f"    spec {x['id']} [{x['status']}]: {x.get('resumo')}")
    notas = brain.consultar(cfg, texto, escolhidos)
    for n in notas:
        linhas.append(f"  brain [{n.get('tipo')}] {n.get('titulo')}: {n.get('resumo')}")
    linhas.append("Próximo passo: metarepo graph local <repo> \"<termo>\"")
    return linhas


def consultar_local(cfg, repo: str, texto: str, limite: int = 8) -> list[str]:
    marcar_consulta()
    g = local(cfg, repo)
    q = termos(texto)
    pont = []
    for n in g["nos"]:
        s = pontuar(q, f"{n['nome']} {n['tipo']} {n['arquivo']} {n.get('extra', {}).get('entidade', '')}")
        if s > 0:
            pont.append((s, n))
    pont.sort(key=lambda x: (-x[0], x[1]["arquivo"]))
    if not pont:
        return [f"Nada em {repo} para '{texto}'. Tente nome de classe, endpoint, tabela ou fila."]
    linhas = [f"LOCAL {repo}@{g['sha'][:8]} para: {texto}"]
    vistos = set()
    for s, n in pont[:limite]:
        linhas.append(f"- {n['tipo']:<10} {n['nome']:<35} {n['arquivo']}:{n['linha']}")
        vistos.add(n["id"])
    por_id = {n["id"]: n for n in g["nos"]}
    viz = []
    for a in g["arestas"]:
        if a["de"] in vistos and a["para"] in por_id and a["para"] not in vistos:
            viz.append(f"  {a['tipo']} -> {por_id[a['para']]['nome']} ({por_id[a['para']]['arquivo']})")
        elif a["para"] in vistos and a["de"] in por_id and a["de"] not in vistos and a["tipo"] == "usa":
            viz.append(f"  usado por <- {por_id[a['de']]['nome']} ({por_id[a['de']]['arquivo']})")
    linhas += sorted(set(viz))[:10]
    quentes = {h["arquivo"]: h for h in g.get("hotspots", [])}
    for s, n in pont[:limite]:
        if n["arquivo"] in quentes:
            h = quentes[n["arquivo"]]
            linhas.append(f"  atenção: {n['arquivo']} mudou {h['mudancas']}x em 180d (dono: {h['dono']})")
            break
    return linhas


def impacto(cfg, repo: str, alvo: str | None = None) -> list[str]:
    """Quem é afetado ao mexer em <repo> (ou num recurso específico dele)."""
    marcar_consulta()
    g = _global(cfg)
    base = g["repos"][repo]
    recursos = {i["nome"] for i in base["infra"]}
    c = base["card"]
    for k in ("filas", "topicos", "buckets", "tabelas", "publica"):
        recursos |= set(c.get(k) or [])
    if alvo:
        recursos = {r for r in recursos if alvo.lower() in r.lower()} or {alvo}
    linhas = [f"IMPACTO de {repo}" + (f" / {alvo}" if alvo else "")]
    for nome, r in g["repos"].items():
        if nome == repo:
            continue
        cc = r["card"]
        outros = set()
        for k in ("filas", "topicos", "buckets", "tabelas", "consome", "depende_de"):
            outros |= set(cc.get(k) or [])
        outros |= {i["nome"] for i in r["infra"]}
        comum = recursos & outros
        if repo in (cc.get("depende_de") or []):
            comum.add(f"depende_de:{repo}")
        if comum:
            linhas.append(f"- {nome}: compartilha {', '.join(sorted(comum))}")
    sp = [x for x in g["specs"] if repo in (x.get("repos") or []) and x.get("status") in ("ativa", "as-is")]
    for x in sp:
        linhas.append(f"  spec vigente {x['id']}: {x.get('resumo')}")
    if len(linhas) == 1:
        linhas.append("- nenhum outro repo compartilha recursos conhecidos (confira o card depende_de)")
    return linhas


def deps(cfg, repo: str) -> dict:
    """Dependências de execução para o metarepo run."""
    g = local(cfg, repo)
    c = card(cfg, repo)
    inf = g.get("infra_bruta", [])
    return {
        "frameworks": g["frameworks"], "infra": inf, "configs": g["configs"],
        "tem_banco": any(n["tipo"] in ("tabela", "dbcontext") for n in g["nos"]) or bool(c.get("tabelas")),
        "depende_de": c.get("depende_de") or [],
    }
