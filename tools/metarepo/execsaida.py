"""metarepo exec: roda build/teste/terraform/docker e devolve só o que importa; o log completo vai para arquivo.

Um `dotnet build` ou `terraform plan` costuma despejar milhares de linhas no contexto. Aqui volta um resumo
de no máximo ~40 linhas: código de saída, contagens e as linhas de erro (deduplicadas).
"""
from __future__ import annotations

import datetime as dt
import re
import shlex
from pathlib import Path

from .util import IS_WINDOWS, gravar, rodar, tokens
from . import metricas

MAX_LINHAS = 40
RE_ERRO = re.compile(r"\b(error|erro|fail(ed|ure)?|exception|fatal|denied|not found|invalid|panic)\b", re.I)
RE_DOTNET_ERRO = re.compile(r"(error [A-Z]{2,}\d+:.*?)(?: \[[^\]]*\])?$")
RE_DOTNET_AVISO = re.compile(r"warning [A-Z]{2,}\d+:")
RE_TF_PLAN = re.compile(r"^Plan: .*|^No changes\..*|^Apply complete!.*|^Error: .*", re.M)
RE_TF_RECURSO = re.compile(r"^\s*# (\S+) (will be|must be) (.+)$", re.M)


def _dedup(linhas):
    vistos, out = set(), []
    for l in linhas:
        chave = re.sub(r"\d+", "#", l.strip())[:160]
        if chave and chave not in vistos:
            vistos.add(chave)
            out.append(l.rstrip())
    return out


def resumir(cmd: str, codigo: int, saida: str) -> list[str]:
    c = cmd.lower()
    linhas = saida.splitlines()
    res = []
    if "dotnet" in c and (" build" in c or " publish" in c or " restore" in c):
        erros = _dedup(m.group(1) for l in linhas if (m := RE_DOTNET_ERRO.search(l.strip())))
        avisos = sum(1 for l in linhas if RE_DOTNET_AVISO.search(l))
        res.append(f"build: {len(erros)} erro(s) distintos, {avisos} aviso(s)")
        res += erros[:25]
    elif "dotnet" in c and " test" in c:
        resumo = [l.strip() for l in linhas if re.search(r"(Passed!|Failed!|Aprovado!|Com falha!|Total tests|Total de testes)", l)]
        falhas = _dedup(l.strip() for l in linhas if re.match(r"\s*(Failed|Com falha)\s+\S", l))
        res += resumo[-5:] or ["(sem linha de resumo do dotnet test)"]
        if falhas:
            res.append(f"{len(falhas)} teste(s) com falha:")
            res += falhas[:15]
            msgs = _dedup(l.strip() for l in linhas if re.search(r"(Assert\.|Expected|Esperado|Actual|Exception)", l))
            res += msgs[:10]
    elif "terraform" in c:
        res += _dedup(f"{m.group(1)} {m.group(2)} {m.group(3)}" for m in RE_TF_RECURSO.finditer(saida))[:25]
        res += _dedup(RE_TF_PLAN.findall(saida))[:10]
    if not res or codigo != 0:
        extra = _dedup(l for l in linhas if RE_ERRO.search(l))
        if extra:
            res += ["linhas de erro:"] + extra[:20]
        if not extra or not res:
            res += ["últimas linhas:"] + [l.rstrip() for l in linhas[-12:]]
    return res[:MAX_LINHAS]


def executar(cfg, comando: list[str], cwd: Path | None = None, timeout: int = 3600) -> tuple[int, list[str]]:
    cmd_txt = " ".join(comando)
    cwd = cwd or Path.cwd()
    carimbo = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", cmd_txt.lower())[:40].strip("-")
    log = Path(cfg["_root"]) / ".metarepo" / "logs" / f"{carimbo}-{slug}.log"
    alvo = comando if len(comando) > 1 or IS_WINDOWS else shlex.split(comando[0])
    r = rodar(alvo, cwd=cwd, timeout=timeout)
    bruto = (r.stdout or "") + ("\n" + r.stderr if r.stderr else "")
    gravar(log, f"$ {cmd_txt}\n(cwd {cwd})\n(exit {r.returncode})\n\n{bruto}")
    res = [f"{'OK  ' if r.returncode == 0 else 'FAIL'} exit {r.returncode}: {cmd_txt}"]
    res += resumir(cmd_txt, r.returncode, bruto)
    res.append(f"log completo: {log.relative_to(cfg['_root']).as_posix()} ({len(bruto.splitlines())} linhas)")
    metricas.registrar(cfg, "exec", tokens("\n".join(res)), tokens(bruto), detalhe=cmd_txt[:80])
    return r.returncode, res
