#!/usr/bin/env python3
"""Barra e dock: onde ficam, de que tamanho e se somem sozinhas.

É a página "Barra e dock" da central rápida e também o único lugar onde os
painéis do Xfce são configurados. Pela linha de comando:
  posicao.py --aplicar MODO [--tamanho 1 a 7] [--esconder sim|nao] [--barra flutuando|transparente|cheia]
  posicao.py --montar    (montar-visual.sh) refaz tudo de fábrica, na posição que ela tiver escolhido
  posicao.py --atualizar (montar-visual.sh --atualizar) só acrescenta o que falta, sem mexer no que ela mudou
Modos: embaixo, esquerda, direita, barra-embaixo, windows.

A barra é feita de três painéis encostados (1 esquerda, 3 meio, 4 direita). Assim o
relógio fica no centro exato da tela, não importa quantos ícones existam na direita.
A dock é o painel 2. No modo windows existe um painel só, o 1.
"""
import argparse
import contextlib
import fcntl
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

NOME = "Barra e dock"
DICA = "Posição e tamanho"
PASTA = os.path.expanduser("~/.local/share/kit-visual")
APPS = os.path.expanduser("~/.local/share/applications")
PAINEL = os.path.expanduser("~/.config/xfce4/panel")
CENTRAL = "br.kit.CentralRapida.desktop"

# modo: nome na página, lado da barra, lado da dock (None: os programas moram na barra)
MODOS = {
    "embaixo": ("Embaixo", "cima", "baixo"),
    "esquerda": ("Esquerda", "cima", "esquerda"),
    "direita": ("Direita", "cima", "direita"),
    "barra-embaixo": ("Em cima", "baixo", "cima"),
    "windows": ("Igual ao Windows", "baixo", None),
}
# do menor ao maior: ícone da dock, ícone dos programas no modo windows, altura da barra no modo windows
TAMANHOS = {1: (38, 26, 42), 2: (42, 28, 44), 3: (46, 30, 46), 4: (50, 32, 48), 5: (54, 35, 51), 6: (58, 37, 53), 7: (62, 40, 56)}
NOMES_TAMANHO = {1: "Pequeno", 4: "Médio", 7: "Grande"}
TAMANHO_ANTIGO = {"pequeno": 1, "medio": 4, "grande": 7}  # até a versão 3 eram só três
ALTURA_BARRA = 40

# número de encaixe do painel na tela: SnapPosition, em panel-window.c do xfce4-panel 4.20
BARRA = {"cima": (6, 9, 2), "baixo": (8, 10, 4)}  # esquerda, meio, direita
DOCK = {"cima": 9, "baixo": 10, "esquerda": 7, "direita": 3}
ESTILOS = {"flutuando": "Flutuando", "transparente": "Transparente", "cheia": "Cheia"}  # só da barra fina; a do Windows é cheia
MARGEM = {"cima": "top", "baixo": "bottom", "esquerda": "left", "direita": "right"}
# itens: 1 menu, 2 espaço, 3 relógio, 5 bandeja, 6 som, 7 central, 8 bateria, 9 respiro do fim, 20 programas.
# 21 a 24 são espaços que só aparecem em alguns modos. O painel dá ao item novo o menor número livre, então
# eles ficam longe para não se misturar com o que ela colocar.
DO_KIT = {1, 2, 3, 5, 6, 7, 8, 9, 20, 21, 22, 23, 24}

# o menu pergunta pela central, que oferece "Atualizar e desligar". Se ela não abrir, ou se for uma versão antiga
# que não tem essa pergunta, vai pelo caminho comum
SAIR = "sh -c 'grep -qs \"def perguntar\" " + PASTA + "/central-rapida.py && gapplication action br.kit.CentralRapida %s || xfce4-session-logout %s'"
FIXOS_MENU = ("firefox thunar kit-word-online kit-powerpoint-online kit-youtube-site libreoffice-writer libreoffice-impress "
              "libreoffice-calc org.gnome.Calculator mintinstall xfce4-screenshooter xfce-settings-manager").split()
