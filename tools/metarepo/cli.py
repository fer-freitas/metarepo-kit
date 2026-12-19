"""CLI do metarepo. Saídas curtas por design: o agente recebe só o recorte necessário."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

__version__ = "1.8.0"


_SAIDA: list[str] = []


def _p(linhas):
    for l in linhas:
        _SAIDA.append(str(l))
        print(l)


def _lista(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="metarepo", description="Metarepo: grafo, gates, execução local e esteira.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup", help="instala/atualiza o workspace (idempotente)")
    s.add_argument("--sem-sync", action="store_true")
    s.add_argument("--sem-grafo", action="store_true")

    s = sub.add_parser("sync", help="clona/atualiza repos do manifesto em .repos e .specs")
    s.add_argument("repos", nargs="*")

    g = sub.add_parser("graph", help="grafo global e local").add_subparsers(dest="sub", required=True)
    x = g.add_parser("build"); x.add_argument("--forcar", action="store_true")
    x = g.add_parser("route"); x.add_argument("texto")
    x = g.add_parser("local"); x.add_argument("repo"); x.add_argument("texto"); x.add_argument("--limite", type=int, default=8)
    x = g.add_parser("impacto"); x.add_argument("repo"); x.add_argument("alvo", nargs="?")

    g = sub.add_parser("specs", help="índice e leitura de specs").add_subparsers(dest="sub", required=True)
    x = g.add_parser("listar"); x.add_argument("--repo")
    x = g.add_parser("ler"); x.add_argument("id"); x.add_argument("--secao")
    g.add_parser("validar")

    g = sub.add_parser("brain", help="base de conhecimento com orçamento").add_subparsers(dest="sub", required=True)
    x = g.add_parser("consultar"); x.add_argument("texto"); x.add_argument("--repos")
    x = g.add_parser("propor")
    for a in ("titulo", "tipo", "escopo", "resumo"):
        x.add_argument(f"--{a}", required=True)
    x.add_argument("--corpo", required=True, help="texto ou @arquivo")
    x.add_argument("--origem", default=""); x.add_argument("--arquivos", default=""); x.add_argument("--tags", default="")
    x = g.add_parser("promover"); x.add_argument("nome")
    g.add_parser("inbox"); g.add_parser("revalidar")

    s = sub.add_parser("validate", help="roda os gates")
    s.add_argument("repo"); s.add_argument("--pasta"); s.add_argument("--ambiente", default="dev")
    s.add_argument("--gates", help="lista: config,versoes,aws,terraform,testes,caracterizacao,ci")
    s.add_argument("--id", default="avulso"); s.add_argument("--base")
    s.add_argument("--permitir-ausente", action="store_true"); s.add_argument("--apenas-validar", action="store_true")

    g = sub.add_parser("gates", help="estado dos gates").add_subparsers(dest="sub", required=True)
    g.add_parser("pendentes"); g.add_parser("limpar")

    s = sub.add_parser("ci", help="mostra o plano do espelho local do Actions")
    s.add_argument("repo"); s.add_argument("--pasta")

    s = sub.add_parser("run", help="sobe o serviço localmente")
    s.add_argument("repo"); s.add_argument("--perfil", choices=["mock", "dev"], default="mock")
    s.add_argument("--pasta"); s.add_argument("--dry-run", action="store_true"); s.add_argument("--sem-smoke", action="store_true")
    s = sub.add_parser("down", help="derruba o ambiente local"); s.add_argument("repo")

    g = sub.add_parser("worktree").add_subparsers(dest="sub", required=True)
    x = g.add_parser("criar"); x.add_argument("repo"); x.add_argument("historia")
    g.add_parser("listar")
    x = g.add_parser("remover"); x.add_argument("repo"); x.add_argument("historia")

    s = sub.add_parser("push", help="gates → push → (PR só no repo pr=manual) → evidência → checks")
    s.add_argument("repo"); s.add_argument("historia"); s.add_argument("--ambiente", default="dev")
    s.add_argument("--gates"); s.add_argument("--pasta"); s.add_argument("--sem-checks", action="store_true")
    s.add_argument("--permitir-ausente", action="store_true")
    s = sub.add_parser("checks", help="acompanha o Actions e reexecuta falhas de infra")
    s.add_argument("repo"); s.add_argument("historia")

    g = sub.add_parser("esteira", help="estado da esteira").add_subparsers(dest="sub", required=True)
    x = g.add_parser("iniciar"); x.add_argument("id"); x.add_argument("--modo", required=True)
    x.add_argument("--titulo", required=True); x.add_argument("--spec"); x.add_argument("--historia")
    x = g.add_parser("preflight"); x.add_argument("id"); x.add_argument("--repos", required=True); x.add_argument("--ambientes")
    x = g.add_parser("chamado"); x.add_argument("id"); x.add_argument("--tipo", required=True)
    x.add_argument("--descricao", required=True); x.add_argument("--prazo", type=int, default=3)
    x.add_argument("--abrir", action="store_true"); x.add_argument("--historias", default="")
    for nome in ("duvida", "premissa", "decisao"):
        x = g.add_parser(nome); x.add_argument("id"); x.add_argument("texto")
    x = g.add_parser("spec"); x.add_argument("id"); x.add_argument("spec_id")
    x = g.add_parser("historias"); x.add_argument("id"); x.add_argument("--plano", required=True)
    x.add_argument("--impactados", default="")
    x.add_argument("--previa", action="store_true", help="valida e mostra o que será gravado, sem gravar")
    x = g.add_parser("validar-plano"); x.add_argument("id"); x.add_argument("--plano", required=True)
    x.add_argument("--impactados", default="")
    x = g.add_parser("avancar"); x.add_argument("id"); x.add_argument("historia"); x.add_argument("status")
    x.add_argument("--comentario", default="")
    for nome in ("status", "retomar", "proxima"):
        x = g.add_parser(nome); x.add_argument("id")
    x = g.add_parser("fase"); x.add_argument("id"); x.add_argument("fase")
    x = g.add_parser("pacote"); x.add_argument("id"); x.add_argument("historia")
    x.add_argument("--orcamento", type=int, default=6000)

    s = sub.add_parser("hook", help="uso interno dos hooks"); s.add_argument("tipo"); s.add_argument("extra", nargs="*")
    g = sub.add_parser("agentes").add_subparsers(dest="sub", required=True); g.add_parser("gerar")
    s = sub.add_parser("globais", help="cópias globais antigas que duplicam o metarepo (instalador do pipflow)")
    s.add_argument("--limpar", action="store_true", help="move para backup em ~/.metarepo-backup")
    s = sub.add_parser("catalogo", help="o que o grafo lê do catálogo de repositórios")
    s.add_argument("acao", nargs="?", choices=["resumo", "chaves"], default="resumo")
    s.add_argument("filtro", nargs="?", help='para "chaves": padrão de arquivo, ex.: "*iupipes*"')
    s = sub.add_parser("adotar", help="aplica o kit num metarepo existente e traz o pipflow (tudo numa branch)")
    s.add_argument("metarepo"); s.add_argument("--pipflow"); s.add_argument("--pasta-skills", default="")
    s.add_argument("--branch-pipflow", default="main")
    s = sub.add_parser("unificar", help="traz o pipflow para dentro do metarepo, com histórico")
    s.add_argument("origem", help="URL ou pasta do repo pipflow"); s.add_argument("--branch", default="main")
    s.add_argument("--pasta-skills", default="", help="subpasta das skills no pipflow (vazio = repo todo)")
    s.add_argument("--sobrescrever", action="store_true")
    g = sub.add_parser("skills", help="skills do metarepo").add_subparsers(dest="sub", required=True)
    g.add_parser("validar")
    x = g.add_parser("sobreposicao"); x.add_argument("--limiar", type=float, default=0.30)
    x = g.add_parser("unir"); x.add_argument("skills", nargs="+"); x.add_argument("--nome", required=True)
    x.add_argument("--sem-commit", action="store_true")
    s = sub.add_parser("exec", help="roda build/teste/terraform/docker e devolve só o resumo")
    s.add_argument("--pasta"); s.add_argument("--timeout", type=int, default=3600)
    s.add_argument("comando", nargs=argparse.REMAINDER)
    s = sub.add_parser("diff", help="o que mudou na história (stat + trechos)")
    s.add_argument("repo"); s.add_argument("historia"); s.add_argument("--pasta")
    g = sub.add_parser("datadog", help="consultas agregadas ao Datadog").add_subparsers(dest="sub", required=True)
    x = g.add_parser("logs"); x.add_argument("--servico", default=""); x.add_argument("--desde", default="30m")
    x.add_argument("--status", default="error"); x.add_argument("--consulta", default=""); x.add_argument("--top", type=int, default=10)
    x = g.add_parser("monitor"); x.add_argument("alvo")
    g = sub.add_parser("metricas", help="tokens devolvidos aos agentes e economia").add_subparsers(dest="sub")
    x = g.add_parser("ver"); x.add_argument("--id")
    x = g.add_parser("fase"); x.add_argument("id"); x.add_argument("fase"); x.add_argument("tokens", type=int)
    sub.add_parser("onboard", help="varre o ambiente e gera relatório de onboarding")
    sub.add_parser("contexto", help="estima o contexto sempre carregado")
    sub.add_parser("versao")

    a = ap.parse_args(argv)

    if a.cmd == "versao":
        print(f"metarepo {__version__}"); return 0
    if a.cmd == "setup":
        from . import setup
        return setup.executar(not a.sem_sync, not a.sem_grafo)
    if a.cmd == "adotar":
        from . import adotar
        _p(adotar.adotar(a.metarepo, a.pipflow, a.pasta_skills, a.branch_pipflow))
        return 0
    if a.cmd == "hook":
        from . import hooks
        return hooks.main(a.tipo, a.extra)

    from . import config
    cfg = config.carregar()

    if a.cmd == "sync":
        from . import sync
        _p(sync.sincronizar(cfg, a.repos or None))
    elif a.cmd == "graph":
        from . import graph
        if a.sub == "build":
            _p(graph.construir(cfg, a.forcar))
        elif a.sub == "route":
            _p(graph.route(cfg, a.texto))
        elif a.sub == "local":
            _p(graph.consultar_local(cfg, a.repo, a.texto, a.limite))
        else:
            _p(graph.impacto(cfg, a.repo, a.alvo))
    elif a.cmd == "specs":
        from . import specs
        idx = specs.indexar(cfg)
        if a.sub == "listar":
            itens = specs.por_repo(idx, a.repo) if a.repo else specs.ativas(idx)
            _p([f"{s['id']} [{s.get('status')}] {s.get('titulo')} — {s.get('resumo')}" for s in itens] or ["nenhuma"])
        elif a.sub == "ler":
            sp = specs.achar(idx, a.id)
            if not a.secao:
                _p([f"{sp['id']}: {sp.get('resumo')}", f"seções: {' | '.join(sp['secoes'])}",
                    f"(~{sp['tokens']} tokens; leia só a seção necessária com --secao)"])
            else:
                _p(specs.secao(cfg, sp, a.secao).splitlines())
        else:
            erros = [(s["id"], specs.validar(s)) for s in idx]
            ruins = [(i, e) for i, e in erros if e]
            _p([f"FAIL {i}: {'; '.join(e)}" for i, e in ruins] or [f"OK   {len(idx)} specs válidas"])
            return 1 if ruins else 0
    elif a.cmd == "brain":
        from . import brain
        if a.sub == "consultar":
            ns = brain.consultar(cfg, a.texto, _lista(a.repos))
            _p([f"[{n.get('tipo')}] {n.get('titulo')} ({n.get('escopo')}): {n.get('resumo')}" for n in ns] or ["nada relevante"])
        elif a.sub == "propor":
            corpo = Path(a.corpo[1:]).read_text(encoding="utf-8") if a.corpo.startswith("@") else a.corpo
            print(brain.propor(cfg, a.titulo, a.tipo, a.escopo, a.resumo, corpo, a.origem, _lista(a.arquivos), _lista(a.tags)))
        elif a.sub == "promover":
            print(brain.promover(cfg, a.nome))
        elif a.sub == "inbox":
            _p([f"{n['_arquivo'].name}: [{n.get('tipo')}] {n.get('titulo')}" for n in brain.notas(cfg, inbox=True)] or ["inbox vazia"])
        else:
            _p(brain.revalidar(cfg))
    elif a.cmd == "validate":
        from . import gates, push
        lista = _lista(a.gates) or push.gates_padrao(cfg, a.repo)
        ok, linhas, _ = gates.executar(cfg, a.repo, Path(a.pasta).resolve() if a.pasta else None, a.ambiente, lista,
                                       a.id, a.permitir_ausente, a.apenas_validar, a.base)
        _p(linhas)
        return 0 if ok else 1
    elif a.cmd == "gates":
        from .util import estado_dir, gravar_json, ler_json
        p = estado_dir() / "gates_pendentes.json"
        if a.sub == "pendentes":
            pend = ler_json(p, {})
            _p([f"{r}: {', '.join(v['falhas'])} ({v['evidencia']})" for r, v in pend.items()] or ["nenhum gate pendente"])
        else:
            gravar_json(p, {}); print("OK   pendências limpas")
    elif a.cmd == "ci":
        from . import ci
        pasta = Path(a.pasta) if a.pasta else config.pasta_repo(cfg, a.repo)
        for pp in ci.plano(pasta):
            alvo = (pp.get("rodar") or "").splitlines()[0][:70] if pp.get("rodar") else f"(só Actions) {pp.get('motivo')}"
            print(f"{pp['workflow']} / {pp['job']} / {pp['nome']}: {alvo}")
    elif a.cmd == "run":
        from . import runlocal
        pasta = Path(a.pasta).resolve() if a.pasta else None
        if a.dry_run:
            _, linhas, _ = runlocal.gerar(cfg, a.repo, a.perfil, pasta)
            _p(linhas)
        else:
            _p(runlocal.subir(cfg, a.repo, a.perfil, pasta, not a.sem_smoke))
    elif a.cmd == "down":
        from . import runlocal
        _p(runlocal.descer(cfg, a.repo))
    elif a.cmd == "worktree":
        from . import worktree
        if a.sub == "criar":
            _p(worktree.criar(cfg, a.repo, a.historia))
        elif a.sub == "listar":
            _p(worktree.listar(cfg))
        else:
            _p(worktree.remover(cfg, a.repo, a.historia))
    elif a.cmd == "push":
        from . import push
        _p(push.push(cfg, a.repo, a.historia, a.ambiente, _lista(a.gates) or None,
                     Path(a.pasta).resolve() if a.pasta else None, not a.sem_checks, a.permitir_ausente))
    elif a.cmd == "checks":
        from . import push
        _p(push.checks(cfg, a.repo, a.historia))
    elif a.cmd == "esteira":
        from . import esteira as e
        if a.sub == "iniciar":
            _p(e.iniciar(cfg, a.id, a.modo, a.titulo, a.spec, a.historia))
        elif a.sub == "preflight":
            _p(e.preflight(cfg, a.id, _lista(a.repos), _lista(a.ambientes) or None))
        elif a.sub == "chamado":
            _p(e.chamado(cfg, a.id, a.tipo, a.descricao, a.prazo, a.abrir, _lista(a.historias)))
        elif a.sub in ("duvida", "premissa", "decisao"):
            _p(e.registrar(cfg, a.id, {"duvida": "duvidas", "premissa": "premissas", "decisao": "decisoes"}[a.sub], a.texto))
        elif a.sub == "spec":
            est = e.carregar(cfg, a.id); est["spec"] = a.spec_id; e.salvar(cfg, est); print(f"OK   spec {a.spec_id}")
        elif a.sub in ("historias", "validar-plano"):
            plano = json.loads(Path(a.plano).read_text(encoding="utf-8"))
            if a.sub == "historias":
                linhas = e.criar_historias(cfg, a.id, plano, _lista(a.impactados), a.previa)
                _p(linhas)
                return 1 if linhas and linhas[0].startswith("GATE") else 0
            est = e.carregar(cfg, a.id)
            from . import specs
            sp = specs.achar(specs.indexar(cfg), est["spec"]) if est.get("spec") else None
            erros = e.validar_plano(cfg, plano, _lista(a.impactados), sp)
            _p([f"FAIL {x}" for x in erros] or ["OK   plano de histórias válido"])
            return 1 if erros else 0
        elif a.sub == "avancar":
            _p(e.avancar(cfg, a.id, a.historia, a.status, a.comentario))
        elif a.sub == "status":
            _p(e.status(cfg, a.id))
        elif a.sub == "retomar":
            _p(e.retomar(cfg, a.id))
        elif a.sub == "proxima":
            h = e.proxima(e.carregar(cfg, a.id))
            print(json.dumps(h, ensure_ascii=False) if h else "nenhuma história liberada")
        elif a.sub == "pacote":
            _p(e.pacote(cfg, a.id, a.historia, a.orcamento))
        elif a.sub == "fase":
            est = e.carregar(cfg, a.id); est["status"] = a.fase; e.salvar(cfg, est); print(f"OK   fase {a.fase}")
    elif a.cmd == "agentes":
        from . import agentsgen
        _p(agentsgen.gerar(cfg))
    elif a.cmd == "exec":
        from . import execsaida
        cmd = a.comando[1:] if a.comando and a.comando[0] == "--" else a.comando
        if not cmd:
            raise SystemExit("uso: metarepo exec -- <comando>")
        codigo, linhas = execsaida.executar(cfg, cmd, Path(a.pasta).resolve() if a.pasta else None, a.timeout)
        for l in linhas:
            print(l)
        return codigo
    elif a.cmd == "diff":
        from . import diffresumo
        _p(diffresumo.diff(cfg, a.repo, a.historia, Path(a.pasta).resolve() if a.pasta else None))
    elif a.cmd == "datadog":
        from . import datadog
        _p(datadog.logs(cfg, a.servico, a.desde, a.status, a.consulta, a.top) if a.sub == "logs"
           else datadog.monitor(cfg, a.alvo))
    elif a.cmd == "metricas":
        from . import metricas
        if a.sub == "fase":
            metricas.registrar(cfg, "fase", a.tokens, None, f"{a.id}/{a.fase}", a.id)
            print(f"OK   fase {a.fase} de {a.id}: {a.tokens} tokens")
        else:
            for l in metricas.resumo(cfg, getattr(a, "id", None)):
                print(l)
    elif a.cmd == "globais":
        from . import globais
        _p(globais.verificar(cfg, a.limpar))
    elif a.cmd == "catalogo":
        from . import catalogo
        _p(catalogo.chaves(cfg, a.filtro) if a.acao == "chaves" else catalogo.resumo(cfg))
    elif a.cmd == "unificar":
        from . import unificar
        _p(unificar.unificar(cfg, a.origem, a.branch, a.pasta_skills, a.sobrescrever))
    elif a.cmd == "skills" and a.sub != "validar":
        from . import skillsmerge
        if a.sub == "sobreposicao":
            _p(skillsmerge.sobreposicao(cfg, a.limiar))
        else:
            _p(skillsmerge.unir(cfg, a.skills, a.nome, not a.sem_commit))
    elif a.cmd == "skills":
        from .gates import gate_skills
        res = gate_skills(cfg, pasta=Path(cfg["_root"]) / ".agents" / "skills")
        _p([res.linha()] + (["  " + x for x in res.detalhe.splitlines()] if res.detalhe else []))
        return 1 if res.status == "FAIL" else 0
    elif a.cmd == "onboard":
        from . import onboard
        _p(onboard.scan(cfg))
    elif a.cmd == "contexto":
        from . import onboard
        _p(onboard.contexto(cfg))
    if a.cmd in ("graph", "specs", "brain") and _SAIDA:
        from . import metricas
        from .util import tokens
        metricas.registrar(cfg, f"{a.cmd}-{a.sub}", tokens("\n".join(_SAIDA)))
    return 0
