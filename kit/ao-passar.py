#!/usr/bin/python3 -I
"""Abre a central rápida quando o mouse para em cima do botão dela, na ponta direita da barra.

Fica dormindo: o X avisa quando o mouse entra na barra, e só enquanto ele está ali este programa olha onde ele parou.
Quem fecha depois é a própria central (ficar_de_olho). Com um programa em tela cheia a barra fica embaixo dele, o mouse
não entra nela e nada abre. Só usa a libX11, para gastar pouca memória.
"""
import contextlib
import ctypes
import fcntl
import json
import os
import select
import subprocess
import sys
import time

PARADO = 0.35  # segundos em cima do botão: passar rápido não abre
PONTA = 46  # largura do botão, contando da beirada da tela
ENTRAR, SAIR, MUDOU = 7, 8, 28  # EnterNotify, LeaveNotify, PropertyNotify

P, U, I = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
X = ctypes.CDLL("libX11.so.6")
for nome, volta, *entradas in (
        ("XOpenDisplay", P, P), ("XDefaultRootWindow", U, P), ("XDisplayWidth", I, P, I), ("XDisplayHeight", I, P, I),
        ("XInternAtom", U, P, ctypes.c_char_p, I), ("XSelectInput", I, P, U, ctypes.c_long), ("XSync", I, P, I),
        ("XPending", I, P), ("XNextEvent", I, P, P), ("XFree", I, P), ("XConnectionNumber", I, P),
        ("XQueryPointer", I, P, U, *[P] * 7), ("XGetWindowProperty", I, P, U, U, *[ctypes.c_long] * 2, I, U, *[P] * 5)):
    funcao = getattr(X, nome)
    funcao.restype, funcao.argtypes = volta, entradas
TRATA = ctypes.CFUNCTYPE(I, P, P)
ignorar = TRATA(lambda *_: 0)  # a barra pode ter fechado bem na hora


def propriedade(tela, janela, nome, tipo):
    """Bytes de uma propriedade. Listas de janelas vêm em pedaços de 8 bytes."""
    achou, formato, quantos, resto, dados = U(), I(), U(), U(), P()
    if X.XGetWindowProperty(tela, janela, X.XInternAtom(tela, nome, 0), 0, 4096, 0, tipo, *map(
            ctypes.byref, (achou, formato, quantos, resto, dados))) or not dados.value:
        return b""
    texto = ctypes.string_at(dados.value, quantos.value * (8 if formato.value == 32 else 1))
    X.XFree(dados)
    return texto


def embaixo():
    try:
        with open(os.path.expanduser("~/.config/kit-visual.json")) as arq:
            return json.load(arq).get("posicao") in ("windows", "barra-embaixo")
    except (OSError, ValueError, AttributeError):
        return False


def principal():
    trava = open(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/kit-ao-passar", "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # já está ligado
    tela = X.XOpenDisplay(None)
    if not tela:
        return 1
    X.XSetErrorHandler(ignorar)
    raiz, evento = X.XDefaultRootWindow(tela), (ctypes.c_long * 24)()
    lista = X.XInternAtom(tela, b"_NET_CLIENT_LIST", 0)
    X.XSelectInput(tela, raiz, 1 << 22)  # avisa quando uma janela abre ou fecha: a barra é religada de vez em quando
    raiz_, filha, x, y, dx, dy, botoes = U(), U(), I(), I(), I(), I(), ctypes.c_uint()

    def procurar_barra():
        bruto = propriedade(tela, raiz, b"_NET_CLIENT_LIST", 33)  # 33 = WINDOW, 31 = STRING
        for n in range(0, len(bruto), 8):
            janela = int.from_bytes(bruto[n:n + 8], sys.byteorder) & 0xffffffff
            if b"xfce4-panel" in propriedade(tela, janela, b"WM_CLASS", 31).lower():
                X.XSelectInput(tela, janela, 1 << 4 | 1 << 5)
        X.XSync(tela, 0)

    def no_botao():
        """Está no botão? E tem algum botão do mouse apertado?"""
        X.XQueryPointer(tela, raiz, *map(ctypes.byref, (raiz_, filha, x, y, dx, dy, botoes)))
        perto = y.value >= X.XDisplayHeight(tela, 0) - 48 if embaixo() else y.value < 40
        return perto and x.value >= X.XDisplayWidth(tela, 0) - PONTA, bool(botoes.value & 0x1f00)

    procurar_barra()
    dentro, desde, pronto = False, 0.0, True
    while True:
        if not X.XPending(tela):
            select.select([X.XConnectionNumber(tela)], [], [], 0.12 if dentro else None)
        while X.XPending(tela):
            X.XNextEvent(tela, evento)
            tipo = evento[0] & 0xffffffff
            if tipo == MUDOU and evento[5] & 0xffffffff == lista:
                procurar_barra()
            elif tipo in (ENTRAR, SAIR):
                dentro = tipo == ENTRAR
                if not dentro:
                    desde, pronto = 0.0, True
        if not dentro:
            continue
        em_cima, apertado = no_botao()
        if not em_cima:
            desde, pronto = 0.0, True
        elif apertado:
            pronto = False  # clicou: o próprio botão cuida disso
        elif pronto:
            desde = desde or time.monotonic()
            if time.monotonic() - desde >= PARADO:
                pronto = False  # só abre de novo depois que o mouse sair
                with contextlib.suppress(OSError):
                    subprocess.run(["gapplication", "action", "br.kit.CentralRapida", "passar"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


if __name__ == "__main__":
    sys.exit(principal())
