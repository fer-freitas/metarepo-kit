"""Teste ponta a ponta do kit com o workspace de demonstração (sem dotnet/terraform/aws obrigatórios).

Rodar: python -m unittest discover -s tests -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]


class E2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="metarepo-teste-"))
        cls.env = {**os.environ, "HOME": str(cls.tmp / "home"), "USERPROFILE": str(cls.tmp / "home"),
                   "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@t"}
        subprocess.run([sys.executable, str(KIT / "examples/demo/criar_demo.py"), str(cls.tmp)], check=True,
                       env=cls.env, capture_output=True)
        cls.ws = cls.tmp / "metarepo-demo"
        cls.env["METAREPO_ROOT"] = str(cls.ws)
        r = cls.m("setup")
        assert r.returncode == 0, r.stdout + r.stderr

    @classmethod
    def m(cls, *args, entrada=None):
        return subprocess.run([sys.executable, str(cls.ws / "tools/run.py"), *args], cwd=cls.ws, env=cls.env,
                              capture_output=True, text=True, input=entrada)

    def test_01_route_negocio(self):
        out = self.m("graph", "route", "notificar cliente quando pagamento for criado").stdout
        linhas = [l for l in out.splitlines() if l.startswith("- ")]
        self.assertTrue(linhas and "notificacoes-lambda" in out and "pagamentos-api" in out, out)
        self.assertNotIn("cadastro-legado", out, out)

    def test_02_local(self):
        out = self.m("graph", "local", "pagamentos-api", "PagamentosController").stdout
        self.assertIn("Controllers/PagamentosController.cs:", out)

    def test_03_impacto_entre_repos(self):
        out = self.m("graph", "impacto", "pagamentos-api").stdout
        self.assertIn("notificacoes-lambda", out, out)

    def test_04_legado_detectado(self):
        card = (self.ws / "cards/cadastro-legado.md").read_text(encoding="utf-8")
        self.assertIn("net-framework-4.7.2", card)
        self.assertIn("EF6", card)

    def test_05_specs(self):
        self.assertIn("Critérios de aceite", self.m("specs", "ler", "SPEC-001").stdout)
        self.assertIn("DLQ", self.m("specs", "ler", "SPEC-001", "--secao", "critérios").stdout)

    def test_06_gate_config_pega_placeholder(self):
        r = self.m("validate", "pagamentos-api", "--gates", "config", "--ambiente", "hom")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("TopicoPagamentos = 'TODO'", r.stdout)
        pend = json.loads((self.ws / ".metarepo/state/gates_pendentes.json").read_text())
        self.assertIn("pagamentos-api", pend)
        stop = self.m("hook", "stop", entrada="{}").stdout
        self.assertIn('"decision": "block"', stop)
        self.m("gates", "limpar")

    def test_07_hooks_agente(self):
        bloqueios = [
            {"tool_name": "Bash", "tool_input": {"command": "git push origin HEAD"}},
            {"tool_name": "Bash", "tool_input": {"command": "git commit --no-verify -m x"}},
            {"tool_name": "Bash", "tool_input": {"command": "gh pr create --fill"}},
            {"tool_name": "Bash", "tool_input": {"command": "terraform apply -var-file=prod.tfvars"}},
            {"tool_name": "Bash", "tool_input": {"command": "git reset --hard HEAD~1"}},
            {"tool_name": "Bash", "tool_input": {"command": "git clean -fd"}},
            {"tool_name": "Bash", "tool_input": {"command": "git branch -D feature/x"}},
            {"tool_name": "Bash", "tool_input": {"command": "git checkout --force main"}},
            {"tool_name": "Bash", "tool_input": {"command": "git restore ."}},
            {"tool_name": "Bash", "tool_input": {"command": "git stash drop"}},
        ]
        for b in bloqueios:
            r = self.m("hook", "pre", entrada=json.dumps(b))
            self.assertEqual(r.returncode, 2, b)
        for c in ("metarepo push pagamentos-api H1", "git checkout -b feature/y", "git restore src/A.cs",
                  "git branch -d feature/x", "git stash push -m x"):
            ok = {"tool_name": "Bash", "tool_input": {"command": c}}
            self.assertEqual(self.m("hook", "pre", entrada=json.dumps(ok)).returncode, 0, c)

    def test_08_busca_cega_exige_grafo(self):
        estado = self.ws / ".metarepo/state/grafo_consultado"
        if estado.exists():
            estado.unlink()
        g = {"tool_name": "Grep", "tool_input": {"pattern": "Pagamento", "path": ".repos/pagamentos-api"}}
        self.assertEqual(self.m("hook", "pre", entrada=json.dumps(g)).returncode, 2)
        self.m("graph", "route", "pagamento")
        self.assertEqual(self.m("hook", "pre", entrada=json.dumps(g)).returncode, 0)

    def test_09_esteira_historias(self):
        self.m("esteira", "iniciar", "DEM-1", "--modo", "completo", "--titulo", "Notificar pagamento")
        self.m("esteira", "spec", "DEM-1", "SPEC-001")
        ruim = {"feature": {"titulo": "F"}, "historias": [
            {"repo": "pagamentos-api", "titulo": "a", "criterios": ["x"], "secao_spec": "API"},
            {"repo": "pagamentos-api", "titulo": "b", "criterios": ["y"], "secao_spec": "API"}]}
        p = self.tmp / "ruim.json"
        p.write_text(json.dumps(ruim))
        r = self.m("esteira", "validar-plano", "DEM-1", "--plano", str(p), "--impactados",
                   "pagamentos-api,notificacoes-lambda")
        self.assertEqual(r.returncode, 1)
        self.assertIn("uma história por repo", r.stdout)
        self.assertIn("notificacoes-lambda sem história", r.stdout)
        bom = {"feature": {"titulo": "Notificar cliente"}, "historias": [
            {"repo": "notificacoes-lambda", "titulo": "Consumir evento", "criterios": ["1 notificação"],
             "secao_spec": "Eventos", "depende_de": ["pagamentos-api"]},
            {"repo": "pagamentos-api", "titulo": "Publicar evento", "criterios": ["publica no tópico"],
             "secao_spec": "API", "depende_de": []}]}
        p.write_text(json.dumps(bom))
        self.m("esteira", "chamado", "DEM-1", "--tipo", "acesso", "--descricao", "acesso ao tópico",
               "--prazo", "5", "--historias", "notificacoes-lambda", "--abrir")
        pv = self.m("esteira", "historias", "DEM-1", "--plano", str(p), "--impactados",
                    "pagamentos-api,notificacoes-lambda", "--previa").stdout
        self.assertIn("PRÉVIA (nada foi gravado", pv)
        self.assertIn("1. [pagamentos-api] Publicar evento", pv)
        self.assertFalse(list((self.ws / ".metarepo/outbox").glob("*criar-feature*")))
        r = self.m("esteira", "historias", "DEM-1", "--plano", str(p), "--impactados",
                   "pagamentos-api,notificacoes-lambda")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1. história PENDENTE", r.stdout)
        st = self.m("esteira", "status", "DEM-1").stdout
        self.assertIn("notificacoes-lambda: bloqueada", st)
        self.assertIn("próxima:", st)
        self.assertIn("pagamentos-api", st.split("próxima:")[1])
        spec = (self.ws / ".specs/pagamentos/SPEC-001.md").read_text(encoding="utf-8")
        self.assertIn("feature: PENDENTE", spec)
        self.m("esteira", "premissa", "DEM-1", "notificação só por e-mail")
        r = self.m("esteira", "pacote", "DEM-1", "pagamentos-api")
        self.assertIn("OK", r.stdout, r.stdout + r.stderr)
        pac = next((self.ws / ".metarepo/esteira/DEM-1/pacotes").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("## Spec SPEC-001 § API", pac)
        self.assertIn("Critérios de aceite", pac)
        self.assertIn("notificação só por e-mail", pac)
        self.assertNotIn("## Contexto", pac)  # só as seções necessárias

    def test_10_brain(self):
        r = self.m("brain", "propor", "--titulo", "DLQ de pagamentos tem maxReceiveCount 5", "--tipo", "armadilha",
                   "--escopo", "pagamentos-api", "--resumo", "Reprocessar DLQ manualmente após 5 falhas",
                   "--corpo", "Use o script de redrive.", "--arquivos", "pagamentos-api:infra/main.tf")
        self.assertIn("OK", r.stdout, r.stdout + r.stderr)
        dup = self.m("brain", "propor", "--titulo", "DLQ de pagamentos tem maxReceiveCount 5", "--tipo", "armadilha",
                     "--escopo", "pagamentos-api", "--resumo", "Reprocessar DLQ manualmente após 5 falhas",
                     "--corpo", "x")
        self.assertIn("DUPLICADA", dup.stdout)
        nome = next((self.ws / "brain/_inbox").glob("*.md")).name
        self.m("brain", "promover", nome)
        self.assertIn("DLQ", self.m("brain", "consultar", "dlq pagamentos").stdout)

    def test_11_run_dry(self):
        r = self.m("run", "pagamentos-api", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        base = self.ws / ".metarepo/run/pagamentos-api"
        compose = (base / "docker-compose.yml").read_text()
        self.assertIn("postgres:16-alpine", compose)
        self.assertIn("localstack", compose)
        init = (base / "localstack-init.sh").read_text()
        self.assertIn("create-queue --queue-name pagamentos-criados", init)
        self.assertIn("sns subscribe", init)
        self.assertIn("RedrivePolicy", init)
        self.assertIn("s3 mb s3://pagamentos-comprovantes", init)
        r = self.m("run", "notificacoes-lambda", "--dry-run")
        init = (self.ws / ".metarepo/run/notificacoes-lambda/localstack-init.sh").read_text()
        self.assertIn("lambda create-function --function-name notificacoes", init)
        self.assertIn("create-event-source-mapping", init)

    def test_12_worktree_e_pre_push(self):
        r = self.m("worktree", "criar", "pagamentos-api", "STRY-1")
        self.assertIn("OK", r.stdout, r.stdout + r.stderr)
        wt = self.ws / ".worktrees/STRY-1-pagamentos-api"
        (wt / "LEIAME.md").write_text("x")
        subprocess.run(["git", "add", "."], cwd=wt, env=self.env, check=True)
        subprocess.run(["git", "commit", "-qm", "STRY-1 teste"], cwd=wt, env=self.env, check=True)
        r = subprocess.run(["git", "push", "origin", "HEAD"], cwd=wt, env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sem gates aprovados", r.stderr)
        # com gates aprovados para o mesmo SHA, o push passa
        r = self.m("validate", "pagamentos-api", "--pasta", str(wt), "--gates", "config", "--id", "STRY-1")
        self.assertEqual(r.returncode, 0, r.stdout)
        r = subprocess.run(["git", "push", "origin", "HEAD"], cwd=wt, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_13_onboard_e_contexto(self):
        self.assertIn("OK", self.m("onboard").stdout)
        rel = (self.ws / ".metarepo/onboarding/relatorio.md").read_text(encoding="utf-8")
        self.assertIn("net-framework-4.7.2", rel)
        self.assertIn("sem frontmatter", rel)
        self.assertIn("TOTAL", self.m("contexto").stdout)

    def test_14_settings_gerados(self):
        s = json.loads((self.ws / ".claude/settings.json").read_text())
        self.assertIn("Bash(git push:*)", s["permissions"]["deny"])
        self.assertEqual(s["enabledMcpjsonServers"], ["datadog", "power-design"])
        self.assertTrue((self.ws / ".claude/skills/metarepo-esteira/SKILL.md").exists())
        self.assertTrue((self.ws / ".claude/agents/localizador.md").exists())
        self.assertTrue((self.ws / ".devin/agents/validador/AGENT.md").exists())
        self.assertTrue((self.ws / ".claude/agents/executor.md").exists())
        self.assertTrue((self.ws / ".claude/agents/analista.md").exists())

    def test_15_edicao_em_clone_bloqueada(self):
        alvo = str(self.ws / ".repos/pagamentos-api/README.md")
        r = self.m("hook", "pre", entrada=json.dumps({"tool_name": "Edit", "tool_input": {"file_path": alvo}}))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("worktree", r.stderr)
        ok = str(self.ws / ".worktrees/STRY-1-pagamentos-api/README.md")
        r = self.m("hook", "pre", entrada=json.dumps({"tool_name": "Write", "tool_input": {"file_path": ok}}))
        self.assertEqual(r.returncode, 0)

    def test_16_unificar_pipflow(self):
        g = lambda *a: subprocess.run(["git", *a], cwd=self.ws, env=self.env, capture_output=True, text=True)  # noqa
        g("add", "-A")
        g("commit", "-qm", "metarepo inicial")
        r = self.m("unificar", str(self.tmp / "remotos/pipflow.git"), "--pasta-skills", "skills")
        self.assertIn("2 skill(s) em .agents/skills", r.stdout, r.stdout + r.stderr)
        self.assertTrue((self.ws / ".agents/skills/pipdocs/references/etapa-1.md").exists())
        self.assertIn("pipdev/SKILL.md: descrição sem 'Use quando'", r.stdout)
        log = g("log", "--oneline").stdout
        self.assertIn("unifica pipflow", log)
        self.assertGreaterEqual(len(log.splitlines()), 4)  # commits do pipflow preservados
        retomada = self.m("unificar", str(self.tmp / "remotos/pipflow.git")).stdout
        self.assertIn("retomando", retomada)

    def test_17_unir_skills_sobrepostas(self):
        sk = self.ws / ".agents/skills/metarepo-refinamento"
        (sk / "scripts").mkdir(parents=True)
        (sk / "SKILL.md").write_text("---\nname: metarepo-refinamento\ndescription: Refinamento da demanda e "
                                     "especificação. Use quando for refinar.\n---\n\n# Refinar\n## Spec\n",
                                     encoding="utf-8")
        (sk / "scripts/gerar_spec.py").write_text("print(1)")
        g = lambda *a: subprocess.run(["git", *a], cwd=self.ws, env=self.env, capture_output=True, text=True)  # noqa
        g("add", "-A"); g("commit", "-qm", "skill de refinamento")
        out = self.m("skills", "sobreposicao").stdout
        self.assertIn("metarepo-refinamento + pipdocs", out, out)
        r = self.m("skills", "unir", "metarepo-refinamento", "pipdocs", "--nome", "metarepo-refinamento")
        self.assertIn("OK", r.stdout, r.stdout + r.stderr)
        base = self.ws / ".agents/skills/metarepo-refinamento"
        self.assertTrue((base / "references/pipdocs-original.md").exists())
        self.assertTrue((base / "references/etapa-1.md").exists())
        self.assertTrue((base / "scripts/gerar_spec.py").exists())
        self.assertFalse((self.ws / ".agents/skills/pipdocs").exists())
        agents_md = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("`pipdocs`", agents_md)
        self.assertIn("metarepo-refinamento", agents_md)
        v = self.m("skills", "validar")
        self.assertEqual(v.returncode, 1)
        self.assertIn("união de skills pendente", v.stdout)

    def test_18_economia_de_tokens(self):
        # comando verboso direto é bloqueado; via exec volta resumo + log
        b = {"tool_name": "Bash", "tool_input": {"command": "cd x && dotnet build -c Release"}}
        r = self.m("hook", "pre", entrada=json.dumps(b))
        self.assertEqual(r.returncode, 2)
        self.assertIn("metarepo exec", r.stderr)
        script = self.tmp / "verboso.py"
        script.write_text("import sys\nfor i in range(3000): print('linha', i)\nprint('error: deu ruim')\nsys.exit(1)\n")
        r = self.m("exec", "--", sys.executable, str(script))
        self.assertEqual(r.returncode, 1)
        self.assertLess(len(r.stdout.splitlines()), 45, r.stdout)
        self.assertIn("error: deu ruim", r.stdout)
        self.assertIn("log completo:", r.stdout)
        # leitura de arquivo grande sem trecho é bloqueada
        grande = self.tmp / "grande.cs"
        grande.write_text("\n".join(f"// {i}" for i in range(1000)))
        r = self.m("hook", "pre", entrada=json.dumps({"tool_name": "Read", "tool_input": {"file_path": str(grande)}}))
        self.assertEqual(r.returncode, 2)
        r = self.m("hook", "pre", entrada=json.dumps({"tool_name": "Read", "tool_input": {
            "file_path": str(grande), "offset": 100, "limit": 50}}))
        self.assertEqual(r.returncode, 0)
        # diff resumido da história
        out = self.m("diff", "pagamentos-api", "STRY-1").stdout
        self.assertIn("LEIAME.md", out)
        self.assertIn("patch completo:", out)
        # métricas
        met = self.m("metricas", "ver").stdout
        self.assertIn("exec", met)
        self.assertIn("graph-route", met)
        self.m("metricas", "fase", "DEM-1", "refino", "42000")
        self.assertIn("DEM-1/refino: 42000", self.m("metricas", "ver").stdout)
        # modelos dos subagentes e aviso de conteúdo dinâmico
        self.assertIn("model: haiku", (self.ws / ".claude/agents/curador.md").read_text())
        self.assertNotIn("model:", (self.ws / ".claude/agents/executor.md").read_text())
        agents = self.ws / "AGENTS.md"
        original = agents.read_text(encoding="utf-8")
        agents.write_text(original + "\nSprint atual: 2026-12-18\n", encoding="utf-8")
        self.assertIn("quebra o cache", self.m("contexto").stdout)
        agents.write_text(original, encoding="utf-8")

    def test_19_adotar_metarepo_existente(self):
        mr = self.tmp / "metarepo-empresa"
        (mr / ".claude/skills/metarepo-refinamento").mkdir(parents=True)
        (mr / ".claude/skills/metarepo-refinamento/SKILL.md").write_text(
            "---\nname: metarepo-refinamento\ndescription: Refina. Use quando refinar.\n---\n# r\n", encoding="utf-8")
        (mr / ".claude/settings.json").write_text('{"permissions": {"deny": ["WebSearch"]}}')
        (mr / "AGENTS.md").write_text("# Regras antigas\n- usar sempre o padrão X\n", encoding="utf-8")
        (mr / ".gitignore").write_text(".repos/\nnode_modules/\n")
        (mr / "scripts").mkdir()
        (mr / "scripts/meu.sh").write_text("echo oi")
        g = lambda *a: subprocess.run(["git", *a], cwd=mr, env=self.env, capture_output=True, text=True)  # noqa
        g("init", "-q", "-b", "main"); g("add", "-A"); g("commit", "-qm", "metarepo antigo")
        r = subprocess.run([sys.executable, str(KIT / "tools/run.py"), "adotar", str(mr), "--pipflow",
                            str(self.tmp / "remotos/pipflow.git"), "--pasta-skills", "skills"],
                           env={k: v for k, v in self.env.items() if k != "METAREPO_ROOT"}, capture_output=True, text=True)
        out = r.stdout + r.stderr
        self.assertIn("PRONTO", out, out)
        self.assertEqual(g("rev-parse", "--abbrev-ref", "HEAD").stdout.strip(), "unificacao")
        self.assertTrue((mr / ".agents/skills/metarepo-refinamento/SKILL.md").exists(), out)
        self.assertTrue((mr / ".agents/skills/pipdocs/SKILL.md").exists(), out)
        self.assertTrue((mr / ".agents/skills/metarepo-esteira/SKILL.md").exists())
        self.assertIn("padrão X", (mr / "docs/antigo/AGENTS.md").read_text(encoding="utf-8"))
        self.assertTrue((mr / "docs/antigo/claude-settings.json").exists())
        self.assertEqual((mr / "CLAUDE.md").read_text().strip(), "@AGENTS.md")
        self.assertTrue((mr / "scripts/meu.sh").exists())
        gi = (mr / ".gitignore").read_text()
        self.assertIn("node_modules/", gi); self.assertIn(".worktrees/", gi)
        self.assertNotIn(".claude/settings.json", g("ls-files").stdout)
        self.assertTrue((mr / ".claude/settings.json").exists())  # regenerado pelo setup
        self.assertTrue((mr / ".claude/skills/pipdocs/SKILL.md").exists())  # junction/link
        log = g("log", "--oneline").stdout
        self.assertIn("adota metarepo-kit", log); self.assertIn("unifica pipflow", log)
        self.assertEqual(g("status", "--porcelain").stdout.strip(), "")
        r2 = subprocess.run([sys.executable, str(KIT / "tools/run.py"), "adotar", str(mr)],
                            env={k: v for k, v in self.env.items() if k != "METAREPO_ROOT"}, capture_output=True, text=True)
        self.assertIn("PRONTO", r2.stdout, r2.stdout + r2.stderr)
        self.assertNotIn("PAROU", r2.stdout)
        self.assertIn("padrão X", (mr / "docs/antigo/AGENTS.md").read_text(encoding="utf-8"))

    def test_20_globais_duplicados(self):
        appdata = self.tmp / "appdata"
        (appdata / "devin/skills/metarepo-esteira").mkdir(parents=True)
        (appdata / "devin/agents").mkdir(parents=True)
        (appdata / "devin/agents/executor.md").write_text("x")
        (appdata / "devin/skills/outra-coisa").mkdir(parents=True)
        home = Path(self.env["HOME"]); home.mkdir(parents=True, exist_ok=True)
        (home / ".npmrc").write_text("registry=x\nstrict-ssl=false\n")
        env = {**self.env, "APPDATA": str(appdata)}
        run = lambda *a: subprocess.run([sys.executable, str(self.ws / "tools/run.py"), *a], cwd=self.ws, env=env,  # noqa
                                        capture_output=True, text=True).stdout
        out = run("globais")
        self.assertIn("2 cópia(s) global(is)", out, out)
        self.assertIn("strict-ssl=false", out)
        out = run("globais", "--limpar")
        self.assertIn("movidas para", out)
        self.assertFalse((appdata / "devin/skills/metarepo-esteira").exists())
        self.assertTrue((appdata / "devin/skills/outra-coisa").exists())
        (home / ".npmrc").unlink()

    def test_21_catalogo_e_pasta_worktrees(self):
        cat = self.ws / "catalog"
        (cat / "conciliacao-batch").mkdir(parents=True, exist_ok=True)
        (cat / "conciliacao-batch/main.tf").write_text(
            'data "aws_sqs_queue" "entrada" {\n  name = "pagamentos-criados"\n}\n'
            'resource "aws_s3_bucket" "relatorios" {\n  bucket = "conciliacao-relatorios"\n}\n')
        (cat / "conciliacao-batch/Dockerfile").write_text('FROM base\nENV TOPICO_SAIDA="pagamentos"\n')
        (cat / "conciliacao-batch/iupipes.yml").write_text(
            "app:\n  name: conciliacao-batch\n  owner: squad-x\ndeploy:\n  namespace: xv9-conciliacao\n"
            "  env:\n    - name: FILA\n      value: pagamentos-criados\n", encoding="utf-8")
        (cat / "notificacoes-lambda").mkdir(exist_ok=True)
        (cat / "notificacoes-lambda/iupipes.yml").write_text("app:\n  name: notificacoes\n  owner: squad-x\n")
        chaves = self.m("catalogo", "chaves", "*iupipes*").stdout
        self.assertIn("app.name", chaves, chaves)
        self.assertNotIn("xv9-conciliacao", chaves)  # só nomes, nunca valores
        local = self.ws / "metarepo.local.toml"
        base = local.read_text(encoding="utf-8") if local.exists() else ""
        local.write_text(base + '\n[catalogo.campos]\nservicos = "app.name"\ndono = "app.owner"\n', encoding="utf-8")
        out = self.m("catalogo").stdout
        self.assertIn("CATÁLOGO: 2 repo(s)", out, out)
        self.assertIn("servicos    em 2/2", out)
        b = self.m("graph", "build").stdout
        self.assertIn("só no catálogo", b, b)
        self.assertIn("relacionamento(s) inferidos", b)
        rota = self.m("graph", "route", "conciliação relatórios").stdout
        self.assertIn("conciliacao-batch", rota, rota)
        self.assertIn("NÃO CLONADO", rota)
        imp = self.m("graph", "impacto", "pagamentos-api").stdout
        self.assertIn("conciliacao-batch", imp, imp)
        self.assertIn("pagamentos-criados", imp)
        local.write_text(base, encoding="utf-8")
        local = self.ws / "metarepo.local.toml"
        original = local.read_text(encoding="utf-8") if local.exists() else ""
        local.write_text(original + '\n[workspace]\npasta_worktrees = ".wt"\n', encoding="utf-8")
        r = self.m("worktree", "criar", "notificacoes-lambda", "STRY-9")
        self.assertIn(".wt", r.stdout, r.stdout + r.stderr)
        self.assertTrue((self.ws / ".wt/STRY-9-notificacoes-lambda").exists())
        local.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
