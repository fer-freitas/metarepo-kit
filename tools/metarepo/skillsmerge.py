"""Consolidação de skills: detectar sobreposição e unir skills que fazem a mesma coisa.

sobreposicao: compara nome, descrição, títulos e scripts citados de cada par de skills e sugere grupos.
unir       : junta N skills numa só com git mv (histórico preservado), sem perder nenhum arquivo, e deixa
             um roteiro para o agente reescrever o SKILL.md final sem duplicação.
"""
from __future__ import annotations

import re
from itertools import combinations
from pathlib import Path

from .util import escrever_frontmatter, gravar, jaccard, ler, ler_frontmatter, rodar, termos

LIMIAR = 0.30
SINONIMOS = {
    "refinamento": "refino", "refinar": "refino", "docs": "refino", "spec": "refino", "specs": "refino",
    "especificacao": "refino", "pipdocs": "refino", "historias": "refino",
    "dev": "desenvolvimento", "desenvolver": "desenvolvimento", "pipdev": "desenvolvimento", "implementar": "desenvolvimento",
    "investigar": "investigacao", "incidente": "investigacao", "debug": "investigacao",
    "banco": "bancodados", "db": "bancodados", "database": "bancodados", "postgres": "bancodados",
    "login": "aws-login", "sso": "aws-login",
}


def _base(cfg) -> Path:
    return Path(cfg["_root"]) / ".agents" / "skills"


def _norm(t: str) -> str:
    return " ".join(SINONIMOS.get(w, w) for w in termos(t))


def _perfil(pasta: Path) -> dict:
    meta, corpo = ler_frontmatter(ler(pasta / "SKILL.md"))
    titulos = " ".join(re.findall(r"^#{1,3}\s+(.+)$", corpo, re.M))
    scripts = set(re.findall(r"[\w./-]+\.(?:py|sh|cmd|ps1|js|ts)\b", corpo))
    for f in pasta.rglob("*"):
        if f.is_file() and f.suffix in (".py", ".sh", ".cmd", ".ps1", ".js", ".ts"):
            scripts.add(f.name)
    nome = str(meta.get("name", pasta.name))
    return {"nome": nome, "pasta": pasta, "descricao": str(meta.get("description", "")),
            "manual": bool(meta.get("disable-model-invocation")),
            "texto_nome": _norm(nome.replace("metarepo-", "").replace("-", " ")),
            "texto": _norm(f"{meta.get('description', '')} {titulos}"), "scripts": scripts}


def sobreposicao(cfg, limiar: float = LIMIAR) -> list[str]:
    base = _base(cfg)
    perfis = [_perfil(p.parent) for p in sorted(base.glob("*/SKILL.md"))]
    pares = []
    for a, b in combinations(perfis, 2):
        s_nome = 1.0 if set(a["texto_nome"].split()) & set(b["texto_nome"].split()) else 0.0
        s_txt = jaccard(a["texto"], b["texto"])
        s_scr = len(a["scripts"] & b["scripts"]) / max(1, len(a["scripts"] | b["scripts"]))
        score = 0.45 * s_nome + 0.4 * s_txt + 0.15 * s_scr
        if score >= limiar:
            motivos = []
            if s_nome:
                motivos.append("mesmo assunto no nome")
            if s_txt >= 0.2:
                motivos.append(f"descrição/títulos {s_txt:.0%} iguais")
            if a["scripts"] & b["scripts"]:
                motivos.append(f"scripts em comum: {', '.join(sorted(a['scripts'] & b['scripts'])[:3])}")
            pares.append((score, a["nome"], b["nome"], motivos))
    if not pares:
        return [f"OK   nenhuma sobreposição relevante entre {len(perfis)} skills"]
    # agrupa pares em componentes (A~B, B~C => {A,B,C})
    grupos: list[set] = []
    for _, a, b, _ in sorted(pares, reverse=True):
        alvo = [g for g in grupos if a in g or b in g]
        if alvo:
            g = alvo[0]
            g.update({a, b})
            for outro in alvo[1:]:
                g.update(outro)
                grupos.remove(outro)
        else:
            grupos.append({a, b})
    linhas = [f"SOBREPOSIÇÃO em {len(perfis)} skills — {len(grupos)} grupo(s) candidato(s) a unir:"]
    for g in grupos:
        linhas.append(f"- {' + '.join(sorted(g))}")
        for score, a, b, mot in sorted(pares, reverse=True):
            if a in g and b in g:
                linhas.append(f"    {a} ~ {b} ({score:.2f}): {'; '.join(mot)}")
        sugestao = next((n for n in sorted(g) if n.startswith("metarepo-")), "metarepo-<assunto>")
        linhas.append(f"    unir: metarepo skills unir {' '.join(sorted(g))} --nome {sugestao}")
    linhas.append("Decida com o critério de references/unir-skills.md: unir quando é a MESMA etapa do fluxo; "
                  "manter separado quando é pré-requisito ou etapa diferente.")
    return linhas


