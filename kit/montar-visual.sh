#!/bin/bash
# Monta a barra, a dock e a central rápida no Xfce, igual às fotos da pasta fotos.
# Só mexe na pasta da pessoa, não usa sudo e nunca apaga nada: o que sai vai para uma pasta de cópia.
#   ./montar-visual.sh             monta
#   ./montar-visual.sh --desfazer  volta ao que era antes da primeira montagem
#   ./montar-visual.sh --atualizar NUMERO  usado pelo atualizar.py: troca só os arquivos e respeita o que ela mudou.
#                                          NUMERO é a versão que estava montada
set -u
: "${HOME:?}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
PASTA="$HOME/.local/share/kit-visual"
COPIA="$PASTA/copia-antes"
APPS="$HOME/.local/share/applications"
SERVICOS="$HOME/.local/share/dbus-1/services"
INICIO="$HOME/.config/autostart"
GTK="$HOME/.config/gtk-3.0"
ID=br.kit.CentralRapida
AJUSTES="$HOME/.config/kit-visual.json"
EU="$(id -un)"
ligar_painel(){ trap - HUP INT TERM; setsid -f xfce4-panel >/dev/null 2>&1 </dev/null; sleep 2; }
parar_painel(){ # pelo D-Bus, porque "xfce4-panel --quit" abre uma janela de erro e fica esperando se a barra não estiver pronta
  local sm; sm="$(tr '\0' '\n' 2>/dev/null < "/proc/$(pgrep -u "$EU" -x xfce4-panel | head -n 1)/environ" | sed -n 's/^SESSION_MANAGER=//p')"
  [ -n "$sm" ] && export SESSION_MANAGER="$sm" # a próxima barra entra na sessão dela mesmo se isto rodar por fora
  gdbus call --session --timeout 8 --dest org.xfce.Panel --object-path /org/xfce/Panel --method org.xfce.Panel.Terminate false >/dev/null 2>&1
  for _ in $(seq 1 16); do pgrep -u "$EU" -x xfce4-panel >/dev/null || return 0; sleep .5; done
  pkill -u "$EU" -x xfce4-panel; sleep 1; }
guardar(){ # move um arquivo para a pasta de removidos, se existir
  [ -e "$1" ] && mkdir -p "$SAIU" && mv -f -- "$1" "$SAIU/"; return 0; }

[ "${XDG_SESSION_TYPE:-x11}" = "wayland" ] && { echo "A miniatura da dock só funciona na sessão X11 (Xorg)."; exit 1; }
xfconf-query -c xfce4-panel -l >/dev/null 2>&1 || { echo "Rode num terminal aberto dentro da sessão dela, sem sudo. Nada foi mudado."; exit 1; }

if [ "${1:-}" = "--desfazer" ]; then
  [ -e /etc/lightdm/lightdm-gtk-greeter.conf.d/90-kit-visual.conf ] && {
    echo "Desfaça primeiro a tela de bloqueio (e a de ligar, se estiver em uso: sudo $AQUI/abertura/instalar-abertura.sh --desfazer): sudo $AQUI/tela-de-bloqueio/instalar-bloqueio.sh --desfazer $EU"; exit 1; }
  [ -d "$COPIA/xfce4" ] || { echo "Não achei a cópia de antes. Nada foi mudado."; exit 1; }
  SAIU="$PASTA/removido-$(date +%Y%m%d-%H%M%S)"; VOLTA="$HOME/.config/xfce4-voltando-$$"; mkdir -p "$SAIU"
  cp -a "$COPIA/xfce4" "$VOLTA" || { echo "Não consegui trazer a cópia de volta. Nada foi mudado; ela continua em $COPIA."; exit 1; }
  trap '' HUP INT TERM # são poucos segundos: fechar o terminal agora deixaria tudo pela metade
  parar_painel; pkill -u "$EU" -x xfconfd; sleep 1
  mv -- "$HOME/.config/xfce4" "$SAIU/xfce4" && mv -T -- "$VOLTA" "$HOME/.config/xfce4"; pkill -u "$EU" -x xfconfd
  guardar "$GTK/gtk.css"; [ -f "$COPIA/gtk.css" ] && cp -a "$COPIA/gtk.css" "$GTK/gtk.css"
  guardar "$SERVICOS/$ID.service"; guardar "$AJUSTES"; guardar "$INICIO/kit-conferir.desktop"; guardar "$INICIO/kit-ao-passar.desktop"
  pkill -u "$EU" -f "$PASTA/ao-passar.py"
  for a in "$ID" kit-powerpoint-online kit-word-online kit-youtube-site kit-lixeira; do guardar "$APPS/$a.desktop"; done
  for a in firefox thunar mintinstall xfce-settings-manager xfce4-screenshooter; do # só os que o kit criou
    grep -qs "^X-Kit-Visual=" "$APPS/$a.desktop" && guardar "$APPS/$a.desktop"; done
  for a in "$HOME"/.themes/Kit-*; do guardar "$a"; done
  [ -d "$COPIA/autostart" ] && cp -a "$COPIA/autostart/." "$INICIO/"
  mv -- "$COPIA" "$SAIU/copia-antes" # se montar outra vez, guarda uma cópia nova
  ligar_painel; pgrep -u "$EU" -x xfdesktop >/dev/null && xfdesktop --reload
  echo "Pronto, voltou ao que era. Saia da sessão e entre de novo para conferir."
  exit 0
