#!/bin/bash
# Instala o kit no laboratório, atualiza, tenta enganar o atualizador, corta a luz no meio e volta atrás.
#   sudo testes/conferir.sh             as fotos ficam em testes/saida/
# Usa uma chave de mentira, criada na hora. Não toca em publicado/.
set -u
LAB="${LAB:-/var/tmp/kit-lab}"; R="$LAB/r"; AQUI="$(cd "$(dirname "$0")" && pwd)"; W="$LAB/obra"; H="$R/home/maria"; K="$H/.local/share/kit-visual"
[ -x "$LAB/x.sh" ] || { echo "Rode antes: sudo testes/laboratorio.sh"; exit 1; }
mkdir -p "$W" "$LAB/velhos" "$AQUI/saida"; ERROS=0
velho(){ [ -e "$1" ] && mv "$1" "$LAB/velhos/$(date +%s%N)"; return 0; }
x(){ "$LAB/x.sh" "$1" 2>&1 | grep -v -i -E 'glycin|PyGI|from gi'; }
espera(){ if [ "$2" = "$3" ]; then echo "  certo  $1"; else echo "  ERRO   $1 (esperava \"$2\", veio \"$3\")"; ERROS=$((ERROS+1)); fi; }
numero(){ sed -n 's/.*"numero": *\([0-9]*\).*/\1/p' "$K/versao.json" | head -1; }
barras(){ ps -u 1097 -o stat=,comm= | grep -v '^Z' | grep -c 'xfce4-panel$'; }
itens(){ for _ in $(seq 1 20); do [ "$(pgrep -u 1097 -f panel/wrapper-2.0 | wc -l)" = 5 ] && break; sleep .5; done; sleep 1.5; pgrep -u 1097 -f panel/wrapper-2.0 | wc -l; } # menu, bandeja, som, bateria e dock
inteiro(){ espera "$1: versão $2" "$2" "$(numero)"; espera "$1: barra com os 5 itens de fora" 5 "$(itens)"; espera "$1: uma barra" 1 "$(barras)"; x 'python3 ~/.local/share/kit-visual/central-rapida.py --provar >/dev/null 2>&1; echo $?' > "$W/r"; espera "$1: a central abre" 0 "$(tail -1 "$W/r")"
  espera "$1: nada pela metade" nao "$([ -e "$K/versoes/no-meio.json" ] && echo sim || echo nao)"; x "import -window root /out/f.png"; cp "$R/out/f.png" "$AQUI/saida/$(echo "$1" | tr ' ' _).png"; }
publica(){ printf '{"numero": %d}' $(($1-1)) > "$W/pub/publicado/versao.json"; (cd "$W/pub" && python3 -I publicar.py --chave "${CHAVE:-$W/chave}" --novidade "teste" >/dev/null) && cp "$W/pub/publicado/"* "$W/srv/"; }
instala(){ x 'python3 ~/.local/share/kit-visual/atualizar.py --instalar >/tmp/i.txt 2>&1; echo $?' | tail -1; }

velho "$W/pub"; velho "$W/srv"; mkdir -p "$W/pub/publicado" "$W/srv"; cp "$AQUI/../publicar.py" "$W/pub/"; cp -r "$AQUI/../kit" "$W/pub/kit"
for c in chave outra; do [ -e "$W/$c" ] || ssh-keygen -q -t ed25519 -N '' -C teste -f "$W/$c"; done
assinante(){ printf 'kit-notebook namespaces="kit-notebook" %s\n' "$(cut -d' ' -f1,2 "$W/$1.pub")"; }
assinante chave > "$W/pub/kit/chave"; publica 2
pkill -f 'http.server --bind 127.0.0.1 8099'; (cd "$W/srv" && setsid -f python3 -m http.server --bind 127.0.0.1 8099 >/dev/null 2>&1 </dev/null)
pkill -9 -u 1097; sleep 1; velho "$H"; mkdir -p "$H/Downloads/kit-notebook/.pacote"; (cd "$H/Downloads/kit-notebook" && unzip -q "$W/srv/kit-2.zip")
cp "$W/srv/kit-2.zip" "$H/Downloads/kit-notebook/.pacote/kit.zip"; cp "$W/srv/"versao.json* "$H/Downloads/kit-notebook/.pacote/"; chown -R 1097:1097 "$H"
"$LAB/entrar.sh"; cp -a "$H/.config" "$W/antes.$$"

