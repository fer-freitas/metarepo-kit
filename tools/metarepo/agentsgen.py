"""Gera as configurações específicas de cada agente a partir de uma fonte única.

Fonte única (versionada): AGENTS.md, .agents/skills/, agents/*.md, metarepo.toml [agentes].
Gerado (fora do git):    .claude/settings.json, .claude/agents/, .claude/skills (junction),
                         .devin/hooks.v1.json, .devin/agents/.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

from .util import IS_WINDOWS, gravar, gravar_json, ler, ler_frontmatter, ler_json, rodar

HOOK_CMD = 'python "$CLAUDE_PROJECT_DIR/tools/run.py" hook {tipo}'


def _deny_mcp(cfg) -> list[str]:
    ag = cfg["agentes"]
    permitidas = ag.get("mcp_permitidas", {})
    conhecidas = ler_json(Path(cfg["_root"]) / ".metarepo" / "mcp-tools.json", {})
    negar = []
    for servidor, ferramentas in conhecidas.items():
        filtros = [f.lower() for f in permitidas.get(servidor, [])]
        if not filtros:
            continue
        for f in ferramentas:
            if not any(x in f.lower() for x in filtros):
                negar.append(f"mcp__{servidor}__{f}")
    return negar


def settings_claude(cfg) -> dict:
    ag = cfg["agentes"]
    return {
        "_gerado_por": "metarepo agentes gerar — não edite; personalize em .claude/settings.local.json",
        "permissions": {
            "allow": ["Bash(metarepo:*)", "Bash(python tools/run.py:*)", "Bash(git status:*)", "Bash(git diff:*)",
                      "Bash(git log:*)", "Bash(git add:*)", "Bash(git commit:*)", "Read(./**)", *ag.get("permitir", [])],
            "deny": ["Bash(git push:*)", "Bash(gh pr create:*)", "Bash(gh pr merge:*)",
                     "Bash(terraform destroy:*)", *ag.get("negar", []), *_deny_mcp(cfg)],
        },
        "enableAllProjectMcpServers": False,
        "enabledMcpjsonServers": ag.get("mcp_habilitados", []),
        "hooks": {
            "PreToolUse": [{"matcher": "Bash|Grep|Glob|Read|Edit|Write|MultiEdit|NotebookEdit",
                            "hooks": [{"type": "command", "command": HOOK_CMD.format(tipo="pre")}]}],
            "Stop": [{"hooks": [{"type": "command", "command": HOOK_CMD.format(tipo="stop")}]}],
        },
    }


def hooks_devin(cfg) -> dict:
    # Devin CLI/Desktop: hooks compatíveis com o formato do Claude Code. Validar no onboarding.
    cmd = 'python "{root}/tools/run.py" hook {tipo}'
    root = Path(cfg["_root"]).as_posix()
    return {"hooks": {
        "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": cmd.format(root=root, tipo="pre")}]}],
        "Stop": [{"hooks": [{"type": "command", "command": cmd.format(root=root, tipo="stop")}]}],
    }}


def _juncao(destino: Path, alvo: Path) -> str:
    """Cria .claude/skills apontando para .agents/skills (junction no Windows: não exige admin)."""
    if destino.is_symlink() or (destino.exists() and _eh_juncao(destino)):
        return "ok (já é link)"
    if destino.exists():
        migradas = []
        for s in destino.iterdir():
            if s.is_dir() and not (alvo / s.name).exists():
                shutil.copytree(s, alvo / s.name)
                migradas.append(s.name)
        bak = destino.with_name(f"skills.bak-{dt.date.today():%Y%m%d}")
        destino.rename(bak)
        msg = f"skills antigas migradas para .agents/skills ({', '.join(migradas) or 'nenhuma nova'}); backup em {bak.name}"
    else:
        msg = "criada"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if IS_WINDOWS:
        r = rodar(["cmd", "/c", "mklink", "/J", str(destino), str(alvo)])
        if r.returncode != 0:
            shutil.copytree(alvo, destino)
            return msg + " — junction falhou, copiado (rode metarepo agentes gerar após editar skills)"
    else:
        os.symlink(os.path.relpath(alvo, destino.parent), destino)
    return msg


def _eh_juncao(p: Path) -> bool:
    try:
        return bool(os.readlink(p))
    except (OSError, ValueError):
        return False


def gerar(cfg) -> list[str]:
    root = Path(cfg["_root"])
    linhas = []
    gravar_json(root / ".claude" / "settings.json", settings_claude(cfg))
    linhas.append("gerado   .claude/settings.json (permissões, MCPs habilitados, hooks)")
    gravar_json(root / ".devin" / "hooks.v1.json", hooks_devin(cfg))
    linhas.append("gerado   .devin/hooks.v1.json")
    (root / ".agents" / "skills").mkdir(parents=True, exist_ok=True)
    linhas.append("link     .claude/skills → .agents/skills: " + _juncao(root / ".claude" / "skills", root / ".agents" / "skills"))
    for a in sorted((root / "agents").glob("*.md")):
        meta, corpo = ler_frontmatter(ler(a))
        nome = meta.get("name", a.stem)
        cl = {"name": nome, "description": meta.get("description", "")}
        if meta.get("tools"):  # sem tools = herda todas (ex.: investigador precisa do MCP do Datadog)
            cl["tools"] = meta["tools"]
        modelo = cfg["agentes"].get("modelos", {}).get(nome, meta.get("model"))
        if modelo and modelo != "herdar":  # modelo menor para trabalho mecânico; "herdar" = o da sessão
            cl["model"] = modelo
        gravar(root / ".claude" / "agents" / f"{nome}.md",
               "---\n" + "\n".join(f"{k}: {v}" for k, v in cl.items()) + "\n---\n\n" + corpo.strip() + "\n")
        gravar(root / ".devin" / "agents" / nome / "AGENT.md",
               "---\n" + f"name: {nome}\ndescription: {cl['description']}\n" + "---\n\n" + corpo.strip() + "\n")
        linhas.append(f"subagente {nome} → .claude/agents e .devin/agents")
    claude_md = root / "CLAUDE.md"
    if not claude_md.exists():
        gravar(claude_md, "@AGENTS.md\n")
    return linhas
