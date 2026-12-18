# Atualização: `--previa` no checkpoint e bloqueio de git destrutivo

Para quem já adotou o kit e não consegue copiar arquivos para o ambiente interno:
cole o bloco abaixo no agente (Claude Code ou Devin), dentro do metarepo. Ele aplica as alterações.

Fica de fora: `metarepo globais`, correções do `adotar`/`unificar` (só servem antes da adoção) e a pasta `examples/`.

```
Aplique estas 3 alterações no motor do metarepo (tools/metarepo/). Não mude mais nada.

1) tools/metarepo/hooks.py — na lista REGRAS_BASH, logo depois da linha do "terraform destroy é proibido para agentes.", acrescente:

    (re.compile(r"\bgit\s+(reset\s+--hard|clean\s+-\w*f|branch\s+-D|checkout\s+(-f|--force)\b|restore\s+(--\s+)?\.(\s|$)|"
                r"stash\s+(drop|clear)|push\s+.*(--force|-f\b))"),
     "comando git destrutivo (perde trabalho sem volta). Se for mesmo necessário, peça ao usuário para rodar."),

2) tools/metarepo/esteira.py — logo ANTES de "def criar_historias(", acrescente a função:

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
    for c in [c for c in e["chamados"] if c.get("historias")]:
        l.append(f"bloqueio: chamado {c.get('id') or c['descricao']} → {', '.join(c['historias'])}")
    if e["premissas"]:
        l.append("premissas: " + "; ".join(p["texto"] for p in e["premissas"]))
    if e["decisoes"]:
        l.append("decisões tomadas sem perguntar: " + "; ".join(d["texto"] for d in e["decisoes"]))
    l.append("Com o 'sim' do usuário: metarepo esteira historias <id> --plano <arquivo> --impactados <repos>")
    return l

   E em criar_historias:
   - troque a assinatura por: def criar_historias(cfg, ident: str, plano: dict, impactados: list[str], so_previa: bool = False) -> list[str]:
   - logo depois do bloco "if erros: return [...GATE HISTÓRIAS REPROVADO...]", acrescente:
    if so_previa:
        return previa(cfg, e, plano)

3) tools/metarepo/cli.py
   - depois da linha  x.add_argument("--impactados", default="")  que vem logo abaixo de  x = g.add_parser("historias")  acrescente:
    x.add_argument("--previa", action="store_true", help="valida e mostra o que será gravado, sem gravar")
   - troque  linhas = e.criar_historias(cfg, a.id, plano, _lista(a.impactados))
     por     linhas = e.criar_historias(cfg, a.id, plano, _lista(a.impactados), a.previa)

Depois, confira:
- metarepo hook pre com {"tool_name":"Bash","tool_input":{"command":"git reset --hard"}} deve sair com código 2;
- com "git checkout -b x" deve sair com código 0;
- metarepo esteira historias --help deve listar --previa.
Rode python -m unittest tests.test_unidades e faça um commit: "motor: --previa no checkpoint e bloqueio de git destrutivo".
```