echo "Instalar"; x '~/Downloads/kit-notebook/montar-visual.sh' | tail -1; sleep 9; inteiro "1 instalar" 2
for m in esquerda direita barra-embaixo windows embaixo; do x "python3 ~/.local/share/kit-visual/posicao.py --aplicar $m"; sleep 2; inteiro "2 posicao $m" 2; done
for c in 7b4fd6 2b69d9; do x "python3 ~/.local/share/kit-visual/central-rapida.py --cor '#$c' --painel"; sleep 2; done; inteiro "3 cores" 2
x "python3 ~/.local/share/kit-visual/central-rapida.py --cor '#2b69d9' --painel --programas Purple --pastas Red"; sleep 2
espera "programas roxos" Kit-escuro-7b4fd6 "$(x 'xfconf-query -c xsettings -p /Net/ThemeName')"; espera "pastas vermelhas" Mint-Y-Red "$(x 'xfconf-query -c xsettings -p /Net/IconThemeName')"
x "python3 ~/.local/share/kit-visual/central-rapida.py --cor '#2b69d9' --painel --programas igual --pastas Sand"; sleep 2; espera "programas na cor da barra" Kit-escuro-2b69d9 "$(x 'xfconf-query -c xsettings -p /Net/ThemeName')"
x "sed -i 's/\"tamanho\": 4/\"tamanho\": \"grande\"/' ~/.config/kit-visual.json; python3 ~/.local/share/kit-visual/posicao.py --atualizar"; sleep 2; espera "tamanho guardado pela versão 3" 62 "$(sed -n 's/^iconSize=//p' "$H/.config/xfce4/panel/docklike-20.rc")"
x "python3 ~/.local/share/kit-visual/posicao.py --aplicar embaixo --tamanho 4"; sleep 2; inteiro "3 tamanho" 2
echo "Enganar o atualizador"
publica 3; printf x >> "$W/srv/kit-3.zip"; espera "pacote trocado é recusado" 3 "$(instala)"
publica 3; sed -i 's/teste/outro/' "$W/srv/versao.json"; espera "dados trocados são recusados" 3 "$(instala)"
assinante outra > "$W/pub/kit/chave"; CHAVE="$W/outra" publica 3; assinante chave > "$W/pub/kit/chave"; espera "outra chave é recusada" 3 "$(instala)"
cp "$W/pub/kit/seguranca.py" "$W/bom"; echo 'raise RuntimeError("teste")' >> "$W/pub/kit/seguranca.py"; publica 3; cp "$W/bom" "$W/pub/kit/seguranca.py"; espera "versão que não abre é recusada" 3 "$(instala)"
cp "$W/pub/kit/montar-visual.sh" "$W/bom"; sed -i 's/^# ---------- 7\. .*/exit 1/' "$W/pub/kit/montar-visual.sh"; publica 3; cp "$W/bom" "$W/pub/kit/montar-visual.sh"; espera "versão que falha volta sozinha" 2 "$(instala)"; inteiro "4 depois das tentativas" 2
echo "Cortar a luz"
for t in 0.1 0.5 0.8; do sleep 6; echo "# corte $t" >> "$W/pub/kit/central-rapida.py"; n=$(( $(numero) + 1 )); publica $n
  "$LAB/x.sh" 'setsid -f python3 ~/.local/share/kit-visual/atualizar.py --instalar >/tmp/i.txt 2>&1 </dev/null'; for _ in $(seq 1 500); do [ -e "$K/versoes/no-meio.json" ] && break; sleep .02; done
  sleep $t; "$LAB/entrar.sh"; sleep 14; inteiro "5 corte $t" "$(numero)"; done
echo "Atualizar e voltar"
n=$(numero); publica $((n+1)); x "xfconf-query -c xfwm4 -p /general/workspace_count -s 3"; espera "atualiza" 0 "$(instala)"; inteiro "6 atualizar" $((n+1)); espera "respeita o que ela mudou" 3 "$(x 'xfconf-query -c xfwm4 -p /general/workspace_count')"
x 'python3 ~/.local/share/kit-visual/atualizar.py --voltar' >/dev/null; inteiro "7 voltar" "$n"
echo "Desfazer"; x '~/Downloads/kit-notebook/montar-visual.sh --desfazer' | tail -1; sleep 3; espera "configuração igual à de antes" igual "$(diff -r -q "$W/antes.$$/xfce4" "$H/.config/xfce4" >/dev/null && echo igual || echo diferente)"
pkill -f 'http.server --bind 127.0.0.1 8099'; echo; [ $ERROS = 0 ] && echo "TUDO CERTO" || { echo "$ERROS ERRO(S)"; exit 1; }
