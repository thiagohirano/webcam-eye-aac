## Resumo / Summary
Descreva o que foi alterado e por quê.

## Checklist
- [ ] Mantém execução 100% offline (nenhuma chamada de rede durante o uso).
- [ ] Código específico de SO isolado em `app/platform_utils.py`.
- [ ] Nenhum dado pessoal, gravação, log, `data/` ou caminho local absoluto incluído.
- [ ] `pytest -v` passa localmente (incluindo paridade de locales e QML sem avisos).
- [ ] `python -m app.main --check --json` retorna saída limpa (`qml_ok: true`).
