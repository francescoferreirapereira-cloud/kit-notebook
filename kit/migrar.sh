#!/bin/bash
# Muda ajustes que já existiam. Recebe o número da versão que estava montada. Pode rodar mais de uma vez.
# Ajuste apagado aqui volta logo em seguida com o valor novo, pelo posicao.py --atualizar.
if [ "$1" -lt 4 ]; then
  for par in restart:reboot shutdown:halt; do # reiniciar e desligar do menu, só se ainda eram os do kit
    chave="/plugins/plugin-1/command-${par%:*}"
    [ "$(xfconf-query -c xfce4-panel -p "$chave" 2>/dev/null)" = "xfce4-session-logout --${par#*:}" ] && xfconf-query -c xfce4-panel -p "$chave" -r
  done
  xfconf-query -c keyboards -p /Default/Numlock -n -t bool -s true # teclado numérico já ligado ao entrar
fi
if [ "$1" -lt 5 ]; then
  # miniatura da dock: era pequena demais para a moldura. Só muda se ainda era a do kit
  sed -i 's/^previewScale=0\.2$/previewScale=0.3/' "$HOME/.config/xfce4/panel/docklike-20.rc" 2>/dev/null
  # consertos feitos à mão antes desta versão, que agora moram no kit
  sed -i '/miniatura-certinha: /,/fim miniatura-certinha/d' "$HOME/.config/gtk-3.0/gtk.css" 2>/dev/null
  FORA="$HOME/.local/share/kit-visual/removido-na-versao-5"
  for a in "$HOME/.config/autostart/central-ao-passar.desktop" "$HOME/.local/bin/central-ao-passar"; do
    [ -e "$a" ] && mkdir -p "$FORA" && mv -f -- "$a" "$FORA/"; done
  pkill -u "$(id -u)" -f '/\.local/bin/central-ao-passar'
  xfconf-query -c xfwm4 -p /general/wrap_windows -n -t bool -s false # arrastar a janela até a beirada encaixa ela na metade
fi
exit 0
