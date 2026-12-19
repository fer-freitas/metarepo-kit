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