def _substituir_referencias(root: Path, antigos: list[str], novo: str) -> list[str]:
    alterados = []
    alvos = [root / "AGENTS.md", *(root / "agents").glob("*.md"), *(root / ".agents" / "skills").rglob("*.md"),
             *(root / "docs").rglob("*.md")]
    for f in alvos:
        if not f.is_file():
            continue
        t = ler(f)
        novo_t = t
        for a in antigos:
            novo_t = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w-])", novo, novo_t)
        if novo_t != t:
            gravar(f, novo_t)
            alterados.append(f.relative_to(root).as_posix())
    return alterados


def unir(cfg, nomes: list[str], novo: str, commit: bool = True) -> list[str]:
    root = Path(cfg["_root"])
    base = _base(cfg)
    if len(nomes) < 2:
        return ["ERRO informe pelo menos duas skills"]
    faltando = [n for n in nomes if not (base / n / "SKILL.md").exists()]
    if faltando:
        return [f"ERRO skill(s) não encontrada(s) em .agents/skills: {', '.join(faltando)}"]
    destino = base / novo
    if destino.exists() and novo not in nomes:
        return [f"ERRO .agents/skills/{novo} já existe"]
    git = rodar(["git", "rev-parse", "--is-inside-work-tree"], cwd=root).returncode == 0

    def mv(origem: Path, alvo: Path):
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if git and rodar(["git", "mv", str(origem), str(alvo)], cwd=root).returncode == 0:
            return
        origem.rename(alvo)

    temp = base / f".unindo-{novo}"
    temp.mkdir(parents=True, exist_ok=True)
    descricoes, corpos, manual = [], [], True
    for n in nomes:
        meta, corpo = ler_frontmatter(ler(base / n / "SKILL.md"))
        descricoes.append(f"- {n}: {meta.get('description', '')}")
        corpos.append((n, corpo.strip()))
        manual &= bool(meta.get("disable-model-invocation"))
        for f in sorted((base / n).rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(base / n)
            if rel.as_posix() == "SKILL.md":
                alvo = temp / "references" / f"{n}-original.md"
            elif rel.parts[0] in ("references", "scripts", "assets", "templates"):
                alvo = temp / rel.parts[0] / (rel.name if not (temp / rel.parts[0] / rel.name).exists()
                                              else f"{n}-{rel.name}")
                if len(rel.parts) > 2:
                    alvo = temp / rel.parts[0] / n / Path(*rel.parts[1:])
            else:
                alvo = temp / "references" / n / rel
            mv(f, alvo)
    for n in nomes:
        p = base / n
        if p.exists():
            for d in sorted(p.rglob("*"), reverse=True):
                if d.is_dir():
                    d.rmdir()
            p.rmdir()
    temp.rename(destino) if not git else None
    if git:
        for f in sorted(temp.rglob("*")):
            if f.is_file():
                mv(f, destino / f.relative_to(temp))
        for d in sorted(temp.rglob("*"), reverse=True):
            if d.is_dir():
                d.rmdir()
        temp.rmdir()
    meta = {"name": novo,
            "description": "REESCREVER: <o que faz>. Use quando <gatilhos>. Não use para <vizinhos>.",
            "disable-model-invocation": manual or None}
    meta = {k: v for k, v in meta.items() if v is not None}
    corpo = ["# " + novo, "", "> UNIÃO PENDENTE: reescreva este arquivo seguindo",
             "> .agents/skills/metarepo-onboarding/references/unir-skills.md e apague este aviso.", "",
             "## Descrições originais", *descricoes, "",
             "## Etapas (mantenha uma só lista, sem duplicar)"]
    for n, _ in corpos:
        corpo.append(f"- conteúdo original de {n}: references/{n}-original.md")
    gravar(destino / "SKILL.md", escrever_frontmatter(meta, "\n".join(corpo) + "\n"))
    alterados = _substituir_referencias(root, nomes, novo)
    linhas = [f"OK   {', '.join(nomes)} → .agents/skills/{novo} (git mv, histórico preservado)",
              f"OK   originais em references/<nome>-original.md; scripts/referências sem perda",
              f"OK   referências atualizadas em {len(alterados)} arquivo(s)"
              + (f": {', '.join(alterados[:8])}" if alterados else "")]
    if git and commit:
        rodar(["git", "add", "-A", str(base)], cwd=root)
        for f in alterados:
            rodar(["git", "add", f], cwd=root)
        r = rodar(["git", "commit", "-q", "-m", f"une skills {', '.join(nomes)} em {novo} (estrutura; texto pendente)"],
                  cwd=root)
        linhas.append("OK   commit criado" if r.returncode == 0 else f"AVISO commit não criado: {r.stderr.strip()[-200:]}")
    linhas.append(f"PENDENTE o agente reescreve .agents/skills/{novo}/SKILL.md (references/unir-skills.md) e roda "
                  f"metarepo skills validar")
    return linhas
