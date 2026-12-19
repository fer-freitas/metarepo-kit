# Atualização: catálogo como fonte do grafo, pasta `.wt` e migração de `specs/`

> **Catálogo: use `catalogo-iupipes.md`** (o catálogo é extraído dos repos: Terraform, Dockerfile, iupipes).
> Deste arquivo valem só os itens 1.3, 1.4, 1.6 (`pasta_worktrees`), 1.7 e a PARTE 4 (migração de `specs/`).

Cole o bloco abaixo no agente (Claude Code ou Devin), dentro do metarepo.

````
Faça em 4 partes, com um commit por parte. Me mostre o resultado de cada uma antes de seguir para a próxima.

PARTE 1 — motor (tools/metarepo/). Não mude mais nada além disto.

1.1) Crie tools/metarepo/catalogo.py com exatamente este conteúdo:

```python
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
```

1.2) tools/metarepo/graph.py
   a) Substitua a função card() inteira por:

```python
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
    return catalogo.mesclar(meta, cat) if cat else meta
```

   b) Em construir(), logo ANTES da linha "idx = specs.indexar(cfg)", acrescente:

```python
    for nome, cat in _catalogo(cfg).items():  # repos só do catálogo: roteáveis, mas não clonados
        if nome in repos:
            continue
        c = card(cfg, nome)
        repos[nome] = {"sha": "-", "frameworks": [], "card": {k: c.get(k) for k in CAMPOS_CARD},
                       "datadog_service": None, "pr": "auto", "infra": [], "nao_clonado": True,
                       "vocab": " ".join([nome, str(c.get("resumo", ""))] + [
                           str(x) for k in CAMPOS_CARD for x in (c.get(k) or []) if isinstance(c.get(k), list)])}
    if _catalogo(cfg):
        linhas.append(f"catálogo  {len(_catalogo(cfg))} repo(s) lidos; "
                      f"{sum(1 for r in repos.values() if r.get('nao_clonado'))} só no catálogo (não clonados)")
```

   c) Em route(), troque a linha
      linhas.append(f"- {nome} (score {s:.2f}; termos: {', '.join(batidos[:6])})")
      por:

```python
        extra = "  [NÃO CLONADO: adicione ao metarepo.toml e rode metarepo sync]" if r.get("nao_clonado") else ""
        linhas.append(f"- {nome} (score {s:.2f}; termos: {', '.join(batidos[:6])}){extra}")
```

1.3) tools/metarepo/config.py — logo depois de  cfg["workspace"].setdefault("pasta_specs", ".specs")  acrescente:
    cfg["workspace"].setdefault("pasta_worktrees", ".worktrees")

1.4) tools/metarepo/worktree.py — na função pasta(), troque  / ".worktrees" /  por
    / cfg["workspace"].get("pasta_worktrees", ".worktrees") /

1.5) tools/metarepo/cli.py
   - antes da linha  s = sub.add_parser("adotar",  acrescente:
    sub.add_parser("catalogo", help="o que o grafo lê do catálogo de repositórios")
   - antes da linha  elif a.cmd == "unificar":  acrescente:
    elif a.cmd == "catalogo":
        from . import catalogo
        _p(catalogo.resumo(cfg))

1.6) metarepo.toml
   - na seção [workspace]:  pasta_worktrees = ".wt"
   - seção nova (antes de [ambientes.dev]):
[catalogo]
pasta = "catalog"
[catalogo.campos]
# só se o nome do campo no catálogo for diferente; aceita caminho com ponto, ex.: publica = "eventos.publica"

1.7) .gitignore: garanta as linhas  .wt/  .tmp/  .ruff_cache/

Teste: metarepo catalogo, metarepo graph build, metarepo graph route "<algo que só o catálogo conhece>".

PARTE 2 — catálogo
Rode metarepo catalogo. Para cada campo com 0 preenchidos que EXISTE no catálogo com outro nome, mapeie em
[catalogo.campos] (o padrão já entende nome/name, description, dependencies, owner, url, publishes, consumes,
queues, topics, tables, services). Rode de novo até os relacionamentos aparecerem. Me mostre a saída.

PARTE 3 — aposentar graph/
Escolha 5 pedidos reais. Para cada um, compare o resultado do grafo antigo (graph/) com metarepo graph route.
Se o antigo achar algo que o novo não acha, me diga o quê (é campo do catálogo não mapeado ou lógica nova?).
Só depois que eu aprovar: apague graph/ e qualquer referência a ele (AGENTS.md, skills, scripts).

PARTE 4 — migrar specs/ para o repo de specs
Liste o que há em specs/. Para cada spec: adicione o frontmatter de templates/spec.md (sem reescrever o conteúdo)
e mova para o lugar certo dentro de .specs/. Rode metarepo specs validar. O commit e o push no repo de specs
seguem o fluxo normal daquele repo (eu faço o push). Depois apague specs/ do metarepo e atualize
referências a "specs/" (sem ponto) em AGENTS.md, skills e docs.

Ao final: remova adotar.cmd do metarepo (só serve uma vez) e mova BACKLOG.md para docs/.
````
