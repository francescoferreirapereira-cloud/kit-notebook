#!/usr/bin/env python3
"""Página "Segurança" da Central rápida: diz se está tudo protegido e o que fazer se não estiver.

Só lê o que qualquer pessoa pode ler e só confere quando a página abre: nada fica rodando.
Senha, só se ela clicar para ligar algo que esteja desligado.
  python3 seguranca.py    mostra a mesma lista no terminal; termina com erro se houver aviso
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

NOME = "Segurança"
DICA = "Está tudo certo?"

UBLOCK = "uBlock0@raymondhill.net"
AUTOMATICA = ("/var/lib/linuxmint/mintupdate-automatic-upgrades-enabled",  # o Mint cria os dois ao ligar
              "/etc/systemd/system/timers.target.wants/mintupdate-automation-upgrade.timer")
OPCOES = "/etc/mintupdate-automatic-upgrades.conf"
PENDRIVE = ["xfconf-query", "-c", "thunar-volman", "-p", "/autorun/enabled"]
PENDENTES = ["nice", "-n", "19", "mintupdate-cli", "list"]
ATUALIZADOR = ["mintupdate"]
UFW = ["pkexec", "/usr/sbin/ufw"]
LIGAR_AUTOMATICA = ["pkexec", "/usr/bin/mintupdate-automation", "upgrade", "enable"]  # o mesmo que o Mint usa por dentro
ESPERE = (None, "Conferindo...", None)
DIAS_DA_COPIA = 60


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arq:
            return arq.read()
    except OSError:
        return ""


def ler_json(caminho):
    try:
        dados = json.loads(ler(caminho))
    except ValueError:
        return {}
    return dados if isinstance(dados, dict) else {}


# Cada conferência devolve (está bom?, frase curta, comando que resolve ou None).
def firewall():
    ligado = re.search(r"^ENABLED=yes", ler("/etc/ufw/ufw.conf"), re.M)
    fechado = re.search(r'^DEFAULT_INPUT_POLICY="(DROP|REJECT)"', ler("/etc/default/ufw"), re.M)
    if not ligado:
        return False, "Desligado. Clique para ligar.", UFW + ["enable"]
    if not fechado:
        return False, "Ligado, mas deixa entrar. Clique para fechar.", UFW + ["default", "deny", "incoming"]
    return True, "Ligado. Barra quem tenta entrar de fora.", None


def automatica():
    if all(map(os.path.lexists, AUTOMATICA)):
        return True, "Ligada. As correções entram sozinhas.", None
    return False, "Desligada. Clique para ligar.", LIGAR_AUTOMATICA


def pendentes(texto):
    """texto: saída de "mintupdate-cli list", uma atualização por linha, com o tipo na frente."""
    tipos = [linha.split()[0] for linha in texto.splitlines() if len(linha.split()) >= 3]
    importantes = tipos.count("security") + tipos.count("kernel")
    if automatica()[0]:  # o que entra sozinho não é problema dela; com --only-security o kernel fica de fora
        importantes = tipos.count("kernel") if "--only-security" in ler(OPCOES) else 0
    if importantes:
        return False, "%d importante%s. Clique para abrir." % (importantes, "s" * (importantes > 1)), ATUALIZADOR
    return True, "%d esperando, sem pressa." % len(tipos) if tipos else "Nada, tudo em dia.", None


def navegador():
    if UBLOCK not in ler("/etc/firefox/policies/policies.json"):
        return False, "Sem proteção. Peça para rodar o kit de segurança.", None
    casa = os.path.expanduser("~")
    for pasta in ("/.config/mozilla/firefox/", "/.mozilla/firefox/"):  # lugar novo e lugar antigo
        for caminho in glob.glob(casa + pasta + "*/extensions.json"):
            for extra in ler_json(caminho).get("addons", []):
                if extra.get("id") == UBLOCK and extra.get("active"):
                    return True, "Bloqueia anúncio e site perigoso.", None
    return False, "Falta abrir com internet uma vez. Clique.", ["firefox"]


def programas():
    if ler("/sys/module/apparmor/parameters/enabled").startswith("Y"):
        return True, "Ligada (AppArmor).", None
    return False, "Desligada (AppArmor). Peça ajuda para ligar.", None


def restauracao():
    abre = ["timeshift-launcher"]
    try:
        copias = sorted(p for p in os.listdir("/timeshift/snapshots") if re.match(r"\d{4}-\d\d-\d\d_", p))
    except OSError:
        copias = []
    if copias:
        dia = time.strptime(copias[-1][:10], "%Y-%m-%d")
        quando = time.strftime("%d/%m/%Y", dia)
        if time.time() - time.mktime(dia) < DIAS_DA_COPIA * 86400:
            return True, "A última é de %s." % quando, None
        return False, "Última em %s. Clique e faça outra." % quando, abre
    if ler_json("/etc/timeshift/timeshift.json").get("snapshot_count", "0") not in ("", "0"):  # guardada em outro disco
        return True, "Já existe uma cópia.", None
    return False, "Nenhuma ainda. Clique para fazer a primeira.", abre


def pendrive(texto):
    if texto == "true":
        return False, "Abre programa sozinho. Clique para desligar.", PENDRIVE + ["-s", "false"]
    return True, "Não abre programa sozinho.", None


def de_longe():
    """Só aparece quando está ligado: num notebook de estudo não faz falta."""
    if glob.glob("/etc/systemd/system/*.wants/ssh*.s*") + glob.glob("/etc/systemd/system/*.requires/ssh*.s*"):
        return False, "Ligado (SSH). Se não usa, peça para desligar.", None
    return None


# nome na página, conferência, comando que ela precisa rodar antes (ou None)
ITENS = (
    ("Firewall", firewall, None),
    ("Atualização automática", automatica, None),
    ("Para instalar", pendentes, PENDENTES),
    ("Navegador", navegador, None),
    ("Trava dos programas", programas, None),
    ("Cópia para voltar atrás", restauracao, None),
    ("Pendrive", pendrive, PENDRIVE),
    ("Acesso de longe", de_longe, None),
)


def existe(comando):
    return shutil.which("mintupdate-cli" if comando is PENDENTES else comando[0])


def pagina(central):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GdkPixbuf, Gio, GLib, Gtk
    nucleo = central.nucleo
    vertical = Gtk.Orientation.VERTICAL

    def icone(bom, lado):
        cor, traco = {True: ("#6fdc8c", "M7 12.5L10.5 16L17 8.5"), False: ("#ffc53d", "M12 6.5V13M12 17V17.1"),
                      None: ("#9fb0cc", "M8 12H8.1M12 12H12.1M16 12H16.1")}[bom]
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{0}" viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="{1}"/>'
               '<path d="{2}" fill="none" stroke="#10151f" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
               ).format(lado, cor, traco)
        fluxo = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg.encode()))
        return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_stream(fluxo, None))

    def frase(texto, classe):
        rotulo = Gtk.Label(label=texto, xalign=0, wrap=True, max_width_chars=1, hexpand=True)
        rotulo.get_style_context().add_class(classe)
        return rotulo

    def faixa(bom, nome, texto, lado, classe):
        caixa = Gtk.Box(spacing=12, margin_top=3, margin_bottom=3)
        caixa.pack_start(icone(bom, lado), False, False, 0)
        letras = Gtk.Box(orientation=vertical, valign=Gtk.Align.CENTER)
        letras.pack_start(frase(nome, classe), False, False, 0)
        letras.pack_start(frase(texto, "dica"), False, False, 0)
        caixa.pack_start(letras, True, True, 0)
        return caixa

    fora = Gtk.Box(orientation=vertical, spacing=14)
    fora.pack_start(frase(NOME, "titulo"), False, False, 0)
    resumo = Gtk.Box()
    resumo.get_style_context().add_class("controles")
    fora.pack_start(resumo, False, False, 0)
    lista = Gtk.Box(orientation=vertical)
    fora.pack_start(lista, False, False, 0)
    if shutil.which(ATUALIZADOR[0]):
        fora.pack_start(central._botao("Gerenciador de Atualizações", lambda *_: resolver("", ATUALIZADOR)), False, False, 0)
    fora.pack_start(central._botao("Voltar", lambda *_: central.paginas.set_visible_child_name("inicio")), False, False, 0)
    achados, textos, marcas = {}, {}, {}

    def resolver(nome, comando):
        if comando[0] in ("pkexec", "xfconf-query"):  # resolve aqui mesmo e confere de novo
            achados[nome] = (None, "Ligando..." if comando[0] == "pkexec" else "Desligando...", None)
            desenhar()
            central.segurar = True  # a janela da senha não pode fechar a central
            nucleo.rodar(comando, lambda *_: (conferir(), central._soltar()))
            return
        central.esconder()
        GLib.timeout_add(250, lambda: nucleo.abrir(comando) and False)

    def desenhar():
        for parte in resumo.get_children() + lista.get_children():
            parte.destroy()
        visiveis = [(nome, achados[nome]) for nome, _, _ in ITENS if achados.get(nome)]
        avisos = sum(1 for _, achado in visiveis if achado[0] is False)
        if avisos:
            resumo.add(faixa(False, "1 aviso" if avisos == 1 else "%d avisos" % avisos, "Veja abaixo o que fazer.", 34, "titulo"))
        elif any(achado[0] is None for _, achado in visiveis):
            resumo.add(faixa(None, "Conferindo...", "Só um instante.", 34, "titulo"))
        else:
            resumo.add(faixa(True, "Tudo certo", "Conferido agora.", 34, "titulo"))
        for nome, (bom, texto, comando) in visiveis:
            peca = faixa(bom, nome, texto, 20, "nome")
            if comando and shutil.which(comando[1 if comando[0] == "pkexec" else 0]):
                peca.pack_end(Gtk.Label(label="›"), False, False, 0)
                botao = Gtk.Button()
                botao.get_style_context().add_class("linha")
                botao.connect("clicked", lambda _, n=nome, c=comando: resolver(n, c))
                botao.add(peca)
                peca = botao
            else:
                peca.set_property("margin-start", 10)
                peca.set_property("margin-end", 10)
                peca.set_size_request(-1, 36)
            lista.pack_start(peca, False, False, 0)
        fora.show_all()
        central.posicionar()  # a lista entra depois: com a barra embaixo, a janela precisa subir junto

    def conferir(*_):
        for nome, funcao, comando in ITENS:
            if not comando:
                achados[nome] = funcao()
                continue
            if not existe(comando):
                continue
            achados[nome] = funcao(textos[nome]) if nome in textos else ESPERE
            if comando is PENDENTES:  # demora uns segundos: só repete se algo foi instalado ou a lista mudou
                marca = [os.stat(c).st_mtime_ns for c in ("/var/lib/dpkg/status", "/var/lib/apt/lists") if os.path.exists(c)]
                if marcas.get(nome) == marca:
                    continue
                marcas[nome] = marca

            def chegou(ok, texto, nome=nome, funcao=funcao, comando=comando):
                # o xfconf responde com erro quando ninguém mexeu no ajuste: é o padrão, desligado
                if ok or comando is PENDRIVE:
                    textos[nome] = texto
                    achados[nome] = funcao(texto)
                else:
                    marcas.pop(nome, None)
                    achados[nome] = (False, "Não deu para conferir. Clique para abrir.", ATUALIZADOR)
                desenhar()

            nucleo.rodar(comando, chegou)
        desenhar()

    fora.connect("map", conferir)
    return fora


def principal():
    avisos = 0
    for nome, funcao, comando in ITENS:
        if comando:
            if not existe(comando):
                continue
            feito = subprocess.run(comando, capture_output=True, text=True, env=dict(os.environ, LC_ALL="C"))
            achado = funcao(feito.stdout.strip()) if not feito.returncode or comando is PENDRIVE else None
        else:
            achado = funcao()
        if achado:
            avisos += not achado[0]
            print("%-6s %-25s %s" % ("ok" if achado[0] else "AVISO", nome, achado[1]))
    print("Tudo certo." if not avisos else "1 aviso." if avisos == 1 else "%d avisos." % avisos)
    return 1 if avisos else 0


if __name__ == "__main__":
    sys.exit(principal())
