# Atualização: catálogo (Terraform, Dockerfile, iupipes) como fonte do grafo

Substitui as partes de catálogo de `catalogo-wt-specs.md`. A pasta `.wt` e a migração de `specs/` daquele arquivo continuam valendo.
Cole o bloco abaixo no agente, dentro do metarepo.

````
Aplique em partes, com um commit por parte, e me mostre o resultado de cada uma.

PARTE 1 — motor (só estes arquivos).

1.1) Crie (ou substitua) tools/metarepo/catalogo.py com exatamente:

```python
"""Catálogo do time (extraído por script: Terraform, Dockerfile, iupipes...) como fonte do grafo global.

Não depende do formato de cada tipo de repo:
- agrupa os arquivos por repo (pelo nível de pasta ou por regex configurável);
- Terraform: recursos (filas, tópicos, buckets, lambdas, ECS, banco) e `data` (o que o repo consome);
- Dockerfile: imagem base, porta, variáveis ENV;
- YAML/JSON (iupipes, manifestos): campos mapeados em [catalogo.campos] + todos os valores de texto,
  que são cruzados com os nomes de recursos dos outros repos para achar relacionamentos.
`metarepo catalogo chaves` lista só os NOMES dos campos encontrados (sem valores) para configurar o mapeamento.
"""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from pathlib import Path

from .localgraph import RE_TF_DATA, RE_TF_NAME, RE_TF_RES, TIPOS_TF
from .util import yaml

LISTAS = {"depende_de", "publica", "consome", "servicos", "filas", "topicos", "buckets", "tabelas"}
RE_ENV = re.compile(r"^\s*ENV\s+(\w+)[ =]\s*\"?([^\"\n]+)\"?", re.M)


def _cfg(cfg) -> dict:
    return cfg.get("catalogo", {})


def _pasta(cfg) -> Path:
    return Path(cfg["_root"]) / _cfg(cfg).get("pasta", "catalog")


def _repo_de(cfg, rel: Path) -> str | None:
    c = _cfg(cfg)
    if c.get("padrao_repo"):
        m = re.search(c["padrao_repo"], rel.as_posix())
        return m.group("repo") if m else None
    nivel = int(c.get("nivel_repo", 1))
    return rel.parts[nivel - 1] if len(rel.parts) > nivel else None


def _arquivos(cfg):
    base = _pasta(cfg)
    if not base.exists():
        return
    for p in sorted(base.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            repo = _repo_de(cfg, p.relative_to(base))
            if repo:
                yield repo, p


def _achatar(d, prefixo=""):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _achatar(v, f"{prefixo}.{k}" if prefixo else str(k))
    elif isinstance(d, list):
        for x in d:
            yield from _achatar(x, f"{prefixo}[]")
    else:
        yield prefixo, d


def _estruturado(p: Path):
    try:
        t = p.read_text(encoding="utf-8-sig", errors="replace")
        if p.suffix.lower() == ".json":
            return json.loads(t)
        if p.suffix.lower() in (".yml", ".yaml"):
            docs = [d for d in yaml.safe_load_all(t) if d is not None]
            return docs[0] if len(docs) == 1 else {"docs": docs}
    except (json.JSONDecodeError, yaml.YAMLError, UnicodeError):
        return None
    return None


def _casa(arquivo: Path, padrao: str) -> bool:
    return fnmatch.fnmatch(arquivo.name.lower(), padrao.lower()) or fnmatch.fnmatch(arquivo.as_posix().lower(), padrao.lower())


def _valor_mapeado(plano: dict, caminho: str):
    if caminho in plano:
        return plano[caminho]
    alvo = re.compile("^" + re.escape(caminho).replace(r"\*", "[^.]+") + r"(\[\])*$")
    achados = [v for k, v in plano.items() if alvo.match(k)]
    return achados or None


def carregar(cfg) -> dict[str, dict]:
    """{repo: {"campos": {...card...}, "infra": [...], "valores": [...], "arquivos": n}}"""
    c = _cfg(cfg)
    mapa: dict = c.get("campos", {})          # campo_do_card = "caminho.no.yaml" (aceita *)
    filtro = c.get("arquivos_campos", "*")    # em quais arquivos procurar os campos (ex.: "*iupipes*")
    out: dict[str, dict] = {}
    for repo, p in _arquivos(cfg):
        e = out.setdefault(repo, {"campos": {}, "infra": [], "valores": set(), "arquivos": 0})
        e["arquivos"] += 1
        nome = p.name.lower()
        if p.suffix.lower() == ".tf":
            t = p.read_text(encoding="utf-8", errors="replace")
            for rx, externo in ((RE_TF_RES, False), (RE_TF_DATA, True)):
                for m in rx.finditer(t):
                    if m.group(1) not in TIPOS_TF:
                        continue
                    nm = RE_TF_NAME.search(m.group(3))
                    e["infra"].append({"id": f"{'data.' if externo else ''}{m.group(1)}.{m.group(2)}",
                                       "tipo": TIPOS_TF[m.group(1)], "nome": nm.group(1) if nm else m.group(2),
                                       "arquivo": f"catalog:{p.name}", "linha": 0,
                                       "extra": {"recurso": m.group(1), "externo": externo}})
        elif nome == "dockerfile" or nome.startswith("dockerfile."):
            t = p.read_text(encoding="utf-8", errors="replace")
            e["valores"].update(v.strip() for _, v in RE_ENV.findall(t))
        else:
            dados = _estruturado(p)
            if dados is None:
                continue
            plano = {}
            for k, v in _achatar(dados):
                if isinstance(v, (str, int, float)) and str(v).strip():
                    plano.setdefault(k, []).append(str(v).strip())
                    e["valores"].add(str(v).strip())
            plano = {k: (v if len(v) > 1 else v[0]) for k, v in plano.items()}
            if _casa(p, filtro):
                for campo, caminho in mapa.items():
                    v = _valor_mapeado(plano, caminho)
                    if v is None:
                        continue
                    vals = []
                    for x in (v if isinstance(v, list) else [v]):
                        vals += x if isinstance(x, list) else [x]
                    if campo in LISTAS:
                        e["campos"][campo] = sorted(set(e["campos"].get(campo, [])) | set(map(str, vals)))
                    elif vals:
                        e["campos"].setdefault(campo, str(vals[0]))
    for e in out.values():
        e["valores"] = sorted(e["valores"])
        por = lambda t: sorted({i["nome"] for i in e["infra"] if i["tipo"] == t and not i["extra"]["externo"]})  # noqa
        for campo, tipo in (("filas", "fila"), ("topicos", "topico"), ("buckets", "bucket")):
            if por(tipo):
                e["campos"][campo] = sorted(set(e["campos"].get(campo, [])) | set(por(tipo)))
        ext = {i["nome"] for i in e["infra"] if i["extra"]["externo"]}
        if ext:
            e["campos"]["consome"] = sorted(set(e["campos"].get("consome", [])) | ext)
    return out


def cruzar(repos_recursos: dict[str, set[str]], cat: dict[str, dict]) -> dict[str, dict[str, set[str]]]:
    """Valores de config de um repo que citam recursos de OUTRO repo → relacionamento {repo: {dono: {recurso}}}."""
    rel: dict[str, dict[str, set[str]]] = {}
    for repo, e in cat.items():
        vals = e["valores"]
        for dono, recursos in repos_recursos.items():
            if dono == repo:
                continue
            for r in recursos:
                if len(r) < 4:
                    continue
                rx = re.compile(rf"(^|[/:._=\s-]){re.escape(r)}($|[/:._\s-])")
                if any(v == r or rx.search(v) for v in vals):
                    rel.setdefault(repo, {}).setdefault(dono, set()).add(r)
    return rel


def mesclar(card: dict, campos: dict) -> dict:
    """Card manual tem prioridade nos textos; listas viram a união."""
    m = dict(card)
    for k, v in campos.items():
        if k in LISTAS:
            m[k] = sorted(set(m.get(k) or []) | set(v))
        elif not m.get(k) or str(m.get(k)).startswith("PREENCHER"):
            m[k] = v
    return m


def chaves(cfg, filtro: str | None = None, limite: int = 80) -> list[str]:
    """Só os NOMES dos campos (sem valores) e em quantos repos aparecem — para montar [catalogo.campos]."""
    cont, repos_por = Counter(), {}
    for repo, p in _arquivos(cfg):
        if filtro and not _casa(p, filtro):
            continue
        dados = _estruturado(p)
        if dados is None:
            continue
        for k in {k for k, _ in _achatar(dados)}:
            k = re.sub(r"\.\d+", "", k)
            if repo not in repos_por.setdefault(k, set()):
                repos_por[k].add(repo)
                cont[k] += 1
    if not cont:
        return [f"nenhum YAML/JSON{' com ' + filtro if filtro else ''} no catálogo"]
    linhas = [f"CAMPOS{' em ' + filtro if filtro else ''} (repos em que aparecem) — sem valores:"]
    linhas += [f"  {n:>4}  {k}" for k, n in cont.most_common(limite)]
    linhas.append("Mapeie em [catalogo.campos], ex.: servicos = \"app.name\", depende_de = \"dependencies[]\"")
    return linhas


def resumo(cfg) -> list[str]:
    cat = carregar(cfg)
    if not cat:
        return [f"nenhum arquivo em {_pasta(cfg).name}/ (ou o agrupamento por repo não bateu: "
                f"ajuste [catalogo] nivel_repo ou padrao_repo)"]
    manifesto = {r["nome"] for r in cfg["repos"]}
    linhas = [f"CATÁLOGO: {len(cat)} repo(s), {sum(e['arquivos'] for e in cat.values())} arquivo(s)",
              f"  infra lida do Terraform: {sum(len(e['infra']) for e in cat.values())} recurso(s)"]
    for campo in ["servicos", "depende_de", "publica", "consome", "dono", "tipo"]:
        n = sum(1 for e in cat.values() if e["campos"].get(campo))
        linhas.append(f"  {campo:<11} em {n}/{len(cat)} repo(s)")
    fora = sorted(set(cat) - manifesto)
    if fora:
        linhas.append(f"  {len(fora)} só no catálogo (entram no grafo como 'não clonado'): "
                      f"{', '.join(fora[:8])}{'...' if len(fora) > 8 else ''}")
    linhas.append("  Exemplo de agrupamento: " + ", ".join(sorted(cat)[:5]))
    linhas.append("  Campos do iupipes: metarepo catalogo chaves \"*iupipes*\" → mapeie em [catalogo.campos]")
    return linhas
```