FIXOS_DOCK = "firefox thunar kit-powerpoint-online kit-word-online kit-youtube-site mintinstall kit-lixeira".split()

CSS = """/* escrito por posicao.py a cada mudança de posição: não edite aqui */
#whiskermenu-1 button { padding: 0 12px; }
#whiskermenu-1 label, #clock-3 label { font-weight: 600; }
#docklike-plugin button, #docklike-plugin button:hover { margin: 0; border-radius: 14px; background-color: transparent; }
#docklike-plugin button:hover { background-color: {bloco}; }
/* cantos redondos na miniatura e no menu */
.xfce-docklike-window .menu_item { border-radius: 13px; }
.xfce-docklike-window .menu_item label { font-size: 10px; font-weight: normal; }
#whiskermenu-window > frame, #whiskermenu-window > stack > frame { border-radius: 18px; }
/* calendário do relógio */
calendar { background-color: {painel}; color: {texto}; border-color: {borda}; }
calendar.header, calendar.button { background-color: {painel}; color: {texto}; border-color: {painel}; }
calendar.highlight { color: {texto2}; }
calendar:indeterminate { color: {trilho}; }
calendar:selected { background-color: {destaque}; color: #ffffff; border-radius: 6px; }
"""
# dock flutuante: o painel dela é transparente e só o miolo tem cor
CSS_DOCK = """#docklike-plugin { background-color: {barra}; border: 1px solid {borda}; border-radius: 22px; padding: %s; margin-%s: 10px; }
#docklike-plugin button { padding: 0; }
"""
# barra fina flutuando: três pedaços soltos, da cor da dock
CSS_FLUTUANDO = """#whiskermenu-1 button, #clock-3 button, #clock-3.button, #pulseaudio-6 button, #power-manager-plugin-8 button,
#launcher-7 button { background-color: {barra}; border: 1px solid {borda}; border-radius: 16px; margin: 4px 0; }
#whiskermenu-1 button { padding: 0 14px; margin-left: 10px; }
#clock-3 button, #clock-3.button { padding: 0 16px; }
/* bandeja, som, bateria e central formam um pedaço só. Margem na bandeja desalinha os ícones dela, então a ponta
   esquerda é um desenho por trás (a central pinta na cor escolhida) */
#systray-5 > box { min-width: 14px; background-image: url("file://PASTA/bandeja.svg"), linear-gradient(to bottom, transparent 10%, {borda} 10%, {borda} 12.5%,
  {barra} 12.5%, {barra} 87.5%, {borda} 87.5%, {borda} 90%, transparent 90%);
  background-size: 18px 40px, 100% 40px; background-position: 0 0, 18px 0; background-repeat: no-repeat; }
#pulseaudio-6 button, #power-manager-plugin-8 button { border-left-width: 0; border-right-width: 0; border-radius: 0; padding: 0 5px; }
#launcher-7 button { border-left-width: 0; border-radius: 0 16px 16px 0; padding: 0 12px 0 6px; }
#whiskermenu-1 button:hover, #clock-3 button:hover, #pulseaudio-6 button:hover, #power-manager-plugin-8 button:hover,
#launcher-7 button:hover { background-color: {bloco}; }
"""
# transparente: a sombra é o que deixa ler as letras em cima de uma foto clara
CSS_TRANSPARENTE = """#whiskermenu-1 label, #clock-3 label, #power-manager-plugin-8 label { text-shadow: 0 1px 3px rgba(0, 0, 0, .8); }
#whiskermenu-1 image, #systray-5 image, #pulseaudio-6 image, #power-manager-plugin-8 image, #launcher-7 image { -gtk-icon-shadow: 0 1px 3px rgba(0, 0, 0, .8); }
"""
CSS_WINDOWS = """#docklike-plugin { margin: 0 6px; }
#docklike-plugin button { padding: 0 7px; border-radius: 10px; }
"""


# ---------- configuração do Xfce ----------
def U(numero):
    return GLib.Variant("u", numero)


