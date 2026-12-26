"""Página "Tela de ligar" da central: a foto e a frase que aparecem enquanto o notebook liga, no lugar da logo.

O que ela escreve e a foto ficam só neste notebook (GUARDADO), nunca no kit. Aqui só se faz a imagem, com o fundo da
tela de bloqueio; quem põe no lugar, com a senha, é o kit-sistema (abertura/instalar-abertura.sh).
"""
import base64
import html
import json
import os
import sys

NOME = "Tela de ligar"
DICA = "Foto e frase"
GUARDADO = os.path.expanduser("~/.local/share/kit-abertura")  # não apaga numa atualização nem entra no relatório
SISTEMA = "/usr/local/sbin/kit-sistema"
INSTALADA = "/usr/share/plymouth/themes/kit-abertura/abertura.png"
PRECISA = (SISTEMA, "/usr/lib/x86_64-linux-gnu/plymouth/script.so", "/usr/sbin/mkinitramfs", "/boot/initrd.img")


def da():
    """Este notebook liga do jeito que o kit conhece? E a parte do sistema já é a que sabe fazer isto?"""
    try:
        with open(SISTEMA, encoding="utf-8") as arq:
            return "--abertura" in arq.read() and all(os.path.exists(c) for c in PRECISA)
    except OSError:
        return False


def ler():
    try:
        with open(GUARDADO + "/escolhas.json", encoding="utf-8") as arq:
            dados = json.load(arq)
        return {nome: str(dados.get(nome, "")) for nome in ("frase", "embaixo")}
    except (OSError, ValueError, AttributeError):
        return {"frase": "", "embaixo": ""}


def imagem(nucleo, frase, embaixo, foto):
    """A imagem inteira, do tamanho da tela. foto: caminho ou None."""
    from gi.repository import GdkPixbuf, Gio, GLib
    larg, alt = nucleo.tamanho_da_tela()
    dentro = lambda bruto, tipo: "data:image/%s;base64,%s" % (tipo, base64.b64encode(bruto).decode())  # noqa: E731
    try:
        fundo = nucleo.ajustar_foto(nucleo.BLOQUEIO + "/fundo.png", 1366, 768)
    except GLib.Error:
        fundo = None
    partes = ['<rect width="1366" height="768" fill="#0b172f"/>']
    if fundo:
        partes.append('<image width="1366" height="768" xlink:href="%s"/>' % dentro(fundo.save_to_bufferv("jpeg", ["quality"], ["92"])[1], "jpeg"))
    # escurece atrás das letras: a foto do fundo pode ser clara
    partes.append('<rect width="1366" height="768" fill="url(#sombra)"/>')
    if foto:
        rosto = nucleo.ajustar_foto(foto, 380, 380).save_to_bufferv("jpeg", ["quality"], ["94"])[1]
        partes.append('<circle cx="683" cy="282" r="98" fill="#ffffff"/>'
                      '<image x="590" y="189" width="186" height="186" clip-path="url(#bola)" xlink:href="%s"/>' % dentro(rosto, "jpeg"))
    primeira, _, resto = frase.strip().partition(" ")
    tamanho = min(72, int(72 * 24 / max(1, len(frase))))
    meio = 436 if foto else 380
    partes.append('<text x="683" y="%d" font-size="%d" text-anchor="middle" xml:space="preserve"><tspan font-weight="700">%s</tspan>'
                  '<tspan font-weight="300">%s</tspan></text>' % (meio + tamanho // 3, tamanho, html.escape(primeira), html.escape(" " + resto if resto else "")))
    partes.append('<text x="683" y="%d" font-size="%d" text-anchor="middle" font-weight="300">%s</text>' % (
        meio + 81, min(28, int(28 * 70 / max(1, len(embaixo)))), html.escape(embaixo.strip())))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%d" height="%d" viewBox="0 0 1366 768" '
           'preserveAspectRatio="xMidYMid slice" font-family="Ubuntu, Noto Sans, Sans" fill="#ffffff"><defs>'
           '<radialGradient id="sombra" cx=".5" cy=".5" r=".6"><stop offset="0" stop-color="#050b1a" stop-opacity=".62"/>'
           '<stop offset="1" stop-color="#050b1a" stop-opacity=".12"/></radialGradient>'
           '<clipPath id="bola"><circle cx="683" cy="282" r="93"/></clipPath></defs>%s</svg>' % (larg, alt, "".join(partes)))
    fluxo = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg.encode()))
    return GdkPixbuf.Pixbuf.new_from_stream(fluxo, None)


