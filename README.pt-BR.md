# Olhar AAC

[Read in English](README.md)

**Comunicador assistivo (CAA / AAC) controlado pelos olhos usando apenas uma webcam comum, 100% offline, multi-idioma, gratuito e open source.**

Criado por **Thiago Hirano** para ajudar uma pessoa com síndrome de Guillain-Barré que só consegue mexer os olhos. O objetivo é oferecer comunicação rápida, gratuita e privada no leito hospitalar ou em casa, no Linux, macOS e Windows, sem depender de hardware dedicado caro de eye-tracking.

---

## Instalar com um Agente de IA

Se você é acompanhante, familiar ou profissional de saúde e não quer mexer no terminal, copie e cole este comando em um assistente de IA com acesso ao computador (Claude Code, Codex, Cursor, Windsurf ou ChatGPT com terminal local):

```text
Instale e teste o Olhar AAC (https://github.com/thiagohirano/webcam-eye-aac) neste computador.
Leia o arquivo AGENTS.md e siga a seção "Assisted Installation Playbook" passo a passo para o meu sistema operacional.
Configure o idioma para Português do Brasil (pt_BR) [ou troque para en_US / es_ES], verifique o Python 3.10-3.12, baixe os modelos offline, rode `python -m app.main --check --json` para confirmar que tudo está pronto e me explique em linguagem simples como abrir o aplicativo.
```

---

## Principais recursos

