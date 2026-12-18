"""Utilitários comuns: raiz do workspace, execução de comandos, frontmatter, saída curta."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent.parent / "vendor"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

import yaml  # noqa: E402  (vendorizado em tools/vendor)

IS_WINDOWS = os.name == "nt"


def raiz() -> Path:
    """Sobe a partir do diretório atual até achar metarepo.toml."""
    env = os.environ.get("METAREPO_ROOT")
    if env:
        return Path(env).resolve()
    p = Path.cwd().resolve()
    for c in [p, *p.parents]:
        if (c / "metarepo.toml").exists():
            return c
    # fallback: pasta do kit
    return Path(__file__).resolve().parents[2]


def estado_dir() -> Path:
    d = raiz() / ".metarepo" / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def rodar(cmd, cwd=None, timeout=None, check=False, env=None) -> subprocess.CompletedProcess:
    """Executa comando sem shell quando recebe lista. Nunca levanta se o binário não existe."""
    try:
        r = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, shell=isinstance(cmd, str), env=env,
        )
    except FileNotFoundError as e:
        r = subprocess.CompletedProcess(cmd, 127, "", str(e))
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess(cmd, 124, "", f"timeout após {timeout}s")
    if check and r.returncode != 0:
        raise RuntimeError(f"falhou ({r.returncode}): {cmd}\n{r.stderr[-2000:]}")
    return r


def tem(binario: str) -> bool:
    return shutil.which(binario) is not None


FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)


def ler_frontmatter(texto: str) -> tuple[dict, str]:
    m = FM_RE.match(texto)
    if not m:
        return {}, texto
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    return (meta if isinstance(meta, dict) else {}), texto[m.end():]


def escrever_frontmatter(meta: dict, corpo: str) -> str:
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n" + corpo.lstrip()


def ler(p: Path) -> str:
    return Path(p).read_text(encoding="utf-8", errors="replace")


def gravar(p: Path, texto: str) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8", newline="\n")


def gravar_json(p: Path, obj) -> None:
    gravar(p, json.dumps(obj, ensure_ascii=False, indent=2))


def ler_json(p: Path, padrao=None):
    p = Path(p)
    if not p.exists():
        return padrao
    return json.loads(p.read_text(encoding="utf-8"))


def tokens(texto: str) -> int:
    """Estimativa grosseira (~4 caracteres por token)."""
    return max(1, len(texto) // 4)


STOP = set("a o e de da do das dos em no na nos nas um uma para por com que se ao à the of to and in on for is".split())


def termos(texto: str) -> list[str]:
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", texto)
    return [w for w in re.findall(r"[a-zà-ú0-9]+", t.lower()) if len(w) > 1 and w not in STOP]


def pontuar(consulta: list[str], alvo: str) -> float:
    if not consulta:
        return 0.0
    at = termos(alvo)
    if not at:
        return 0.0
    s = set(at)
    acertos = 0.0
    for q in consulta:
        if q in s:
            acertos += 1
        elif any(q in a or a in q for a in s if len(a) > 3 and len(q) > 3):
            acertos += 0.5
        elif len(q) >= 5 and any(len(a) >= 5 and a[:5] == q[:5] for a in s):
            acertos += 0.5  # radical em português: notificar ~ notificacoes
    return acertos / len(consulta)


def jaccard(a: str, b: str) -> float:
    sa, sb = set(termos(a)), set(termos(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def saida(linhas, titulo: str | None = None) -> None:
    if titulo:
        print(titulo)
    for l in linhas:
        print(l)


def git_sha(repo: Path) -> str:
    r = rodar(["git", "rev-parse", "HEAD"], cwd=repo)
    return r.stdout.strip() if r.returncode == 0 else "sem-git"
