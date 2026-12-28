"""Usa o mouse e o teclado do notebook com Windows, passo a passo.

Só acontece o que estava na lista que você autorizou. Mexer no mouse ou apertar Esc para
tudo na hora. As janelas do próprio Ultron ficam de fora: senão, ele poderia tocar em
"Autorizar" no seu lugar.
"""

import ctypes
import re
import sys
import time

import atalhos
import notebook
import permissoes
import seguranca
from personalidade import NOME

MAXIMO = 15  # passos por autorização
ESPERA = 1.5  # segundos para você soltar o mouse depois de autorizar
PROCURAR_JANELA = 10  # segundos até uma janela aparecer
FOLGA = 12  # quantos pontos o mouse pode tremer sem contar como "pare"

CLIQUES = {"clicar": "esquerdo", "clique duplo": "duplo", "clique direito": "direito"}
ACOES = ("abrir", "janela", *CLIQUES, "digitar", "tecla", "rolar", "esperar")
FORMATO = (
    'Cada passo é uma ação, dois-pontos e o alvo, como "clicar: botão Salvar". '
    f"Ações: {', '.join(ACOES)}. No máximo {MAXIMO} passos."
)

TECLAS = {
    "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "espaco": 0x20, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21,
    "pagedown": 0x22, "esquerda": 0x25, "cima": 0x26, "direita": 0x27, "baixo": 0x28,
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
    **{f"f{numero}": 0x6F + numero for numero in range(1, 13)},
    **{letra: ord(letra.upper()) for letra in "abcdefghijklmnopqrstuvwxyz0123456789"},
}  # fmt: skip
# O Windows precisa saber que estas não são as do teclado numérico.
ESTENDIDAS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B}


COMANDOS = re.compile(
    r"\b(win ?\+ ?[rx]|cmd|powershell|terminal|prompt de comando|regedit)\b"
)


class Parar(Exception):
    """Algo impede de continuar. O texto explica para o usuário."""


def ler_teclas(texto):
    """Lê uma combinação como "ctrl+s". Devolve None se não conhecer alguma tecla."""
    nomes = [atalhos.sem_acentos(um).strip() for um in texto.split("+")]
    codigos = [TECLAS.get(nome) for nome in nomes]
    return None if None in codigos else codigos


def ler_passos(textos):
    """Confere a lista inteira antes de começar. Devolve pares (ação, alvo)."""
    if not textos or len(textos) > MAXIMO:
        raise ValueError(FORMATO)
    passos = []
    for texto in textos:
        nome, separador, alvo = texto.partition(":")
        nome = atalhos.sem_acentos(nome).strip()
        # Os espaços só importam no que será digitado.
        alvo = alvo.removeprefix(" ") if nome == "digitar" else alvo.strip()
        if nome not in ACOES or not separador or not alvo:
            raise ValueError(f"Não entendi o passo: {texto}. {FORMATO}")
        if nome == "tecla" and ler_teclas(alvo) is None:
            raise ValueError(f"Não conheço a tecla: {alvo}.")
        if nome == "esperar" and not (alvo.isdecimal() and 1 <= int(alvo) <= 10):
            raise ValueError("Em esperar, use de 1 a 10 segundos.")
        if nome == "rolar" and alvo not in ("cima", "baixo"):
            raise ValueError("Em rolar, use cima ou baixo.")
        if any(permissoes.limpar(linha) != linha for linha in alvo.split("\n")):
            raise ValueError("Um passo tem letras invisíveis. Nada foi feito.")
        if seguranca.tem_chave(alvo):
            raise ValueError(seguranca.BLOQUEADO)
        passos.append((nome, alvo))
    return passos


def descrever(passos):
    """Mostra os passos numerados, para o pedido de permissão."""
    linhas = []
    for numero, (nome, alvo) in enumerate(passos, 1):
        # Uma quebra de linha digitada aperta Enter: precisa aparecer no pedido.
        linhas.append(f"{numero}. {nome}: " + alvo.replace("\n", " [Enter] "))
    if COMANDOS.search(atalhos.sem_acentos(" ".join(alvo for _, alvo in passos))):
        linhas.append(
            "ATENÇÃO: isto parece dar comandos ao Windows, que podem mudar ou apagar "
            "qualquer coisa. Na dúvida, recuse."
        )
    return "\n".join(linhas)


