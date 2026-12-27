#!/bin/bash
# Ensaia a passagem da versão que já foi publicada (a que está no notebook) para a que está em kit/, ida e volta, com o computador do jeito que
# ficou de verdade: dock na direita, barra transparente, teclas repetidas, programas abertos. Com falta de luz, sem internet e de novo.
#   sudo testes/ensaio.sh              DE=5 escolhe outra versão publicada para sair dela. CORTES="1 fim" escolhe os segundos em que a luz acaba. As fotos ficam em testes/saida/
# Rode antes do publicar.py. Usa uma chave de mentira e não toca em publicado/.
. "$(dirname "$0")/comum.sh"
DE="${DE:-$(ls "$AQUI/../publicado" | sed -n 's/^kit-\([0-9]*\)\.zip$/\1/p' | sort -n | tail -1)}"; NOVA=$((DE+1)); servidor

# a versão publicada igual, só com a chave de mentira no lugar da verdadeira
python3 -I - "$AQUI/../publicado/kit-$DE.zip" "$W/pub/kit/chave" "$W/srv" "$DE" <<'FIM2'
import hashlib, io, json, sys, zipfile
de, chave, pasta, numero = sys.argv[1:]
saida = io.BytesIO()
with zipfile.ZipFile(de) as velho, zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as novo:
    for parte in velho.infolist():
        novo.writestr(parte, open(chave, "rb").read() if parte.filename == "chave" else velho.read(parte))
    versao = json.loads(velho.read("versao.json"))
versao.update(arquivo="kit-%s.zip" % numero, sha256=hashlib.sha256(saida.getvalue()).hexdigest())
open(pasta + "/" + versao["arquivo"], "wb").write(saida.getvalue())
open(pasta + "/versao.json", "w").write(json.dumps(versao))
FIM2
ssh-keygen -q -Y sign -f "$W/chave" -n kit-notebook "$W/srv/versao.json"; P="$W/pessoa"; velho "$P"; de_pacote "$DE" "$P"
estado(){ # do jeito que o notebook ficou: o Mint e a versão 4 tinham posto duas teclas em cada ação, e a tecla Windows era do Xfce
  dentro <<'FIM2'
p(){ xfconf-query -c xfce4-keyboard-shortcuts -p "$1" -n -t string -s "$2"; }
for x in custom default; do p /commands/$x/Super_L xfce4-popup-whiskermenu; p "/commands/$x/<Super>i" xfce4-settings-manager; p "/commands/$x/<Shift><Super>s" "xfce4-screenshooter -r -c"; p "/commands/$x/Print" xfce4-screenshooter
  while read -r tecla acao; do p "/xfwm4/$x/$tecla" $acao; done <<'T'
<Super>Left tile_left_key
<Super>KP_Left tile_left_key
<Super>Right tile_right_key
<Super>KP_Right tile_right_key
<Super>Up maximize_window_key
<Alt>F10 maximize_window_key
<Super>Down hide_window_key
<Alt>F9 hide_window_key
<Super>d show_desktop_key
<Primary><Alt>d show_desktop_key
T
done
python3 ~/.local/share/kit-visual/posicao.py --aplicar direita --barra transparente >/dev/null 2>&1; sleep 2; python3 ~/.local/share/kit-visual/central-rapida.py --cor '#c8912f' --painel >/dev/null 2>&1; sleep 3
FIM2
}
teclas(){ dentro <<FIM2
menu(){ sleep 1.2; xdotool search --onlyvisible --name "Whisker Menu" 2>/dev/null | wc -l; }
[ "\$(menu)" = 0 ] || { xdotool key Escape; sleep .6; }
xdotool mousemove 600 500 key super; espera "$1: a tecla Windows abre o menu" 1 "\$(menu)"; xdotool key Escape; espera "$1: e Esc fecha" 0 "\$(menu)"
xdotool key super+i; for _ in \$(seq 40); do sleep .25; wmctrl -l | grep -q ' Configurações\$' && break; done; espera "$1: Windows + I abre as Configurações" 1 "\$(wmctrl -l | grep -c ' Configurações\$')"; wmctrl -c Configurações; sleep .5
FIM2
}
repetidas(){ x 'xfconf-query -c xfce4-keyboard-shortcuts -lv' | awk '/^\/xfwm4\/custom\// && $2 ~ /^(tile_left|tile_right|maximize_window|hide_window|show_desktop)_key$/ {print $2}' | sort | uniq -d | tr '\n' ' '; }

echo "A versão $DE, como está no notebook"; pessoa_nova "$P"; x '~/Downloads/kit-notebook/montar-visual.sh' | tail -1; sleep 9; estado; inteiro "0 antes" "$DE"; [ "$DE" -ge 6 ] || espera "tem teclas repetidas, como lá" 5 "$(repetidas | wc -w)"
publica $NOVA
echo "Sem internet"; desligar_servidor; espera "diz que não deu" 4 "$(instala)"; inteiro "1 sem internet" "$DE"; ligar_servidor
echo "Ida, com tudo aberto"; x 'setsid -f mousepad >/dev/null 2>&1; setsid -f thunar ~ >/dev/null 2>&1; setsid -f xfce4-settings-manager >/dev/null 2>&1; gapplication launch br.kit.CentralRapida'; sleep 4
espera "atualiza" 0 "$(instala)"; inteiro "2 ida" $NOVA; espera "os programas dela continuam abertos" 2 "$(x 'wmctrl -lx' | grep -ciE 'mousepad|thunar\.')"; x 'pkill mousepad; thunar --quit; wmctrl -c Configurações'
[ "$DE" -ge 6 ] || espera "sem teclas repetidas" "" "$(repetidas)"; teclas "2 ida" # quem já estava na 6 fica com o que mudou depois dela
echo "Volta"; espera "volta" 0 "$(volta)"; inteiro "3 volta" "$DE"; teclas "3 volta"
echo "Ida outra vez"; espera "atualiza" 0 "$(instala)"; inteiro "4 ida outra vez" $NOVA; teclas "4 ida outra vez"
"$LAB/entrar.sh"; sleep 6; inteiro "5 desligou e ligou" $NOVA; teclas "5 desligou e ligou"
echo "A luz acaba no meio da volta e da ida"
for t in ${CORTES:-0.2 1 2 3.5 5 8 fim}; do for para in voltar instalar; do
  [ "$(numero)" = $([ $para = voltar ] && echo $NOVA || echo "$DE") ] || { [ $para = voltar ] && instala || volta; } >/dev/null; sleep 1; corta $t $para; inteiro "6 corte $t ao $para" "$(numero)"; teclas "6 corte $t ao $para"; done; done
[ "$(numero)" = $NOVA ] || instala >/dev/null; inteiro "7 no fim" $NOVA; teclas "7 no fim"; desligar_servidor; fim
