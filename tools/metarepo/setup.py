"""Instalador: chamado pelo install.cmd (Windows) ou install.sh. Idempotente — pode rodar de novo."""
from __future__ import annotations

import os
import shutil
import stat
import sys
from pathlib import Path

from . import agentsgen, config, graph, sync
from .util import IS_WINDOWS, gravar, rodar, tem

FERRAMENTAS = [("git", True), ("docker", False), ("dotnet", False), ("terraform", False), ("aws", False),
               ("gh", False)]


def _bin_usuario() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Microsoft" / "WindowsApps"
    return Path.home() / ".local" / "bin"


def instalar_comando(root: Path) -> list[str]:
    """Coloca 'metarepo' no PATH do usuário sem PowerShell e sem admin."""
    destino = _bin_usuario()
    linhas = []
    try:
        destino.mkdir(parents=True, exist_ok=True)
        run_py = root / "tools" / "run.py"
        if IS_WINDOWS:
            gravar(destino / "metarepo.cmd", f'@echo off\r\npython "{run_py}" %*\r\n')
        sh = destino / "metarepo"
        gravar(sh, f'#!/bin/sh\nexec python "{run_py.as_posix()}" "$@"\n' if IS_WINDOWS else
               f'#!/bin/sh\nexec python3 "{run_py}" "$@"\n')
        sh.chmod(sh.stat().st_mode | stat.S_IEXEC)
        linhas.append(f"OK   comando 'metarepo' instalado em {destino}")
        if not shutil.which("metarepo"):
            linhas.append(f"AVISO {destino} não está no PATH desta sessão; abra um terminal novo "
                          f"(ou use: python tools/run.py ...)")
    except OSError as e:
        linhas.append(f"AVISO não consegui instalar o comando global ({e}); use: python tools/run.py ...")
    return linhas


def executar(fazer_sync: bool = True, fazer_grafo: bool = True) -> int:
    root = Path(__file__).resolve().parents[2]
    os.environ["METAREPO_ROOT"] = str(root)
    print(f"metarepo setup em {root}\n")
    if sys.version_info < (3, 11):
        print(f"FAIL python {sys.version.split()[0]}: precisa 3.11+")
        return 1
    print(f"OK   python {sys.version.split()[0]}")
    obrigatorio_falhou = False
    for b, obrig in FERRAMENTAS:
        ok = tem(b)
        print(f"{'OK  ' if ok else ('FAIL' if obrig else 'AVISO')} {b}{'' if ok else ' não encontrado'}")
        obrigatorio_falhou |= obrig and not ok
    if obrigatorio_falhou:
        return 1
    local = root / "metarepo.local.toml"
    if not local.exists() and (root / "metarepo.local.toml.example").exists():
        shutil.copy(root / "metarepo.local.toml.example", local)
        print("OK   metarepo.local.toml criado (configuração pessoal, fora do git)")
    cfg = config.carregar(root)
    pend = [l.strip() for l in (root / "metarepo.toml").read_text(encoding="utf-8").splitlines() if "PREENCHER" in l and not l.strip().startswith("#")]
    if pend:
        print(f"AVISO metarepo.toml tem {len(pend)} valor(es) PREENCHER (rode o onboarding)")
    for l in agentsgen.gerar(cfg):
        print(f"OK   {l}")
    hook = root / "hooks" / "git" / "pre-push"
    if hook.exists() and not IS_WINDOWS:
        hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
    for l in instalar_comando(root):
        print(l)
    from . import globais
    for l in globais.verificar(cfg):
        print(l)
    if fazer_sync and cfg["repos"]:
        print("\nsincronizando repos...")
        for l in sync.sincronizar(cfg):
            print(l)
    if fazer_grafo:
        print("\nconstruindo grafos...")
        for l in graph.construir(cfg):
            print(l)
    print("\nPronto. Próximos passos:\n"
          "  1. Abra o Claude Code ou o Devin Desktop nesta pasta.\n"
          "  2. Primeira vez: peça 'rode o onboarding do metarepo' (skill metarepo-onboarding).\n"
          "  3. Dia a dia: /metarepo-esteira <demanda> (modos refino | completo | dev).")
    return 0
