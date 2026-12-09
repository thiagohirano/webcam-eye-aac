# Olhar AAC

**Comunicador assistivo (CAA / AAC) controlado pelos olhos usando apenas uma webcam comum — 100% offline, multi-idioma, gratuito e open source.**

Criado por **Thiago Hirano** para ajudar uma pessoa com síndrome de Guillain-Barré que só consegue mexer os olhos. O objetivo é oferecer uma forma simples, gratuita e privada de comunicação no leito hospitalar ou em casa sem depender de hardware dedicado de eye-tracking.

> **English summary:** *Olhar AAC* is a free, open-source, 100% offline webcam eye-gaze Augmentative and Alternative Communication (AAC) desktop app created by **Thiago Hirano** to help a person with Guillain-Barré syndrome who can only move their eyes. Built for bedside hospital care (ICU, Guillain-Barré, ALS, tracheostomy, stroke) and everyday home use, it runs on **Linux, macOS, and Windows** with only a standard webcam, supporting **Portuguese, English, Spanish, and pluggable JSON locales**, offline neural voices (Canora / Piper + OS fallback), low-light night boost, 3D head-pose compensation, quick 3-second center recalibration, and a low-fatigue binary-split interface.

---

## Principais recursos / Key features

- **Apenas uma webcam comum** — não exige hardware dedicado caro de eye-tracking.
- **100% offline e privado** — após baixar os modelos uma única vez (direto pela interface ou CLI), nenhum vídeo, áudio ou frase sai do computador.
- **Multiplataforma (Linux, macOS e Windows)** — interface nativa em Qt6/QML com reprodução local de voz e scripts de instalação simplificados (`install.sh` / `install.bat`).
- **Multi-idioma plugável** — pronto em **Português (BR)**, **English** e **Español**, com teclado alfabético, previsão de palavras, frases e vozes neurais por idioma. Qualquer pessoa pode adicionar um novo idioma criando apenas 1 arquivo JSON em `locales/`.
- **Baixa fadiga ocular** — modo **Metades** (escolha binária Esquerda / Direita / Cima), teclado alfabético A–Z com previsão de palavras, pausador inteligente para piscadas naturais, modo **Dia Cansado** em 1 clique e **Repetir última frase** pelo olhar.
- **Pronto para ambiente hospitalar** — assistente de primeira execução (onboarding), modo noite automático (CLAHE), compensação 3D da cabeça, **recalibração rápida do centro em 3s (`Z`)**, tela de descanso escura (`P`), alerta sonoro de ajuda, aviso de bateria baixa e indicador de rosto fora do enquadramento.
- **Vozes e frases personalizáveis** — vozes neurais offline (Canora *Beatriz*/*Rafael* + Piper multi-idioma), controle de velocidade da fala (`0.70x`–`1.40x`), presets (*UTI / Traqueostomia*, *Hospital Geral*, *Casa / Dia a Dia*) e gerenciador completo para adicionar, editar, apagar, exportar e importar frases em JSON.

---

## Aviso importante (Disclaimer)

O **Olhar AAC** é uma ferramenta assistiva de comunicação (CAA / AAC) de código aberto. **Ele não é um dispositivo médico certificado** e **não substitui** campainha de chamada hospitalar, monitores de sinais vitais ou protocolos clínicos de emergência.

---

## Instalação rápida / Quick Install (Linux, macOS e Windows)

### Pré-requisitos
- Python **3.10, 3.11 ou 3.12** ([python.org](https://www.python.org/downloads/) — no Windows, marque *"Add python.exe to PATH"*)
- Uma webcam integrada ou USB (720p recomendada)
- Internet **apenas uma vez** para instalar as dependências e baixar os modelos offline (~120 MB)

### Opção recomendada (1 comando / 1 clique)

**Linux / macOS:**
```bash
git clone https://github.com/thiagohirano/webcam-eye-aac.git
cd webcam-eye-aac
./install.sh          # ou ./install.sh en_US  /  ./install.sh es_ES
./run.sh
```
> **Linux (Debian/Ubuntu):** se não usar PipeWire (`pw-play`), instale `sudo apt install libportaudio2`.

**Windows:**
1. Baixe ou clone o repositório.
2. Clique duas vezes em **`install.bat`** (cria a `.venv`, instala tudo e baixa os modelos sem precisar mexer no PowerShell).
3. Clique duas vezes em **`run.bat`** para abrir o Olhar AAC.

### Download de modelos e vozes adicionais
Você pode baixar modelos e novas vozes **direto pela interface do app** (no banner superior ou no painel do Cuidador `C`), ou pelo terminal:

```bash
python -m app.download_models --lang pt_BR   # ou en_US, es_ES, all
python -m app.download_models --voice en_US-lessac-medium
```

---

## Guia rápido para acompanhantes e equipe de saúde (3 passos)

1. **Posicionar (`A`):** clique em **Posicionar** na barra superior e ajuste o suporte do computador até o rosto ficar centralizado dentro do oval e o indicador ficar **verde**.
2. **Calibrar (`K` ou `Z`):** use **Calibrar (`K`, 15s)** na primeira vez ou quando mudar o suporte; se a pessoa apenas escorregou um pouco no travesseiro, use **Centro (`Z`, 3s)** para reajustar só o centro rapidamente.
3. **Comunicar:**
   - **Olhar para a Esquerda / Direita:** seleciona a metade da tela com a opção desejada.
   - **Olhar para Cima:** volta um passo (ou, no teclado com texto digitado, abre o menu para **Falar Frase**).
   - **Centro (ponto verde):** zona neutra de descanso.

### Atalhos de teclado úteis para acompanhantes

| Tecla | Ação |
| --- | --- |
| `A` | Abrir assistente de posicionamento e seleção de câmera |
| `Z` | Recalibração rápida do centro (3s) |
| `K` | Iniciar calibração completa guiada (15s) |
| `R` | Repetir última frase falada |
| `C` | Abrir painel do cuidador (idioma, voz, velocidade, frases, ritmo) |
| `P` | Pausar / Modo Descanso (escurece a tela) |
| `H` | Voltar ao Menu Principal |
| `F11` | Alternar tela cheia / janela |
| `←` `→` `↑` | Simular gestos oculares pelo teclado |
| `Esc` | Fechar janela/modal aberto |

---

## Adicionando um novo idioma / Adding a new language

O Olhar AAC descobre idiomas automaticamente a partir de arquivos JSON em `app/locales/` (ou numa pasta `locales/` na raiz):

1. Copie `app/locales/en_US.json` para `app/locales/<codigo>.json` (ex.: `fr_FR.json`, `de_DE.json`, `it_IT.json`).
2. Traduza as chaves de `ui`, alfabeto (`alphabet_left`/`alphabet_right`), palavras frequentes (`base_words`) e presets de frases.
3. Opcionalmente, adicione uma voz neural [Piper](https://huggingface.co/rhasspy/piper-voices) colocando o par `.onnx` + `.onnx.json` em `models/` (descoberto automaticamente!).
4. Valide o novo arquivo rodando `python -m unittest discover -s tests -v`.

---

## Privacidade

- **Nenhum dado é enviado para a internet** durante o uso.
- Configurações, calibração, histórico em memória e frases personalizadas ficam apenas na pasta local `data/`.
- A gravação de sessões de teste (telemetria / webcam opcional) vem **desativada por padrão** e só ocorre quando iniciada manualmente para diagnóstico local na pasta `sessions/`.

---

## Arquitetura do projeto

```text
webcam-eye-aac/
├── app/
│   ├── main.py              # Ponto de entrada Qt6/QML + CLI --check
│   ├── controller.py        # Ponte entre EyeTracker, TTS, lógica AAC, i18n e QML
│   ├── eye_tracker.py       # Rastreamento ocular (MediaPipe + One-Euro + dwell + 3D head pose)
│   ├── aac_logic.py         # Teclado binário multi-idioma, predição e gerenciador de frases
│   ├── i18n.py              # Carregador plugável de idiomas (JSON)
│   ├── locales/             # Pacotes de idioma (pt_BR.json, en_US.json, es_ES.json)
│   ├── tts_engine.py        # Síntese de voz offline (Canora + Piper multi-idioma + OS fallback)
│   ├── platform_utils.py    # Camada multiplataforma (câmera, áudio, volume, bateria, stay-awake)
│   ├── session_recorder.py  # Gravador local opcional de sessões de teste UX
│   ├── download_models.py   # Downloader CLI e in-app dos modelos/vozes offline
│   └── qml/Main.qml         # Interface principal em Qt Quick (QML)
├── install.sh / install.bat # Instaladores 1-passo para Linux/macOS e Windows
├── run.sh / run.bat         # Inicializadores com watchdog
├── ops/                     # Scripts opcionais para Linux (atalho .desktop e modo hospitalar)
├── tests/                   # Testes automatizados + validação de locales e QML headless
├── tools/                   # Ferramentas offline de calibração e benchmark do rastreador
└── AGENTS.md                # Guia técnico e invariantes para agentes de IA e contribuidores
```

---

## Testes e diagnóstico

```bash
# Diagnóstico rápido do ambiente, modelos, vozes e QML (sem abrir janela)
python -m app.main --check

# Suíte de testes automatizados (inclui paridade de idiomas e QML headless)
python -m unittest discover -s tests -v
# ou com pytest:
pip install -e ".[dev]" && pytest -v
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md) e [AGENTS.md](AGENTS.md) para diretrizes de contribuição.

---

## Créditos e licenças de terceiros

- **Código do Olhar AAC:** [GNU GPL v3.0](LICENSE)
- **MediaPipe Face Landmarker:** Google AI Edge — Apache-2.0
- **Canora Portuguese TTS (Beatriz & Rafael):** EmpirioLabs AI — Apache-2.0
- **Piper TTS & vozes:** Rhasspy / OHF-Voice — MIT / CC-BY (com `espeak-ng` sob GPL-3.0)
- **PySide6 (Qt for Python):** The Qt Company — LGPL-3.0