- **Apenas uma webcam comum:** Funciona com a webcam integrada do notebook ou câmera USB (720p recomendada), sem hardware dedicado caro.
- **100% offline e privado:** Após baixar os modelos uma única vez (pela interface do app ou pelo terminal), nenhum vídeo, áudio, calibração ou frase sai do computador.
- **Multiplataforma (Linux, macOS e Windows):** Interface nativa em Qt6/QML com reprodução local de voz e scripts de instalação em um passo (`install.sh` e `install.bat`).
- **Multi-idioma plugável:** Pronto em **English (`en_US`, padrão)**, **Português (BR) (`pt_BR`)** e **Español (`es_ES`)**, com teclado alfabético, previsão de palavras, frases e vozes neurais por idioma. Para adicionar um novo idioma, basta colocar um arquivo JSON em `locales/`.
- **Baixa fadiga ocular:** Modo **Metades** (escolha binária Esquerda / Direita / Cima), teclado alfabético A-Z com previsão de palavras, pausa inteligente para piscadas naturais, modo **Dia Cansado** em 1 clique e **Repetir última frase** pelo olhar.
- **Pronto para ambiente hospitalar:** Assistente de primeira execução (onboarding), modo noite automático (CLAHE), compensação 3D da cabeça, **recalibração rápida do centro em 3s (`Z`)**, tela de descanso escura (`P`), alerta sonoro de ajuda, aviso de bateria baixa e alerta de rosto fora do enquadramento.
- **Vozes e frases personalizáveis:** Vozes neurais offline (Canora *Beatriz*/*Rafael* para português + Piper multi-idioma + voz nativa do sistema como reserva), controle de velocidade da fala (`0.70x` a `1.40x`), presets (*UTI / Traqueostomia*, *Hospital Geral*, *Casa / Dia a Dia*) e gerenciador completo para adicionar, editar, apagar, exportar e importar frases em JSON.

---

## Aviso importante (Disclaimer)

O **Olhar AAC** é uma ferramenta assistiva de comunicação (CAA / AAC) de código aberto. **Ele não é um dispositivo médico certificado** e **não substitui** campainha de chamada hospitalar, monitores de sinais vitais ou protocolos clínicos de emergência.

---

## Status das plataformas (Omarchy / Linux, macOS e Windows)

O Olhar AAC foi **desenvolvido, testado e usado em ambiente real no Linux ([Omarchy](https://omarchy.org/) / Arch Linux + Hyprland)**, rodando em uma máquina dedicada totalmente configurada em torno desta aplicação.

Depois, o código foi **portado para macOS e Windows** (com testes automatizados de CI passando nas três plataformas), mas macOS e Windows tiveram muito menos uso real no dia a dia do que o Omarchy. Pequenos ajustes específicos de cada sistema (permissões de câmera, roteamento de áudio, tela cheia ou energia) ainda podem ser necessários — relatos de problemas e pull requests de quem usar no macOS, Windows ou outras distribuições Linux são muito bem-vindos!

---

## Instalação rápida (Linux, macOS e Windows)

### Pré-requisitos

- Python **3.10, 3.11 ou 3.12** ([python.org](https://www.python.org/downloads/). No Windows, marque *"Add python.exe to PATH"*.)
- Uma webcam integrada ou USB (720p recomendada)
- Internet **apenas uma vez** para instalar as dependências e baixar os modelos offline (~70 a 120 MB conforme o idioma)

### Opção recomendada (1 comando / 1 clique)

**Linux / macOS:**
```bash
git clone https://github.com/thiagohirano/webcam-eye-aac.git
cd webcam-eye-aac
./install.sh pt_BR    # ou ./install.sh (padrão en_US) / ./install.sh es_ES
./run.sh
```
> **Linux (Debian/Ubuntu):** Se não usar PipeWire (`pw-play`), instale `sudo apt install libportaudio2`.

**Windows:**
1. Baixe ou clone o repositório.
2. Para instalar já com as vozes em português, abra o Prompt de Comando na pasta e rode **`install.bat pt_BR`** (clicar duas vezes em **`install.bat`** instala o idioma padrão `en_US`, e você pode trocar o idioma e baixar a voz em português dentro do app).
3. Clique duas vezes em **`run.bat`** para abrir o Olhar AAC.

### Download de modelos e vozes adicionais

Você pode baixar modelos e novas vozes direto pela interface do app (no banner superior ou no painel do Cuidador `C`), ou pelo terminal:

```bash
python -m app.download_models --lang pt_BR   # ou en_US, es_ES, all
python -m app.download_models --voice beatriz
```

---

## Guia rápido para acompanhantes e equipe de saúde (3 passos)

1. **Posicionar (`A`):** Clique em **Posicionar** na barra superior e ajuste o suporte do computador até o rosto ficar centralizado dentro do oval e o indicador ficar **verde**.
2. **Calibrar (`K` ou `Z`):** Use **Calibrar (`K`, 15s)** na primeira vez ou quando mudar o suporte. Se a pessoa apenas escorregou um pouco no travesseiro, use **Centro (`Z`, 3s)** para reajustar só o centro rapidamente.
3. **Comunicar:**
   - **Olhar para a Esquerda / Direita:** Seleciona a metade da tela com a opção desejada.
   - **Olhar para Cima:** Volta um passo (ou, no teclado com texto digitado, abre o menu para **Falar Frase**).
   - **Centro (ponto verde):** Zona neutra de descanso.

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

## Adicionando um novo idioma

O Olhar AAC descobre idiomas automaticamente a partir de arquivos JSON em `app/locales/` (ou numa pasta `locales/` na raiz):

1. Copie `app/locales/en_US.json` para `app/locales/<codigo>.json` (ex.: `fr_FR.json`, `de_DE.json`, `it_IT.json`).
2. Traduza as chaves de `ui`, alfabeto (`alphabet_left` e `alphabet_right`), palavras frequentes (`base_words`) e presets de frases.
3. Opcionalmente, adicione uma voz neural [Piper](https://huggingface.co/rhasspy/piper-voices) colocando o par `.onnx` + `.onnx.json` em `models/` (descoberto automaticamente).
4. Valide o novo arquivo rodando `pytest -v`.

---

## Privacidade

- **Nenhum dado é enviado para a internet** durante o uso.
- Configurações, calibração, histórico em memória e frases personalizadas ficam apenas na pasta local `data/` (ignorada pelo Git).
- A gravação de sessões de teste (telemetria e webcam opcional) vem **desativada por padrão** e só ocorre quando iniciada manualmente para diagnóstico local na pasta `sessions/`.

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
│   ├── locales/             # Pacotes de idioma (en_US.json, pt_BR.json, es_ES.json)
│   ├── tts_engine.py        # Síntese de voz offline (Piper multi-idioma + Canora pt-BR + reserva do SO)
│   ├── platform_utils.py    # Camada multiplataforma (câmera, áudio, volume, bateria, stay-awake)
│   ├── session_recorder.py  # Gravador local opcional de sessões de teste UX
│   ├── download_models.py   # Downloader CLI e in-app dos modelos/vozes offline com SHA-256
│   └── qml/Main.qml         # Interface principal em Qt Quick (QML)
├── install.sh / install.bat # Instaladores 1-passo para Linux/macOS e Windows
├── run.sh / run.bat         # Inicializadores com watchdog
├── ops/                     # Scripts opcionais para Linux (atalho .desktop e modo hospitalar)
├── tests/                   # Testes automatizados + validação de locales e QML headless
├── tools/                   # Ferramentas offline de calibração e benchmark do rastreador
└── AGENTS.md                # Guia técnico, invariantes e playbook de instalação assistida por IA
```

---

## Testes e diagnóstico

```bash
# Diagnóstico rápido do ambiente, modelos, vozes e QML (sem abrir janela)
python -m app.main --check --json

# Suíte de testes automatizados (inclui paridade de idiomas e QML headless)
pip install -e ".[dev]" && pytest -v
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), [SECURITY.md](SECURITY.md) e [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) para diretrizes do projeto.

---

## Créditos e licenças de terceiros

- **Código do Olhar AAC:** [GNU GPL v3.0](LICENSE)
- **MediaPipe Face Landmarker:** Google AI Edge (Apache-2.0)
- **Canora Portuguese TTS (Beatriz & Rafael):** EmpirioLabs AI (Apache-2.0)
- **Piper TTS e vozes:** Rhasspy / OHF-Voice (MIT / CC-BY, com `espeak-ng` sob GPL-3.0)
- **PySide6 (Qt for Python):** The Qt Company (LGPL-3.0)
