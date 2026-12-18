"""metarepo run: sobe o serviço localmente com as dependências tiradas do grafo.

perfil mock: Postgres (mesma versão do RDS) + LocalStack (SQS/SNS/S3/Lambda criados a partir
             do Terraform do repo) + WireMock para serviços externos.
perfil dev : só o serviço local, usando as dependências reais da conta de dev (aws-login).
"""
from __future__ import annotations

import os
import re
import time
import urllib.request
import zipfile
from pathlib import Path

from . import config, graph
from .util import IS_WINDOWS, gravar, rodar, tem, yaml

RE_ATTR = lambda nome: re.compile(rf'^\s*{nome}\s*=\s*"?([^"\n]+)"?', re.M)  # noqa: E731


def _attr(corpo: str, nome: str) -> str | None:
    m = RE_ATTR(nome).search(corpo)
    return m.group(1).strip() if m else None


def _ref_nome(valor: str | None, por_ref: dict) -> str | None:
    """aws_sqs_queue.pedidos.arn -> nome real da fila."""
    if not valor:
        return None
    m = re.match(r"(aws_\w+)\.([\w-]+)\.", valor)
    return por_ref.get(f"{m.group(1)}.{m.group(2)}") if m else valor


def script_localstack(infra: list[dict], pasta_lambdas: str = "/lambdas") -> tuple[str, list[dict]]:
    por_ref = {i["id"]: i["nome"] for i in infra}
    l = ["#!/bin/bash", "set -e", "# gerado por metarepo run — recursos lidos do Terraform do repo"]
    lambdas = []
    for i in infra:
        r, c, n = i["extra"]["recurso"], i["corpo"], i["nome"]
        if r == "aws_sqs_queue":
            attrs = []
            if "fifo_queue" in c and "true" in (_attr(c, "fifo_queue") or ""):
                attrs.append("FifoQueue=true")
            vis = _attr(c, "visibility_timeout_seconds")
            if vis and vis.isdigit():
                attrs.append(f"VisibilityTimeout={vis}")
            l.append(f"awslocal sqs create-queue --queue-name {n}" +
                     (f" --attributes {','.join(attrs)}" if attrs else ""))
    for i in infra:
        r, c, n = i["extra"]["recurso"], i["corpo"], i["nome"]
        if r == "aws_sns_topic":
            l.append(f"awslocal sns create-topic --name {n}")
        elif r == "aws_s3_bucket":
            l.append(f"awslocal s3 mb s3://{n}")
    for i in infra:
        r, c = i["extra"]["recurso"], i["corpo"]
        if r == "aws_sqs_queue" and "redrive_policy" in c:
            dlq = re.search(r"deadLetterTargetArn\s*=\s*(aws_sqs_queue\.[\w-]+)\.arn", c)
            mx = re.search(r"maxReceiveCount\s*=\s*(\d+)", c)
            if dlq:
                alvo = por_ref.get(dlq.group(1))
                l.append(f"awslocal sqs set-queue-attributes --queue-url "
                         f"http://localhost:4566/000000000000/{i['nome']} --attributes "
                         f"'{{\"RedrivePolicy\":\"{{\\\"deadLetterTargetArn\\\":\\\"arn:aws:sqs:us-east-1:000000000000:{alvo}\\\",\\\"maxReceiveCount\\\":\\\"{mx.group(1) if mx else 3}\\\"}}\"}}'")
        if r == "aws_sns_topic_subscription":
            topico = _ref_nome(_attr(c, "topic_arn"), por_ref)
            fila = _ref_nome(_attr(c, "endpoint"), por_ref)
            if topico and fila and (_attr(c, "protocol") or "sqs") == "sqs":
                l.append(f"awslocal sns subscribe --topic-arn arn:aws:sns:us-east-1:000000000000:{topico} "
                         f"--protocol sqs --notification-endpoint arn:aws:sqs:us-east-1:000000000000:{fila}"
                         + (" --attributes RawMessageDelivery=true" if "raw_message_delivery" in c and "true" in c else ""))
    for i in infra:
        r, c, n = i["extra"]["recurso"], i["corpo"], i["nome"]
        if r == "aws_lambda_function":
            handler, runtime = _attr(c, "handler"), _attr(c, "runtime") or "dotnet8"
            lambdas.append({"nome": n, "handler": handler, "runtime": runtime})
            l.append(f"awslocal lambda create-function --function-name {n} --runtime {runtime} "
                     f"--handler '{handler}' --role arn:aws:iam::000000000000:role/local "
                     f"--zip-file fileb://{pasta_lambdas}/{n}.zip --timeout 60")
            l.append(f"awslocal lambda wait function-active-v2 --function-name {n}")
    for i in infra:
        r, c = i["extra"]["recurso"], i["corpo"]
        if r == "aws_lambda_event_source_mapping":
            fila = _ref_nome(_attr(c, "event_source_arn"), por_ref)
            fn = _ref_nome(_attr(c, "function_name"), por_ref)
            if fila and fn:
                l.append(f"awslocal lambda create-event-source-mapping --function-name {fn} "
                         f"--event-source-arn arn:aws:sqs:us-east-1:000000000000:{fila} --batch-size 10")
    l.append('echo "metarepo: recursos locais criados"')
    return "\n".join(l) + "\n", lambdas