def variante(valor):
    if isinstance(valor, GLib.Variant):
        return valor
    if isinstance(valor, (list, tuple)):
        return GLib.Variant("av", [variante(v) for v in valor])
    return GLib.Variant({bool: "b", int: "i", float: "d", str: "s"}[type(valor)], valor)


def dbus(nome, caminho, metodo, argumentos=None):
    return Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
        nome, caminho, nome, metodo, argumentos, None, Gio.DBusCallFlags.NONE, 10000, None).unpack()


def xfconf(metodo, tipos, *argumentos):
    """Direto pelo D-Bus: um xfconf-query por valor levaria segundos num notebook fraco."""
    return dbus("org.xfce.Xfconf", "/org/xfce/Xfconf", metodo, GLib.Variant("(s" + tipos + ")", ("xfce4-panel",) + argumentos))


def ler(base):
    try:
        return xfconf("GetAllProperties", "s", base)[0]
    except GLib.Error:  # ainda não existe
        return {}


def painel(numero, encaixe, itens, altura, cor, comprimento=0.0, icone=18, em_pe=False, esconder=False):
    """comprimento em % da tela; 0 = do tamanho do que tem dentro."""
    base = "/panels/panel-%d/" % numero
    return {base + chave: valor for chave, valor in {
        "position": "p=%d;x=0;y=0" % encaixe, "position-locked": True, "mode": U(int(em_pe)),
        "size": U(altura), "icon-size": U(icone), "length": comprimento or 1.0, "length-adjust": not comprimento,
        "autohide-behavior": U(int(esconder)), "enable-struts": True,  # 1 = some só quando uma janela precisa do lugar
        "background-style": U(1), "background-rgba": cor, "plugin-ids": itens}.items()}


def paineis(modo, tamanho, esconder, cor, extras, altura_tela):
    """Quais painéis existem neste modo e onde fica cada um. Devolve também o tamanho do ícone dos programas."""
    _, lado, lado_dock = MODOS[modo]
    icone, icone_barra, altura = TAMANHOS[tamanho]
    esquerda, meio, direita = BARRA[lado]
    if not lado_dock:
        return [1], icone_barra, painel(1, esquerda, [1, 20, 2, *extras, 5, 6, 8, 3, 7, 9], altura, cor, 100.0, 20,
                                        esconder=esconder)
    config = painel(1, esquerda, [1], ALTURA_BARRA, cor, 34.0)
    config.update(painel(3, meio, [2, 3, 21], ALTURA_BARRA, cor, 34.0))
    config.update(painel(4, direita, [22, *extras, 5, 6, 8, 7, 9], ALTURA_BARRA, cor, 34.0))
    if lado_dock in ("esquerda", "direita"):
        # em pé ela mora numa faixa que não chega na barra: solta, com muitos programas abertos, cobriria o menu
        icone = min(icone, 56)
        config.update(painel(2, DOCK[lado_dock], [23, 20, 24], icone + 34, [0.0] * 4,
                             100.0 * (altura_tela - 2 * ALTURA_BARRA) / altura_tela, em_pe=True, esconder=esconder))
    else:
        config.update(painel(2, DOCK[lado_dock], [20], icone + 34, [0.0] * 4, esconder=esconder))
    return [1, 3, 4, 2], icone, config


def programas(nomes, fim):
    pastas = (APPS, "/usr/share/applications")
    return [nome + fim for nome in nomes if any(os.path.isfile("%s/%s.desktop" % (pasta, nome)) for pasta in pastas)]


