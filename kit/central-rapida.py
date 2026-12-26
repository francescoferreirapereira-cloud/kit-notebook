#!/usr/bin/env python3
"""Central rápida: painel de ajustes para o Linux Mint Xfce (GTK 3).

Abre pelo botão da barra:  gapplication launch br.kit.CentralRapida
O D-Bus liga o programa só quando ele é chamado. Depois de alguns minutos
fechado, ele sai sozinho da memória. Não acessa a internet e não usa root.

Também cuida das cores (barra, dock, janelas, pastas, fundo e tela de bloqueio):
  central-rapida.py --cor "#2b69d9" [--claro] [--fundo] [--programas VARIANTE] [--pastas VARIANTE]
VARIANTE é a cor do tema Mint-Y (Blue, Sand...); "igual" acompanha a cor da barra.
E das fotos escolhidas por ela para o fundo, o bloqueio e o perfil.
"""
import colorsys
import contextlib
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

APP_ID = "br.kit.CentralRapida"
LARGURA = 360
MINUTOS_NA_MEMORIA = 10
MODO_CPU = "/usr/local/sbin/modo-cpu"  # criado na parte de desempenho; opcional

PASTA = os.path.expanduser("~/.local/share/kit-visual")
AJUSTES = os.path.expanduser("~/.config/kit-visual.json")
GTK_CSS = os.path.expanduser("~/.config/gtk-3.0/gtk.css")
BLOQUEIO = "/var/lib/kit-visual"  # criado pela instalação da tela de bloqueio; opcional
COR_PADRAO = "#2b69d9"

# nome na prateleira, cor, variante do tema Mint-Y
CORES = (
    ("Azul", "#2b69d9", "Blue"),
    ("Roxo", "#7b4fd6", "Purple"),
    ("Rosa", "#c9387f", "Pink"),
    ("Vermelho", "#c43a3a", "Red"),
    ("Laranja", "#b9591a", "Orange"),
    ("Verde", "#2a7f4c", ""),
    ("Turquesa", "#117d8c", "Teal"),
    ("Grafite", "#5c6678", "Grey"),
)
AMARELO = "Sand"  # o amarelo das pastas do Mint-Y; a barra não tem, porque letra branca some nele
CORES_JANELAS = CORES + (("Amarelo", "#c8912f", AMARELO),)


def claridade(rgb):
    canais = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def para_hex(rgb):
    return "#%02x%02x%02x" % tuple(round(255 * max(0, min(1, c))) for c in rgb)


def paleta(cor):
    """Monta todos os tons a partir de uma cor, sempre com letra branca legível."""
    rgb = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    matiz, luz, forca = colorsys.rgb_to_hls(*rgb)
    while 1.05 / (claridade(colorsys.hls_to_rgb(matiz, luz, forca)) + 0.05) < 4.6 and luz > 0.05:
        luz -= 0.01
    luz = max(luz, 0.30)
    fator = min(1.0, forca / 0.55)

    def tom(l, f):
        return para_hex(colorsys.hls_to_rgb(matiz, l, f * fator))

    return {
        "destaque": para_hex(colorsys.hls_to_rgb(matiz, luz, forca)),
        "destaque2": para_hex(colorsys.hls_to_rgb(matiz, min(luz + 0.06, 0.62), forca)),
        "barra": tom(0.116, 0.63), "painel": tom(0.165, 0.50), "controle": tom(0.216, 0.49),
        "passou": tom(0.243, 0.45), "bloco": tom(0.267, 0.456), "bloco2": tom(0.32, 0.44),
        "borda": tom(0.33, 0.43), "trilho": tom(0.367, 0.37), "claro": tom(0.71, 0.95),
        "texto": "#f2f6ff", "texto2": tom(0.82, 0.45),
        "ceu": tom(0.155, 0.59), "onda1": tom(0.23, 0.61), "onda2": tom(0.31, 0.63),
        "onda3": tom(0.39, 0.63), "lua": tom(0.80, 0.95),
    }


CSS = """
window.central { background-color: transparent; }
.central-caixa { background-color: {painel}; border: 1px solid {borda}; border-radius: 18px;
  padding: 16px; color: {texto}; font-size: 14px; }
.central-caixa label { color: {texto}; text-shadow: none; }
.central-caixa button { background-image: none; background-color: transparent; border: none;
  box-shadow: none; text-shadow: none; outline-offset: -3px; outline-color: {claro}; padding: 0; min-height: 0; min-width: 0; }
.central-caixa button.bloco { background-color: {bloco}; border-radius: 14px; padding: 12px 14px; }
.central-caixa button.bloco:hover { background-color: {bloco2}; }
.central-caixa button.bloco:checked { background-color: {destaque}; }
.central-caixa button.bloco:checked:hover { background-color: {destaque2}; }
.central-caixa button.bloco:disabled { opacity: .55; }
.central-caixa .nome { font-weight: 600; }
.central-caixa .titulo { font-weight: 600; font-size: 16px; }
.central-caixa .estado { font-size: 12px; }
.central-caixa .controles { background-color: {controle}; border-radius: 14px; padding: 12px 14px; }
.central-caixa scale { padding: 6px 2px; }
.central-caixa scale trough { background-image: none; background-color: {trilho}; border: none;
  border-radius: 4px; min-height: 6px; box-shadow: none; }
.central-caixa scale highlight { background-image: none; background-color: {claro}; border: none; border-radius: 4px; }
.central-caixa scale slider { background-image: none; background-color: {claro}; border: none; box-shadow: none;
  min-width: 16px; min-height: 16px; margin: -5px; border-radius: 9px; }
.central-caixa scale.pontinhos { padding: 6px 14px 0 14px; }
.central-caixa scale.pontinhos marks { margin-top: 8px; color: {texto2}; font-size: 12px; }
.central-caixa scale.pontinhos indicator { min-width: 6px; min-height: 6px; border-radius: 3px; background-color: {claro}; color: transparent; margin-bottom: 4px; }
.central-caixa button.linha { border-radius: 10px; padding: 0 10px; min-height: 42px; }
.central-caixa button.linha:hover { background-color: {passou}; }
.central-caixa .dica { font-size: 12px; color: {texto2}; }
.central-caixa .novidade .dica { font-weight: 600; color: {texto}; }
.central-caixa button.energia { background-color: {controle}; border-radius: 12px; min-height: 44px; }
.central-caixa button.energia label { font-size: 13px; }
.central-caixa button.energia:hover { background-color: {bloco2}; }
.central-caixa button.energia:checked, .central-caixa button.principal { background-color: {destaque}; }
.central-caixa button.principal:hover { background-color: {destaque2}; }
.central-caixa button.confirma { background-color: #b3261e; }
.central-caixa button.confirma:hover { background-color: #c93a31; }
.central-caixa entry { background-image: none; background-color: {barra}; border: 1px solid {trilho}; border-radius: 12px;
  color: {texto}; box-shadow: none; min-height: 38px; padding: 0 12px; }
.central-caixa entry:focus { border-color: {claro}; }
.central-caixa button.cor { border-radius: 14px; min-height: 52px; border: 3px solid transparent; }
.central-caixa button.cor:checked { border-color: #ffffff; }
"""

