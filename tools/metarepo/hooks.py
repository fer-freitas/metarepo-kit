"""Hooks: agentes (Claude Code e Devin — formato compatível) e git pre-push.

Agente  PreToolUse : bloqueia push direto, --no-verify, abrir PR, destroy/apply em prod e busca
                     cega em .repos/.specs sem consultar o grafo antes.
Agente  Stop       : não deixa encerrar com gate reprovado.
Git     pre-push   : só deixa subir commit que tem evidência de gates aprovados para o mesmo SHA.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from . import config
from .util import ler, ler_json, rodar, estado_dir

JANELA_GRAFO_SEG = 4 * 3600

REGRAS_BASH = [
    (re.compile(r"--no-verify\b"), "--no-verify é proibido: os gates não podem ser pulados."),
    (re.compile(r"\bgit\s+push\b"), "push direto é proibido. Use: metarepo push <repo> <historia>"),
    (re.compile(r"\bgh\s+pr\s+(create|merge)\b"),
     "abrir/mesclar PR pelo agente é proibido (o PR é criado pela Action). "
     "No repo com pr=manual (KaaS) use: metarepo push"),
    (re.compile(r"\bterraform\s+destroy\b"), "terraform destroy é proibido para agentes."),
    (re.compile(r"\bgit\s+(reset\s+--hard|clean\s+-\w*f|branch\s+-D|checkout\s+(-f|--force)\b|restore\s+(--\s+)?\.(\s|$)|"
                r"stash\s+(drop|clear)|push\s+.*(--force|-f\b))"),
     "comando git destrutivo (perde trabalho sem volta). Se for mesmo necessário, peça ao usuário para rodar."),
    (re.compile(r"\bterraform\s+apply\b.*\b(prod|prd|producao|production)\b", re.I),
     "apply em produção é ação irreversível: fica para o final, com aprovação humana."),
]
VERBOSO = re.compile(r"(^|[;&|]\s*|\s)(dotnet\s+(build|test|publish|restore)|terraform\s+(plan|apply|init)|"
                     r"docker\s+(build|compose\s+up)|npm\s+(install|ci|test|run\s+build)|mvn\s|gradle\s)", re.I)
BUSCA_CEGA = re.compile(r"(^|[\s;&|])(grep|rg|find|ls\s+-R|tree)\b.*(\.repos|\.specs)")


def _grafo_recente() -> bool:
    p = estado_dir() / "grafo_consultado"
    try:
        return time.time() - float(ler(p)) < JANELA_GRAFO_SEG
    except (FileNotFoundError, ValueError):
        return False


def _bloquear(msg: str) -> int:
    print(f"[metarepo] BLOQUEADO: {msg}", file=sys.stderr)
    return 2


def pre_tool(dados: dict) -> int:
    ferramenta = dados.get("tool_name", "")
    entrada = dados.get("tool_input", {}) or {}
    if ferramenta in ("Bash", "run_command", "shell"):
        cmd = entrada.get("command", "") or entrada.get("CommandLine", "")
        if re.search(r"\b(metarepo|tools[/\\]run\.py)\b", cmd) and "git push" not in cmd:
            return 0
        if "terraform apply" in cmd and re.search(r"prod|prd", os.environ.get("AWS_PROFILE", ""), re.I):
            return _bloquear("AWS_PROFILE aponta para produção; apply proibido para agentes.")
        for rx, msg in REGRAS_BASH:
            if rx.search(cmd):
                return _bloquear(msg)
        if VERBOSO.search(cmd):
            return _bloquear("comando verboso: rode com saída filtrada → metarepo exec -- " + cmd.strip()[:120])
        if BUSCA_CEGA.search(cmd) and not _grafo_recente():
            return _bloquear("busca em .repos/.specs sem rota. Consulte antes: metarepo graph route \"<pedido>\" "
                             "e metarepo graph local <repo> \"<termo>\"")
    if ferramenta in ("Read", "view_file", "read_file"):
        alvo = str(entrada.get("file_path") or entrada.get("AbsolutePath") or entrada.get("path") or "")
        com_trecho = any(entrada.get(k) not in (None, "", 0) for k in ("offset", "limit", "StartLine", "EndLine"))
        if alvo and not com_trecho:
            try:
                cfg = config.carregar()
                limite = int(cfg["contexto"].get("read_max_linhas", 400))
                p = Path(alvo)
                if p.is_file() and p.stat().st_size < 50_000_000 and p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif", ".pdf"):
                    with p.open("rb") as f:
                        n = sum(1 for _ in f)
                    if n > limite:
                        return _bloquear(f"{p.name} tem {n} linhas (limite {limite} sem trecho). Leia só o trecho: "
                                         f"use a linha do grafo (metarepo graph local) com offset/limit.")
            except (OSError, SystemExit, ValueError):
                pass
    if ferramenta in ("Edit", "Write", "MultiEdit", "NotebookEdit", "edit_file", "write_to_file"):
        alvo = str(entrada.get("file_path") or entrada.get("notebook_path") or entrada.get("TargetFile") or "")
        if alvo:
            try:
                real = Path(alvo).resolve()
                cfg = config.carregar()
                root = Path(cfg["_root"]).resolve()
                for pasta in (cfg["workspace"]["pasta_repos"], cfg["workspace"]["pasta_specs"]):
                    base = (root / pasta).resolve()
                    if real == base or base in real.parents:
                        rel = real.relative_to(base).parts
                        repo = rel[0] if rel else ""
                        return _bloquear(f"{alvo} está no clone {pasta}/{repo} (inclui skills ligadas, ex.: pipflow). "
                                         f"Edite numa worktree: metarepo worktree criar {repo or '<repo>'} <historia>")
            except (OSError, ValueError, SystemExit):
                pass
    if ferramenta in ("Grep", "Glob", "grep_search", "find_by_name"):
        alvo = " ".join(str(entrada.get(k, "")) for k in ("path", "pattern", "SearchPath", "glob"))
        if re.search(r"\.repos|\.specs", alvo) and not _grafo_recente():
            return _bloquear("busca em .repos/.specs sem rota. Consulte antes: metarepo graph route \"<pedido>\"")
    return 0


def stop(dados: dict) -> int:
    if dados.get("stop_hook_active"):
        return 0
    pend = ler_json(estado_dir() / "gates_pendentes.json", {})
    if pend:
        motivo = "; ".join(f"{r}: {', '.join(v['falhas'])} (ver {v['evidencia']}/relatorio.md)" for r, v in pend.items())
        print(json.dumps({"decision": "block", "reason":
                          f"Gates reprovados: {motivo}. Corrija e rode metarepo validate. "
                          f"Se a falha depende de chamado, registre em metarepo esteira bloquear."}))
    return 0


def _repo_do_git(cfg, cwd: Path) -> str | None:
    comum = rodar(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=cwd).stdout.strip()
    if not comum:
        return None
    pasta = Path(comum).resolve().parent
    for r in cfg["repos"]:
        if config.pasta_repo(cfg, r["nome"]).resolve() == pasta:
            return r["nome"]
    return None


def pre_push(cwd: str, entrada: str) -> int:
    from .push import evidencia_ok
    cfg = config.carregar()
    repo = _repo_do_git(cfg, Path(cwd))
    if not repo:
        return 0  # repo fora do manifesto: não é responsabilidade do metarepo
    principal = config.repo(cfg, repo).get("branch", "main")
    for l in entrada.splitlines():
        partes = l.split()
        if len(partes) < 4:
            continue
        _, sha_local, ref_remota, _ = partes
        if set(sha_local) == {"0"}:
            continue  # deleção de branch
        if ref_remota.endswith(f"/{principal}"):
            print(f"[metarepo] push na branch principal ({principal}) é proibido.", file=sys.stderr)
            return 1
        if not evidencia_ok(cfg, repo, sha_local):
            print(f"[metarepo] {repo}@{sha_local[:8]} sem gates aprovados. Rode: metarepo push {repo} <historia>",
                  file=sys.stderr)
            return 1
    return 0


def main(tipo: str, extra: list[str]) -> int:
    if tipo == "pre-push":
        return pre_push(extra[0] if extra else os.getcwd(), sys.stdin.read())
    bruto = sys.stdin.read() or "{}"
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError:
        dados = {}
    return pre_tool(dados) if tipo == "pre" else stop(dados)