def itens():
    """O que mora na barra e na dock: número do item, tipo e opções."""
    lista = {
        1: ("whiskermenu", {  # no jeito do menu Iniciar: busca em cima, fixados em grade, pessoa e desligar embaixo
            "button-title": " Menu", "show-button-icon": True, "button-icon": PASTA + "/icones/menu.svg",
            "menu-width": 600, "menu-height": 600, "menu-opacity": 99,  # com 100 os cantos ficam pretos
            "view-mode": 0, "launcher-icon-size": 3,
            "launcher-show-description": False, "default-category": 0, "position-profile-alternate": True,
            "position-search-alternate": False, "position-categories-alternate": False,
            "position-categories-horizontal": True, "category-show-name": False, "category-icon-size": 1,
            "recent-items-max": 12, "command-lockscreen": "xflock4", "command-suspend": "xfce4-session-logout --suspend",
            "command-restart": SAIR % ("reiniciar", "--reboot"), "command-shutdown": SAIR % ("desligar", "--halt"),
            "confirm-session-command": False,  # quem pergunta é a central
            "favorites": programas(FIXOS_MENU, ".desktop")}),
        2: ("separator", {"expand": True, "style": U(0)}),
        3: ("clock", {"mode": U(2), "tooltip-format": "", "digital-date-format": "%d/%m/%Y", "digital-date-font": "Sans 9"}),
        5: ("systray", {"icon-size": 18, "square-icons": True}),
        6: ("pulseaudio", {"enable-keyboard-shortcuts": True}),
        7: ("launcher", {"items": [CENTRAL], "disable-tooltips": True}),  # o nome tampava a central
        8: ("power-manager-plugin", {}),
        9: ("separator", {"style": U(0)}),
        20: ("docklike", {}),
    }
    for espaco in (21, 22, 23, 24):
        lista[espaco] = ("separator", {"expand": True, "style": U(0)})
    for sim, comandos in ((True, "settings lockscreen suspend restart shutdown"),
                          (False, "switchuser logoutuser hibernate logout menueditor profile")):
        lista[1][1].update({"show-command-" + comando: sim for comando in comandos.split()})
    config = {}
    for numero, (tipo, opcoes) in lista.items():
        config["/plugins/plugin-%d" % numero] = tipo
        config.update({"/plugins/plugin-%d/%s" % (numero, chave): valor for chave, valor in opcoes.items()})
    return config


def itens_do_modo(modo):
    """O pouco que muda nos itens quando a barra vira a do Windows: relógio em duas linhas e menu só com o desenho."""
    windows = modo == "windows"
    return {
        "/plugins/plugin-1/show-button-title": not windows,
        "/plugins/plugin-3/digital-layout": U(1 if windows else 3),  # 1 = hora em cima da data, 3 = uma linha só
        "/plugins/plugin-3/digital-time-format": "%H:%M" if windows else "%a %d %b, %H:%M",
        "/plugins/plugin-3/digital-time-font": "Sans 9" if windows else "Sans Bold 10",
    }


def gravar_dock(nucleo, icone, de_fabrica):
    """Arquivo do docklike. Os programas que ela prendeu na dock ficam como estão."""
    caminho = PAINEL + "/docklike-20.rc"
    arquivo = GLib.KeyFile()
    try:
        arquivo.load_from_file(caminho, GLib.KeyFileFlags.NONE)
    except GLib.Error:
        pass
    padrao = {"showPreviews": "true", "previewScale": "0.3", "previewSleep": "3000", "noWindowsListIfSingle": "false",
              "indicatorColorFromTheme": "false", "indicatorColor": "rgb(223,232,255)", "inactiveColor": "rgb(223,232,255)",
              "indicatorStyle": "3", "inactiveIndicatorStyle": "3",
              "pinned": "".join(programas(FIXOS_DOCK, ";"))}
    try:
        tem = set(arquivo.get_keys("user")[0])
    except GLib.Error:
        tem = set()
    for chave, valor in padrao.items():
        if chave not in tem or (de_fabrica and chave != "pinned"):
            arquivo.set_value("user", chave, valor)
    arquivo.set_value("user", "forceIconSize", "true")
    arquivo.set_value("user", "iconSize", str(icone))
    nucleo.gravar(caminho, arquivo.to_data()[0])


# ---------- escolha dela ----------
def some_sozinha(dados, modo):
    """Enquanto ela não escolher, a dock some quando uma janela precisa do lugar (a tela é baixa: fixa, ela corta
    a janela e sobra uma faixa vazia). A barra igual à do Windows fica sempre à vista."""
    return bool(dados.get("esconder_dock")) if dados.get("escolheu_esconder") else MODOS[modo][2] is not None