# barra, dock, janelinhas e menu do Xfce, na mesma paleta
CSS_XFCE = """
.xfce4-panel.background { background-image: none; border: none; color: {texto}; }
.xfce4-panel button, .xfce4-panel label { color: {texto}; text-shadow: none; }
.xfce4-panel button { background-image: none; background-color: transparent; border: none; box-shadow: none; border-radius: 9px; }
.xfce4-panel button:hover { background-color: {passou}; }
.xfce4-panel button:checked, .xfce4-panel button:active { background-color: {bloco}; }
.xfce4-panel menubar, .xfce4-panel menubar > menuitem { background-color: transparent; }
.xfce-docklike-window { background-color: transparent; }
.xfce-docklike-window .menu { background-color: {painel}; border: 1px solid {borda}; border-radius: 14px; }
.xfce-docklike-window .menu_item { color: {texto}; background-color: transparent; padding: 8px; }
.xfce-docklike-window .menu_item label { color: {texto}; }
.xfce-docklike-window .hover_menu_item { background-color: {bloco}; }
.xfce-docklike-window .active_menu_item { background-color: {controle}; }
#whiskermenu-window, #whiskermenu-window > * { background-color: transparent; background-image: none; box-shadow: none; }
#whiskermenu-window > frame, #whiskermenu-window > stack > frame { background-color: {painel}; }
#whiskermenu-window frame > border { border: 1px solid {borda}; border-radius: 18px; }
#whiskermenu-window { color: {texto}; }
#whiskermenu-window label { color: {texto}; }
#whiskermenu-window scrolledwindow, #whiskermenu-window viewport, #whiskermenu-window stack,
#whiskermenu-window .launchers-pane { background-color: transparent; border: none; }
#whiskermenu-window .search-area { padding: 8px 8px 4px 8px; }
#whiskermenu-window entry { background-image: none; background-color: {barra}; border: 1px solid {trilho}; border-radius: 20px;
  color: {texto}; box-shadow: none; min-height: 38px; padding: 0 14px; font-size: 15px; }
#whiskermenu-window entry:focus { border-color: {claro}; }
#whiskermenu-window entry image { color: {texto2}; }
#whiskermenu-window .launchers { background-color: transparent; color: {texto}; padding: 6px; }
#whiskermenu-window .launchers:hover, #whiskermenu-window .launchers.cell:hover { background-color: {passou}; border-radius: 12px; }
#whiskermenu-window .launchers:selected, #whiskermenu-window .launchers.cell:selected { background-color: {bloco}; color: #ffffff; border-radius: 12px; }
#whiskermenu-window .categories { margin: 0 8px; }
#whiskermenu-window button { background-image: none; background-color: transparent; border: none; box-shadow: none; color: {texto};
  border-radius: 12px; padding: 7px 10px; }
#whiskermenu-window button:hover { background-color: {passou}; }
#whiskermenu-window button:checked { background-color: {bloco}; }
#whiskermenu-window .title-area { background-color: {barra}; border-radius: 0 0 17px 17px; padding: 10px 14px; margin-top: 6px; }
#whiskermenu-window .title-area button { min-width: 24px; min-height: 24px; }
"""

FUNDO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="{larg}" height="{alt}" viewBox="0 0 1366 768" preserveAspectRatio="xMidYMid slice">'
    '<rect width="1366" height="768" fill="{ceu}"/><circle cx="1010" cy="250" r="92" fill="{lua}"/>'
    '<path d="M0 400 C220 290 420 440 690 350 S1120 260 1366 360 V768 H0Z" fill="{onda1}"/>'
    '<path d="M0 510 C260 410 480 560 780 460 S1180 420 1366 500 V768 H0Z" fill="{onda2}"/>'
    '<path d="M0 640 C300 540 560 690 860 600 S1220 570 1366 630 V768 H0Z" fill="{onda3}"/></svg>'
)


def pintar(modelo, tons):
    return re.sub(r"\{(\w+)\}", lambda m: str(tons[m.group(1)]) if m.group(1) in tons else m.group(0), modelo)

ICONES = {
    "wifi": "M3 9C8 4 16 4 21 9M6.5 13C10 10 14 10 17.5 13M12 18H12.01",
    "estudo": "M3 5H10L12 7L14 5H21V19H14L12 21L10 19H3ZM12 7V21",
    "noite": "M20 14A8 8 0 1 1 10 4A7 7 0 0 0 20 14Z",
    "cpu": "M13 3L5 14H11L10 21L19 10H13Z",
}


def desenho(nome, escala=1):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{0}" viewBox="0 0 24 24">'
        '<path d="{1}" fill="none" stroke="#ffffff" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    ).format(22 * escala, ICONES[nome])
    fluxo = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg.encode()))
    return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_stream(fluxo, None))


def rodar(comando, retorno=None):
    """Roda um comando sem travar a janela. retorno(ok, texto)."""
    if not shutil.which(comando[0]):
        if retorno:
            retorno(False, "")
        return
    lancador = Gio.SubprocessLauncher.new(
        Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
    )
    lancador.setenv("LC_ALL", "C", True)
    try:
        processo = lancador.spawnv(comando)
    except GLib.Error:
        if retorno:
            retorno(False, "")
        return

    def fim(proc, resultado):
        try:
            _, saida, _ = proc.communicate_utf8_finish(resultado)
            bom = proc.get_successful()
        except GLib.Error:
            saida, bom = "", False
        if retorno:
            retorno(bom, (saida or "").strip())

    processo.communicate_utf8_async(None, None, fim)


def abrir(comando):
    """Abre um programa solto da central."""
    try:
        GLib.spawn_async(comando, flags=GLib.SpawnFlags.SEARCH_PATH
                         | GLib.SpawnFlags.STDOUT_TO_DEV_NULL | GLib.SpawnFlags.STDERR_TO_DEV_NULL)
    except GLib.Error:
        pass


def primeiro(*opcoes):
    for opcao in opcoes:
        if shutil.which(opcao[0]):
            return opcao
    return None


def ler_ajustes():
    """Escolhas salvas. Completa o que faltar, sem jogar fora o que as outras páginas guardaram.
    programas e pastas: variante do Mint-Y, ou None para acompanhar a cor da barra."""
    dados = {"cor": COR_PADRAO, "claro": False, "programas": None, "pastas": AMARELO}
    try:
        with open(AJUSTES) as arq:
            dados.update(json.load(arq))
    except (OSError, ValueError, TypeError):
        pass
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(dados["cor"])):
        dados["cor"] = COR_PADRAO
    return dados