1.2) tools/metarepo/graph.py
  a) Substitua a função card() (e, se existirem, _CATALOGO e _catalogo) por:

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
    return catalogo.mesclar(meta, cat["campos"]) if cat else meta
```

  b) Em construir(): se existir um bloco que começa com "for nome, cat in _catalogo(cfg).items():", apague-o
     até a linha antes de "idx = specs.indexar(cfg)". Depois, logo ANTES de "idx = specs.indexar(cfg)", insira:

```python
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
```

  c) Em route(), troque  linhas.append(f"- {nome} (score {s:.2f}; termos: {', '.join(batidos[:6])})")  por:

```python
        extra = "  [NÃO CLONADO: adicione ao metarepo.toml e rode metarepo sync]" if r.get("nao_clonado") else ""
        linhas.append(f"- {nome} (score {s:.2f}; termos: {', '.join(batidos[:6])}){extra}")
```

1.3) tools/metarepo/cli.py
  - antes de  s = sub.add_parser("adotar",  acrescente:
    s = sub.add_parser("catalogo", help="o que o grafo lê do catálogo de repositórios")
    s.add_argument("acao", nargs="?", choices=["resumo", "chaves"], default="resumo")
    s.add_argument("filtro", nargs="?", help='para "chaves": padrão de arquivo, ex.: "*iupipes*"')
  - antes de  elif a.cmd == "unificar":  acrescente:
    elif a.cmd == "catalogo":
        from . import catalogo
        _p(catalogo.chaves(cfg, a.filtro) if a.acao == "chaves" else catalogo.resumo(cfg))
  (se já existir um parser/branch "catalogo" de uma versão anterior, substitua)

1.4) metarepo.toml — seção (antes de [ambientes.dev]):
[catalogo]
pasta = "catalog"
nivel_repo = 1                   # catalog/<repo>/... = 1; catalog/<tipo>/<repo>/... = 2
# padrao_repo = "^[^/]+/(?P<repo>[^/]+)/"   # alternativa por regex com grupo "repo"
arquivos_campos = "*iupipes*"
[catalogo.campos]

Teste: python -m unittest tests.test_unidades ; metarepo catalogo

PARTE 2 — agrupamento por repo
Rode metarepo catalogo e veja a linha "Exemplo de agrupamento". Os nomes têm de ser nomes de REPO.
Se aparecer nome de tipo de pasta (ex.: "kaas", "lambdas"), ajuste nivel_repo (ou padrao_repo) até bater.

PARTE 3 — campos do iupipes (sem expor valores)
Rode metarepo catalogo chaves "*iupipes*" (lista só NOMES de campos). Proponha o mapeamento para
[catalogo.campos] dos campos do card: servicos (nome da app/serviço), dono, tipo, depende_de, publica, consome
(use [] para listas, ex.: "deploy.dependencies[]"; * para qualquer chave, ex.: "env.*.value").
Me mostre a proposta; depois aplique e rode metarepo catalogo até os campos aparecerem preenchidos.

PARTE 4 — grafo
metarepo graph build → confira "relacionamento(s) inferidos". Escolha 5 pedidos reais e compare
metarepo graph route / metarepo graph impacto <repo> com o grafo antigo (graph/). Me mostre as diferenças.
Só com a minha aprovação: apague graph/ e as referências a ele.
````