def escolha(dados):
    modo = dados.get("posicao") if dados.get("posicao") in MODOS else "embaixo"
    tamanho = TAMANHO_ANTIGO.get(dados.get("tamanho"), dados.get("tamanho"))
    return (modo, tamanho if tamanho in TAMANHOS else 4, some_sozinha(dados, modo),
            dados.get("estilo_barra") if dados.get("estilo_barra") in ESTILOS else "flutuando")


# ---------- desligar e ligar a barra ----------
@contextlib.contextmanager
def uma_por_vez():
    """Cor e posição mexem nos mesmos arquivos e na mesma barra: a segunda troca espera a primeira acabar."""
    pasta = os.open(PASTA, os.O_RDONLY)
    try:
        fcntl.flock(pasta, fcntl.LOCK_EX)
        yield
    finally:
        os.close(pasta)


def ligada():
    return dbus("org.freedesktop.DBus", "/org/freedesktop/DBus", "NameHasOwner", GLib.Variant("(s)", ("org.xfce.Panel",)))[0]


def espera(condicao, segundos):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return False


def parar():
    """Fecha a barra e devolve as variáveis com que ela rodava, para a próxima nascer igual.

    Não usar Terminate(true), "xfce4-panel -r" nem "--quit": no primeiro, a barra nova às vezes nasce antes
    de a velha sair, acha que já existe uma e desiste (3 vezes em 30 no teste); os outros abrem janela de erro."""
    ambiente = {chave: valor for chave, valor in os.environ.items() if chave != "LC_ALL"}
    pid = 0
    try:
        pid = dbus("org.freedesktop.DBus", "/org/freedesktop/DBus", "GetConnectionUnixProcessID",
                   GLib.Variant("(s)", ("org.xfce.Panel",)))[0]
        with open("/proc/%d/environ" % pid) as arq:
            ambiente = dict(par.split("=", 1) for par in arq.read().split("\0") if "=" in par)
        dbus("org.xfce.Panel", "/org/xfce/Panel", "Terminate", GLib.Variant("(b)", (False,)))
    except (GLib.Error, OSError):  # não estava ligada
        pass
    if not espera(lambda: not ligada(), 10) and pid:  # travou e não sai por bem
        os.kill(pid, signal.SIGKILL)
        espera(lambda: not ligada(), 3)
    return ambiente