def xfconf(*args):
    try:
        return subprocess.run(["xfconf-query", *args], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def gravar(caminho, conteudo):
    """Grava num arquivo temporário e troca de uma vez, para nunca deixar pela metade."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    novo = caminho + ".novo"
    with open(novo, "wb" if isinstance(conteudo, bytes) else "w") as arq:
        arq.write(conteudo)
    os.chmod(novo, 0o644)
    os.replace(novo, caminho)


def variante_mint(cor):
    """Nome do tema Mint-Y mais parecido com a cor escolhida."""
    for _, tom, variante in CORES:
        if tom == cor.lower():
            return variante
    rgb = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    matiz, _, forca = colorsys.rgb_to_hls(*rgb)
    if forca < 0.2:
        return "Grey"

    def distancia(item):
        outro = colorsys.rgb_to_hls(*[int(item[1][i:i + 2], 16) / 255 for i in (1, 3, 5)])[0]
        return min(abs(matiz - outro), 1 - abs(matiz - outro))

    return min(CORES[:-1], key=distancia)[2]


def tema_existe(nome, pasta):
    return any(os.path.isdir(os.path.join(raiz, nome)) for raiz in
               ("/usr/share/" + pasta, os.path.expanduser("~/." + pasta), os.path.expanduser("~/.local/share/" + pasta)))


# ponta esquerda do pedaço da bandeja, quando a barra está flutuando
BANDEJA_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="40" viewBox="0 0 18 40">
<path d="M20 4.5H16A15.5 15.5 0 0 0 16 35.5H20" fill="{barra}" stroke="{borda}"/></svg>"""


def barra_sem_fundo(dados):
    """Flutuando ou transparente, o painel não tem fundo: quem pinta os pedaços é o gtk.css (veja posicao.py)."""
    return dados.get("posicao") != "windows" and dados.get("estilo_barra", "flutuando") != "cheia"


def aplicar_cor(cor, claro=False, forcar_fundo=False, largura=1366, altura=768, partes=None):
    """Pinta barra, dock, menu, janelas, pastas, papel de parede e tela de bloqueio."""
    tons = paleta(cor)
    # 1. barra, dock e menu: bloco marcado dentro do gtk.css da pessoa
    marca = ("/* kit-visual: inicio */", "/* kit-visual: fim */")
    try:
        with open(GTK_CSS) as arq:
            atual = arq.read()
    except OSError:
        atual = ""
    atual = re.sub(re.escape(marca[0]) + r".*?" + re.escape(marca[1]) + r"\n?", "", atual, flags=re.S)
    extra = ""
    try:
        with open(os.path.join(PASTA, "dock.css")) as arq:
            extra = arq.read()
    except OSError:
        pass
    gravar(PASTA + "/bandeja.svg", pintar(BANDEJA_SVG, tons))
    gravar(GTK_CSS, atual + marca[0] + pintar(CSS_XFCE + extra, tons) + marca[1] + "\n")
    # a barra muda de cor na hora; a dock é pintada pelo gtk.css
    barra = [str(int(tons["barra"][i:i + 2], 16) / 255) for i in (1, 3, 5)] + ["0" if barra_sem_fundo(ler_ajustes()) else "1"]
    for n in (1, 3, 4):  # a barra é feita de três painéis encostados (veja posicao.py)
        xfconf("-c", "xfce4-panel", "-p", "/panels/panel-%d/background-rgba" % n, "-n", "-a",
               *[parte for canal in barra for parte in ("-t", "double", "-s", canal)])
    # 2. papel de parede: só troca se for o do kit (foto escolhida por ela fica)
    svg = pintar(FUNDO_SVG, dict(tons, larg=largura, alt=altura))
    fluxo = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg.encode()))
    ok, png = GdkPixbuf.Pixbuf.new_from_stream(fluxo, None).save_to_bufferv("png", [], [])
    fundo = os.path.join(PASTA, "fundo-%s.png" % cor[1:].lower())
    gravar(fundo, png)
    for chave in fundos():
        if forcar_fundo or xfconf("-c", "xfce4-desktop", "-p", chave).startswith(PASTA + "/fundo-"):
            xfconf("-c", "xfce4-desktop", "-p", chave, "-n", "-t", "string", "-s", fundo)
    for velho in glob.glob(PASTA + "/fundo-*.png") + (glob.glob(PASTA + "/foto-*.jpg") if forcar_fundo else []):
        if velho != fundo:
            os.remove(velho)
    # 3. programas e pastas: a cor que ela escolheu para eles, ou a variante do Mint-Y mais parecida com a da barra
    ajustes = dict(ler_ajustes(), **(partes or {}))
    fim = {parte: "-" + (variante_mint(cor) if ajustes[parte] is None else ajustes[parte]) for parte in ("programas", "pastas")}
    tema = ("Mint-Y" + ("" if claro else "-Dark") + fim["programas"]).rstrip("-")
    if tema_existe(tema, "themes"):
        pinta = carregar_extra("tema")
        if pinta:  # o Mint só colore os detalhes: o fundo das janelas quem colore é o tema.py
            tema = pinta.montar(tema, next((tom for _, tom, nome in CORES_JANELAS if nome == ajustes["programas"]), cor), claro)
        xfconf("-c", "xsettings", "-p", "/Net/ThemeName", "-n", "-t", "string", "-s", tema)
        xfconf("-c", "xfwm4", "-p", "/general/theme", "-n", "-t", "string", "-s", tema)
    pastas = ("Mint-Y" + fim["pastas"]).rstrip("-")
    if tema_existe(pastas, "icons"):
        xfconf("-c", "xsettings", "-p", "/Net/IconThemeName", "-n", "-t", "string", "-s", pastas)
    # 4. tela de bloqueio, se foi instalada (foto escolhida por ela fica)
    if forcar_fundo:
        ajustes["foto_bloqueio"] = False
    if os.access(BLOQUEIO, os.W_OK):
        try:
            if not ajustes.get("foto_bloqueio") or not os.path.exists(BLOQUEIO + "/fundo.png"):
                gravar(BLOQUEIO + "/fundo.png", png)
            gravar(BLOQUEIO + "/cor.css", "".join(
                "@define-color kit_%s %s;\n" % (n, tons[n])
                for n in ("destaque", "destaque2", "painel", "borda", "texto", "texto2", "barra", "bloco")))
        except OSError:
            pass
    ajustes.update(cor=cor.lower(), claro=bool(claro))
    gravar(AJUSTES, json.dumps(ajustes))


