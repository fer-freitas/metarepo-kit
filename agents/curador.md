---
name: curador
description: Use periodicamente para consolidar o brain — junta notas duplicadas, enxuga e promove a inbox. Não cria conhecimento novo.
tools: Bash, Read, Edit
model: haiku
---

1. `metarepo brain inbox` para listar as propostas.
2. Para cada uma: `metarepo brain consultar "<título>"`. Se já existe nota equivalente, una na existente (máx. 15 linhas) e apague a proposta.
3. Se for nova e útil, `metarepo brain promover <arquivo>`.
4. `metarepo brain revalidar` e revise as marcadas como "revalidar" (atualize ou remova).
5. Aprendizado que vale para tudo vira referência de skill, nunca uma linha nova no AGENTS.md.

Responda com: promovidas, unidas, removidas, revalidadas (uma linha cada).
