"""metarepo adotar: aplica o kit num metarepo que já existe e traz o pipflow junto — tudo numa branch.

Roda a partir da pasta do kit:  python tools/run.py adotar <metarepo> [--pipflow URL --pasta-skills X]
Nada é sobrescrito sem guardar o original; nada é enviado (push). Cada passo vira um commit.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .util import rodar

KIT = Path(__file__).resolve().parents[2]
COPIAR = ["tools", "hooks", "agents", "templates", "docs", "tests", "examples", "install.cmd", "install.sh",
          "adotar.cmd", "metarepo.toml", "metarepo.local.toml.example", "README.md",
          ".agents/skills/metarepo-esteira", ".agents/skills/metarepo-onboarding", "cards", "brain"]
BRANCH = "unificacao"


def _git(args, cwd, check=True):
    r = rodar(["git", *args], cwd=cwd, timeout=600)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} falhou:\n{r.stderr.strip()[-600:]}")
    return r


def _commit(cwd, msg):
    _git(["add", "-A"], cwd)
    if _git(["diff", "--cached", "--quiet"], cwd, check=False).returncode == 0:
        return False
    autor = [] if _git(["config", "user.email"], cwd, check=False).stdout.strip() else \
        ["-c", "user.name=metarepo", "-c", "user.email=metarepo@local"]
    _git([*autor, "commit", "-q", "-m", msg], cwd)
    return True


def _copiar(origem: Path, destino: Path, relatorio: list[str]):
    if origem.is_dir():
        for f in origem.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                _copiar(f, destino / f.relative_to(origem), relatorio)
        return
    if destino.exists():
        if destino.read_bytes() != origem.read_bytes():
            relatorio.append(f"mantido (já existia): {destino}")
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origem, destino)


def adotar(alvo: str, pipflow: str | None = None, pasta_skills: str = "", branch_pipflow: str = "main") -> list[str]:
    mr = Path(alvo).resolve()
    if mr == KIT:
        return ["ERRO informe o metarepo da empresa (não a pasta do kit)"]
    if _git(["rev-parse", "--is-inside-work-tree"], mr, check=False).returncode != 0:
        return [f"ERRO {mr} não é um repositório git"]
    if _git(["status", "--porcelain", "--untracked-files=no"], mr).stdout.strip():
        return ["ERRO o metarepo tem alterações não commitadas (pode ser sobra de uma rodada que falhou).",
                "Para guardar essas sobras e recomeçar (reversível com git stash pop):",
                f"  git -C \"{mr}\" stash push -u -m sobra-adotar",
                "e rode o adotar de novo."]
    linhas = []
    atual = _git(["rev-parse", "--abbrev-ref", "HEAD"], mr).stdout.strip()
    if atual != BRANCH:
        existe = _git(["rev-parse", "--verify", BRANCH], mr, check=False).returncode == 0
        _git(["checkout", "-q", BRANCH] if existe else ["checkout", "-q", "-b", BRANCH], mr)
    linhas.append(f"OK   branch {BRANCH} (sua branch anterior: {atual})")

    # 1. arquivos que colidem: guarda o original em docs/antigo/ para o onboarding juntar
    antigo = mr / "docs" / "antigo"
    for nome in ("AGENTS.md", "CLAUDE.md"):
        p = mr / nome
        kit_txt = (KIT / nome).read_text(encoding="utf-8", errors="replace").strip() if (KIT / nome).exists() else ""
        if (antigo / nome).exists():
            continue  # rodada anterior já guardou o original: não sobrescrever
        if p.exists() and p.read_text(encoding="utf-8", errors="replace").strip() not in ("", "@AGENTS.md", kit_txt):
            antigo.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, antigo / nome)
            p.unlink()
            linhas.append(f"OK   {nome} antigo guardado em docs/antigo/{nome} (o onboarding traz o que ainda vale)")
    if (mr / ".claude" / "settings.json").exists() and not (antigo / "claude-settings.json").exists() and \
            _git(["ls-files", "--error-unmatch", ".claude/settings.json"], mr, check=False).returncode == 0:
        antigo.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mr / ".claude" / "settings.json", antigo / "claude-settings.json")
        _git(["rm", "-q", "--cached", ".claude/settings.json"], mr, check=False)
        (mr / ".claude" / "settings.json").unlink()
        linhas.append("OK   .claude/settings.json antigo guardado em docs/antigo/ (agora é gerado pelo metarepo.toml)")

    # 2. skills de .claude/skills → .agents/skills com histórico
    velhas = mr / ".claude" / "skills"
    if velhas.is_dir() and not velhas.is_symlink():
        (mr / ".agents" / "skills").mkdir(parents=True, exist_ok=True)
        movidas = []
        for s in sorted(velhas.iterdir()):
            if s.is_dir():
                dest = mr / ".agents" / "skills" / s.name
                if dest.exists():
                    linhas.append(f"CONFLITO skill {s.name} existe nos dois lugares; ficou em .claude/skills")
                    continue
                if _git(["mv", str(s.relative_to(mr)), str(dest.relative_to(mr))], mr, check=False).returncode != 0:
                    shutil.move(str(s), str(dest))
                movidas.append(s.name)
        if movidas:
            linhas.append(f"OK   {len(movidas)} skill(s) movidas para .agents/skills: {', '.join(movidas)}")

    # 3. kit
    rel: list[str] = []
    for item in COPIAR:
        if (KIT / item).exists():
            _copiar(KIT / item, mr / item, rel)
    gi_kit = (KIT / ".gitignore").read_text(encoding="utf-8").splitlines()
    gi = mr / ".gitignore"
    atuais = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    novas = [l for l in gi_kit if l.strip() and l not in atuais]
    if novas:
        gi.write_text("\n".join(atuais + ["", "# metarepo-kit"] + novas) + "\n", encoding="utf-8")
    (mr / "AGENTS.md").write_text((KIT / "AGENTS.md").read_text(encoding="utf-8"), encoding="utf-8")
    (mr / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
    for p in [x for x in (mr / ".claude" / "skills",) if x.exists() and not any(x.iterdir())]:
        p.rmdir()
    _commit(mr, "adota metarepo-kit (motor, esteira, onboarding, skills em .agents/skills)")
    linhas.append("OK   kit copiado e commitado")
    linhas += [f"     {r}" for r in rel[:15]]

    # 4. pipflow
    if pipflow:
        r = subprocess.run([sys.executable, str(mr / "tools" / "run.py"), "unificar", pipflow, "--branch", branch_pipflow,
                            "--pasta-skills", pasta_skills], cwd=mr, capture_output=True, text=True,
                           env={**os.environ, "METAREPO_ROOT": str(mr)})
        saida = (r.stdout + r.stderr).strip()
        linhas += ["", "PIPFLOW:"] + [f"  {l}" for l in saida.splitlines()
                                       if not l.startswith(("Próximos", "  1.", "  2.", "  3.", "  4.", "  5."))]
        if "skill(s) em .agents/skills" not in saida and "retomando" not in saida:
            _git(["merge", "--abort"], mr, check=False)
            return linhas + ["", "PAROU: o pipflow não foi trazido (veja o erro acima). O kit já está na branch "
                             f"{BRANCH}; corrija e rode de novo só esta parte:",
                             f"  metarepo unificar {pipflow} --pasta-skills \"{pasta_skills}\""]

    # 5. instalação (sem clonar: o manifesto ainda tem PREENCHER)
    r = subprocess.run([sys.executable, str(mr / "tools" / "run.py"), "setup", "--sem-sync", "--sem-grafo"], cwd=mr,
                       capture_output=True, text=True, env={**os.environ, "METAREPO_ROOT": str(mr)})
    linhas.append("")
    linhas.append("OK   instalação feita" if r.returncode == 0 else "AVISO instalação com problema:\n" + r.stdout[-800:])
    linhas += ["", "PRONTO. Agora só falta uma coisa:",
               f"  Abra o Claude Code ou o Devin em {mr} e diga:",
               '  "rode o onboarding do metarepo"',
               "  Ele junta as skills repetidas, traz as regras do AGENTS.md antigo, preenche o metarepo.toml",
               "  com você numa rodada só de perguntas e clona os repos.",
               f"Nada foi enviado. Tudo está na branch {BRANCH}; para desfazer: git checkout {atual} && git branch -D {BRANCH}"]
    return linhas
