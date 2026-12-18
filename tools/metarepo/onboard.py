"""Onboarding dentro da empresa: varre o que existe e gera um relatório para o agente agir.

Nada aqui sai da máquina: o relatório fica em .metarepo/onboarding/ e o agente (Claude ou Devin)
usa a skill metarepo-onboarding para aplicar as mudanças.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import ci, config, specs
from .util import gravar, ler, ler_frontmatter, tokens, yaml


def _skills(base: Path, origem: str) -> list[dict]:
    out = []
    if not base.exists():
        return out
    for s in sorted(base.glob("*/SKILL.md")):
        meta, corpo = ler_frontmatter(ler(s))
        real = s.parent.resolve()
        org = origem
        if real != s.parent.absolute() and ".repos" in real.parts:
            org = f"repo {real.parts[real.parts.index('.repos') + 1]}"
        out.append({"nome": meta.get("name", s.parent.name), "origem": org,
                    "descricao": str(meta.get("description", "")),
                    "tokens_descricao": tokens(str(meta.get("description", ""))),
                    "tokens_skill": tokens(corpo), "manual": bool(meta.get("disable-model-invocation")),
                    "refs": len(list(s.parent.rglob("*.md"))) - 1})
    return out


def contexto(cfg) -> list[str]:
    root = Path(cfg["_root"])
    linhas, total = ["CONTEXTO SEMPRE CARREGADO (estimativa)"], 0
    for f in ("AGENTS.md", "CLAUDE.md"):
        p = root / f
        if p.exists():
            t = tokens(ler(p))
            total += t
            linhas.append(f"  {f:<34} ~{t} tokens")
    sk = _skills(root / ".agents" / "skills", "projeto") + _skills(Path.home() / ".claude" / "skills", "usuario")
    t = sum(s["tokens_descricao"] for s in sk if not s["manual"])
    total += t
    linhas.append(f"  descrições de {len(sk)} skills{'':<12} ~{t} tokens "
                  f"({sum(1 for s in sk if s['origem'] == 'usuario')} globais do usuário)")
    aninhados = [p for p in (root / cfg["workspace"]["pasta_repos"]).rglob("CLAUDE.md")] if \
        (root / cfg["workspace"]["pasta_repos"]).exists() else []
    if aninhados:
        t = sum(tokens(ler(p)) for p in aninhados)
        linhas.append(f"  CLAUDE.md dentro de .repos ({len(aninhados)})  ~{t} tokens (carregam ao ler arquivos dali)")
    import re as _re
    dinamico = _re.compile(r"(\b20\d\d-\d\d-\d\d\b|\b\d\d/\d\d/20\d\d\b|\bhoje\b|sprint atual|status atual|atualizado em|"
                           r"\bnesta semana\b|\bem andamento\b)", _re.I)
    fixos = [root / "AGENTS.md", root / "CLAUDE.md", *(root / "agents").glob("*.md")]
    achados = []
    for f in fixos:
        if f.exists():
            for i, l in enumerate(ler(f).splitlines(), 1):
                if dinamico.search(l):
                    achados.append(f"{f.relative_to(root).as_posix()}:{i}")
    for s_ in sk:
        if dinamico.search(s_["descricao"]):
            achados.append(f"descrição da skill {s_['nome']}")
    if achados:
        linhas.append(f"  AVISO conteúdo dinâmico no que é sempre carregado (quebra o cache do prompt): {', '.join(achados[:8])}")
    linhas.append(f"  TOTAL fixo do workspace              ~{total} tokens (+ sistema e ferramentas do agente)")
    linhas.append("  No Claude Code, confira o total real com /context.")
    return linhas


def scan(cfg) -> list[str]:
    root = Path(cfg["_root"])
    rel = []
    sk = _skills(root / ".agents" / "skills", "projeto") + _skills(Path.home() / ".claude" / "skills", "usuario")
    cl = root / ".claude" / "skills"
    if cl.exists() and cl.resolve() != (root / ".agents" / "skills").resolve():
        sk += _skills(cl, "projeto(.claude, não migrada)")
    rel += ["# Relatório de onboarding do metarepo", "",
            "Use com a skill `metarepo-onboarding`. Nada deste arquivo sai da máquina.", "",
            "## 1. Contexto sempre carregado", "```", *contexto(cfg), "```", "",
            "## 2. Skills encontradas", "",
            "| skill | origem | manual | tokens descrição | tokens SKILL.md | refs | problemas |", "|---|---|---|---|---|---|---|"]
    for s in sk:
        prob = []
        if not s["nome"].startswith("metarepo-") and s["origem"] == "projeto":
            prob.append("sem prefixo metarepo-")
        if "use quando" not in s["descricao"].lower():
            prob.append("descrição sem 'Use quando'")
        if s["tokens_skill"] > 2500 and s["refs"] == 0:
            prob.append("SKILL.md grande sem references/")
        rel.append(f"| {s['nome']} | {s['origem']} | {'sim' if s['manual'] else 'não'} | {s['tokens_descricao']} | "
                   f"{s['tokens_skill']} | {s['refs']} | {'; '.join(prob) or '-'} |")
    rel += ["", "## 3. MCP", ""]
    for f in (root / ".mcp.json", Path.home() / ".claude.json"):
        if f.exists():
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                rel.append(f"- {f.name}: servidores {', '.join((d.get('mcpServers') or {}).keys()) or 'nenhum'}")
            except json.JSONDecodeError:
                rel.append(f"- {f.name}: JSON ilegível")
    rel.append("- Habilitados no manifesto: " + ", ".join(cfg["agentes"].get("mcp_habilitados", [])))
    rel.append("- Para filtrar ferramentas: grave os nomes vistos em /mcp em .metarepo/mcp-tools.json "
               '({"datadog": ["ferramenta1", ...]}) e rode metarepo agentes gerar.')
    rel += ["", "## 4. Repos", "", "| repo | clonado | frameworks | workflows | passos CI locais | Dockerfile | Terraform | card revisado |",
            "|---|---|---|---|---|---|---|---|"]
    for r in cfg["repos"]:
        p = config.pasta_repo(cfg, r["nome"])
        if not p.exists():
            rel.append(f"| {r['nome']} | não | - | - | - | - | - | - |")
            continue
        fws = set()
        for cs in p.rglob("*.csproj"):
            from .localgraph import RE_TF, RE_TF_OLD
            t = cs.read_text(encoding="utf-8", errors="replace")
            fws.update(f for m in RE_TF.findall(t) for f in m.split(";"))
            fws.update(f"net-framework-{v.lstrip('v')}" for v in RE_TF_OLD.findall(t))
        passos = ci.plano(p)
        card = root / "cards" / f"{r['nome']}.md"
        revisado = ler_frontmatter(ler(card))[0].get("revisado") if card.exists() else None
        rel.append(f"| {r['nome']} | sim | {', '.join(sorted(fws)) or '?'} | {len(ci.workflows(p))} | "
                   f"{sum(1 for x in passos if x.get('rodar'))}/{len(passos)} | "
                   f"{'sim' if list(p.rglob('Dockerfile')) else 'não'} | {'sim' if list(p.rglob('*.tf')) else 'não'} | "
                   f"{revisado} |")
    idx = specs.indexar(cfg)
    invalidas = [(s["id"], specs.validar(s)) for s in idx if specs.validar(s)]
    rel += ["", "## 5. Specs", f"- {len(idx)} com frontmatter; {len(invalidas)} com problemas"]
    rel += [f"  - {i}: {'; '.join(e)}" for i, e in invalidas[:20]]
    base_specs = config.pasta_specs(cfg)
    sem_fm = [p for p in base_specs.rglob("*.md") if ".git" not in p.parts and not ler_frontmatter(ler(p))[0]] \
        if base_specs.exists() else []
    rel.append(f"- {len(sem_fm)} arquivo(s) .md sem frontmatter (migrar com o template templates/spec.md)")
    pend = []
    txt = (root / "metarepo.toml").read_text(encoding="utf-8")
    if any("PREENCHER" in l and not l.strip().startswith("#") for l in txt.splitlines()):
        pend.append("metarepo.toml ainda tem valores PREENCHER")
    rel += ["", "## 6. Pendências de configuração", *[f"- {p}" for p in pend or ["nenhuma"]], "",
            "## 7. Tarefas para o agente (skill metarepo-onboarding)",
            "1. Reescrever descrições das skills com problema (formato Use quando / Não use quando).",
            "2. Marcar como manuais (disable-model-invocation: true) pipdocs, pipdev e pré-requisitos.",
            "3. Revisar cards com revisado=False (resumo, depende_de, padrões locais).",
            "4. Mapear as etapas da pipdocs/pipdev para os gates (references/mapa-etapas.md).",
            "5. Adaptar o script da metarepo-servicenow ao contrato (references/contrato-servicenow.md).",
            "6. Migrar specs sem frontmatter (só o frontmatter; não reescrever conteúdo).",
            "7. Rodar metarepo agentes gerar e conferir /context antes e depois."]
    destino = root / ".metarepo" / "onboarding" / "relatorio.md"
    gravar(destino, "\n".join(rel) + "\n")
    return [f"OK   relatório em {destino.relative_to(root)} ({len(sk)} skills, {len(cfg['repos'])} repos, {len(idx)} specs)"]