def ler_lugar(resposta):
    """Lê "[cima, esquerda, baixo, direita]", de 0 a 1000. Devolve o centro, de 0 a 1."""
    numeros = [int(um) for um in re.findall(r"\d+", resposta)]
    if len(numeros) != 4 or max(numeros) > 1000:
        return None
    cima, esquerda, baixo, direita = numeros
    if cima >= baixo or esquerda >= direita:
        return None
    return (esquerda + direita) / 2000, (cima + baixo) / 2000


def onde_fica(alvo):
    """A pergunta que acompanha a foto da tela."""
    return (
        f"onde fica isto na tela: {alvo}? Responda só com a caixa em volta dele, no "
        "formato [ymin, xmin, ymax, xmax], com números inteiros de 0 a 1000. Se não "
        "estiver visível, ou se houver dúvida entre dois lugares, responda só: não"
    )


class Ponto(ctypes.Structure):
    _fields_ = (("x", ctypes.c_long), ("y", ctypes.c_long))


class DoMouse(ctypes.Structure):
    _fields_ = (
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
        ("dados", ctypes.c_ulong),
        ("opcoes", ctypes.c_ulong),
        ("hora", ctypes.c_ulong),
        ("extra", ctypes.c_size_t),
    )


class DoTeclado(ctypes.Structure):
    _fields_ = (
        ("tecla", ctypes.c_ushort),
        ("letra", ctypes.c_ushort),
        ("opcoes", ctypes.c_ulong),
        ("hora", ctypes.c_ulong),
        ("extra", ctypes.c_size_t),
    )


class Qual(ctypes.Union):
    _fields_ = (("mouse", DoMouse), ("teclado", DoTeclado))


class Entrada(ctypes.Structure):
    _fields_ = (("tipo", ctypes.c_ulong), ("qual", Qual))


