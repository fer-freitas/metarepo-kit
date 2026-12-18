"""Espelho local do GitHub Actions: lê os workflows do repo e roda os mesmos comandos `run:`.

Steps com `uses:` (actions) não rodam localmente; são listados para transparência
(setup-dotnet, checkout etc. já estão cobertos pela máquina local). Para jobs simples
dá para usar o `act`, mas em ambiente corporativo ele costuma esbarrar em runner,
actions privadas e segredos — por isso o espelho é o caminho principal.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .util import rodar, yaml

CATEGORIAS = [
    ("terraform", re.compile(r"\bterraform\b")),
    ("teste", re.compile(r"dotnet\s+test|\btest\b")),
    ("build", re.compile(r"dotnet\s+(build|publish|restore)|docker\s+build")),
    ("lint", re.compile(r"dotnet\s+format|lint|sonar|checkov|tfsec|trivy|tflint")),
]
SEGREDO = re.compile(r"\$\{\{\s*(secrets|vars)\.")


def workflows(repo_dir: Path) -> list[Path]:
    d = repo_dir / ".github" / "workflows"
    return sorted(list(d.glob("*.yml")) + list(d.glob("*.yaml"))) if d.exists() else []


def _gatilho_paths(wf: dict) -> list[str]:
    on = wf.get("on") or wf.get(True) or {}
    pats = []
    if isinstance(on, dict):
        for ev in ("push", "pull_request"):
            e = on.get(ev)
            if isinstance(e, dict):
                pats += e.get("paths") or []
    return pats


def plano(repo_dir: Path, arquivos_alterados: list[str] | None = None) -> list[dict]:
    passos = []
    for p in workflows(repo_dir):
        try:
            wf = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            passos.append({"workflow": p.name, "job": "-", "nome": "YAML inválido", "rodar": None,
                           "motivo": str(e)[:120]})
            continue
        pats = _gatilho_paths(wf)
        if arquivos_alterados is not None and pats:
            if not any(fnmatch.fnmatch(a, pt) for a in arquivos_alterados for pt in pats):
                passos.append({"workflow": p.name, "job": "*", "nome": "não afetado pelo diff", "rodar": None,
                               "motivo": "paths do gatilho não batem"})
                continue
        for jnome, job in (wf.get("jobs") or {}).items():
            wd_job = ((job.get("defaults") or {}).get("run") or {}).get("working-directory")
            env_job = job.get("env") or {}
            for i, st in enumerate(job.get("steps") or []):
                nome = st.get("name") or st.get("uses") or f"step {i + 1}"
                if "uses" in st:
                    passos.append({"workflow": p.name, "job": jnome, "nome": nome, "rodar": None,
                                   "motivo": f"action {st['uses']} (não roda local)"})
                    continue
                cmd = st.get("run")
                if not cmd:
                    continue
                if SEGREDO.search(cmd) or any(SEGREDO.search(str(v)) for v in (st.get("env") or {}).values()):
                    passos.append({"workflow": p.name, "job": jnome, "nome": nome, "rodar": None,
                                   "motivo": "usa secrets/vars do GitHub (só roda no Actions)"})
                    continue
                if "${{" in cmd:
                    passos.append({"workflow": p.name, "job": jnome, "nome": nome, "rodar": None,
                                   "motivo": "usa expressão ${{ }} do Actions"})
                    continue
                cat = next((c for c, rx in CATEGORIAS if rx.search(cmd)), "outro")
                passos.append({"workflow": p.name, "job": jnome, "nome": nome, "rodar": cmd.strip(),
                               "categoria": cat, "cwd": st.get("working-directory") or wd_job or ".",
                               "env": {**{k: str(v) for k, v in env_job.items()},
                                       **{k: str(v) for k, v in (st.get("env") or {}).items()}}})
    return passos


def executar(repo_dir: Path, passos: list[dict], categorias: set[str] | None = None,
             timeout: int = 1800) -> list[dict]:
    import os
    res = []
    for p in passos:
        if not p.get("rodar"):
            res.append({**p, "status": "SKIP"})
            continue
        if categorias and p.get("categoria") not in categorias:
            res.append({**p, "status": "SKIP", "motivo": f"categoria {p.get('categoria')} fora do filtro"})
            continue
        env = {**os.environ, **p.get("env", {})}
        import shutil
        shell = shutil.which("bash")  # no Windows: Git Bash do Git for Windows
        cmd = [shell, "-ec", p["rodar"]] if shell else p["rodar"]
        r = rodar(cmd, cwd=repo_dir / p["cwd"], timeout=timeout, env=env)
        res.append({**p, "status": "PASS" if r.returncode == 0 else "FAIL", "codigo": r.returncode,
                    "log": (r.stdout + r.stderr)[-4000:]})
    return res
