"""Métricas de contexto: quanto cada comando devolveu ao agente e quanto foi economizado.

Registro em .metarepo/metricas.jsonl (local, fora do git). `metarepo metricas` resume por tipo e por demanda.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path


def _arq(cfg) -> Path:
    p = Path(cfg["_root"]) / ".metarepo" / "metricas.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def registrar(cfg, tipo: str, devolvido: int, bruto: int | None = None, detalhe: str = "", ident: str | None = None):
    try:
        reg = {"em": dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "tokens": devolvido,
               "bruto": bruto, "detalhe": detalhe, "id": ident or os.environ.get("METAREPO_DEMANDA")}
        with _arq(cfg).open("a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    except OSError:
        pass  # métrica nunca quebra o fluxo


def resumo(cfg, ident: str | None = None) -> list[str]:
    p = _arq(cfg)
    if not p.exists():
        return ["sem métricas ainda"]
    regs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    if ident:
        regs = [r for r in regs if r.get("id") == ident]
    por = defaultdict(lambda: {"n": 0, "tokens": 0, "bruto": 0})
    for r in regs:
        d = por[r["tipo"]]
        d["n"] += 1
        d["tokens"] += r.get("tokens") or 0
        d["bruto"] += r.get("bruto") or r.get("tokens") or 0
    linhas = [f"MÉTRICAS{' de ' + ident if ident else ''} — tokens devolvidos aos agentes (estimativa)",
              f"{'tipo':<14}{'chamadas':>9}{'devolvido':>11}{'sem filtro':>12}{'economia':>10}"]
    tot_d = tot_b = 0
    for tipo, d in sorted(por.items(), key=lambda x: -x[1]["tokens"]):
        eco = 1 - d["tokens"] / d["bruto"] if d["bruto"] else 0
        linhas.append(f"{tipo:<14}{d['n']:>9}{d['tokens']:>11}{d['bruto']:>12}{eco:>9.0%}")
        tot_d += d["tokens"]
        tot_b += d["bruto"]
    linhas.append(f"{'TOTAL':<14}{len(regs):>9}{tot_d:>11}{tot_b:>12}{(1 - tot_d / tot_b if tot_b else 0):>9.0%}")
    fases = [r for r in regs if r["tipo"] == "fase"]
    if fases:
        linhas.append("fases registradas (/cost do agente):")
        linhas += [f"  {r['detalhe']}: {r['tokens']} tokens" for r in fases]
    return linhas
