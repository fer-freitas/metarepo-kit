"""Gera o grafo local de um repo (.NET + Terraform) sem compilar.

Parser heurístico (regex): funciona em .NET Framework 4.x e .NET 6+, mesmo quando o
projeto não compila na máquina. Não substitui o Roslyn para análise semântica, mas é
suficiente para localizar arquivos/linhas e para o roteamento.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from .util import git_sha, rodar

IGNORAR = {"bin", "obj", ".git", "node_modules", "packages", ".vs", "TestResults", ".terraform"}

RE_TF = re.compile(r"<TargetFrameworks?>([^<]+)</TargetFrameworks?>")
RE_TF_OLD = re.compile(r"<TargetFrameworkVersion>([^<]+)</TargetFrameworkVersion>")
RE_PKG = re.compile(r'<PackageReference\s+Include="([^"]+)"(?:\s+Version="([^"]+)")?')
RE_NS = re.compile(r"^\s*namespace\s+([\w.]+)", re.M)
RE_TIPO = re.compile(
    r"^\s*(?:\[[^\]]*\]\s*)*(?:public|internal|private|protected)?\s*(?:static\s+|sealed\s+|abstract\s+|partial\s+)*"
    r"(class|interface|record|struct)\s+(\w+)(?:<[^>]*>)?(?:\s*\([^)]*\))?\s*(?::\s*([^{\n]+))?", re.M)
RE_METODO = re.compile(
    r"^\s*public\s+(?:static\s+|virtual\s+|override\s+|async\s+)*[\w<>\[\],.? ]+\s+(\w+)\s*\(", re.M)
RE_HTTP = re.compile(r'\[(Http(Get|Post|Put|Delete|Patch))(?:\("([^"]*)"\))?\]')
RE_ROUTE = re.compile(r'\[Route\("([^"]*)"\)\]')
RE_DBSET = re.compile(r"DbSet<(\w+)>\s+(\w+)")
RE_TF_RES = re.compile(r'resource\s+"(aws_[\w]+)"\s+"([\w-]+)"\s*\{(.*?)\n\}', re.S)
RE_TF_DATA = re.compile(r'data\s+"(aws_[\w]+)"\s+"([\w-]+)"\s*\{(.*?)\n\}', re.S)
RE_TF_NAME = re.compile(r'^\s*(?:name|bucket|function_name|identifier)\s*=\s*"([^"]+)"', re.M)
RE_TF_REF = re.compile(r"(aws_[\w]+)\.([\w-]+)\.")
RE_ENV_FILE = re.compile(r"appsettings(\.[\w-]+)?\.json$", re.I)

TIPOS_TF = {
    "aws_sqs_queue": "fila", "aws_sns_topic": "topico", "aws_s3_bucket": "bucket",
    "aws_lambda_function": "lambda", "aws_ecs_service": "ecs", "aws_db_instance": "banco",
    "aws_rds_cluster": "banco", "aws_sns_topic_subscription": "assinatura",
    "aws_lambda_event_source_mapping": "gatilho",
}


def _arquivos(raiz: Path, sufixos: tuple[str, ...]):
    for p in raiz.rglob("*"):
        if p.is_file() and p.suffix.lower() in sufixos and not (set(p.relative_to(raiz).parts) & IGNORAR):
            yield p


def _linha(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def _flatten(d, prefixo=""):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _flatten(v, f"{prefixo}:{k}" if prefixo else k)
    else:
        yield prefixo, d


def construir(repo_dir: Path, nome: str, churn_dias: int = 180) -> dict:
    nos, arestas = [], []
    rel = lambda p: str(p.relative_to(repo_dir)).replace("\\", "/")  # noqa: E731

    frameworks, pacotes = set(), {}
    for cs in _arquivos(repo_dir, (".csproj",)):
        t = cs.read_text(encoding="utf-8", errors="replace")
        fws = [f.strip() for m in RE_TF.findall(t) for f in m.split(";") if f.strip()]
        fws += [f"net-framework-{v.lstrip('v')}" for v in RE_TF_OLD.findall(t)]
        frameworks.update(fws)
        for inc, ver in RE_PKG.findall(t):
            pacotes[inc] = ver or "?"
        nos.append({"id": f"proj:{cs.stem}", "tipo": "projeto", "nome": cs.stem, "arquivo": rel(cs), "linha": 1,
                    "extra": {"frameworks": fws}})

    tipos_conhecidos: dict[str, str] = {}
    arquivos_cs = list(_arquivos(repo_dir, (".cs",)))
    textos = {}
    for f in arquivos_cs:
        t = f.read_text(encoding="utf-8", errors="replace")
        textos[f] = t
        ns = (RE_NS.search(t).group(1) if RE_NS.search(t) else "")
        for m in RE_TIPO.finditer(t):
            kind, nm, bases = m.group(1), m.group(2), (m.group(3) or "")
            tipo = kind
            b = bases.lower()
            if "controller" in b:
                tipo = "controller"
            elif "dbcontext" in b:
                tipo = "dbcontext"
            elif "backgroundservice" in b or "ihostedservice" in b:
                tipo = "worker"
            nid = f"tipo:{nm}"
            tipos_conhecidos[nm] = nid
            nos.append({"id": nid, "tipo": tipo, "nome": nm, "arquivo": rel(f), "linha": _linha(t, m.start()),
                        "extra": {"namespace": ns, "bases": bases.strip()}})
            for base in re.findall(r"\b([A-Z]\w+)", bases):
                arestas.append({"de": nid, "para": f"tipo:{base}", "tipo": "herda"})
        rota_base = RE_ROUTE.search(t)
        for m in RE_HTTP.finditer(t):
            mm = RE_METODO.search(t, m.end())
            metodo = mm.group(1) if mm else "?"
            rota = "/".join(x for x in [(rota_base.group(1) if rota_base else ""), m.group(3) or ""] if x)
            nos.append({"id": f"endpoint:{m.group(2).upper()} {rota}", "tipo": "endpoint",
                        "nome": f"{m.group(2).upper()} /{rota}", "arquivo": rel(f), "linha": _linha(t, m.start()),
                        "extra": {"metodo": metodo}})
        for m in RE_DBSET.finditer(t):
            nos.append({"id": f"tabela:{m.group(2)}", "tipo": "tabela", "nome": m.group(2), "arquivo": rel(f),
                        "linha": _linha(t, m.start()), "extra": {"entidade": m.group(1)}})
        for m in RE_METODO.finditer(t):
            if m.group(1) in ("FunctionHandler", "Handler", "HandleAsync"):
                nos.append({"id": f"handler:{rel(f)}:{m.group(1)}", "tipo": "handler", "nome": m.group(1),
                            "arquivo": rel(f), "linha": _linha(t, m.start()), "extra": {}})

    # arestas de uso entre tipos conhecidos (mesmo arquivo referenciando outro tipo)
    nomes = set(tipos_conhecidos)
    for f, t in textos.items():
        declarados = {m.group(2) for m in RE_TIPO.finditer(t)}
        usados = set(re.findall(r"\b([A-Z]\w{2,})\b", t)) & nomes
        for d in declarados:
            for u in usados - declarados:
                arestas.append({"de": f"tipo:{d}", "para": tipos_conhecidos[u], "tipo": "usa"})

    infra = []
    for tf in _arquivos(repo_dir, (".tf",)):
        t = tf.read_text(encoding="utf-8", errors="replace")
        for m in RE_TF_RES.finditer(t):
            rtype, rname, corpo = m.group(1), m.group(2), m.group(3)
            nm = RE_TF_NAME.search(corpo)
            tipo = TIPOS_TF.get(rtype, "recurso")
            nid = f"{rtype}.{rname}"
            item = {"id": nid, "tipo": tipo, "nome": nm.group(1) if nm else rname, "arquivo": rel(tf),
                    "linha": _linha(t, m.start()), "extra": {"recurso": rtype}}
            nos.append(item)
            infra.append({**item, "corpo": corpo})
            for ref_t, ref_n in RE_TF_REF.findall(corpo):
                arestas.append({"de": nid, "para": f"{ref_t}.{ref_n}", "tipo": "referencia"})
        for m in RE_TF_DATA.finditer(t):  # recurso de outro repo que este consome
            rtype, rname, corpo = m.group(1), m.group(2), m.group(3)
            nm = RE_TF_NAME.search(corpo)
            if rtype not in TIPOS_TF:
                continue
            item = {"id": f"data.{rtype}.{rname}", "tipo": TIPOS_TF[rtype], "nome": nm.group(1) if nm else rname,
                    "arquivo": rel(tf), "linha": _linha(t, m.start()), "extra": {"recurso": rtype, "externo": True}}
            nos.append(item)
            infra.append({**item, "corpo": corpo})

    configs = {}
    for js in _arquivos(repo_dir, (".json",)):
        if RE_ENV_FILE.search(js.name):
            try:
                dados = json.loads(js.read_text(encoding="utf-8-sig", errors="replace"))
            except json.JSONDecodeError:
                continue
            configs[rel(js)] = dict(_flatten(dados))

    churn, donos = Counter(), {}
    r = rodar(["git", "log", f"--since={churn_dias}.days", "--name-only", "--pretty=format:@%an"], cwd=repo_dir)
    if r.returncode == 0:
        autor = None
        por_arquivo: dict[str, Counter] = {}
        for l in r.stdout.splitlines():
            if l.startswith("@"):
                autor = l[1:]
            elif l.strip():
                churn[l.strip()] += 1
                por_arquivo.setdefault(l.strip(), Counter())[autor] += 1
        donos = {k: v.most_common(1)[0][0] for k, v in por_arquivo.items()}

    return {
        "repo": nome, "sha": git_sha(repo_dir), "frameworks": sorted(frameworks), "pacotes": pacotes,
        "nos": nos, "arestas": arestas, "infra": [{k: v for k, v in i.items() if k != "corpo"} for i in infra],
        "infra_bruta": infra, "configs": configs,
        "hotspots": [{"arquivo": a, "mudancas": n, "dono": donos.get(a)} for a, n in churn.most_common(15)],
    }
