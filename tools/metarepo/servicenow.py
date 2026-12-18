"""Adaptador para a skill metarepo-servicenow (que já fala com o ServiceNow/iuclick por script).

Contrato: <comando> <acao> --json <arquivo>  → imprime JSON no stdout com pelo menos {"id": "..."}.
Ações: criar-feature, criar-historia, atualizar-historia, comentar, abrir-chamado, consultar.
Sem comando configurado: modo rascunho — grava o payload em .metarepo/outbox e devolve id PENDENTE-n.
"""
from __future__ import annotations

import json
import shlex
from pathlib import Path

from .util import gravar_json, rodar

ACOES = {"criar-feature", "criar-historia", "atualizar-historia", "comentar", "abrir-chamado", "consultar"}


def chamar(cfg, acao: str, payload: dict) -> dict:
    if acao not in ACOES:
        raise SystemExit(f"ação inválida: {acao}")
    root = Path(cfg["_root"])
    outbox = root / ".metarepo" / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    n = len(list(outbox.glob("*.json"))) + 1
    arq = outbox / f"{n:04d}-{acao}.json"
    gravar_json(arq, payload)
    comando = cfg.get("servicenow", {}).get("comando", "").strip()
    if not comando:
        return {"id": f"PENDENTE-{n}", "rascunho": True, "arquivo": str(arq.relative_to(root))}
    partes = shlex.split(comando, posix=True) + [acao, "--json", str(arq)]
    r = rodar(partes, cwd=root, timeout=300)
    if r.returncode != 0:
        raise SystemExit(f"servicenow {acao} falhou: {r.stderr[-600:]}")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        raise SystemExit(f"servicenow {acao}: saída não é JSON: {r.stdout[-300:]}")