class Windows:
    """Os pedidos feitos ao Windows, em um lugar só."""

    BOTOES: dict = {  # noqa: RUF012 - nunca muda
        "esquerdo": (0x02, 0x04),
        "duplo": (0x02, 0x04, 0x02, 0x04),
        "direito": (0x08, 0x10),
    }

    def __init__(self):
        self.usuario = usuario = ctypes.WinDLL("user32")
        janela = ctypes.c_void_p
        usuario.GetForegroundWindow.restype = janela
        usuario.WindowFromPoint.argtypes = [Ponto]
        usuario.WindowFromPoint.restype = janela
        usuario.GetAncestor.argtypes = [janela, ctypes.c_uint]
        usuario.GetAncestor.restype = janela
        usuario.GetWindowTextW.argtypes = [janela, ctypes.c_wchar_p, ctypes.c_int]
        for funcao in (
            usuario.IsWindowVisible,
            usuario.IsIconic,
            usuario.SetForegroundWindow,
        ):
            funcao.argtypes = [janela]
        usuario.ShowWindow.argtypes = [janela, ctypes.c_int]
        # As mesmas medidas da foto, em telas com as letras ampliadas.
        usuario.SetProcessDPIAware()
        # A janela preta também aceita o "sim" de uma permissão: precisa ter o nome dele.
        ctypes.windll.kernel32.SetConsoleTitleW(NOME)

    def titulo(self, janela):
        texto = ctypes.create_unicode_buffer(512)
        self.usuario.GetWindowTextW(janela, texto, 512)
        return texto.value

    def janelas(self):
        """Devolve o código e o título das janelas abertas, da frente para trás."""
        lista = []

        @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
        def anotar(janela, _):
            if self.usuario.IsWindowVisible(janela) and (nome := self.titulo(janela)):
                lista.append((janela, nome))
            return 1

        self.usuario.EnumWindows(anotar, None)
        return lista

    def da_frente(self):
        """Devolve o título da janela da frente, ou None com a tela bloqueada."""
        janela = self.usuario.GetForegroundWindow()
        return self.titulo(janela) if janela else None

    def no_ponto(self, x, y):
        """Devolve o título da janela que receberia um clique neste ponto."""
        janela = self.usuario.WindowFromPoint(Ponto(x, y))
        return self.titulo(self.usuario.GetAncestor(janela, 2)) if janela else ""

    def trazer(self, janela):
        """Traz a janela para a frente. Devolve se conseguiu."""
        # O Windows só deixa trocar de janela quem mexeu por último no mouse ou no
        # teclado. Um movimento de zero ponto resolve isso.
        self.enviar([Entrada(0, Qual(mouse=DoMouse()))])
        if self.usuario.IsIconic(janela):
            self.usuario.ShowWindow(janela, 9)
        self.usuario.SetForegroundWindow(janela)
        time.sleep(0.3)
        return self.usuario.GetForegroundWindow() == janela

    def tamanho(self):
        return self.usuario.GetSystemMetrics(0), self.usuario.GetSystemMetrics(1)

    def mouse(self):
        ponto = Ponto()
        self.usuario.GetCursorPos(ctypes.byref(ponto))
        return ponto.x, ponto.y

    def esc(self):
        """Diz se você apertou Esc."""
        return bool(self.usuario.GetAsyncKeyState(0x1B) & 0x8001)

    def levar_mouse(self, x, y):
        self.usuario.SetCursorPos(x, y)

    def enviar(self, entradas):
        lista = (Entrada * len(entradas))(*entradas)
        feitas = self.usuario.SendInput(len(lista), lista, ctypes.sizeof(Entrada))
        if feitas != len(lista):
            raise Parar("o Windows não deixou usar o mouse ou o teclado nesta janela")

    def clicar(self, botao):
        self.enviar(
            [Entrada(0, Qual(mouse=DoMouse(opcoes=um))) for um in self.BOTOES[botao]]
        )

    def rolar(self, para):
        quanto = 360 if para == "cima" else -360
        dados = ctypes.c_ulong(quanto).value
        self.enviar([Entrada(0, Qual(mouse=DoMouse(dados=dados, opcoes=0x800)))])

    def teclas(self, codigos):
        """Aperta todas na ordem e solta na ordem contrária."""

        def uma(codigo, soltar):
            opcoes = (codigo in ESTENDIDAS) | (2 if soltar else 0)
            return Entrada(1, Qual(teclado=DoTeclado(tecla=codigo, opcoes=opcoes)))

        self.enviar(
            [uma(um, False) for um in codigos]
            + [uma(um, True) for um in reversed(codigos)]
        )
        if 0x1B in codigos:
            self.esc()  # este Esc foi do Ultron, não seu

    def letra(self, letra):
        if letra in "\n\t":
            self.teclas([TECLAS["enter" if letra == "\n" else "tab"]])
            return
        dados = letra.encode("utf-16-le")
        # Um emoji ocupa dois códigos.
        for posicao in range(0, len(dados), 2):
            codigo = int.from_bytes(dados[posicao : posicao + 2], "little")
            self.enviar(
                [
                    Entrada(1, Qual(teclado=DoTeclado(letra=codigo, opcoes=4 | soltar)))
                    for soltar in (0, 2)
                ]
            )


def do_ultron(titulo):
    """Diz se a janela é do Ultron: a tela dele, a janela preta ou uma permissão."""
    return atalhos.sem_acentos(titulo).startswith(atalhos.sem_acentos(NOME))


