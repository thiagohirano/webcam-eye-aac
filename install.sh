#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

LANG_ARG="${1:-pt_BR}"

pick_python() {
  for cand in python3.12 python3.11 python3.10 python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)' 2>/dev/null; then
        echo "$cand"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON_SYS="$(pick_python || true)"
if [[ -z "$PYTHON_SYS" ]]; then
  echo "Erro: Python 3.10, 3.11 ou 3.12 não encontrado." >&2
  echo "Instale em https://www.python.org/downloads/ e rode ./install.sh novamente." >&2
  exit 1
fi

echo "==> [1/4] Criando ambiente virtual (.venv) com $PYTHON_SYS..."
if [[ ! -d "$DIR/.venv" ]]; then
  "$PYTHON_SYS" -m venv "$DIR/.venv"
fi

VENV_PY="$DIR/.venv/bin/python"

echo "==> [2/4] Instalando dependências do Olhar AAC..."
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install .

echo "==> [3/4] Baixando modelos offline (idioma: $LANG_ARG)..."
"$VENV_PY" -m app.download_models --lang "$LANG_ARG"

if [[ "$(uname -s)" == "Linux" && -x "$DIR/ops/install-launcher.sh" ]]; then
  echo "==> [4/4] Criando atalho no menu de aplicativos (Linux)..."
  "$DIR/ops/install-launcher.sh"
else
  echo "==> [4/4] Verificando instalação..."
  "$VENV_PY" -m app.main --check || true
fi

echo ""
echo "Instalação concluída! Execute ./run.sh para abrir o Olhar AAC."
