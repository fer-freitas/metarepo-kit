"""Estado da esteira: modos (refino | completo | dev), pré-voo, chamados, histórias por repo, retomada.

Tudo fica em .metarepo/esteira/<id>/ — assim qualquer agente (Claude ou Devin) retoma de onde parou
sem depender do histórico da conversa.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import config, graph, servicenow, specs
from .util import (escrever_frontmatter, gravar, gravar_json, ler, ler_frontmatter, ler_json, rodar, tem)

MODOS = {"refino", "completo", "dev"}
STATUS_HIST = {"pendente", "em_dev", "bloqueada", "validada", "enviada", "concluida"}


def _dir(cfg, ident: str) -> Path:
    return Path(cfg["_root"]) / ".metarepo" / "esteira" / ident


def carregar(cfg, ident: str) -> dict:
    e = ler_json(_dir(cfg, ident) / "estado.json")
    if not e:
        raise SystemExit(f"esteira '{ident}' não existe. Rode: metarepo esteira iniciar {ident} --modo ...")
    return e


def salvar(cfg, e: dict) -> None:
    e["atualizado"] = dt.datetime.now().isoformat(timespec="seconds")
    gravar_json(_dir(cfg, e["id"]) / "estado.json", e)


def iniciar(cfg, ident: str, modo: str, titulo: str, spec: str | None = None, historia: str | None = None) -> list[str]:
    if modo not in MODOS:
        raise SystemExit(f"modo inválido: {modo} (refino | completo | dev)")
    if modo == "dev" and not (spec or historia):
        raise SystemExit("modo dev precisa de --spec ou --historia (sem spec, a pipdev gera spec mínima antes)")
    e = {"id": ident, "modo": modo, "titulo": titulo, "status": "preflight", "spec": spec, "feature": None,
         "historias": [], "chamados": [], "duvidas": [], "premissas": [], "decisoes": [],
         "criado": dt.datetime.now().isoformat(timespec="seconds")}
    if historia:
        e["historias"].append({"id": historia, "repo": None, "ordem": 1, "depende_de": [], "status": "pendente"})
    salvar(cfg, e)
    tpl = Path(cfg["_root"]) / "templates" / "preflight.md"
    if tpl.exists():
        gravar(_dir(cfg, ident) / "preflight.md", ler(tpl).replace("{id}", ident).replace("{titulo}", titulo))
    return [f"OK   esteira {ident} ({modo}) iniciada",
            f"Próximo: metarepo esteira preflight {ident} --repos <repos da rota>",
            f"Preencha .metarepo/esteira/{ident}/preflight.md (chamados → dúvidas → premissas)"]


# ------------------------------------------------------------------ pré-voo
def preflight(cfg, ident: str, repos: list[str], ambientes: list[str] | None = None) -> list[str]:
    e = carregar(cfg, ident)
    linhas = [f"PRÉ-VOO {ident}"]
    falhas = 0

    def chk(ok, msg, dica=""):
        nonlocal falhas
        if not ok:
            falhas += 1
        linhas.append(f"{'OK  ' if ok else 'FAIL'} {msg}" + (f" → {dica}" if (dica and not ok) else ""))

    for b in ["git", "docker", "dotnet", "terraform", "aws", "gh"]:
        chk(tem(b), f"{b} instalado", "instalar ou colocar no PATH")
    if tem("docker"):
        chk(rodar(["docker", "info"], timeout=30).returncode == 0, "Docker Desktop rodando", "abrir o Docker Desktop")
    for r in repos:
        rr = config.repo(cfg, r)
        ok = rodar(["git", "ls-remote", "--heads", rr["url"]], timeout=60).returncode == 0
        chk(ok, f"acesso ao repo {r}", "abrir chamado de acesso (prioridade)")
        chk(config.pasta_repo(cfg, r).exists(), f"{r} clonado", f"metarepo sync {r}")
    for amb in ambientes or ["dev"]:
        from .gates import gate_aws
        res = gate_aws(cfg, ambiente=amb)
        chk(res.status == "PASS", f"sessão AWS {amb}: {res.resumo}", "metarepo-aws-login")
    chk(config.pasta_specs(cfg).exists(), "repo de specs clonado", "metarepo sync specs")
    chk((Path(cfg["_root"]) / ".graphs" / "global.json").exists(), "grafo global construído", "metarepo graph build")
    e["preflight"] = {"repos": repos, "falhas": falhas, "em": dt.datetime.now().isoformat(timespec="seconds")}
    e["status"] = "aguardando_respostas"
    salvar(cfg, e)
    linhas.append(f"{falhas} pendência(s) de ambiente. Falha de acesso vira chamado (metarepo esteira chamado).")
    linhas.append("Agora: registre chamados primeiro, depois faça TODAS as perguntas numa rodada só.")
    return linhas


def chamado(cfg, ident: str, tipo: str, descricao: str, prazo_dias: int, abrir: bool, historias: list[str]) -> list[str]:
    e = carregar(cfg, ident)
    item = {"tipo": tipo, "descricao": descricao, "prazo_dias": prazo_dias, "status": "registrado",
            "historias": historias, "id": None}
    if abrir:
        res = servicenow.chamar(cfg, "abrir-chamado", {"demanda": ident, **item})
        item["id"], item["status"] = res["id"], ("rascunho" if res.get("rascunho") else "aberto")
    e["chamados"].append(item)
    e["chamados"].sort(key=lambda c: -int(c.get("prazo_dias") or 0))
    for h in e["historias"]:
        if h["repo"] in historias or h["id"] in historias:
            h["status"], h["chamado"] = "bloqueada", item["id"] or descricao
    salvar(cfg, e)
    return [f"OK   chamado {item['id'] or '(não aberto)'} [{tipo}] prazo ~{prazo_dias}d: {descricao}"]


def registrar(cfg, ident: str, campo: str, texto: str) -> list[str]:
    e = carregar(cfg, ident)
    e[campo].append({"texto": texto, "em": dt.datetime.now().isoformat(timespec="seconds")})
    salvar(cfg, e)
    return [f"OK   {campo[:-1]} registrada"]


# ------------------------------------------------------------------ histórias por repo
def validar_plano(cfg, plano: dict, impactados: list[str], spec: dict | None) -> list[str]:
    erros = []
    nomes = {r["nome"] for r in cfg["repos"]}
    hs = plano.get("historias") or []
    if not plano.get("feature", {}).get("titulo"):
        erros.append("feature sem título")
    por_repo: dict[str, int] = {}
    for i, h in enumerate(hs, 1):
        repo = h.get("repo")
        if not repo or isinstance(repo, list):
            erros.append(f"história {i}: precisa de exatamente UM repo")
            continue
        if repo not in nomes:
            erros.append(f"história {i}: repo '{repo}' não está no manifesto")
        por_repo[repo] = por_repo.get(repo, 0) + 1
        if not h.get("titulo"):
            erros.append(f"história {i}: sem título")
        if not h.get("criterios"):
            erros.append(f"história {i} ({repo}): sem critérios de aceite")
        if spec is not None:
            sec = h.get("secao_spec")
            if not sec or not any(sec.lower() in s.lower() for s in spec.get("secoes", [])):
                erros.append(f"história {i} ({repo}): secao_spec '{sec}' não existe na spec")
        for d in h.get("depende_de") or []:
            if d not in {x.get("repo") for x in hs}:
                erros.append(f"história {i} ({repo}): depende de '{d}', que não tem história")
    for r, n in por_repo.items():
        if n > 1:
            erros.append(f"repo {r} tem {n} histórias (regra: uma história por repo)")
    for r in impactados:
        if r not in por_repo:
            erros.append(f"repo impactado {r} sem história")
    if not erros:
        try:
            ordenar(hs)
        except ValueError as ex:
            erros.append(str(ex))
    return erros


def ordenar(hs: list[dict]) -> list[dict]:
    restantes = {h["repo"]: h for h in hs}
    ordem, feitos = [], set()
    while restantes:
        prontos = [r for r, h in restantes.items() if set(h.get("depende_de") or []) <= feitos]
        if not prontos:
            raise ValueError(f"dependência circular entre: {', '.join(restantes)}")
        for r in sorted(prontos):
            ordem.append(restantes.pop(r))
            feitos.add(r)
    return ordem


def previa(cfg, e: dict, plano: dict) -> list[str]:
    """O que SERÁ gravado no ServiceNow — para o checkpoint, sem gravar nada."""
    f = plano["feature"]
    l = ["PRÉVIA (nada foi gravado no ServiceNow)", f"Feature: {f.get('titulo')}"]
    if f.get("descricao"):
        l.append(f"  descrição: {str(f['descricao'])[:300]}")
    for n, h in enumerate(ordenar(plano["historias"]), 1):
        dep = f" (depois de: {', '.join(h.get('depende_de') or [])})" if h.get("depende_de") else ""
        l.append(f"{n}. [{h['repo']}] {h['titulo']}{dep}")
        l.append(f"   spec: {e.get('spec') or '-'} § {h.get('secao_spec') or '-'}")
        l += [f"   - {c}" for c in h.get("criterios") or []]
    bloqueadas = [c for c in e["chamados"] if c.get("historias")]
    for c in bloqueadas:
        l.append(f"bloqueio: chamado {c.get('id') or c['descricao']} → {', '.join(c['historias'])}")
    if e["premissas"]:
        l.append("premissas: " + "; ".join(p["texto"] for p in e["premissas"]))
    if e["decisoes"]:
        l.append("decisões tomadas sem perguntar: " + "; ".join(d["texto"] for d in e["decisoes"]))
    l.append("Com o 'sim' do usuário: metarepo esteira historias <id> --plano <arquivo> --impactados <repos>")
    return l


def criar_historias(cfg, ident: str, plano: dict, impactados: list[str], so_previa: bool = False) -> list[str]:
    e = carregar(cfg, ident)
    idx = specs.indexar(cfg)
    sp = specs.achar(idx, e["spec"]) if e.get("spec") else None
    erros = validar_plano(cfg, plano, impactados, sp)
    if erros:
        return ["GATE HISTÓRIAS REPROVADO:"] + [f"  - {x}" for x in erros]
    if so_previa:
        return previa(cfg, e, plano)
    fe = servicenow.chamar(cfg, "criar-feature", {"demanda": ident, "spec": e.get("spec"), **plano["feature"]})
    linhas = [f"OK   feature {fe['id']}" + (" (rascunho em .metarepo/outbox)" if fe.get("rascunho") else "")]
    e["feature"], e["historias"] = fe["id"], []
    for n, h in enumerate(ordenar(plano["historias"]), 1):
        payload = {"feature": fe["id"], "ordem": n, "spec": e.get("spec"), **h}
        res = servicenow.chamar(cfg, "criar-historia", payload)
        e["historias"].append({"id": res["id"], "repo": h["repo"], "ordem": n, "titulo": h["titulo"],
                               "depende_de": h.get("depende_de") or [], "secao_spec": h.get("secao_spec"),
                               "status": "pendente"})
        linhas.append(f"OK   {n}. história {res['id']} → {h['repo']}: {h['titulo']}")
    for c in e["chamados"]:
        for h in e["historias"]:
            if h["repo"] in c.get("historias", []):
                h["status"], h["chamado"] = "bloqueada", c.get("id") or c["descricao"]
    salvar(cfg, e)
    if sp:
        p = config.pasta_specs(cfg) / sp["arquivo"]
        meta, corpo = ler_frontmatter(ler(p))
        meta["feature"] = fe["id"]
        meta["historias"] = [{"id": h["id"], "repo": h["repo"]} for h in e["historias"]]
        gravar(p, escrever_frontmatter(meta, corpo))
        linhas.append(f"OK   spec {sp['id']} atualizada com feature e histórias (commit no repo de specs)")
    return linhas


def avancar(cfg, ident: str, historia: str, status: str, comentario: str = "") -> list[str]:
    if status not in STATUS_HIST:
        raise SystemExit(f"status inválido ({', '.join(sorted(STATUS_HIST))})")
    e = carregar(cfg, ident)
    for h in e["historias"]:
        if h["id"] == historia or h["repo"] == historia:
            h["status"] = status
            servicenow.chamar(cfg, "atualizar-historia", {"id": h["id"], "status": status, "comentario": comentario})
            salvar(cfg, e)
            return [f"OK   {h['id']} ({h['repo']}) → {status}"]
    raise SystemExit(f"história {historia} não encontrada")


def proxima(e: dict) -> dict | None:
    feitos = {h["repo"] for h in e["historias"] if h["status"] in ("validada", "enviada", "concluida")}
    for h in sorted(e["historias"], key=lambda x: x["ordem"]):
        if h["status"] in ("pendente", "em_dev") and set(h.get("depende_de") or []) <= feitos:
            return h
    return None


def retomar(cfg, ident: str) -> list[str]:
    e = carregar(cfg, ident)
    linhas = [f"RETOMAR {ident}"]
    for c in e["chamados"]:
        if c.get("id") and c["status"] not in ("resolvido",):
            res = servicenow.chamar(cfg, "consultar", {"id": c["id"]})
            if str(res.get("status", "")).lower() in ("resolvido", "resolved", "closed", "fechado", "encerrado"):
                c["status"] = "resolvido"
                for h in e["historias"]:
                    if h.get("chamado") == c["id"]:
                        h["status"] = "pendente"
                        linhas.append(f"DESBLOQ {h['id']} ({h['repo']}) — chamado {c['id']} resolvido")
    salvar(cfg, e)
    linhas += status(cfg, ident)
    return linhas


def status(cfg, ident: str) -> list[str]:
    e = carregar(cfg, ident)
    l = [f"{e['id']} [{e['modo']}] {e['status']} — {e['titulo']}",
         f"spec: {e.get('spec') or '-'} | feature: {e.get('feature') or '-'}"]
    for h in sorted(e["historias"], key=lambda x: x["ordem"]):
        extra = f" (chamado {h['chamado']})" if h.get("chamado") and h["status"] == "bloqueada" else ""
        l.append(f"  {h['ordem']}. {h['id']} {h['repo']}: {h['status']}{extra}")
    pend = [c for c in e["chamados"] if c["status"] != "resolvido"]
    if pend:
        l.append(f"chamados abertos: {', '.join(str(c.get('id') or c['descricao']) for c in pend)}")
    if e["decisoes"]:
        l.append(f"decisões tomadas sem perguntar: {len(e['decisoes'])} (revisar no fim)")
    p = proxima(e)
    l.append(f"próxima: {p['id']} ({p['repo']})" if p else "próxima: nenhuma liberada")
    l.append(f"retomar (após /clear): /metarepo-esteira {e['modo']} {e['id']} — siga do status acima, sem reler o refino")
    return l


# ------------------------------------------------------------------ pacote de contexto mínimo
def pacote(cfg, ident: str, historia: str, orcamento: int = 6000) -> list[str]:
    """Monta o contexto MÍNIMO de uma história para o subagente executor (sem histórico do refino)."""
    from .util import tokens
    e = carregar(cfg, ident)
    h = next((x for x in e["historias"] if x["id"] == historia or x["repo"] == historia), None)
    if not h:
        raise SystemExit(f"história {historia} não encontrada em {ident}")
    repo = h["repo"]
    r = config.repo(cfg, repo)
    partes = [f"# Pacote {h['id']} — {repo}", "",
              f"- Demanda: {ident} — {e['titulo']}", f"- História: {h.get('titulo', '')}",
              f"- Repo: {repo} (tipo {r.get('tipo', 'servico')}, PR {r.get('pr', 'auto')})",
              f"- Depende de: {', '.join(h.get('depende_de') or []) or 'nada'}",
              f"- Gates: {', '.join(cfg.get('gates', {}).get('por_tipo', {}).get(r.get('tipo', 'servico'), ['config', 'versoes', 'testes', 'ci']))}",
              ""]
    if e.get("spec") and h.get("secao_spec"):
        idx = specs.indexar(cfg)
        sp = specs.achar(idx, e["spec"])
        try:
            partes += [f"## Spec {sp['id']} § {h['secao_spec']}", specs.secao(cfg, sp, h["secao_spec"]), ""]
        except SystemExit as ex:
            partes += [f"## Spec: {ex}", ""]
        try:
            partes += ["## Critérios de aceite (spec)", specs.secao(cfg, sp, "Critérios"), ""]
        except SystemExit:
            pass
    c = graph.card(cfg, repo)
    if c:
        partes += ["## Padrões do repo (seguir, mesmo que não sejam o ideal)",
                   f"- frameworks: {', '.join(c.get('frameworks') or []) or '?'}",
                   f"- padrões: {c.get('padroes')}", f"- entrada: {', '.join(c.get('entrada') or [])}", ""]
        if c.get("_corpo"):
            partes += [c["_corpo"][:800], ""]
    analise = _dir(cfg, ident) / "analise.md"
    if analise.exists():
        trecho = [l for l in ler(analise).splitlines() if repo in l][:15]
        if trecho:
            partes += ["## Da análise (só linhas deste repo)", *trecho, ""]
    if e["premissas"]:
        partes += ["## Premissas", *[f"- {p['texto']}" for p in e["premissas"]], ""]
    if e["decisoes"]:
        partes += ["## Decisões já tomadas", *[f"- {d['texto']}" for d in e["decisoes"][-10:]], ""]
    from . import brain
    notas = brain.consultar(cfg, f"{e['titulo']} {h.get('titulo', '')}", [repo])
    if notas:
        partes += ["## Brain", *[f"- [{n.get('tipo')}] {n.get('titulo')}: {n.get('resumo')}" for n in notas], ""]
    texto = "\n".join(partes)
    t = tokens(texto)
    if t > orcamento:
        texto = texto[: orcamento * 4] + "\n\n[cortado: pacote acima do orçamento; leia a spec por seção]"
    destino = _dir(cfg, ident) / "pacotes" / f"{h['id']}.md"
    gravar(destino, texto + "\n")
    from . import metricas
    metricas.registrar(cfg, "pacote", min(t, orcamento), None, h["id"], ident)
    return [f"OK   pacote {destino.relative_to(cfg['_root'])} (~{min(t, orcamento)} tokens)"]