def fundos():
    """Onde o Xfce guarda o fundo de cada tela: as que ele já conhece e as que estão ligadas agora."""
    chaves = {c for c in xfconf("-c", "xfce4-desktop", "-l").splitlines() if c.endswith("/last-image")}
    tela = Gdk.Display.get_default()
    return chaves | {"/backdrop/screen0/monitor%s/workspace0/last-image" % tela.get_monitor(n).get_model()
                     for n in range(tela.get_n_monitors() if tela else 0)}


def tamanho_da_tela():
    tela = Gdk.Display.get_default()
    monitor = tela and (tela.get_primary_monitor() or tela.get_monitor(0))
    if not monitor:
        return 1366, 768
    area, escala = monitor.get_geometry(), monitor.get_scale_factor()
    return area.width * escala, area.height * escala


def ajustar_foto(origem, largura, altura):
    """Abre a foto, corrige a rotação do celular, recorta no centro e reduz para o tamanho pedido."""
    _, larg, alt = GdkPixbuf.Pixbuf.get_file_info(origem)
    if larg > 0 and alt > 0:  # já abre pequena: foto de celular inteira gastaria memória demais
        lado = 2 * max(largura, altura)
        fator = min(1, lado / max(larg, alt))
        foto = GdkPixbuf.Pixbuf.new_from_file_at_scale(origem, max(1, int(larg * fator)), max(1, int(alt * fator)), True)
    else:
        foto = GdkPixbuf.Pixbuf.new_from_file(origem)
    foto = foto.apply_embedded_orientation() or foto
    fator = max(largura / foto.get_width(), altura / foto.get_height())
    final = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, largura, altura)
    final.fill(0xffffffff)  # parte transparente da foto vira branco
    foto.composite(final, 0, 0, largura, altura, (largura - foto.get_width() * fator) / 2,
                   (altura - foto.get_height() * fator) / 2, fator, fator, GdkPixbuf.InterpType.BILINEAR, 255)
    return final


def usar_foto(destino, origem):
    """destino: fundo, bloqueio ou perfil."""
    if destino == "perfil":
        foto = ajustar_foto(origem, 256, 256)
        rosto = os.path.expanduser("~/.face")
        gravar(rosto, foto.save_to_bufferv("png", [], [])[1])
        # o sistema deixa cada pessoa trocar a própria foto, sem senha de administrador
        Gio.bus_get_sync(Gio.BusType.SYSTEM, None).call_sync(
            "org.freedesktop.Accounts", "/org/freedesktop/Accounts/User%d" % os.getuid(),
            "org.freedesktop.Accounts.User", "SetIconFile", GLib.Variant("(s)", (rosto,)),
            None, Gio.DBusCallFlags.NONE, 5000, None)
        return
    foto = ajustar_foto(origem, *tamanho_da_tela())
    ajustes = ler_ajustes()
    if destino == "bloqueio":
        gravar(BLOQUEIO + "/fundo.png", foto.save_to_bufferv("png", [], [])[1])
        ajustes["foto_bloqueio"] = True
    else:
        novo = os.path.join(PASTA, "foto-%d.jpg" % time.time())  # nome novo, senão o Xfce não percebe a troca
        gravar(novo, foto.save_to_bufferv("jpeg", ["quality"], ["92"])[1])
        for chave in fundos():
            xfconf("-c", "xfce4-desktop", "-p", chave, "-n", "-t", "string", "-s", novo)
        for velha in glob.glob(PASTA + "/foto-*.jpg"):
            if velha != novo:
                os.remove(velha)
    gravar(AJUSTES, json.dumps(ajustes))


class Bloco(Gtk.ToggleButton):
    def __init__(self, icone, nome, ao_trocar):
        super().__init__()
        self.get_style_context().add_class("bloco")
        self.set_size_request(-1, 88)
        self._silencio = False
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        imagem = desenho(icone)
        imagem.set_halign(Gtk.Align.START)
        caixa.pack_start(imagem, False, False, 0)
        self.estado = Gtk.Label(label="...", xalign=0, ellipsize=3)
        self.estado.get_style_context().add_class("estado")
        rotulo = Gtk.Label(label=nome, xalign=0)
        rotulo.get_style_context().add_class("nome")
        caixa.pack_end(self.estado, False, False, 0)
        caixa.pack_end(rotulo, False, False, 0)
        self.add(caixa)
        self._ao_trocar = ao_trocar
        self.connect("toggled", self._trocou)

    def _trocou(self, _):
        if not self._silencio:
            self._ao_trocar(self.get_active())

    def mostrar(self, ligado, texto):
        self._silencio = True
        self.set_active(bool(ligado))
        self._silencio = False
        self.estado.set_text(texto)


def carregar_extra(nome):
    """Páginas que moram em arquivos ao lado deste. Se faltar ou der erro, a central abre sem ela."""
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), nome + ".py")
    if not os.path.exists(caminho):
        return None
    try:
        guia = importlib.util.spec_from_file_location(nome, caminho)
        modulo = importlib.util.module_from_spec(guia)
        guia.loader.exec_module(modulo)
        return modulo
    except Exception as erro:  # noqa: BLE001
        print("Página %s não abriu: %s" % (nome, erro), file=sys.stderr)
        return None


