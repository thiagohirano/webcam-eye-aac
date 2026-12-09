# Contribuindo com o Olhar AAC

Obrigado pelo interesse em ajudar a tornar a comunicação por olhar gratuita, offline e acessível para mais pessoas!

---

## Formas de contribuir (técnicas e não-técnicas)

- **Perfis de frases e vocabulário:** sugestões de cartões para diferentes contextos clínicos (UTI, ELA, AVC, fonoaudiologia, pediatria, uso doméstico).
- **Internacionalização (i18n):** revisão das traduções existentes (`pt_BR`, `en_US`, `es_ES`) e adição de novos idiomas (francês, alemão, italiano, etc.) com alfabetos e dicionários preditivos.
- **Testes em diferentes sistemas e webcams:** relatos de uso no Windows, macOS e Linux, com óculos, iluminação fraca ou câmeras USB.
- **Melhorias no rastreamento ocular e UX:** redução de falsos positivos, novos modos de varredura, acessibilidade visual e empacotamento de instaladores (`.exe`, `.dmg`, `.AppImage`).

---

## Ambiente de desenvolvimento

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m app.download_models
```

### Rodando os testes

```bash
pytest -v
# ou sem pytest:
python -m unittest discover -s tests -v
```

---

## Diretrizes para Pull Requests

1. **Mantenha o app 100% offline em tempo de execução** — nenhuma chamada de rede deve ser exigida após o download inicial dos modelos.
2. **Preserve a compatibilidade multiplataforma** — qualquer lógica dependente de SO (áudio, câmera, energia, bateria) deve ficar encapsulada em `app/platform_utils.py`.
3. **Privacidade em primeiro lugar** — nunca inclua gravações, sessões, fotos, nomes reais de pacientes ou caminhos locais absolutos nos commits.
4. **Cobertura de testes** — adicione ou atualize testes em `tests/` ao alterar `aac_logic.py`, `eye_tracker.py`, `tts_engine.py` ou `platform_utils.py`.
5. **Acessibilidade real** — prefira alvos grandes, alto contraste, linguagem clara e baixa carga cognitiva para quem está usando o app em situação de fadiga ou internação.

---

## Reportando problemas

Ao abrir uma issue, informe se possível:
- Sistema operacional e versão (Linux / macOS / Windows)
- Versão do Python
- Modelo de webcam (integrada ou USB)
- Passos para reproduzir e, se houver, trecho relevante de `logs/olhar.log` (sem dados pessoais)
