#!/bin/bash
# A central abre com o mouse em cima do botão e fecha quando ele sai? Entre parênteses, o número esperado. Precisa do laboratorio.sh
L=/var/tmp/kit-lab; R=$L/r; H=$R/home/maria
x(){ $L/x.sh "$1" 2>&1 | grep -viE 'glycin|PyGI|from gi'; }
vis(){ x "xdotool search --onlyvisible --name '^Central rápida$' 2>/dev/null | wc -l"; }
[ -x $L/x.sh ] || { echo "Rode antes: sudo testes/laboratorio.sh"; exit 1; }
KIT="$(cd "$(dirname "$0")/../kit" && pwd)"
pkill -9 -u 1097; sleep 1; mkdir -p $L/velhos; [ -e $H ] && mv $H $L/velhos/h$(date +%s); mkdir -p $H/k; cp -r "$KIT/." $H/k/; chown -R 1097:1097 $H; $L/entrar.sh
x 'bash ~/k/montar-visual.sh' | tail -1; sleep 9
grep -q "^Exec=." $H/.config/autostart/kit-conferir.desktop && echo "procura versão nova ao ligar: certo" || echo "ERRO: kit-conferir vazio"
pgrep -u 1097 -af ao-passar; P=$(pgrep -u 1097 -f 'ao-passar.py' | tail -1)
x 'xdotool mousemove 600 400'; sleep 1; echo "longe: $(vis)"
x 'xdotool mousemove 1340 20'; sleep .1; x 'xdotool mousemove 600 400'; sleep 2; echo "passou rapido (0): $(vis)"
x 'xdotool mousemove 1340 20'; sleep 4; echo "parado (1): $(vis)"; x 'import -window root /out/h1.png'
x 'xdotool mousemove 1200 200'; sleep 1.5; echo "dentro dela (1): $(vis)"
x 'xdotool mousemove 400 500'; sleep 1.5; echo "saiu (0): $(vis)"
x 'xdotool mousemove 1340 20'; sleep .8; x 'xdotool click 1'; sleep 1.2; echo "clicou logo que abriu (1): $(vis)"
x 'xdotool mousemove 400 500'; sleep 1.5; echo "saiu depois do clique (1): $(vis)"
x 'xdotool click 1'; sleep 1; echo "clicou fora (0): $(vis)"
x 'xdotool mousemove 1340 20 click 1'; sleep 2; echo "clique direto (1): $(vis)"
x 'xdotool click 1'; sleep 1; echo "clique de novo (0): $(vis)"
x 'xdotool mousemove 400 500'; x 'python3 ~/.local/share/kit-visual/posicao.py --aplicar windows'; sleep 5
x 'xdotool mousemove 1340 745'; sleep 3; echo "windows, barra religada (1): $(vis)"; x 'import -window root /out/h2.png'; x 'xdotool mousemove 400 300'; sleep 1.5; echo "saiu (0): $(vis)"
x 'python3 ~/.local/share/kit-visual/posicao.py --aplicar embaixo'; sleep 4
setsid -f $L/x.sh mousepad >/dev/null 2>&1; for i in $(seq 1 40); do x 'wmctrl -lx' | grep -q mousepad && break; sleep .5; done; sleep 2
x 'wmctrl -x -r mousepad -b add,fullscreen'; sleep 2; x 'xdotool mousemove 1340 15'; sleep 2; echo "tela cheia (0): $(vis)"
P=$(pgrep -u 1097 -f 'python3 -I.*ao-passar.py'|tail -1); A=$(awk '{print $14+$15}' /proc/$P/stat); C=$(awk '/^voluntary/{print $2}' /proc/$P/status); sleep 10; echo "cpu em 10s parado: $(( $(awk '{print $14+$15}' /proc/$P/stat)-A )) tiques, acordou $(( $(awk '/^voluntary/{print $2}' /proc/$P/status)-C )) vezes, $(awk '/VmRSS/{print $2}' /proc/$P/status) KB"