def _porta_dockerfile(pasta: Path) -> int:
    df = next(iter(sorted(pasta.rglob("Dockerfile"))), None)
    if df:
        m = re.search(r"^EXPOSE\s+(\d+)", df.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            return int(m.group(1))
    return 8080


def _env_app(cfg, d: dict, perfil: str, nomes_filas: set[str]) -> dict:
    run = cfg.get("run", {})
    env = {"ASPNETCORE_ENVIRONMENT": run.get("ambiente_aspnet", "Local"), "DOTNET_ENVIRONMENT": "Local"}
    if perfil == "mock":
        env.update({"AWS_ENDPOINT_URL": "http://localstack:4566", "AWS_ACCESS_KEY_ID": "test",
                    "AWS_SECRET_ACCESS_KEY": "test", "AWS_REGION": "us-east-1", "AWS_DEFAULT_REGION": "us-east-1"})
        if d["tem_banco"]:
            env[run.get("chave_conexao", "ConnectionStrings__Default")] = (
                "Host=postgres;Port=5432;Database=app;Username=app;Password=app")
        # troca nomes/URLs de filas da configuração pelas filas do LocalStack
        for arq, chaves in d["configs"].items():
            for k, v in chaves.items():
                if isinstance(v, str):
                    for fila in nomes_filas:
                        if fila and fila in v:
                            env[k.replace(":", "__")] = (v if not v.startswith("http") else
                                                         f"http://localstack:4566/000000000000/{fila}")
        for k, v in run.get("env_extra", {}).items():
            env[k] = v
    else:
        amb = cfg["ambientes"].get("dev", {})
        env.update({"AWS_PROFILE": amb.get("perfil_aws", ""), "AWS_REGION": amb.get("regiao", "sa-east-1")})
    return env


def empacotar_lambdas(pasta: Path, destino: Path, lambdas: list[dict]) -> list[str]:
    linhas = []
    destino.mkdir(parents=True, exist_ok=True)
    for lb in lambdas:
        assembly = (lb.get("handler") or "").split("::")[0]
        proj = next((p for p in pasta.rglob("*.csproj") if p.stem == assembly), None) or \
            next((p for p in pasta.rglob("*.csproj") if "test" not in p.stem.lower()), None)
        if not proj:
            linhas.append(f"AVISO lambda {lb['nome']}: projeto não encontrado")
            continue
        saida = destino / f"{lb['nome']}-publish"
        r = rodar(["dotnet", "publish", str(proj), "-c", "Release", "-o", str(saida)], timeout=900)
        if r.returncode != 0:
            linhas.append(f"ERRO  lambda {lb['nome']}: publish falhou\n{r.stdout[-800:]}")
            continue
        with zipfile.ZipFile(destino / f"{lb['nome']}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in saida.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(saida))
        linhas.append(f"OK    lambda {lb['nome']} empacotada")
    return linhas


def gerar(cfg, repo: str, perfil: str = "mock", pasta: Path | None = None) -> tuple[Path, list[str], dict]:
    pasta = pasta or config.pasta_repo(cfg, repo)
    d = graph.deps(cfg, repo)
    run = cfg.get("run", {})
    base = Path(cfg["_root"]) / ".metarepo" / "run" / repo
    base.mkdir(parents=True, exist_ok=True)
    infra = d["infra"]
    filas = {i["nome"] for i in infra if i["tipo"] == "fila"}
    script, lambdas = script_localstack(infra)
    porta = _porta_dockerfile(pasta)
    servicos: dict = {}
    if perfil == "mock":
        if d["tem_banco"]:
            servicos["postgres"] = {
                "image": f"postgres:{cfg['versoes'].get('postgres', '16')}-alpine",
                "environment": {"POSTGRES_DB": "app", "POSTGRES_USER": "app", "POSTGRES_PASSWORD": "app"},
                "ports": [f"{run.get('porta_postgres', 5432)}:5432"],
                "healthcheck": {"test": ["CMD-SHELL", "pg_isready -U app"], "interval": "3s", "retries": 30}}
            seed = pasta / run.get("seed", "db/seed")
            if seed.exists():
                servicos["postgres"]["volumes"] = [f"{seed.resolve().as_posix()}:/docker-entrypoint-initdb.d:ro"]
        if infra:
            gravar(base / "localstack-init.sh", script)
            vols = [f"{(base / 'localstack-init.sh').resolve().as_posix()}:/etc/localstack/init/ready.d/init.sh"]
            if lambdas:
                vols += [f"{(base / 'lambdas').resolve().as_posix()}:/lambdas:ro",
                         "//var/run/docker.sock:/var/run/docker.sock" if IS_WINDOWS
                         else "/var/run/docker.sock:/var/run/docker.sock"]
            servicos["localstack"] = {
                "image": run.get("localstack_imagem", "localstack/localstack:3.8"),
                "environment": {"SERVICES": "sqs,sns,s3" + (",lambda" if lambdas else ""), "AWS_DEFAULT_REGION": "us-east-1"},
                "ports": ["4566:4566"], "volumes": vols,
                "healthcheck": {"test": ["CMD-SHELL", "awslocal sqs list-queues >/dev/null 2>&1"],
                                "interval": "3s", "retries": 40}}
        mocks = pasta / run.get("wiremock", "wiremock")
        if mocks.exists():
            servicos["wiremock"] = {"image": "wiremock/wiremock:3.9.1", "ports": ["8089:8080"],
                                    "volumes": [f"{mocks.resolve().as_posix()}:/home/wiremock:ro"]}
    env = _env_app(cfg, d, perfil, filas)
    dockerfile = next(iter(sorted(pasta.rglob("Dockerfile"))), None)
    tipo = config.repo(cfg, repo).get("tipo", "servico")
    if dockerfile and tipo != "lambda":
        app = {"build": {"context": pasta.resolve().as_posix(),
                         "dockerfile": dockerfile.relative_to(pasta).as_posix()},
               "environment": env, "ports": [f"{run.get('porta_app', 5000)}:{porta}"],
               "depends_on": {s: {"condition": "service_healthy"} for s in servicos if s != "wiremock"}}
        if perfil == "dev":
            home = Path.home().as_posix()
            app["volumes"] = [f"{home}/.aws:/root/.aws:ro"]
        servicos["app"] = app
    compose = {"name": f"metarepo-{repo}", "services": servicos}
    gravar(base / "docker-compose.yml", yaml.safe_dump(compose, sort_keys=False, allow_unicode=True))
    gravar(base / "local.env", "\n".join(f"{k}={v}".replace("localstack:4566", "localhost:4566")
                                          .replace("Host=postgres", "Host=localhost") for k, v in env.items()) + "\n")
    info = {"porta_app": run.get("porta_app", 5000), "tem_app": "app" in servicos, "lambdas": lambdas,
            "servicos": list(servicos)}
    resumo = [f"compose  {base.relative_to(cfg['_root'])}/docker-compose.yml ({', '.join(servicos) or 'vazio'})",
              f"recursos {len(filas)} fila(s), {sum(1 for i in infra if i['tipo'] == 'topico')} tópico(s), "
              f"{sum(1 for i in infra if i['tipo'] == 'bucket')} bucket(s), {len(lambdas)} lambda(s)"]
    if not info["tem_app"] and tipo != "lambda":
        resumo.append(f"app      sem Dockerfile: rode com variáveis de {base.relative_to(cfg['_root'])}/local.env "
                      f"(dotnet watch run)")
    return base, resumo, info


def subir(cfg, repo: str, perfil: str = "mock", pasta: Path | None = None, smoke: bool = True) -> list[str]:
    if not tem("docker"):
        return ["ERRO docker não encontrado. Abra o Docker Desktop."]
    if rodar(["docker", "info"], timeout=30).returncode != 0:
        return ["ERRO Docker Desktop não está rodando."]
    pasta = pasta or config.pasta_repo(cfg, repo)
    base, linhas, info = gerar(cfg, repo, perfil, pasta)
    if info["lambdas"]:
        linhas += empacotar_lambdas(pasta, base / "lambdas", info["lambdas"])
    r = rodar(["docker", "compose", "-f", str(base / "docker-compose.yml"), "up", "-d", "--build", "--wait"],
              timeout=1800)
    if r.returncode != 0:
        return linhas + ["ERRO docker compose up falhou:", r.stderr[-1500:]]
    linhas.append("OK    dependências no ar")
    if info["tem_app"]:
        url = f"http://localhost:{info['porta_app']}{cfg.get('run', {}).get('health_path', '/health')}"
        for _ in range(40):
            try:
                with urllib.request.urlopen(url, timeout=3) as resp:
                    if resp.status < 500:
                        linhas.append(f"OK    app no ar em http://localhost:{info['porta_app']} (health {resp.status})")
                        break
            except Exception:
                time.sleep(3)
        else:
            linhas.append(f"FALHA health check {url} não respondeu")
    sm = cfg.get("run", {}).get("smoke", {}).get(repo)
    if smoke and sm:
        r = rodar(sm, cwd=pasta, timeout=600)
        linhas.append(("OK    smoke test" if r.returncode == 0 else "FALHA smoke test\n" + (r.stdout + r.stderr)[-800:]))
    linhas.append(f"Para derrubar: metarepo down {repo}")
    return linhas


def descer(cfg, repo: str) -> list[str]:
    base = Path(cfg["_root"]) / ".metarepo" / "run" / repo
    f = base / "docker-compose.yml"
    if not f.exists():
        return [f"nada rodando para {repo}"]
    r = rodar(["docker", "compose", "-f", str(f), "down", "-v"], timeout=300)
    return [f"OK    {repo} derrubado" if r.returncode == 0 else f"ERRO {r.stderr[-500:]}"]