class Maos:
    """Faz os passos, conferindo antes de cada um se pode continuar."""

    def __init__(self, olhar, sistema):
        self.olhar = olhar
        self.sistema = sistema
        self.lugar = None  # onde o Ultron deixou o mouse

    def conferir(self, titulo=None):
        """Para se você mexeu no mouse, ou se a janela que vai receber é do Ultron."""
        x, y = self.sistema.mouse()
        if abs(x - self.lugar[0]) > FOLGA or abs(y - self.lugar[1]) > FOLGA:
            raise Parar("você mexeu no mouse")
        if self.sistema.esc():
            raise Parar("você apertou Esc")
        if titulo is None:
            titulo = self.sistema.da_frente()
        if titulo is None:
            raise Parar("a tela está bloqueada")
        if do_ultron(titulo):
            raise Parar(
                f"a janela da frente é a do {NOME}, e eu não mexo nela. "
                "Comece pelo passo janela, com o nome do programa certo"
            )

    def pausar(self, segundos):
        """Espera, atento a um "pare"."""
        limite = time.monotonic() + segundos
        while (falta := limite - time.monotonic()) > 0:
            self.conferir("")
            time.sleep(min(0.1, falta))

    def janela(self, nome):
        procurado = atalhos.sem_acentos(nome)
        limite = time.monotonic() + PROCURAR_JANELA
        while True:
            for codigo, titulo in self.sistema.janelas():
                if procurado in atalhos.sem_acentos(titulo) and not do_ultron(titulo):
                    if self.sistema.trazer(codigo):
                        return
                    raise Parar(f"o Windows não trouxe para a frente a janela {nome}")
            if time.monotonic() >= limite:
                raise Parar(f"não achei uma janela aberta com o nome {nome}")
            self.pausar(0.5)

    def abrir(self, nome):
        achado = notebook.procurar_programa(nome)
        if isinstance(achado, str):
            raise Parar(achado)
        notebook.abrir_programa(achado)
        self.pausar(1)
        self.janela(achado[0])

    def clicar(self, nome, alvo):
        imagem = notebook.fotografar_tela()
        if imagem is None:
            raise Parar("não consegui ver a tela")
        lugar = ler_lugar(self.olhar(imagem, onde_fica(alvo)))
        if lugar is None:
            raise Parar(f"não achei na tela, ou o Gemini não respondeu: {alvo}")
        largura, altura = self.sistema.tamanho()
        x, y = int(lugar[0] * largura), int(lugar[1] * altura)
        self.conferir(self.sistema.no_ponto(x, y))
        self.sistema.levar_mouse(x, y)
        self.lugar = self.sistema.mouse()
        time.sleep(0.2)
        # De novo, porque uma janela pode ter aparecido nesse instante.
        self.conferir(self.sistema.no_ponto(x, y))
        self.sistema.clicar(CLIQUES[nome])

    def digitar(self, texto):
        for letra in texto.replace("\r\n", "\n"):
            # A cada letra, porque a janela da frente pode mudar no meio.
            self.conferir()
            self.sistema.letra(letra)
            time.sleep(0.01)

    def fazer(self, nome, alvo):
        if nome == "abrir":
            self.abrir(alvo)
        elif nome == "janela":
            self.janela(alvo)
        elif nome in CLIQUES:
            self.clicar(nome, alvo)
        elif nome == "digitar":
            self.digitar(alvo)
        elif nome == "esperar":
            self.pausar(int(alvo))
        else:
            self.conferir()
            if nome == "tecla":
                self.sistema.teclas(ler_teclas(alvo))
            else:
                self.sistema.rolar(alvo)

    def executar(self, passos):
        """Faz a lista e conta até onde foi."""
        time.sleep(ESPERA)
        self.lugar = self.sistema.mouse()
        self.sistema.esc()  # esquece um Esc apertado antes
        for numero, (nome, alvo) in enumerate(passos, 1):
            try:
                self.conferir("")
                self.fazer(nome, alvo)
                self.pausar(0.3)
            except Parar as motivo:
                feitos = numero - 1
                return f"Parei no passo {numero} de {len(passos)}: {motivo}. " + (
                    f"Passos já feitos: {feitos}." if feitos else "Nada foi feito."
                )
        return f"Pronto: fiz os {len(passos)} passos no notebook. Confira na tela."


def executar(passos, olhar):
    """Faz no notebook os passos devolvidos por ler_passos()."""
    if sys.platform != "win32":
        return notebook.SO_WINDOWS
    return Maos(olhar, Windows()).executar(passos)
