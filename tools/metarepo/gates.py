"""Gates de validação determinísticos. Quem valida é script, não o modelo.

Saída: uma linha PASS/FAIL/SKIP por gate; detalhes só do que falhou; log completo em .evidencias/.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from . import ci, config
from .util import gravar, gravar_json, ler_json, rodar, tem, estado_dir

PLACEHOLDER = re.compile(r"(TODO|CHANGEME|PREENCHER|xxx+|<[^>]+>|\{\{.*\}\})", re.I)
TODOS = ["skills", "config", "versoes", "aws", "terraform", "testes", "caracterizacao", "ci"]


class Resultado:
    def __init__(self, gate, status, resumo, detalhe=""):
        self.gate, self.status, self.resumo, self.detalhe = gate, status, resumo, detalhe

    def linha(self):
        return f"{self.status:<4} {self.gate:<15} {self.resumo}"


def _ausente(gate, binario, permitir):
    return Resultado(gate, "SKIP" if permitir else "FAIL", f"'{binario}' não encontrado no PATH")


# ------------------------------------------------------------------ config
def gate_config(cfg, pasta: Path, ambiente: str, **_):
    obrig = cfg.get("gates", {}).get("chaves_obrigatorias", [])
    problemas, arquivos = [], 0
    alvos = [p for p in pasta.rglob("appsettings*.json") if not ({"bin", "obj"} & set(p.parts))]
    for p in alvos:
        sufixo = p.stem.split(".", 1)[1].lower() if "." in p.stem else ""
        if sufixo and sufixo not in (ambiente.lower(), "local", "development") and sufixo in {
                a.lower() for a in cfg["ambientes"]}:
            continue
        arquivos += 1
        try:
            dados = json.loads(p.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            problemas.append(f"{p.relative_to(pasta)}: JSON inválido ({e.msg})")
            continue
        from .localgraph import _flatten
        plano = dict(_flatten(dados))
        for k, v in plano.items():
            if isinstance(v, str) and (v.strip() == "" or PLACEHOLDER.search(v)):
                problemas.append(f"{p.relative_to(pasta)}: {k} = '{v}'")
        if not sufixo or sufixo == ambiente.lower():
            for ch in obrig:
                if ch not in plano and not any(k.startswith(ch + ":") for k in plano):
                    problemas.append(f"{p.relative_to(pasta)}: chave obrigatória ausente {ch}")
    if not arquivos:
        return Resultado("config", "SKIP", "nenhum appsettings*.json")
    if problemas:
        return Resultado("config", "FAIL", f"{len(problemas)} problema(s) em {arquivos} arquivo(s)",
                         "\n".join(problemas))
    return Resultado("config", "PASS", f"{arquivos} arquivo(s) sem placeholder/vazio")


# ------------------------------------------------------------------ versões
def _ver_ok(atual: str, esperado: str) -> bool:
    return atual.strip().lstrip("v").startswith(str(esperado).strip())


def gate_versoes(cfg, pasta: Path, permitir_ausente=False, **_):
    pol = cfg["versoes"]
    falhas, ok = [], []
    if pol.get("dotnet_sdk"):
        gj = pasta / "global.json"
        if gj.exists():
            v = (json.loads(gj.read_text(encoding="utf-8-sig")).get("sdk") or {}).get("version", "")
            (ok if _ver_ok(v, pol["dotnet_sdk"]) else falhas).append(f"global.json sdk {v} (política {pol['dotnet_sdk']})")
        if tem("dotnet"):
            v = rodar(["dotnet", "--version"], cwd=pasta).stdout.strip()
            (ok if _ver_ok(v, pol["dotnet_sdk"]) else falhas).append(f"dotnet {v} (política {pol['dotnet_sdk']})")
        elif not permitir_ausente:
            falhas.append("dotnet não instalado")
    if pol.get("terraform") and list(pasta.rglob("*.tf")):
        if tem("terraform"):
            out = rodar(["terraform", "version", "-json"]).stdout
            try:
                v = json.loads(out).get("terraform_version", "")
            except json.JSONDecodeError:
                v = out.split()[1] if out else ""
            (ok if _ver_ok(v, pol["terraform"]) else falhas).append(f"terraform {v} (política {pol['terraform']})")
        elif not permitir_ausente:
            falhas.append("terraform não instalado")
    pacotes = pol.get("pacotes", {})
    proibidos = set(pol.get("pacotes_proibidos", []))
    for cs in pasta.rglob("*.csproj"):
        t = cs.read_text(encoding="utf-8", errors="replace")
        for inc, ver in re.findall(r'<PackageReference\s+Include="([^"]+)"(?:\s+Version="([^"]+)")?', t):
            if inc in proibidos:
                falhas.append(f"{cs.name}: pacote proibido {inc}")
            if inc in pacotes and ver and not _ver_ok(ver, pacotes[inc]):
                falhas.append(f"{cs.name}: {inc} {ver} (política {pacotes[inc]})")
    if falhas:
        return Resultado("versoes", "FAIL", f"{len(falhas)} divergência(s)", "\n".join(falhas))
    if not ok and not pacotes:
        return Resultado("versoes", "SKIP", "sem política de versões aplicável")
    return Resultado("versoes", "PASS", "; ".join(ok) or "pacotes conforme política")


# ------------------------------------------------------------------ conta AWS
def gate_aws(cfg, ambiente: str, permitir_ausente=False, **_):
    amb = cfg["ambientes"].get(ambiente)
    if not amb:
        return Resultado("aws", "FAIL", f"ambiente '{ambiente}' não existe em [ambientes]")
    if not tem("aws"):
        return _ausente("aws", "aws", permitir_ausente)
    cmd = ["aws", "sts", "get-caller-identity", "--output", "json"]
    if amb.get("perfil_aws"):
        cmd += ["--profile", amb["perfil_aws"]]
    r = rodar(cmd, timeout=60)
    if r.returncode != 0:
        return Resultado("aws", "FAIL", "sem sessão AWS válida — rode metarepo-aws-login", r.stderr[-500:])
    conta = json.loads(r.stdout).get("Account")
    esperado = str(amb.get("conta_aws", ""))
    if conta != esperado:
        return Resultado("aws", "FAIL", f"conta {conta} ≠ esperada {esperado} para {ambiente}")
    return Resultado("aws", "PASS", f"conta {conta} = {ambiente}")


# ------------------------------------------------------------------ terraform
def gate_terraform(cfg, pasta: Path, ambiente: str, permitir_ausente=False, apenas_validar=False, **_):
    dirs = sorted({p.parent for p in pasta.rglob("*.tf") if ".terraform" not in p.parts})
    if not dirs:
        return Resultado("terraform", "SKIP", "sem Terraform")
    if not tem("terraform"):
        return _ausente("terraform", "terraform", permitir_ausente)
    tcfg = cfg.get("gates", {}).get("terraform", {})
    raizes = [pasta / d for d in tcfg.get("raizes", [])] or [d for d in dirs if (d / "main.tf").exists()] or dirs
    falhas, ok = [], []
    for d in raizes:
        rel = d.relative_to(pasta)
        fmt = rodar(["terraform", "fmt", "-check", "-recursive"], cwd=d)
        if fmt.returncode != 0:
            falhas.append(f"{rel}: terraform fmt pendente ({fmt.stdout.strip()[:200]})")
        init_args = ["terraform", "init", "-input=false"] + (["-backend=false"] if apenas_validar else
                                                             tcfg.get("init_args", []))
        r = rodar(init_args, cwd=d, timeout=600)
        if r.returncode != 0:
            falhas.append(f"{rel}: init falhou\n{r.stderr[-800:]}")
            continue
        r = rodar(["terraform", "validate", "-no-color"], cwd=d)
        if r.returncode != 0:
            falhas.append(f"{rel}: validate falhou\n{r.stderr[-800:]}")
            continue
        if apenas_validar:
            ok.append(f"{rel}: validate ok")
            continue
        varfile = tcfg.get("var_file", "").replace("{ambiente}", ambiente)
        plan = ["terraform", "plan", "-detailed-exitcode", "-input=false", "-no-color", "-lock=false"]
        if varfile and (d / varfile).exists():
            plan.append(f"-var-file={varfile}")
        r = rodar(plan, cwd=d, timeout=1200)
        if r.returncode == 0:
            ok.append(f"{rel}: aplicado, sem drift")
        elif r.returncode == 2:
            resumo = re.findall(r"Plan: .*", r.stdout)
            falhas.append(f"{rel}: há mudanças não aplicadas ({resumo[-1] if resumo else 'ver log'})")
        else:
            falhas.append(f"{rel}: plan com erro\n{r.stderr[-800:]}")
    if falhas:
        return Resultado("terraform", "FAIL", f"{len(falhas)} problema(s)", "\n".join(falhas))
    return Resultado("terraform", "PASS", "; ".join(ok))


# ------------------------------------------------------------------ testes
def _trx(pasta_res: Path):
    tot = {"total": 0, "passed": 0, "failed": 0}
    falhas = []
    for f in pasta_res.rglob("*.trx"):
        root = ET.parse(f).getroot()
        ns = {"t": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
        c = root.find(".//t:Counters", ns) if ns else root.find(".//Counters")
        if c is not None:
            for k in tot:
                tot[k] += int(c.get(k, 0))
        for r in root.findall(".//t:UnitTestResult", ns) if ns else root.findall(".//UnitTestResult"):
            if r.get("outcome") == "Failed":
                falhas.append(r.get("testName"))
    return tot, falhas


def _cobertura(pasta_res: Path):
    taxas = []
    for f in pasta_res.rglob("coverage.cobertura.xml"):
        taxas.append(float(ET.parse(f).getroot().get("line-rate", 0)) * 100)
    return min(taxas) if taxas else None


def gate_testes(cfg, pasta: Path, evid: Path, permitir_ausente=False, filtro=None, nome="testes", **_):
    if not list(pasta.rglob("*.csproj")):
        return Resultado(nome, "SKIP", "sem projetos .NET")
    if not tem("dotnet"):
        return _ausente(nome, "dotnet", permitir_ausente)
    res = evid / f"{nome}-resultados"
    minimo = float(cfg["testes"].get("cobertura_minima", 0) or 0)
    cmd = ["dotnet", "test", "--logger", "trx", "--results-directory", str(res)]
    if filtro:
        cmd += ["--filter", filtro]
    if minimo > 0 and not filtro:
        cmd += ["--collect", "XPlat Code Coverage"]
    alvo = cfg.get("gates", {}).get("solucao")
    if alvo:
        cmd.insert(2, alvo)
    r = rodar(cmd, cwd=pasta, timeout=3600)
    tot, falhas = _trx(res)
    gravar(evid / f"{nome}.log", r.stdout[-20000:] + r.stderr[-5000:])
    if tot["total"] == 0:
        if filtro:
            return Resultado(nome, "FAIL", f"nenhum teste com filtro {filtro} — crie os testes de caracterização")
        return Resultado(nome, "FAIL", "nenhum teste executado", r.stdout[-1500:])
    if r.returncode != 0 or tot["failed"]:
        return Resultado(nome, "FAIL", f"{tot['failed']}/{tot['total']} falharam", "\n".join(falhas[:20]))
    cob = _cobertura(res)
    if minimo > 0 and not filtro:
        if cob is None:
            return Resultado(nome, "FAIL", "cobertura não coletada (coverlet.collector instalado?)")
        if cob < minimo:
            return Resultado(nome, "FAIL", f"cobertura {cob:.1f}% < mínimo {minimo:.0f}%")
    return Resultado(nome, "PASS", f"{tot['passed']}/{tot['total']} ok" + (f", cobertura {cob:.1f}%" if cob else ""))


def gate_caracterizacao(cfg, pasta, evid, permitir_ausente=False, **kw):
    filtro = cfg["testes"].get("filtro_caracterizacao", "Category=Caracterizacao")
    return gate_testes(cfg, pasta, evid, permitir_ausente, filtro=filtro, nome="caracterizacao")


# ------------------------------------------------------------------ CI espelho
def gate_ci(cfg, pasta: Path, evid: Path, base: str | None = None, **_):
    alterados = None
    if base:
        r = rodar(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=pasta)
        if r.returncode == 0:
            alterados = [l for l in r.stdout.splitlines() if l.strip()]
    passos = ci.plano(pasta, alterados)
    if not passos:
        return Resultado("ci", "SKIP", "sem .github/workflows")
    cats = set(cfg.get("gates", {}).get("ci_categorias", ["build", "teste", "lint", "terraform", "outro"]))
    res = ci.executar(pasta, passos, cats)
    gravar(evid / "ci.log", "\n\n".join(f"## {x['workflow']} / {x['job']} / {x['nome']} [{x['status']}]\n"
                                         f"{x.get('motivo', '')}\n{x.get('log', '')}" for x in res))
    falhas = [x for x in res if x["status"] == "FAIL"]
    rodados = [x for x in res if x["status"] == "PASS"]
    pulados = [x for x in res if x["status"] == "SKIP"]
    if falhas:
        det = "\n".join(f"{x['job']} / {x['nome']}: código {x['codigo']}\n{x['log'][-600:]}" for x in falhas)
        return Resultado("ci", "FAIL", f"{len(falhas)} passo(s) falharam", det)
    return Resultado("ci", "PASS", f"{len(rodados)} passo(s) ok, {len(pulados)} só no Actions")


def gate_skills(cfg, pasta: Path, **_):
    """Repo de skills (pipflow): frontmatter válido, descrição assertiva e SKILL.md enxuto."""
    from .util import ler_frontmatter, tokens
    problemas, n = [], 0
    for sk in sorted(pasta.rglob("SKILL.md")):
        if ".git" in sk.parts or "references" in sk.parts or any(x.startswith(".unindo") for x in sk.parts):
            continue
        n += 1
        meta, corpo = ler_frontmatter(sk.read_text(encoding="utf-8", errors="replace"))
        rel = sk.relative_to(pasta)
        if not meta.get("name") or not meta.get("description"):
            problemas.append(f"{rel}: frontmatter sem name/description")
            continue
        if meta["name"] != sk.parent.name:
            problemas.append(f"{rel}: name '{meta['name']}' diferente da pasta '{sk.parent.name}'")
        if "UNIÃO PENDENTE" in corpo or str(meta.get("description", "")).startswith("REESCREVER"):
            problemas.append(f"{rel}: união de skills pendente (reescrever SKILL.md)")
        d = str(meta["description"])
        if len(d) > 1024:
            problemas.append(f"{rel}: descrição com {len(d)} caracteres (máx. 1024)")
        if "use quando" not in d.lower() and not meta.get("disable-model-invocation"):
            problemas.append(f"{rel}: descrição sem 'Use quando' (dispara errado)")
        if tokens(corpo) > 5000 and not (sk.parent / "references").exists():
            problemas.append(f"{rel}: SKILL.md com ~{tokens(corpo)} tokens e sem references/")
    if not n:
        return Resultado("skills", "SKIP", "nenhum SKILL.md")
    if problemas:
        return Resultado("skills", "FAIL", f"{len(problemas)} problema(s) em {n} skill(s)", "\n".join(problemas))
    return Resultado("skills", "PASS", f"{n} skill(s) ok")


GATES = {"skills": gate_skills, "config": gate_config, "versoes": gate_versoes, "aws": gate_aws, "terraform": gate_terraform,
         "testes": gate_testes, "caracterizacao": gate_caracterizacao, "ci": gate_ci}


def executar(cfg, repo: str, pasta: Path | None, ambiente: str, lista: list[str], ident: str = "avulso",
             permitir_ausente=False, apenas_validar=False, base=None) -> tuple[bool, list[str], Path]:
    pasta = pasta or config.pasta_repo(cfg, repo)
    carimbo = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    evid = Path(cfg["_root"]) / ".evidencias" / ident / f"{carimbo}-{repo}"
    evid.mkdir(parents=True, exist_ok=True)
    sha = rodar(["git", "rev-parse", "HEAD"], cwd=pasta).stdout.strip()
    resultados = []
    for g in lista:
        if g not in GATES:
            resultados.append(Resultado(g, "FAIL", f"gate desconhecido (use {', '.join(TODOS)})"))
            continue
        try:
            resultados.append(GATES[g](cfg, pasta=pasta, ambiente=ambiente, evid=evid,
                                       permitir_ausente=permitir_ausente, apenas_validar=apenas_validar, base=base))
        except Exception as e:  # gate nunca derruba a esteira sem registrar
            resultados.append(Resultado(g, "FAIL", f"erro interno: {e}"))
    ok = all(r.status != "FAIL" for r in resultados)
    linhas = [f"GATES {repo}@{sha[:8]} ambiente={ambiente}"] + [r.linha() for r in resultados]
    for r in resultados:
        if r.status == "FAIL" and r.detalhe:
            linhas.append(f"  --- {r.gate}:\n    " + r.detalhe[:1200].replace("\n", "\n    "))
    linhas.append(f"{'APROVADO' if ok else 'REPROVADO'} — evidências: {evid.relative_to(cfg['_root'])}")
    relatorio = "\n".join([f"# Evidência {ident} — {repo}", f"- SHA: {sha}", f"- Ambiente: {ambiente}",
                           f"- Data: {carimbo}", "", "| Gate | Status | Resumo |", "|---|---|---|"] +
                          [f"| {r.gate} | {r.status} | {r.resumo} |" for r in resultados] +
                          ["", *[f"## {r.gate}\n```\n{r.detalhe}\n```" for r in resultados if r.detalhe]])
    gravar(evid / "relatorio.md", relatorio)
    gravar_json(evid / "resultado.json", {"repo": repo, "sha": sha, "ok": ok, "ambiente": ambiente,
                                          "gates": [r.__dict__ for r in resultados]})
    pend_p = estado_dir() / "gates_pendentes.json"
    pend = ler_json(pend_p, {})
    if ok:
        pend.pop(repo, None)
    else:
        pend[repo] = {"sha": sha, "falhas": [r.gate for r in resultados if r.status == "FAIL"],
                      "evidencia": str(evid.relative_to(cfg["_root"]))}
    gravar_json(pend_p, pend)
    return ok, linhas, evid
