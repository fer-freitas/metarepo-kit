"""Instalações globais antigas (ex.: .bat do pipflow) que duplicam skills/subagentes do metarepo.

Quem rodou o instalador antigo tem cópias em pastas do usuário (Devin, Claude, Copilot). Essas cópias são
carregadas em TODO projeto e competem com as do metarepo: mesma skill duas vezes = confusão + contexto em dobro.
`metarepo globais` lista; `metarepo globais --limpar` move para um backup (reversível), nunca apaga.
"""
from __future__ import annotations

import datetime as dt
import os
import shutil
from pathlib import Path


def _pastas_usuario() -> list[tuple[str, Path]]:
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    return [
        ("devin skills", appdata / "devin" / "skills"), ("devin agents", appdata / "devin" / "agents"),
        ("devin skills", home / ".config" / "devin" / "skills"), ("devin agents", home / ".config" / "devin" / "agents"),
        ("skills globais", home / ".agents" / "skills"),
        ("claude skills", home / ".claude" / "skills"), ("claude agents", home / ".claude" / "agents"),
    ]


def _nomes_metarepo(root: Path) -> set[str]:
    nomes = {p.parent.name for p in (root / ".agents" / "skills").glob("*/SKILL.md")}
    nomes |= {p.stem for p in (root / "agents").glob("*.md")}
    return nomes


def duplicados(cfg) -> list[tuple[str, Path]]:
    root = Path(cfg["_root"])
    nomes = _nomes_metarepo(root)
    extras = set(cfg.get("globais", {}).get("nomes_antigos", []))
    achados = []
    for rotulo, pasta in _pastas_usuario():
        if not pasta.is_dir():
            continue
        for item in sorted(pasta.iterdir()):
            nome = item.stem if item.is_file() else item.name
            if nome in nomes or nome in extras:
                achados.append((rotulo, item))
    return achados


def npmrc_inseguro() -> Path | None:
    p = Path.home() / ".npmrc"
    try:
        if p.exists() and "strict-ssl=false" in p.read_text(encoding="utf-8", errors="replace").replace(" ", ""):
            return p
    except OSError:
        pass
    return None


def verificar(cfg, limpar: bool = False) -> list[str]:
    linhas = []
    dup = duplicados(cfg)
    if not dup:
        linhas.append("OK   nenhuma cópia global duplicando skills/subagentes do metarepo")
    elif not limpar:
        linhas.append(f"AVISO {len(dup)} cópia(s) global(is) duplicam o metarepo (carregam em todo projeto):")
        linhas += [f"       {r}: {p}" for r, p in dup[:20]]
        linhas.append("      Para mover para backup (reversível): metarepo globais --limpar")
    else:
        bak = Path.home() / ".metarepo-backup" / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        for rotulo, p in dup:
            destino = bak / rotulo.replace(" ", "-") / p.name
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(destino))
        linhas.append(f"OK   {len(dup)} cópia(s) global(is) movidas para {bak} (para desfazer, mova de volta)")
    n = npmrc_inseguro()
    if n:
        linhas.append(f"AVISO {n} tem strict-ssl=false (gravado pelo instalador antigo do Copilot). "
                      f"Remova essa linha: ela desliga a verificação de certificado do npm.")
    return linhas