def pagina(central):
    from gi.repository import GdkPixbuf, GLib, Gtk
    nucleo = central.nucleo
    fora = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    estado = {"foto": None}

    def frase(texto, classe):
        rotulo = Gtk.Label(label=texto, xalign=0, wrap=True, max_width_chars=40)
        rotulo.get_style_context().add_class(classe)
        return rotulo

    def campo(nome, exemplo, limite):
        fora.pack_start(frase(nome, "nome"), False, False, 0)
        entrada = Gtk.Entry(placeholder_text=exemplo, max_length=limite)
        entrada.get_accessible().set_name(nome)
        entrada.connect("changed", lambda *_: mudou())
        fora.pack_start(entrada, False, False, 0)
        return entrada

    fora.pack_start(frase(NOME, "titulo"), False, False, 0)
    amostra = Gtk.Image()
    fora.pack_start(amostra, False, False, 0)
    cima = campo("Frase ao ligar", "Escreva aqui", 40)
    baixo = campo("Embaixo dela", "Se quiser", 80)
    fotos = Gtk.Box(spacing=8, homogeneous=True)
    fotos.pack_start(central._botao("Escolher foto", lambda *_: escolher()), True, True, 0)
    sem_foto = central._botao("Sem foto", lambda *_: (estado.update(foto=None), desenhar()))
    fotos.pack_start(sem_foto, True, True, 0)
    fora.pack_start(fotos, False, False, 0)
    explica = frase(EXPLICA, "dica")
    fora.pack_start(explica, False, False, 0)
    usar = central._botao("Usar ao ligar", lambda *_: por())
    usar.get_style_context().add_class("principal")
    fora.pack_start(usar, False, False, 0)
    tirar = central._botao("Voltar à logo de antes", lambda *_: mandar("tirar"))
    fora.pack_start(tirar, False, False, 0)
    sair = central._botao("Voltar", lambda *_: central.paginas.set_visible_child_name("cores"))
    fora.pack_start(sair, False, False, 0)
    espera = {"sinal": 0}

    def mudou():
        if espera["sinal"]:
            GLib.source_remove(espera["sinal"])
        espera["sinal"] = GLib.timeout_add(400, desenhar)

    def desenhar():
        espera["sinal"] = 0
        sem_foto.set_sensitive(bool(estado["foto"]))
        usar.set_sensitive(bool(cima.get_text().strip() or estado["foto"]))
        erro = None
        try:
            pronta = imagem(nucleo, cima.get_text(), baixo.get_text(), estado["foto"])
            amostra.set_from_pixbuf(pronta.scale_simple(326, round(326 * pronta.get_height() / pronta.get_width()), GdkPixbuf.InterpType.BILINEAR))
        except GLib.Error:
            erro = "Não consegui usar essa foto."
            estado["foto"] = None
        explica.set_text(erro or EXPLICA)
        return False

    def escolher():
        central.segurar = True
        janela = Gtk.FileChooserDialog(title="Foto da tela de ligar", transient_for=central, modal=True, action=Gtk.FileChooserAction.OPEN)
        janela.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Usar esta foto", Gtk.ResponseType.OK)
        janela.set_default_size(860, 520)
        filtro = Gtk.FileFilter()
        filtro.set_name("Fotos")
        filtro.add_pixbuf_formats()
        janela.add_filter(filtro)
        if janela.run() == Gtk.ResponseType.OK:
            estado["foto"] = janela.get_filename()
        janela.destroy()
        desenhar()
        central._soltar()

    def por():
        try:
            nucleo.gravar(GUARDADO + "/escolhas.json", json.dumps({"frase": cima.get_text(), "embaixo": baixo.get_text()}, ensure_ascii=False))
            if estado["foto"]:
                nucleo.gravar(GUARDADO + "/foto.jpg", nucleo.ajustar_foto(estado["foto"], 380, 380).save_to_bufferv("jpeg", ["quality"], ["94"])[1])
            elif os.path.exists(GUARDADO + "/foto.jpg"):
                os.remove(GUARDADO + "/foto.jpg")
            foto = GUARDADO + "/foto.jpg" if estado["foto"] else None
            nucleo.gravar(GUARDADO + "/abertura.png", imagem(nucleo, cima.get_text(), baixo.get_text(), foto).save_to_bufferv("png", [], [])[1])
        except (GLib.Error, OSError):
            explica.set_text("Não consegui fazer a imagem.")
            return
        mandar(GUARDADO + "/abertura.png")

    def mandar(o_que):
        """Pede a senha e espera. Refazer a hora de ligar leva alguns minutos num HD comum."""
        versoes = nucleo.PASTA + "/versoes"
        with open(nucleo.PASTA + "/versao.json", encoding="utf-8") as arq:
            pacote = "%s/%d/.pacote" % (versoes, json.load(arq)["numero"])
        central.segurar = True
        fora.set_sensitive(False)
        explica.set_text("Digite a senha na janela que vai abrir. Depois leva alguns minutos: não desligue nem solte o cabo.")

        def pronto(certo, texto):
            central.segurar = False
            fora.set_sensitive(True)
            sincronizar()
            ultima = (texto.splitlines() or [""])[-1]
            explica.set_text("Pronto! Aparece na próxima vez que ligar." if certo and o_que != "tirar" else
                             "Pronto, voltou a logo de antes." if certo else ultima or "Não mudei nada.")
            central._soltar()

        nucleo.rodar(["pkexec", SISTEMA, "--abertura", pacote, o_que], pronto)

    def sincronizar():
        tirar.set_visible(os.path.exists(INSTALADA))

    def abriu(*_):
        dados = ler()
        cima.set_text(dados["frase"])
        baixo.set_text(dados["embaixo"])
        estado["foto"] = GUARDADO + "/foto.jpg" if os.path.exists(GUARDADO + "/foto.jpg") else estado["foto"]
        sincronizar()
        desenhar()

    fora.connect("map", abriu)
    return fora


EXPLICA = "Fica só neste notebook. O fundo é a foto da tela de bloqueio."

if __name__ == "__main__":  # abertura.py FRASE EMBAIXO FOTO SAIDA.png: só faz a imagem, para testar
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import importlib.util
    guia = importlib.util.spec_from_file_location("nucleo", os.path.dirname(os.path.abspath(__file__)) + "/central-rapida.py")
    nucleo_ = importlib.util.module_from_spec(guia)
    guia.loader.exec_module(nucleo_)
    imagem(nucleo_, sys.argv[1], sys.argv[2], sys.argv[3] or None).savev(sys.argv[4], "png", [], [])
