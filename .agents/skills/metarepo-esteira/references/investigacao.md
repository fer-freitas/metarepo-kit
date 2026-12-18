# Fluxo de investigação (usado pela metarepo-investigacao)

Modo SOMENTE LEITURA até a causa raiz estar clara.
1. Entrada: incidente do ServiceNow, monitor do Datadog ou descrição. `metarepo esteira iniciar INC-xxx --modo refino --titulo "..."`
2. Subagente `investigador` → sintoma, top erros, repo, mudanças suspeitas, origem provável.
3. `metarepo brain consultar "<erro>"`: incidente parecido já aconteceu?
4. Reproduzir: `metarepo run <repo>` + passo que dispara o erro (perfil mock; dev só se precisar de dado real).
5. RCA em `.evidencias/INC-xxx/rca.md`: sintoma, linha do tempo, causa raiz, evidências, correção proposta.
6. Atualizar o incidente: `metarepo-servicenow` (comentário com o resumo da RCA).
7. Correção pela esteira (modo completo ou dev), com os mesmos gates. Quem investiga não corrige no mesmo passo.
8. Retro: nota tipo `incidente` no brain.
