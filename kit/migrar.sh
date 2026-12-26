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
exit 0
