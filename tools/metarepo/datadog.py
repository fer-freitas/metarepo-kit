"""Consultas ao Datadog já agregadas: em vez de milhares de linhas de log, ~20 linhas (erro + contagem + exemplo).

Credenciais: variáveis de ambiente DD_API_KEY e DD_APP_KEY (nunca no metarepo.toml), site em [datadog] site.
O proxy corporativo é respeitado (HTTPS_PROXY). O MCP do Datadog fica como reserva.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from collections import Counter

RE_VARIAVEL = re.compile(
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\b\d{3,}\b|0x[0-9a-f]+|'[^']{1,60}'|\"[^\"]{1,60}\")",
    re.I)


def normalizar(msg: str) -> str:
    """Agrupa mensagens iguais que só mudam ids, números e valores entre aspas."""
    primeira = (msg or "").strip().splitlines()[0] if msg else ""
    return RE_VARIAVEL.sub("<x>", primeira)[:200]


def agregar(eventos: list[dict], top: int = 10) -> list[str]:
    grupos: dict[str, dict] = {}
    cont = Counter()
    for e in eventos:
        a = e.get("attributes", e)
        msg = a.get("message") or ""
        k = normalizar(msg)
        cont[k] += 1
        g = grupos.setdefault(k, {"primeiro": a.get("timestamp"), "ultimo": a.get("timestamp"),
                                  "exemplo": msg.strip()[:300], "servicos": set()})
        ts = a.get("timestamp")
        if ts:
            g["primeiro"] = min(g["primeiro"] or ts, ts)
            g["ultimo"] = max(g["ultimo"] or ts, ts)
        if a.get("service"):
            g["servicos"].add(a["service"])
    linhas = [f"{len(eventos)} evento(s), {len(cont)} padrão(ões) distintos"]
    for k, n in cont.most_common(top):
        g = grupos[k]
        linhas.append(f"×{n:<5} {k}")
        linhas.append(f"       {g['primeiro']} → {g['ultimo']} | {', '.join(sorted(g['servicos'])) or '-'}")
        if g["exemplo"] and g["exemplo"] != k:
            linhas.append(f"       ex.: {g['exemplo'][:200]}")
    return linhas


def _req(cfg, metodo, caminho, corpo=None):
    api, app = os.environ.get("DD_API_KEY"), os.environ.get("DD_APP_KEY")
    if not api or not app:
        raise SystemExit("defina DD_API_KEY e DD_APP_KEY no ambiente (não no metarepo.toml)")
    site = cfg.get("datadog", {}).get("site", "datadoghq.com")
    req = urllib.request.Request(f"https://api.{site}{caminho}", method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"DD-API-KEY": api, "DD-APPLICATION-KEY": app,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def logs(cfg, servico: str, desde: str = "30m", status: str = "error", consulta: str = "", top: int = 10) -> list[str]:
    q = " ".join(x for x in [f"service:{servico}" if servico else "", f"status:{status}" if status else "", consulta] if x)
    maximo = int(cfg.get("datadog", {}).get("max_eventos", 5000))
    eventos, cursor = [], None
    while len(eventos) < maximo:
        corpo = {"filter": {"query": q, "from": f"now-{desde}", "to": "now"}, "page": {"limit": 1000},
                 "sort": "-timestamp"}
        if cursor:
            corpo["page"]["cursor"] = cursor
        r = _req(cfg, "POST", "/api/v2/logs/events/search", corpo)
        eventos += r.get("data", [])
        cursor = ((r.get("meta") or {}).get("page") or {}).get("after")
        if not cursor:
            break
    return [f"LOGS {q} (últimos {desde})"] + agregar(eventos, top)


def monitor(cfg, alvo: str) -> list[str]:
    if alvo.isdigit():
        ms = [_req(cfg, "GET", f"/api/v1/monitor/{alvo}")]
    else:
        from urllib.parse import quote
        ms = _req(cfg, "GET", f"/api/v1/monitor?name={quote(alvo)}")[:5]
    linhas = []
    for m in ms:
        linhas.append(f"MONITOR {m.get('id')} [{m.get('overall_state')}] {m.get('name')}")
        linhas.append(f"  query: {str(m.get('query'))[:200]}")
        if m.get("overall_state_modified"):
            linhas.append(f"  estado desde: {m['overall_state_modified']}")
    return linhas or [f"nenhum monitor para '{alvo}'"]
