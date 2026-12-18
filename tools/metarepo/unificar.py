"""Unifica o pipflow (ou outro repo de skills) dentro do metarepo, preservando o histórico do git.

Passos:
  1. subtree merge do repo de origem em pipflow-legado/ (os commits do pipflow entram no histórico)
  2. cada pasta com SKILL.md vai para .agents/skills/<nome> (git mv)
  3. o que não é skill fica em pipflow-legado/ para triagem (mover ou apagar)
  4. aponta referências a caminhos antigos que precisam de ajuste
  5. roda o gate de skills
Cada passo vira um commit; nada é enviado (push) automaticamente.
"""
from __future__ import annotations

import re
from pathlib import Path

from .util import rodar

PASTA_IMPORT = "pipflow-legado"
RE_CAMINHO = re.compile(r"(pipflow/[\w./-]+|\.\./[\w./-]+|(?<![\w.])skills/[\w./-]+)")


def _git(args, root, check=True):
    ident = [] if rodar(["git", "config", "user.email"], cwd=root).stdout.strip() else \
        ["-c", "user.name=metarepo", "-c", "user.email=metarepo@local"]
    r = rodar(["git", *ident, *args], cwd=root, timeout=600)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} falhou:\n{r.stderr.strip()[-800:]}")
    return r


def _commit(root, msg):
    return _git(["commit", "-q", "-m", msg], root)


def unificar(cfg, origem: str, branch: str = "main", pasta_skills: str = "", sobrescrever: bool = False) -> list[str]:
    root = Path(cfg["_root"])
    if _git(["rev-parse", "--is-inside-work-tree"], root, check=False).returncode != 0:
        return ["ERRO o metarepo precisa ser um repositório git (git init / clone) antes de unificar."]
    if _git(["status", "--porcelain", "--untracked-files=no"], root).stdout.strip():
        return ["ERRO há alterações não commitadas no metarepo. Faça commit antes de unificar."]
    if (root / ".git" / "MERGE_HEAD").exists():
        return ["ERRO há uma importação pela metade (merge em andamento). Rode: git merge --abort",
                "e depois este comando de novo."]
    linhas = []
    if (root / PASTA_IMPORT).exists():
        # retomada: o pipflow já foi importado; só refaz a separação das skills (ex.: subpasta errada antes)
        linhas.append(f"OK   pipflow já importado em {PASTA_IMPORT}/ — retomando a partir da separação das skills")
    else:
        # 1. subtree merge com histórico
        _git(["fetch", "-q", origem, branch], root)
        _git(["merge", "-s", "ours", "--no-commit", "--allow-unrelated-histories", "FETCH_HEAD"], root)
        _git(["read-tree", f"--prefix={PASTA_IMPORT}/", "-u", "FETCH_HEAD"], root)
        _commit(root, f"unifica pipflow no metarepo (histórico preservado) — origem {origem}@{branch}")
        linhas.append(f"OK   pipflow importado com histórico em {PASTA_IMPORT}/")

    # 2. skills para .agents/skills
    base = root / PASTA_IMPORT / pasta_skills if pasta_skills else root / PASTA_IMPORT
    destino_base = root / ".agents" / "skills"
    destino_base.mkdir(parents=True, exist_ok=True)
    movidas, conflitos = [], []
    for sk in sorted(base.rglob("SKILL.md"), key=lambda p: len(p.parts)):
        pasta = sk.parent
        if not pasta.exists() or ".git" in pasta.parts:
            continue  # já movida junto com a pasta-pai
        nome = pasta.name
        alvo = destino_base / nome
        if alvo.exists():
            if not sobrescrever:
                conflitos.append(nome)
                continue
            _git(["rm", "-r", "-q", str(alvo.relative_to(root))], root)
        _git(["mv", str(pasta.relative_to(root)), str(alvo.relative_to(root))], root)
        movidas.append(nome)
    if movidas:
        _commit(root, f"move skills do pipflow para .agents/skills: {', '.join(movidas)}")
    linhas.append(f"OK   {len(movidas)} skill(s) em .agents/skills: {', '.join(movidas) or '-'}")
    for c in conflitos:
        linhas.append(f"CONFLITO {c}: já existe em .agents/skills (mantida a do metarepo; a do pipflow ficou em "
                      f"{PASTA_IMPORT}/). Compare e una à mão, ou rode de novo com --sobrescrever.")

    # 3. o que sobrou
    restantes = [p for p in (root / PASTA_IMPORT).rglob("*") if p.is_file()] if (root / PASTA_IMPORT).exists() else []
    if restantes:
        linhas.append(f"TRIAGEM {len(restantes)} arquivo(s) que não são skill ficaram em {PASTA_IMPORT}/ "
                      f"(scripts → tools/ ou para dentro da skill que usa; docs → docs/; resto → apagar):")
        linhas += [f"         {p.relative_to(root).as_posix()}" for p in restantes[:25]]
        if len(restantes) > 25:
            linhas.append(f"         ... e mais {len(restantes) - 25}")
    else:
        linhas.append(f"OK   nada sobrou em {PASTA_IMPORT}/")

    # 4. referências a caminhos antigos
    refs = []
    for nome in movidas:
        for f in (destino_base / nome).rglob("*"):
            if f.is_file() and f.suffix.lower() in (".md", ".py", ".sh", ".ps1", ".json", ".yml", ".yaml", ".txt", ".cmd"):
                for i, l in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    for m in RE_CAMINHO.finditer(l):
                        refs.append(f"         {f.relative_to(root).as_posix()}:{i}  {m.group(0)}")
    if refs:
        linhas.append(f"REVISAR {len(refs)} referência(s) a caminhos do layout antigo:")
        linhas += refs[:30]

    # 5. gate de skills
    from .gates import gate_skills
    res = gate_skills(cfg, pasta=destino_base)
    linhas.append(res.linha())
    if res.detalhe:
        linhas += ["         " + x for x in res.detalhe.splitlines()[:20]]
    linhas += ["",
               "Próximos passos:",
               "  1. metarepo agentes gerar   (atualiza .claude/ e .devin/)",
               f"  2. Fazer a triagem de {PASTA_IMPORT}/ e ajustar as referências apontadas; commit.",
               "  3. Revisar e dar push do metarepo (pelo fluxo normal do repo).",
               "  4. Arquivar o repo pipflow com um README apontando para o metarepo.",
               "  5. Avisar o time: skills novas ou alteradas agora só no metarepo (.agents/skills)."]
    return linhas