def ligar(ambiente):
    for _ in range(3):
        subprocess.Popen(["xfce4-panel"], env=ambiente, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if espera(ligada, 10):
            return True
    return False


def religar():
    return ligar(parar())


# ---------- fazer a troca ----------
def trocar(nucleo, quer, de_fabrica=False):
    """Prepara tudo com a barra ligada. Ela só some no instante de gravar, e sempre volta.
    de_fabrica: refaz também as opções dos itens, menos os programas que ela prendeu."""
    dados = nucleo.ler_ajustes()
    modo, tamanho, esconder, estilo = escolha(quer)
    primeira = de_fabrica and "posicao" not in dados  # primeira montagem: a barra que existia sai inteira
    lado = MODOS[modo][2]
    if lado:
        css = CSS_DOCK % ("8px 10px" if lado in ("cima", "baixo") else "10px 8px", MARGEM[lado])
        if estilo == "flutuando":
            css += CSS_FLUTUANDO.replace("PASTA", PASTA)
        elif estilo == "transparente":
            css += CSS_TRANSPARENTE
    else:
        css = CSS_WINDOWS
    nucleo.gravar(PASTA + "/dock.css", CSS + css)
    tela = nucleo.tamanho_da_tela()
    nucleo.aplicar_cor(dados["cor"], dados.get("claro", False), primeira, *tela)

    # itens e painéis que ela tiver colocado por conta própria continuam
    antes, existem = ({}, {}) if primeira else (ler("/panels"), ler("/plugins"))
    atuais = antes.get("/panels")
    atuais = atuais if isinstance(atuais, list) else []
    usados = [i for n in atuais if n in (1, 3, 4) for i in antes.get("/panels/panel-%d/plugin-ids" % n, [])]
    extras = [i for i in dict.fromkeys(usados) if i not in DO_KIT and "/plugins/plugin-%d" % i in existem]
    tom = nucleo.paleta(dados["cor"])["barra"]
    cor = [int(tom[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [0.0 if nucleo.barra_sem_fundo({"posicao": modo, "estilo_barra": estilo}) else 1.0]
    ordem, icone, config = paineis(modo, tamanho, esconder, cor, extras, tela[1])
    ordem += [n for n in atuais if n not in (1, 2, 3, 4)]
    novos = itens()
    # número do kit ocupado por outro tipo de item (configuração perdida numa queda de luz): refaz o item inteiro
    perdidos = tuple(chave for chave, tipo in novos.items() if chave.count("/") == 2 and existem.get(chave, tipo) != tipo)
    for chave, valor in novos.items():
        if chave not in existem or chave.startswith(perdidos) or (de_fabrica and not chave.endswith("/favorites")):
            config[chave] = valor
    config.update(itens_do_modo(modo))
    config.update({"/configver": 2, "/panels": ordem, "/panels/dark-mode": True})

    for sinal in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):  # fechar o terminal agora deixaria a barra pela metade
        signal.signal(sinal, lambda *_: None)
    ambiente = parar()
    try:
        for raiz in ("/panels", "/plugins") if primeira else ():
            with contextlib.suppress(GLib.Error):
                xfconf("ResetProperty", "sb", raiz, True)
        for chave, valor in config.items():
            xfconf("SetProperty", "sv", chave, variante(valor))
        gravar_dock(nucleo, icone, de_fabrica)
        os.makedirs(PAINEL + "/launcher-7", exist_ok=True)
        if os.path.isfile(APPS + "/" + CENTRAL):
            shutil.copy(APPS + "/" + CENTRAL, PAINEL + "/launcher-7/")
        dados = nucleo.ler_ajustes()
        dados.update(posicao=modo, tamanho=tamanho, esconder_dock=esconder, estilo_barra=estilo)
        if quer.get("escolheu_esconder"):
            dados["escolheu_esconder"] = True
        nucleo.gravar(nucleo.AJUSTES, json.dumps(dados))
    finally:
        ligou = ligar(ambiente)
    return ligou


# ---------- página da central ----------
def desenho(modo):
    """Telinha com a barra e a dock no lugar em que elas vão ficar."""
    _, barra, dock = MODOS[modo]
    partes = ['<rect x="1" y="1" width="70" height="42" rx="5" fill="#ffffff" fill-opacity=".14" stroke="#ffffff" stroke-width="1.6"/>']

    def risco(x, y, largura, altura):
        partes.append('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="#ffffff"/>' % (x, y, largura, altura, min(largura, altura, 6) / 2))

    def furos(x, y, passo_x, passo_y, quantos):
        for n in range(quantos):
            partes.append('<rect x="%g" y="%g" width="4" height="4" rx="1" fill="#0b172f" fill-opacity=".6"/>' % (x + n * passo_x, y + n * passo_y))

    if not dock:
        partes.append('<path d="M1.8 32H70.2V38A4.2 4.2 0 0 1 66 42.2H6A4.2 4.2 0 0 1 1.8 38Z" fill="#ffffff"/>')
        furos(6, 35, 7, 0, 4)
        furos(62, 35, 0, 0, 1)
    else:
        risco(5, 5 if barra == "cima" else 36, 62, 3)
        if dock in ("cima", "baixo"):
            risco(19, 6 if dock == "cima" else 30, 34, 8)
            furos(23, 8 if dock == "cima" else 32, 7.3, 0, 4)
        else:
            risco(6 if dock == "esquerda" else 58, 12, 8, 26)
            furos(8 if dock == "esquerda" else 60, 15, 0, 5.4, 4)
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="72" height="44" viewBox="0 0 72 44">%s</svg>' % "".join(partes)
    fluxo = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg.encode()))
    return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_stream(fluxo, None))


