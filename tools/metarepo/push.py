"""metarepo push: única porta de saída. Gates → push → (PR só no repo com pr=manual) → evidência → checks.

O PR dos demais repos é criado pela Action; o agente nunca abre PR fora do KaaS.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import config, gates, worktree
from .util import ler_json, rodar, tem

PADROES_INFRA_PADRAO = [
    "The runner has received a shutdown signal", "lost communication with the server", "timed out",
    "ETIMEDOUT", "ECONNRESET", "503 Service Unavailable", "502 Bad Gateway", "No space left on device",
    "Could not resolve host", "rate limit", "The hosted runner encountered an error",
]


def gates_padrao(cfg, repo: str) -> list[str]:
    tipo = config.repo(cfg, repo).get("tipo", "servico")
    etapas = cfg.get("gates", {}).get("por_tipo", {})
    return etapas.get(tipo) or ["config", "versoes", "testes", "ci"]


def evidencia_ok(cfg, repo: str, sha: str) -> Path | None:
    base = Path(cfg["_root"]) / ".evidencias"
    if not base.exists():
        return None
    candidatos = sorted(base.glob(f"*/*-{repo}/resultado.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for c in candidatos:
        r = ler_json(c, {})
        if r.get("sha") == sha and r.get("ok"):
            return c.parent
    return None


def _gh(args, cwd, timeout=120):
    return rodar(["gh", *args], cwd=cwd, timeout=timeout)


def push(cfg, repo: str, historia: str, ambiente: str = "dev", lista: list[str] | None = None,
         pasta: Path | None = None, observar: bool = True, permitir_ausente: bool = False) -> list[str]:
    r = config.repo(cfg, repo)
    pasta = pasta or worktree.pasta(cfg, repo, historia)
    if not pasta.exists():
        return [f"ERRO worktree não existe: {pasta}. Rode: metarepo worktree criar {repo} {historia}"]
    branch = rodar(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=pasta).stdout.strip()
    if branch in ("main", "master", r.get("branch", "main")):
        return [f"ERRO push direto na branch principal ({branch}) é proibido"]
    if rodar(["git", "status", "--porcelain"], cwd=pasta).stdout.strip():
        return ["ERRO há alterações não commitadas na worktree. Faça commit antes do push."]
    principal = r.get("branch", "main")
    ok, linhas, evid = gates.executar(cfg, repo, pasta, ambiente, lista or gates_padrao(cfg, repo), historia,
                                      permitir_ausente=permitir_ausente, base=f"origin/{principal}")
    if not ok:
        return linhas + ["PUSH BLOQUEADO: corrija os gates e rode de novo."]
    res = rodar(["git", "push", "-u", "origin", "HEAD"], cwd=pasta, timeout=600)
    if res.returncode != 0:
        return linhas + ["ERRO push falhou:", res.stderr[-800:]]
    linhas.append(f"OK    push de {branch}")
    if not tem("gh"):
        return linhas + ["AVISO gh não instalado: PR/evidência/checks não automatizados"]
    relatorio = evid / "relatorio.md"
    if r.get("pr", "auto") == "manual":
        existente = _gh(["pr", "list", "--head", branch, "--json", "number,url"], pasta)
        prs = json.loads(existente.stdout or "[]")
        if prs:
            numero, url = prs[0]["number"], prs[0]["url"]
        else:
            criado = _gh(["pr", "create", "--base", principal, "--head", branch, "--title",
                          f"{historia}: {rodar(['git', 'log', '-1', '--format=%s'], cwd=pasta).stdout.strip()}",
                          "--body-file", str(relatorio)], pasta)
            if criado.returncode != 0:
                return linhas + ["ERRO ao abrir PR:", criado.stderr[-600:]]
            url = criado.stdout.strip().splitlines()[-1]
            numero = url.rstrip("/").split("/")[-1]
        linhas.append(f"OK    PR {url} (repo com pr=manual)")
    else:
        numero, url = _esperar_pr(pasta, branch, int(cfg["github"].get("espera_pr_seg", 300)))
        if not numero:
            return linhas + ["AVISO a Action ainda não criou o PR. Depois rode: "
                             f"metarepo checks {repo} {historia}"]
        _gh(["pr", "comment", str(numero), "--body-file", str(relatorio)], pasta)
        linhas.append(f"OK    PR {url} criado pela Action; evidência comentada")
    if observar:
        linhas += checks(cfg, repo, historia, pasta)
    return linhas


def _esperar_pr(pasta, branch, espera):
    fim = time.time() + espera
    while time.time() < fim:
        r = _gh(["pr", "list", "--head", branch, "--json", "number,url"], pasta)
        prs = json.loads(r.stdout or "[]") if r.returncode == 0 else []
        if prs:
            return prs[0]["number"], prs[0]["url"]
        time.sleep(15)
    return None, None


def checks(cfg, repo: str, historia: str, pasta: Path | None = None) -> list[str]:
    """Acompanha os workflows da branch; reexecuta só falhas de infra; reporta falhas reais."""
    pasta = pasta or worktree.pasta(cfg, repo, historia)
    branch = worktree.branch_de(cfg, historia)
    gh = cfg.get("github", {})
    maximo = int(gh.get("max_reexecucoes", 2))
    limite = time.time() + int(gh.get("timeout_checks_seg", 3600))
    padroes = gh.get("padroes_falha_infra", PADROES_INFRA_PADRAO)
    tentativas: dict[int, int] = {}
    linhas = []
    while time.time() < limite:
        r = _gh(["run", "list", "--branch", branch, "--limit", "20", "--json",
                 "databaseId,status,conclusion,workflowName,headSha"], pasta)
        runs = json.loads(r.stdout or "[]") if r.returncode == 0 else []
        if not runs:
            time.sleep(20)
            continue
        sha = runs[0]["headSha"]
        runs = [x for x in runs if x["headSha"] == sha]
        pendentes = [x for x in runs if x["status"] != "completed"]
        if pendentes:
            time.sleep(30)
            continue
        falhos = [x for x in runs if x["conclusion"] not in ("success", "skipped", "neutral")]
        if not falhos:
            return linhas + [f"OK    {len(runs)} workflow(s) verdes no Actions"]
        reexecutou = False
        for f in falhos:
            rid = f["databaseId"]
            log = _gh(["run", "view", str(rid), "--log-failed"], pasta, timeout=300).stdout[-20000:]
            infra = next((p for p in padroes if p.lower() in log.lower()), None)
            if infra and tentativas.get(rid, 0) < maximo:
                tentativas[rid] = tentativas.get(rid, 0) + 1
                _gh(["run", "rerun", str(rid), "--failed"], pasta)
                linhas.append(f"REEXEC {f['workflowName']}: falha de infra ('{infra}'), "
                              f"tentativa {tentativas[rid]}/{maximo}")
                reexecutou = True
            elif infra:
                linhas.append(f"FALHA INFRA PERSISTENTE {f['workflowName']} (run {rid}) após {maximo} "
                              f"reexecuções: '{infra}'. Acione o time de plataforma.")
            else:
                trecho = "\n".join(l for l in log.splitlines() if any(
                    k in l.lower() for k in ("error", "fail", "exception")))[-1500:]
                linhas.append(f"FALHA REAL {f['workflowName']} (run {rid}):\n{trecho or log[-1500:]}")
        if not reexecutou:
            return linhas + ["Checks com falha real: corrija, valide (metarepo validate) e faça novo push."]
        time.sleep(30)
    return linhas + ["AVISO tempo de espera esgotado; rode metarepo checks de novo mais tarde."]
