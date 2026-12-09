#!/usr/bin/env bash
# Script OPCIONAL para preparar uma máquina Linux dedicada (Arch/Debian com systemd).
# Não é necessário para usar o Olhar AAC no dia a dia.
#
# O que ele faz:
#  1. Desativa suspensão por inatividade e ao fechar a tampa via systemd-logind.
#  2. Opcional (--with-tailscale): instala e ativa SSH + Tailscale para manutenção remota.
#
# Uso:
#  ./ops/setup-hospital.sh                   # apenas energia / anti-suspensão
#  ./ops/setup-hospital.sh --with-tailscale  # inclui SSH + Tailscale remoto
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_TAILSCALE=0

for arg in "$@"; do
  case "$arg" in
    --with-tailscale) WITH_TAILSCALE=1 ;;
    -h|--help)
      sed -n '2,12p' "$0"
      exit 0
      ;;
    *)
      echo "Opção desconhecida: $arg (use --help)" >&2
      exit 1
      ;;
  esac
done

echo "==> Desativando suspensão por inatividade do systemd-logind (pede senha sudo)"
sudo mkdir -p /etc/systemd/logind.conf.d
cat <<'EOF' | sudo tee /etc/systemd/logind.conf.d/99-olhar-hospital.conf >/dev/null
[Login]
IdleAction=ignore
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
EOF

if [[ "$WITH_TAILSCALE" == "1" ]]; then
  echo ""
  echo "==> Instalando e ativando Tailscale + SSH (Arch/Debian)"
  if ! command -v tailscale >/dev/null 2>&1; then
    if command -v pacman >/dev/null 2>&1; then
      sudo pacman -S --needed --noconfirm tailscale openssh
    elif command -v apt-get >/dev/null 2>&1; then
      sudo apt-get update && sudo apt-get install -y tailscale openssh-server
    else
      echo "Instale o Tailscale manualmente: https://tailscale.com/download"
    fi
  fi
  sudo systemctl enable --now sshd tailscaled 2>/dev/null || sudo systemctl enable --now ssh tailscaled

  echo ""
  echo "==> Conectando ao Tailscale (vai abrir link de login se ainda não autenticado)"
  sudo tailscale up --ssh || sudo tailscale up

  echo ""
  echo "IP Tailscale desta máquina:"
  tailscale ip -4 || true
  echo ""
  echo "Para acessar remotamente:"
  echo "  ssh $(whoami)@$(tailscale ip -4 2>/dev/null | head -n1)"
  echo "Para atualizar o app remotamente:"
  echo "  cd \"$DIR\" && git pull && pkill -f 'app.main' || true"
else
  echo ""
  echo "Configuração de energia concluída. Use --with-tailscale se desejar acesso remoto via SSH/Tailscale."
fi