def pagina(central):
    nucleo = central.nucleo
    fora = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    nomes = ("posicao", "tamanho", "esconder", "barra")
    quer = dict(zip(nomes, escolha(nucleo.ler_ajustes())))
    estado = {"mudando": False, "de_novo": False, "calado": False, "esconder": False, "espera": 0}
    botoes = {nome: {} for nome in nomes if nome != "tamanho"}

    def texto(conteudo, classe, **opcoes):
        rotulo = Gtk.Label(label=conteudo, xalign=0, **opcoes)
        rotulo.get_style_context().add_class(classe)
        return rotulo

    def opcao(grupo, valor, classe, filho):
        """Botões em que só um fica marcado."""
        irmaos = botoes[grupo]
        botao = Gtk.RadioButton.new_from_widget(next(iter(irmaos.values()), None))
        botao.set_mode(False)
        botao.get_style_context().add_class(classe)
        botao.add(filho)
        botao.set_active(quer[grupo] == valor)
        botao.connect("toggled", escolheu, grupo, valor)
        irmaos[valor] = botao
        return botao

    def escolheu(botao, grupo, valor):
        if botao.get_active() and not estado["calado"]:
            quer[grupo] = valor
            estado["esconder"] = estado["esconder"] or grupo == "esconder"  # só vira escolha dela se ela tocou nisso
            aplicar()

    def mudou_tamanho(escala):
        """Cada pontinho é um tamanho. Só aplica quando ela para de arrastar, porque a barra pisca a cada troca."""
        if estado["calado"]:
            return
        if estado["espera"]:
            GLib.source_remove(estado["espera"])

        def agora():
            estado["espera"] = 0
            if quer["tamanho"] != int(escala.get_value()):
                quer["tamanho"] = int(escala.get_value())
                aplicar()
            return False

        central.segurar = True
        estado["espera"] = GLib.timeout_add(700, lambda: (agora(), estado["mudando"] or soltar()) and False)

    def aplicar():
        if estado["mudando"]:  # clicou de novo antes de terminar: faz a última escolha em seguida
            estado["de_novo"] = True
            return
        estado["mudando"] = central.segurar = True
        nucleo.rodar([sys.executable, os.path.abspath(__file__), "--aplicar", quer["posicao"], "--tamanho", str(quer["tamanho"]),
                      "--barra", quer["barra"]]
                     + (["--esconder", "sim" if quer["esconder"] else "nao"] if estado["esconder"] else []), acabou)

    def acabou(certo, _):
        estado["mudando"] = False
        if estado["de_novo"]:
            estado["de_novo"] = False
            aplicar()
            return
        estado["esconder"] = False
        explica.set_text(EXPLICA if certo else "Não consegui mudar agora. Tente de novo daqui a pouco.")
        sincronizar()
        GLib.timeout_add(900, soltar)
        for demora in (2000, 4000, 8000):  # num HD lento a dock demora a ocupar o lugar dela
            GLib.timeout_add(demora, central.posicionar)

    def soltar():
        if not estado["mudando"]:
            central.posicionar()
            central._soltar()
        return False

    def sincronizar(*_):
        """Mostra marcado o que está valendo de verdade."""
        if estado["mudando"]:
            return
        estado["calado"] = True
        quer.update(zip(nomes, escolha(nucleo.ler_ajustes())))
        fina.set_visible(quer["posicao"] != "windows")
        for grupo, irmaos in botoes.items():
            irmaos[quer[grupo]].set_active(True)
        escala.set_value(quer["tamanho"])
        estado["calado"] = False

    fora.pack_start(texto(NOME, "titulo"), False, False, 0)

    lugar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    lugar.pack_start(texto("Onde ficam os programas", "nome"), False, False, 0)
    grade = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
    for nome, coluna, linha, largura in (("embaixo", 0, 0, 2), ("esquerda", 2, 0, 2), ("direita", 4, 0, 2),
                                         ("barra-embaixo", 0, 1, 3), ("windows", 3, 1, 3)):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        caixa.pack_start(desenho(nome), False, False, 0)
        rotulo = Gtk.Label(label=MODOS[nome][0])
        rotulo.get_style_context().add_class("estado")
        caixa.pack_start(rotulo, False, False, 0)
        grade.attach(opcao("posicao", nome, "bloco", caixa), coluna, linha, largura, 1)
    lugar.pack_start(grade, False, False, 0)
    fora.pack_start(lugar, False, False, 0)

    fina = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    fina.pack_start(texto("Barra do relógio", "nome"), False, False, 0)
    fila = Gtk.Box(spacing=8, homogeneous=True)
    for nome, rotulo in ESTILOS.items():
        fila.pack_start(opcao("barra", nome, "energia", Gtk.Label(label=rotulo)), True, True, 0)
    fina.pack_start(fila, False, False, 0)
    fora.pack_start(fina, False, False, 0)

    medida = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    medida.pack_start(texto("Tamanho dos ícones", "nome"), False, False, 0)
    escala = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, len(TAMANHOS), 1)
    escala.set_draw_value(False)
    escala.set_round_digits(0)
    escala.set_value(quer["tamanho"])
    escala.get_accessible().set_name("Tamanho dos ícones")
    escala.get_style_context().add_class("pontinhos")
    for passo in TAMANHOS:
        escala.add_mark(passo, Gtk.PositionType.BOTTOM, NOMES_TAMANHO.get(passo))
    escala.connect("value-changed", mudou_tamanho)
    medida.pack_start(escala, False, False, 0)
    fora.pack_start(medida, False, False, 0)

    some = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    fila = Gtk.Box(spacing=8, homogeneous=True)
    for valor, rotulo in ((False, "Sempre à vista"), (True, "Esconder sozinha")):
        fila.pack_start(opcao("esconder", valor, "energia", Gtk.Label(label=rotulo)), True, True, 0)
    some.pack_start(fila, False, False, 0)
    explica = texto(EXPLICA, "dica", wrap=True, max_width_chars=40)
    some.pack_start(explica, False, False, 0)
    fora.pack_start(some, False, False, 0)

    fora.pack_start(central._botao("Voltar", lambda *_: central.paginas.set_visible_child_name("inicio")), False, False, 0)
    fora.connect("map", sincronizar)
    return fora