class Central(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Central rápida")
        self.nucleo = sys.modules[__name__]
        self.fechou_em = 0
        self.velha = False
        self._pedido = None
        self._pintando = False
        self._espera_som = 0
        self._espera_brilho = 0
        self._mexendo = False
        self._passou_em = 0  # quando abriu sozinha, com o mouse em cima do botão; 0 = foi aberta por clique
        self.get_style_context().add_class("central")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual and self.get_screen().is_composited():
            self.set_visual(visual)
        self.connect("focus-out-event", lambda *_: self._acabou_de_passar() or self.esconder())
        self.connect("button-press-event", lambda *_: self._usou())
        self.connect("key-press-event", self._tecla)
        self.connect("delete-event", lambda *_: self.esconder() or True)

        self.connect("map-event", lambda *_: self.posicionar())
        self.segurar = False
        self.paginas = Gtk.Stack(transition_type=Gtk.StackTransitionType.NONE, vhomogeneous=False)
        self.paginas.get_style_context().add_class("central-caixa")
        self.paginas.set_size_request(LARGURA, -1)
        self.paginas.connect("notify::visible-child", lambda *_: self.posicionar())  # cada página tem uma altura
        self.add(self.paginas)
        fora = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.paginas.add_named(fora, "inicio")

        grade = Gtk.Grid(column_spacing=10, row_spacing=10, column_homogeneous=True)
        self.wifi = Bloco("wifi", "Wi-Fi", self.trocar_wifi)
        self.estudo = Bloco("estudo", "Modo estudo", self.trocar_estudo)
        self.noite = Bloco("noite", "Luz noturna", self.trocar_noite)
        self.cpu = Bloco("cpu", "Desempenho", self.trocar_cpu)
        for i, bloco in enumerate((self.wifi, self.estudo, self.noite, self.cpu)):
            grade.attach(bloco, i % 2, i // 2, 1, 1)
        fora.pack_start(grade, False, False, 0)

        controles = Gtk.Grid(column_spacing=12, row_spacing=4)
        controles.get_style_context().add_class("controles")
        self.som = self._controle(controles, 0, "Som", 0, self._mudou_som)
        self.brilho = self._controle(controles, 1, "Brilho", 5, self._mudou_brilho)
        fora.pack_start(controles, False, False, 0)

        self.extras, self.linhas, self.falhas = {}, {}, []
        lista = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for nome, dica, comando in (
            ("Configurações", "Tudo do sistema", primeiro(["xfce4-settings-manager"])),
            ("Cores e aparência", "Do seu jeito", lambda: self.paginas.set_visible_child_name("cores")),
            ("posicao", None, None),
            ("seguranca", None, None),
            ("atualizar", None, None),
            ("Tirar print", "Print", primeiro(["xfce4-screenshooter"])),
            ("Monitor do sistema", "Ctrl + Alt + Del", primeiro(["xfce4-taskmanager"], ["mate-system-monitor"])),
        ):
            if dica is None:  # página extra
                extra = carregar_extra(nome)
                if extra:
                    self.extras[nome] = extra
                    self.linhas[nome] = self._linha(extra.NOME, extra.DICA, lambda n=nome: self.paginas.set_visible_child_name(n))
                    lista.pack_start(self.linhas[nome], False, False, 0)
            elif comando:
                lista.pack_start(self._linha(nome, dica, comando), False, False, 0)
        extra = carregar_extra("abertura")  # abre pela página de cores
        if extra:
            self.extras["abertura"] = extra
        fora.pack_start(lista, False, False, 0)
        normal = Gtk.Box(spacing=8, homogeneous=True)
        for nome, acao in (
            ("Bloquear", lambda *_: (self.esconder(), abrir(["xflock4"]))),
            ("Suspender", lambda *_: (self.esconder(), abrir(["xfce4-session-logout", "--suspend"]))),
            ("Reiniciar", lambda *_: self.perguntar("--reboot")),
            ("Desligar", lambda *_: self.perguntar("--halt")),
        ):
            normal.pack_start(self._botao(nome, acao), True, True, 0)
        fora.pack_start(normal, False, False, 0)
        self.paginas.add_named(self._pagina_cores(), "cores")
        self.paginas.add_named(self._pagina_energia(), "energia")
        for nome, extra in self.extras.items():
            try:
                self.paginas.add_named(extra.pagina(self), nome)
            except Exception as erro:  # noqa: BLE001
                print("Página %s não abriu: %s" % (nome, erro), file=sys.stderr)
                self.falhas.append(nome)
                self.paginas.add_named(self._botao("Voltar", lambda *_: self.paginas.set_visible_child_name("inicio")), nome)
        self.paginas.show_all()

    # ---------- montagem ----------
    def _controle(self, grade, linha, nome, minimo, ao_mudar):
        rotulo = Gtk.Label(label=nome, xalign=0)
        rotulo.set_size_request(50, -1)
        escala = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, minimo, 100, 5)
        escala.set_draw_value(False)
        escala.set_hexpand(True)
        rotulo.set_mnemonic_widget(escala)
        escala.get_accessible().set_name(nome)
        escala.connect("value-changed", ao_mudar)
        grade.attach(rotulo, 0, linha, 1, 1)
        grade.attach(escala, 1, linha, 1, 1)
        escala.rotulo = rotulo
        return escala

    def _linha(self, nome, dica, comando):
        botao = Gtk.Button()
        botao.get_style_context().add_class("linha")
        caixa = Gtk.Box(spacing=8)
        caixa.pack_start(Gtk.Label(label=nome, xalign=0), True, True, 0)
        texto = Gtk.Label(label=dica)
        texto.get_style_context().add_class("dica")
        caixa.pack_end(texto, False, False, 0)
        botao.add(caixa)
        botao.dica = texto

        def clicou(_):
            if callable(comando):
                comando()
                return
            self.esconder()
            GLib.timeout_add(250, lambda: abrir(comando) and False)

        botao.connect("clicked", clicou)
        return botao

    def _pagina_energia(self):
        """Reiniciar ou desligar. Com versão nova do kit, oferece atualizar antes, como o Windows."""
        pagina = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.pergunta = Gtk.Label(xalign=0)
        self.pergunta.get_style_context().add_class("titulo")
        self.novidade = Gtk.Label(label="Tem versão nova do kit. Atualizar leva cerca de um minuto a mais.", xalign=0,
                                  wrap=True, max_width_chars=40, no_show_all=True)
        self.novidade.get_style_context().add_class("dica")
        self.atualizar_antes = self._botao("", lambda *_: self.extras["atualizar"].atualizar_e_sair(self, self.saida))
        self.atualizar_antes.set_no_show_all(True)
        self.atualizar_antes.get_style_context().add_class("principal")
        self.sair_agora = self._botao("", lambda *_: (self.esconder(), abrir(["xfce4-session-logout", self.saida])))
        self.sair_agora.get_style_context().add_class("confirma")
        for peca in (self.pergunta, self.novidade, self.atualizar_antes, self.sair_agora,
                     self._botao("Cancelar", lambda *_: self.esconder())):
            pagina.pack_start(peca, False, False, 0)
        return pagina

    def perguntar(self, saida):
        self.saida, verbo = saida, {"--reboot": "reiniciar", "--halt": "desligar"}[saida]
        tem = "atualizar" in self.extras and self.extras["atualizar"].situacao()["estado"] in ("nova", "falta-senha")
        self.pergunta.set_text("Quer %s o notebook?" % verbo)
        self.atualizar_antes.set_label("Atualizar e " + verbo)
        self.sair_agora.set_label(verbo.capitalize() + (" sem atualizar" if tem else " agora"))
        for peca in (self.novidade, self.atualizar_antes):
            peca.set_visible(tem)
        self.paginas.set_visible_child_name("energia")
        (self.atualizar_antes if tem else self.sair_agora).grab_focus()

    def _botao(self, nome, acao):
        botao = Gtk.Button(label=nome)
        botao.get_style_context().add_class("energia")
        botao.connect("clicked", acao)
        return botao

    def _pagina_cores(self):
        pagina = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        titulo = Gtk.Label(label="Cores e aparência", xalign=0)
        titulo.get_style_context().add_class("titulo")
        pagina.pack_start(titulo, False, False, 0)
        ajustes = ler_ajustes()
        self._silencio = True
        self.partes, self.amostras, self.parte = {parte: ajustes[parte] for parte in ("programas", "pastas")}, {}, "barra"
        fila = Gtk.Box(spacing=8, homogeneous=True)
        primeira = None
        for parte, nome in (("barra", "Barra e fundo"), ("programas", "Programas"), ("pastas", "Pastas")):
            primeira = botao = Gtk.RadioButton.new_with_label_from_widget(primeira, nome)
            botao.set_mode(False)
            botao.get_style_context().add_class("energia")
            botao.connect("toggled", self._escolheu_parte, parte)
            fila.pack_start(botao, True, True, 0)
        pagina.pack_start(fila, False, False, 0)
        grade = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        for i, (nome, cor, variante) in enumerate(CORES_JANELAS):
            botao = Gtk.ToggleButton(label=nome, tooltip_text=nome)
            botao.get_child().set_property("wrap", False)
            estilo = botao.get_style_context()
            estilo.add_class("cor")
            tinta = Gtk.CssProvider()
            tinta.load_from_data(("button.cor{background-color:%s} button.cor label{font-size:12px;color:#fff}" % cor).encode())
            estilo.add_provider(tinta, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
            botao.get_child().get_style_context().add_provider(tinta, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
            botao.connect("toggled", self._escolheu_cor, cor, variante)
            grade.attach(botao, i % 3, i // 3, 1, 1)
            self.amostras[cor, variante] = botao
        self.amarelo = botao
        self.amarelo.set_no_show_all(True)
        self.outra = self._botao("Outra cor", self._outra_cor)
        grade.attach(self.outra, 2, 2, 1, 1)
        pagina.pack_start(grade, False, False, 0)
        self.igual = Gtk.ToggleButton(label="Igual à cor da barra", no_show_all=True)
        self.igual.get_style_context().add_class("energia")
        self.igual.connect("toggled", self._escolheu_cor, None, None)
        pagina.pack_start(self.igual, False, False, 0)

        temas = Gtk.Box(spacing=8, homogeneous=True)
        self.escuro = Gtk.ToggleButton(label="Janelas escuras")
        self.claro = Gtk.ToggleButton(label="Janelas claras")
        for botao, eh_claro in ((self.escuro, False), (self.claro, True)):
            botao.get_style_context().add_class("energia")
            botao.set_active(bool(ajustes.get("claro")) == eh_claro)
            botao.connect("toggled", self._escolheu_tema, eh_claro)
            temas.pack_start(botao, True, True, 0)
        pagina.pack_start(temas, False, False, 0)
        fotos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for nome, dica, acao in (
            ("Foto de fundo", "Escolher", lambda: self._escolher_foto("fundo", "Foto de fundo")),
            ("Foto do bloqueio", "Escolher", lambda: self._escolher_foto("bloqueio", "Foto da tela de bloqueio")),
            ("Foto de perfil", "Aparece no menu e no bloqueio", lambda: self._escolher_foto("perfil", "Foto de perfil")),
            ("Tela de ligar", "Foto e frase", lambda: self.paginas.set_visible_child_name("abertura")),
            ("Voltar às ondas", "Tira as fotos de fundo", lambda: self.pintar_tudo(
                ler_ajustes()["cor"], ler_ajustes().get("claro", False), True)),
        ):
            linha = self._linha(nome, dica, acao)
            fotos.pack_start(linha, False, False, 0)
            if nome == "Foto do bloqueio":
                linha.set_sensitive(os.access(BLOQUEIO, os.W_OK))
            if nome == "Tela de ligar":  # confere cada vez que a página abre: a parte do sistema chega depois, com a senha
                linha.show_all()
                linha.hide()
                linha.set_no_show_all(True)
                if "abertura" in self.extras:
                    pagina.connect("map", lambda _, linha=linha: linha.set_visible(self.extras["abertura"].da()))
        pagina.pack_start(fotos, False, False, 0)
        pagina.pack_start(self._botao("Voltar", lambda *_: self.paginas.set_visible_child_name("inicio")), False, False, 0)
        self._silencio = False
        self._marcar_cores(ajustes["cor"])
        return pagina

    # ---------- cores ----------
    def _escolheu_parte(self, botao, parte):
        if botao.get_active():
            self.parte = parte
            for peca in (self.amarelo, self.igual):
                peca.set_visible(parte != "barra")
            self.outra.set_visible(parte == "barra")
            self._marcar_cores(ler_ajustes()["cor"])

    def _marcar_cores(self, cor):
        """Mostra marcada a cor da parte escolhida em cima: barra, programas ou pastas."""
        self._silencio = True
        for (tom, variante), botao in self.amostras.items():
            botao.set_active(tom == cor if self.parte == "barra" else variante == self.partes[self.parte])
        self.igual.set_active(self.parte != "barra" and self.partes[self.parte] is None)
        self._silencio = False

    def _escolheu_cor(self, _, cor, variante):
        if self._silencio:
            return
        ajustes = ler_ajustes()
        if self.parte == "barra":
            ajustes["cor"] = cor
        else:
            self.partes[self.parte] = variante
        self.pintar_tudo(ajustes["cor"], ajustes.get("claro", False))

    def _escolheu_tema(self, _, claro):
        if not self._silencio:
            self.pintar_tudo(ler_ajustes()["cor"], claro)

    def _outra_cor(self, _):
        self.segurar = True
        janela = Gtk.ColorChooserDialog(title="Escolha a cor", transient_for=self, modal=True)
        janela.set_use_alpha(False)
        atual = Gdk.RGBA()
        atual.parse(ler_ajustes()["cor"])
        janela.set_rgba(atual)
        if janela.run() == Gtk.ResponseType.OK:
            nova = janela.get_rgba()
            self.pintar_tudo(para_hex((nova.red, nova.green, nova.blue)), ler_ajustes().get("claro", False))
        janela.destroy()
        self.segurar = False
        self.present_with_time(Gdk.CURRENT_TIME)

    def _escolher_foto(self, destino, titulo):
        self.segurar = True
        janela = Gtk.FileChooserDialog(title=titulo, transient_for=self, modal=True, action=Gtk.FileChooserAction.OPEN)
        janela.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Usar esta foto", Gtk.ResponseType.OK)
        janela.set_default_response(Gtk.ResponseType.OK)
        # o GTK abre esta janela mais alta que a tela do notebook: encolhe e centraliza
        limite = Gdk.Geometry()
        limite.min_width, limite.min_height, limite.max_width, limite.max_height = 560, 380, 900, 560
        janela.set_geometry_hints(None, limite, Gdk.WindowHints.MIN_SIZE | Gdk.WindowHints.MAX_SIZE)
        filtro = Gtk.FileFilter()
        filtro.set_name("Fotos")
        filtro.add_pixbuf_formats()
        janela.add_filter(filtro)
        imagens = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if imagens and os.path.isdir(imagens):
            janela.set_current_folder(imagens)
        amostra = Gtk.Image()
        janela.set_preview_widget(amostra)

        def mostrar(_):
            try:
                foto = GdkPixbuf.Pixbuf.new_from_file_at_scale(janela.get_preview_filename() or "", 240, 240, True)
                amostra.set_from_pixbuf(foto.apply_embedded_orientation() or foto)
                janela.set_preview_widget_active(True)
            except GLib.Error:
                janela.set_preview_widget_active(False)

        janela.connect("update-preview", mostrar)
        escolhida = janela.get_filename() if janela.run() == Gtk.ResponseType.OK else None
        janela.destroy()
        if escolhida:
            try:
                usar_foto(destino, escolhida)
            except (GLib.Error, OSError) as erro:
                aviso = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR,
                                          buttons=Gtk.ButtonsType.OK, text="Não consegui usar essa foto.")
                aviso.format_secondary_text(str(getattr(erro, "message", erro)))
                aviso.run()
                aviso.destroy()
        self._soltar()

    def pintar_tudo(self, cor, claro, ondas=False):
        self._marcar_cores(cor)
        self._silencio = True
        self.claro.set_active(claro)
        self.escuro.set_active(not claro)
        self._silencio = False
        self.segurar = True
        self.get_application().usar_paleta(cor)
        # uma troca por vez: clicando rápido em várias cores, só a última é aplicada
        ondas = ondas or "--fundo" in (self._pedido or [])
        self._pedido = [sys.executable, os.path.abspath(__file__), "--cor", cor, "--painel"] \
            + (["--claro"] if claro else []) + (["--fundo"] if ondas else []) \
            + [parte for nome, variante in self.partes.items() for parte in ("--" + nome, "igual" if variante is None else variante)]
        if not self._pintando:
            self._proxima_cor()

    def _proxima_cor(self, *_):
        comando, self._pedido = self._pedido, None
        self._pintando = bool(comando)
        if comando:
            rodar(comando, self._proxima_cor)
        else:
            GLib.timeout_add(1500, self._soltar)

    def _soltar(self):
        self.segurar = False
        if self.get_visible():
            self.present_with_time(Gdk.CURRENT_TIME)
        return False

    # ---------- abrir e fechar ----------
    def _tecla(self, _, evento):
        self._usou()
        if evento.keyval == Gdk.KEY_Escape:
            self.esconder()
            return True
        return False

    def esconder(self):
        if self.get_visible() and not self.segurar:
            self.fechou_em = GLib.get_monotonic_time()
            self.hide()
            if self.velha:  # o kit foi atualizado: a próxima abertura já carrega a versão nova
                GLib.timeout_add(600, self.get_application().quit)  # dá tempo de abrir o programa em que ela clicou
            else:
                self.get_application().agendar_saida()
        return False

    def alternar(self, saida=None):
        """saida: --reboot ou --halt abre direto na pergunta (é o botão do menu Iniciar)."""
        if self.get_visible() and not saida:
            if self._acabou_de_passar():
                self._usou()
            else:
                self.esconder()
            return
        # o clique no botão da barra já fecha a janela por perda de foco: não reabrir
        if not saida and GLib.get_monotonic_time() - self.fechou_em < 350000:
            return
        if self.segurar:  # no meio de uma atualização: continua mostrando ela, sem oferecer para desligar
            self.present_with_time(Gdk.CURRENT_TIME)
            return
        self.paginas.set_visible_child_name("inicio")
        if saida:
            self.perguntar(saida)
        self.posicionar()
        self.show()
        self.present_with_time(Gdk.CURRENT_TIME)
        if not saida:
            self.wifi.grab_focus()
        self.ler_tudo()

    # ---------- abrir com o mouse em cima do botão (quem percebe o mouse é o ao-passar.py) ----------
    def passar(self):
        if self.get_visible() or self.segurar:
            return
        self.fechou_em = 0
        self.alternar()
        self._passou_em, fora = GLib.get_monotonic_time(), {"desde": 0}

        def ficar_de_olho():
            """Fecha quando o mouse vai embora. Se ela clicar ou digitar, passa a fechar do jeito normal."""
            if not self._passou_em or not self.get_visible():
                self._passou_em = 0
                return False
            _, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
            (jx, jy), (_, alt) = self.get_position(), self.get_size()
            if self.segurar or jx - 25 <= x and jy - 60 <= y <= jy + alt + 60:
                fora["desde"] = 0
                return True
            agora = GLib.get_monotonic_time()
            fora["desde"] = fora["desde"] or agora
            if agora - fora["desde"] > 600000:
                self._passou_em = 0
                self.esconder()
            return bool(self._passou_em)

        GLib.timeout_add(120, ficar_de_olho)

    def _acabou_de_passar(self):
        """Quem ia clicar no botão e viu a central abrir antes do clique não quer que ela feche."""
        return bool(self._passou_em) and GLib.get_monotonic_time() - self._passou_em < 1500000

    def _usou(self):
        self._passou_em = 0
        return False

    def posicionar(self):
        """No canto do botão: logo abaixo da barra ou, com a barra embaixo, logo acima dela."""
        tela = Gdk.Display.get_default()
        monitor = tela.get_primary_monitor() or tela.get_monitor(0)
        area, inteira = monitor.get_workarea(), monitor.get_geometry()
        y = area.y + 10
        if ler_ajustes().get("posicao") in ("windows", "barra-embaixo"):
            altura = self.get_preferred_height_for_width(self.get_preferred_width()[1])[1]
            y = area.y + area.height - altura - 10
            if area.height == inteira.height:  # barra que se esconde não reserva lugar
                y -= 56
        self.move(area.x + area.width - self.get_preferred_width()[1] - 10, max(area.y, y))
        return False

    # ---------- leitura ----------
    def ler_tudo(self):
        self.ler_wifi()
        rodar(["xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb"], self._leu_estudo)
        rodar(["xsct"], self._leu_noite)
        self.ler_cpu()
        rodar(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], self._leu_som)
        self.ler_brilho()
        if "atualizar" in self.linhas:
            self.extras["atualizar"].avisar(self, self.linhas["atualizar"])

    def ler_wifi(self):
        def leu(ok, texto):
            estado, nome = "", ""
            for linha in texto.splitlines():
                partes = linha.split(":")
                if partes[0] == "wifi":
                    estado, nome = partes[1], ":".join(partes[2:]).replace("\\", "")
                    break
            if not ok or not estado:
                self.wifi.set_sensitive(False)
                self.wifi.mostrar(False, "Não encontrado")
                return
            self.wifi.set_sensitive(True)
            if estado == "unavailable":
                self.wifi.mostrar(False, "Desligado")
            elif estado.startswith("connected"):
                self.wifi.mostrar(True, nome or "Conectado")
            elif estado.startswith("connecting"):
                self.wifi.mostrar(True, "Conectando...")
            else:
                self.wifi.mostrar(True, "Sem conexão")

        rodar(["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device"], leu)

    def _leu_estudo(self, ok, texto):
        ligado = ok and texto == "true"
        self.estudo.mostrar(ligado, "Avisos em silêncio" if ligado else "Avisos ligados")

    def _leu_noite(self, ok, texto):
        achou = re.search(r"temperature\s*~?\s*(\d+)", texto)
        self.noite.set_sensitive(bool(achou))
        if not achou:
            self.noite.mostrar(False, "Falta instalar o xsct")
            return
        ligada = 1000 <= int(achou.group(1)) < 6000
        self.noite.mostrar(ligada, "Tela mais quente" if ligada else "Desligada")

    def ler_cpu(self):
        try:
            with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") as arq:
                maximo = arq.read().strip() == "performance"
        except OSError:
            maximo = None
        pode = maximo is not None and os.path.exists(MODO_CPU)
        self.cpu.set_sensitive(pode)
        self.cpu.mostrar(maximo, "Não disponível" if maximo is None else "Máximo" if maximo else "Economia")

    def _leu_som(self, ok, texto):
        achou = re.search(r"(\d+)%", texto)
        self._mexendo = True
        for peca in (self.som, self.som.rotulo):
            peca.set_sensitive(bool(achou))
        if achou:
            self.som.set_value(min(100, int(achou.group(1))))
        self._mexendo = False

    def ler_brilho(self):
        telas = sorted(glob.glob("/sys/class/backlight/*"), key=lambda c: "intel" not in c)
        self.tela = telas[0] if telas else None
        for peca in (self.brilho, self.brilho.rotulo):
            peca.set_visible(bool(self.tela))
        if not self.tela:
            return
        with open(self.tela + "/max_brightness") as arq:
            self.brilho_max = int(arq.read())
        with open(self.tela + "/brightness") as arq:
            atual = int(arq.read())
        self._mexendo = True
        self.brilho.set_value(round(100 * atual / max(1, self.brilho_max)))
        self._mexendo = False

    # ---------- ações ----------
    def trocar_wifi(self, ligar):
        self.wifi.estado.set_text("Ligando..." if ligar else "Desligando...")
        rodar(["nmcli", "radio", "wifi", "on" if ligar else "off"],
              lambda *_: [GLib.timeout_add(t, lambda: self.ler_wifi() and False) for t in (800, 4000)])

    def trocar_estudo(self, ligar):
        rodar(["xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb", "-n", "-t", "bool",
               "-s", "true" if ligar else "false"],
              lambda *_: rodar(["xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb"], self._leu_estudo))

    def trocar_noite(self, ligar):
        rodar(["xsct", "4200" if ligar else "6500"], lambda *_: rodar(["xsct"], self._leu_noite))

    def trocar_cpu(self, ligar):
        rodar(["sudo", "-n", MODO_CPU, "maximo" if ligar else "economia"], lambda *_: self.ler_cpu())

    def _mudou_som(self, escala):
        if self._mexendo or self._espera_som:
            return

        def aplicar():
            self._espera_som = 0
            rodar(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "%d%%" % escala.get_value()])
            return False

        self._espera_som = GLib.timeout_add(80, aplicar)

    def _mudou_brilho(self, escala):
        if self._mexendo or self._espera_brilho or not self.tela:
            return

        def aplicar():
            self._espera_brilho = 0
            valor = max(1, round(self.brilho_max * escala.get_value() / 100))
            barra = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            # o próprio systemd deixa o usuário da sessão mudar o brilho, sem senha
            barra.call("org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                       "org.freedesktop.login1.Session", "SetBrightness",
                       GLib.Variant("(ssu)", ("backlight", os.path.basename(self.tela), valor)),
                       None, Gio.DBusCallFlags.NONE, 2000, None, None)
            return False

        self._espera_brilho = GLib.timeout_add(80, aplicar)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.janela = None
        self._saida = 0

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.estilo = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.estilo, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.usar_paleta(ler_ajustes()["cor"])
        for nome in ("reiniciar", "desligar"):
            acao = Gio.SimpleAction.new(nome, None)
            acao.connect("activate", lambda _, __, saida: self.do_activate(saida), {"reiniciar": "--reboot", "desligar": "--halt"}[nome])
            self.add_action(acao)
        acao = Gio.SimpleAction.new("passar", None)
        acao.connect("activate", lambda *_: self.do_activate(passar=True))
        self.add_action(acao)

    def usar_paleta(self, cor):
        self.estilo.load_from_data(pintar(CSS, paleta(cor)).encode())

    def do_activate(self, saida=None, passar=False):
        if self._saida:
            GLib.source_remove(self._saida)
            self._saida = 0
        if not self.janela:
            self.janela = Central(self)
        if passar:
            self.janela.passar()
        else:
            self.janela.alternar(saida)

    def agendar_saida(self):
        if not self._saida:
            self._saida = GLib.timeout_add_seconds(60 * MINUTOS_NA_MEMORIA, self.quit)


def provar():
    """Monta tudo sem mostrar nada. O atualizador usa antes de trocar de versão: se algo não abre, ele não troca."""
    aplicativo = Gtk.Application(flags=Gio.ApplicationFlags.NON_UNIQUE)
    aplicativo.register(None)
    for _, cor, *_ in CORES:
        Gtk.CssProvider().load_from_data(pintar(CSS, paleta(cor)).encode())
    janela = Central(aplicativo)
    ao_lado = os.path.dirname(os.path.abspath(__file__))
    faltou = [nome for nome in ("posicao", "seguranca", "atualizar", "abertura")
              if os.path.exists("%s/%s.py" % (ao_lado, nome)) and nome not in janela.extras] + janela.falhas
    if faltou:
        print("Não abriu: " + ", ".join(faltou))
    return 1 if faltou else 0


def principal(args):
    if "--provar" in args:
        return provar()
    if "--cor" not in args:
        return App().run(sys.argv)
    cor = args[args.index("--cor") + 1]
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
        print("Use uma cor assim: #2b69d9")
        return 1
    partes = {nome: None if args[args.index("--" + nome) + 1] == "igual" else args[args.index("--" + nome) + 1]
              for nome in ("programas", "pastas") if "--" + nome in args}
    posicao = carregar_extra("posicao")
    with posicao.uma_por_vez() if posicao else contextlib.nullcontext():  # cor e posição mexem na mesma barra
        aplicar_cor(cor, "--claro" in args, "--fundo" in args, *tamanho_da_tela(), partes)
        if posicao and "--painel" in args:
            posicao.religar()
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