fi

ATUALIZAR=""; [ "${1:-}" = "--atualizar" ] && ATUALIZAR="${2:-0}"
[ -n "$ATUALIZAR" ] && [ ! -d "$COPIA" ] && { echo "O kit não está montado nesta conta."; exit 1; }

# ---------- 1. conferir ----------
falta=""
for p in xfce4-docklike-plugin xfce4-whiskermenu-plugin xfce4-pulseaudio-plugin xfce4-power-manager-plugins \
         xfce4-screenshooter xfce4-taskmanager xfce4-notifyd xsct pulseaudio-utils python3-gi gir1.2-gtk-3.0 librsvg2-common; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "ok installed" || falta="$falta $p"
done
[ -n "$falta" ] && { echo "Falta instalar:$falta"; echo "Rode: sudo apt install$falta"; exit 1; }

# ---------- 2. cópia de segurança (só na primeira vez) ----------
mkdir -p "$PASTA" "$APPS" "$GTK" "$INICIO" "$SERVICOS"
mapfile -t DOCKS < <(grep -lsE '^Exec=(.*/)?plank( |$)' "$INICIO"/*.desktop) # a dock antiga pode ter sido criada com outro nome
if [ ! -d "$COPIA" ]; then # só ganha o nome final quando tudo foi copiado
  sleep 6 # o Xfce leva até 5 segundos para gravar no disco um ajuste que acabou de mudar
  T="$PASTA/copia-incompleta-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$T"
  cp -a "$HOME/.config/xfce4" "$T/xfce4" &&
  { [ ! -e "$GTK/gtk.css" ] || cp -a "$GTK/gtk.css" "$T/gtk.css"; } &&
  { [ ${#DOCKS[@]} -eq 0 ] || { mkdir "$T/autostart" && cp -a -- "${DOCKS[@]}" "$T/autostart/"; }; } &&
  mv -T -- "$T" "$COPIA" || { echo "Não consegui guardar a cópia. Parei aqui, sem mudar nada."; exit 1; }
fi

# ---------- 3. arquivos do kit ----------
N="$(sed -n 's/.*"numero": *\([0-9]*\).*/\1/p' "$AQUI/versao.json" 2>/dev/null | head -n 1)"; N="${N:-1}"
if [ "$AQUI" != "$PASTA/versoes/$N" ]; then # guarda esta versão inteira, para o botão de voltar
  mkdir -p "$PASTA/versoes"; T="$(mktemp -d "$PASTA/versoes/.guardando-XXXXXX")"; chmod 755 "$T"
  tar -C "$AQUI" --exclude=./fotos --exclude=./PROMPT.txt --exclude=__pycache__ -cf - . | tar -C "$T" -xf - || { echo "Não consegui guardar a versão. Parei aqui."; exit 1; }
  [ -e "$PASTA/versoes/$N" ] && mv -T -- "$PASTA/versoes/$N" "$PASTA/versoes/.velha-$N-$(date +%Y%m%d-%H%M%S)"
  mv -T -- "$T" "$PASTA/versoes/$N"; fi
for a in icones central-rapida.py posicao.py tema.py seguranca.py atualizar.py ao-passar.py abertura.py chave; do # troca inteiro de uma vez: falta de luz não deixa arquivo pela metade
  [ -d "$AQUI/$a" ] && { cp -r "$AQUI/$a" "$PASTA/"; continue; }
  [ -e "$AQUI/$a" ] && cp "$AQUI/$a" "$PASTA/$a.novo" && mv -f -- "$PASTA/$a.novo" "$PASTA/$a"; done
[ -z "$ATUALIZAR" ] && [ -e "$AQUI/versao.json" ] && cp "$AQUI/versao.json" "$PASTA/versao.json"
chmod +x "$PASTA/central-rapida.py"
por(){ # canal, propriedade, tipo, valor. Numa atualização não passa por cima do que ela mudou
  [ -n "$ATUALIZAR" ] && xfconf-query -c "$1" -p "$2" >/dev/null 2>&1 && return 0
  xfconf-query -c "$1" -p "$2" -n -t "$3" -s "$4"; }
cat > "$SERVICOS/$ID.service" <<X
[D-BUS Service]
Name=$ID
Exec=/usr/bin/python3 "$PASTA/central-rapida.py" --gapplication-service
X
# toda vez que ela liga e entra, procura se há versão nova e avisa. Espera dois minutos para não pesar na hora de ligar;
# sem internet, tenta mais duas vezes e desiste
cat > "$INICIO/kit-conferir.desktop" <<X
[Desktop Entry]
Type=Application
Name=Procurar versão nova do kit
NoDisplay=true
Exec=sh -c "sleep 120; exec nice python3 $PASTA/atualizar.py --conferir --agora --avisar --insistir"
X
cat > "$INICIO/kit-ao-passar.desktop" <<X
[Desktop Entry]
Type=Application
Name=Abrir a central com o mouse
NoDisplay=true
Exec=/usr/bin/python3 -I $PASTA/ao-passar.py
X
icone(){ # desenho do kit, ícones do próprio aplicativo que o Mint já traz (o primeiro que existir, no tamanho grande)
  local n d
  for n in ${2:-}; do for d in Mint-Y/apps/48@2x hicolor/128x128/apps hicolor/256x256/apps Mint-Y/apps/48; do
    [ -e "/usr/share/icons/$d/$n.png" ] && { echo "/usr/share/icons/$d/$n.png"; return; }; done; done
  echo "$PASTA/icones/$1.svg"; }
atalho(){ # arquivo, nome, comando, ícone, categorias
cat > "$APPS/$1.desktop" <<X
[Desktop Entry]
Type=Application
Name=$2
Exec=$3
Icon=$4
Terminal=false
Categories=$5;
X
}
if command -v firefox >/dev/null; then ABRE="firefox --new-window"; else ABRE=xdg-open; fi
atalho "$ID" "Central rápida" "gapplication launch $ID" "$(icone central)" "Settings"
atalho kit-powerpoint-online "PowerPoint Online" "$ABRE https://powerpoint.cloud.microsoft/" "$(icone apresentacoes ms-powerpoint)" "Office;Education"
atalho kit-word-online "Word Online" "$ABRE https://word.cloud.microsoft/" "$(icone textos ms-word)" "Office;Education"
atalho kit-youtube-site "YouTube" "$ABRE https://www.youtube.com/" "$(icone videos 'web-google-youtube YouTube-youtube.com youtube')" "Network;Education"
LIXEIRA=user-trash; [ -d /usr/share/icons/Mint-Y/places ] || LIXEIRA="$(icone lixeira)" # pelo nome, acompanha a cor que ela escolher
atalho kit-lixeira "Lixeira" "exo-open trash:///" "$LIXEIRA" "Utility"
# mesmos programas do Mint, só com nome mais simples
simples(){ # programa, nome, ícone (ou -)
  local de="/usr/share/applications/$1.desktop" para="$APPS/$1.desktop"
  if [ -f "$de" ] && { [ ! -f "$para" ] || grep -qs "^X-Kit-Visual=" "$para"; }; then
    awk -v nome="$2" -v icone="$3" '
      /^\[/ { principal = ($0 == "[Desktop Entry]"); print; if (principal) { print "Name=" nome; print "X-Kit-Visual=1" } next }
      principal && /^Name(\[|=)/ { next }
      principal && icone != "-" && /^Icon=/ { print "Icon=" icone; next }
      { print }' "$de" > "$para"; fi; }
simples firefox "Firefox" "$(icone navegador 'firefox org.mozilla.firefox')"; simples thunar "Arquivos" -
simples mintinstall "Programas" "$(icone programas mintinstall)"
simples xfce-settings-manager "Configurações" -; simples xfce4-screenshooter "Tirar print" -
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null

# ---------- 4. janelas e bateria ----------
por xfce4-power-manager /xfce4-power-manager/show-panel-label int 1
wm(){ por xfwm4 "/general/$1" "$2" "$3"; }
wm use_compositing bool true        # a miniatura foi testada com isto ligado
wm show_frame_shadow bool false; wm show_popup_shadow bool false; wm show_dock_shadow bool false
for x in show-home show-filesystem show-trash; do por xfce4-desktop /desktop-icons/file-icons/$x bool false; done
wm button_layout string "|HMC"; wm title_alignment string left; wm workspace_count int 1
wm wrap_windows bool false          # arrastar até a beirada encaixa a janela na metade
# a janela de Salvar abria mais alta que a tela e escondia os botões
gsettings set org.gtk.Settings.FileChooser window-size "(860, 540)" 2>/dev/null

# ---------- 5. teclas iguais às do Windows ----------
tecla(){ por xfce4-keyboard-shortcuts "/commands/custom/$1" string "$2"; }
tecla "Super_L" "xfce4-popup-whiskermenu"; tecla "Print" "xfce4-screenshooter"
tecla "<Primary><Alt>Delete" "xfce4-taskmanager"; tecla "<Super>e" "thunar"; tecla "<Super>l" "xflock4"
tecla "<Super>a" "gapplication launch $ID"
por keyboards /Default/Numlock bool true; por keyboards /Default/RestoreNumlock bool true # teclado numérico já ligado

# ---------- 6. fundo do kit em cada tela, só na primeira vez ----------
if [ ! -f "$AJUSTES" ]; then
  for m in $(xrandr --query 2>/dev/null | awk '/ connected/{print $1}'); do
    B="/backdrop/screen0/monitor$m/workspace0"
    xfconf-query -c xfce4-desktop -p "$B/last-image" -n -t string -s "$PASTA/fundo-"
    xfconf-query -c xfce4-desktop -p "$B/image-style" -n -t int -s 5
  done; fi

# ---------- 7. barra, dock e cores, na posição e na cor que ela escolheu ----------
for a in "${DOCKS[@]}"; do sed -i -e '/^Hidden=/d' -e '/^\[Desktop Entry\]/a Hidden=true' "$a"; done
pkill -u "$EU" -x plank 2>/dev/null
command -v dbus-send >/dev/null && dbus-send --session --type=method_call --dest=org.freedesktop.DBus / org.freedesktop.DBus.ReloadConfig
if [ -n "$ATUALIZAR" ] && [ -f "$AQUI/migrar.sh" ]; then bash "$AQUI/migrar.sh" "$ATUALIZAR" || exit 1; fi
if [ -n "$ATUALIZAR" ]; then COMO=--atualizar; else COMO=--montar; fi
python3 "$PASTA/posicao.py" $COMO || { echo "Não consegui montar a barra. Para voltar atrás: $AQUI/montar-visual.sh --desfazer"; exit 1; }
pgrep -u "$EU" -x xfdesktop >/dev/null && xfdesktop --reload
pkill -u "$EU" -f "$PASTA/ao-passar.py"
setsid -f sh -c "sleep 1; exec /usr/bin/python3 -I '$PASTA/ao-passar.py'" >/dev/null 2>&1 </dev/null
sync # sem bateria, a luz pode acabar a qualquer hora
echo "Visual montado. Para voltar atrás: $AQUI/montar-visual.sh --desfazer"