EXPLICA = "Sozinha, ela some quando uma janela precisa do lugar. Para voltar, encoste o mouse na beirada da tela."


# ---------- linha de comando ----------
def carregar_nucleo():
    """As funções de cor e de gravação moram na central; não vale repetir aqui."""
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "central-rapida.py")
    guia = importlib.util.spec_from_file_location("nucleo", caminho)
    nucleo = importlib.util.module_from_spec(guia)
    guia.loader.exec_module(nucleo)
    return nucleo


def principal():
    args = argparse.ArgumentParser(description="Posição e tamanho da barra e da dock")
    acao = args.add_mutually_exclusive_group(required=True)
    acao.add_argument("--aplicar", choices=MODOS, metavar="MODO", help=", ".join(MODOS))
    acao.add_argument("--montar", action="store_true", help="refaz tudo de fábrica na posição já escolhida")
    acao.add_argument("--atualizar", action="store_true", help="só acrescenta o que falta")
    args.add_argument("--tamanho", type=int, choices=TAMANHOS)
    args.add_argument("--esconder", choices=("sim", "nao"))
    args.add_argument("--barra", choices=ESTILOS)
    pedido = args.parse_args()
    nucleo = carregar_nucleo()
    with uma_por_vez():
        quer = nucleo.ler_ajustes()
        for nome, valor in (("posicao", pedido.aplicar), ("tamanho", pedido.tamanho), ("estilo_barra", pedido.barra)):
            if valor:
                quer[nome] = valor
        if pedido.esconder:
            quer.update(escolheu_esconder=True, esconder_dock=pedido.esconder == "sim")
        return 0 if trocar(nucleo, quer, pedido.montar) else 1


if __name__ == "__main__":
    sys.exit(principal())
