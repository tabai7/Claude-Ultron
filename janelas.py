"""Diz com certeza o que está aberto no notebook, e fecha, minimiza ou mostra uma janela.

Pergunta ao próprio Windows, em vez de olhar uma foto da tela. Depois de fechar, confere
se fechou mesmo. As janelas do Ultron ficam de fora.
"""

import ctypes
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import PureWindowsPath

import atalhos
import desempenho
import maos
import processos

SO_WINDOWS = "Só consigo fazer isso em um notebook com Windows."
ESPERA = 8  # segundos para um programa fechar sozinho
SOBRA = 3  # segundos para ele sair também do segundo plano
# O pedido que o botão X faz. Outros jeitos podem pular a pergunta "quer salvar?".
NO_MENU, FECHAR = 0x0112, 0xF060
NOMES = {
    "winword.exe": "Word",
    "excel.exe": "Excel",
    "powerpnt.exe": "PowerPoint",
    "outlook.exe": "Outlook",
    "notepad.exe": "Bloco de Notas",
    "mspaint.exe": "Paint",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox",
    "explorer.exe": "Explorador de Arquivos",
    "taskmgr.exe": "Gerenciador de Tarefas",
    "calculatorapp.exe": "Calculadora",
    "systemsettings.exe": "Configurações",
    "whatsapp.exe": "WhatsApp",
    "whatsapp.root.exe": "WhatsApp",
    "claude.exe": "Claude",
    "code.exe": "Visual Studio Code",
    "vlc.exe": "VLC",
    "windowsterminal.exe": "Terminal do Windows",
    "python.exe": "Python",
    "pythonw.exe": "Python",
}
# O Windows precisa destes para continuar funcionando: nunca são fechados à força.
DO_WINDOWS = ("explorer.exe", "applicationframehost.exe", "")
MOLDURA = "applicationframehost.exe"  # a janela dos aplicativos da loja é dele
ESCONDIDAS = ("Progman", "WorkerW", "Shell_TrayWnd")
TUDO = ("tudo", "todos", "todas", "todos os programas", "todas as janelas")
ACOES = {
    "minimizar": (6, "Minimizei"),
    "maximizar": (3, "Maximizei"),
    "mostrar": (9, "Trouxe para a frente"),
}


# Os programas em que uma janela do próprio Ultron pode estar: navegadores e a janela preta.
CASAS = {
    f"{um}.exe"
    for um in [
        "msedge",
        "chrome",
        "firefox",
        "brave",
        "opera",
        "vivaldi",
        "iexplore",
        "windowsterminal",
        "openconsole",
        "conhost",
        "cmd",
        "powershell",
        "pwsh",
        "python",
        "pythonw",
        "py",
    ]
}


@dataclass
class Janela:
    codigo: int
    titulo: str
    dono: int  # o número do processo
    exe: str  # vazio se o Windows não quis contar
    minimizada: bool = False

    @property
    def programa(self):
        return NOMES.get(self.exe) or (
            desempenho.nome_do_programa(self.exe) if self.exe else self.titulo
        )


def preparar():
    """As funções do Windows, com os tipos certos."""
    usuario = ctypes.WinDLL("user32", use_last_error=True)
    janela = wintypes.HWND
    for nome in ("IsWindow", "IsWindowVisible", "IsIconic"):
        getattr(usuario, nome).argtypes = (janela,)
    usuario.GetWindow.argtypes = (janela, wintypes.UINT)
    usuario.GetWindow.restype = janela
    usuario.GetWindowLongW.argtypes = (janela, ctypes.c_int)
    usuario.GetWindowTextW.argtypes = (janela, ctypes.c_wchar_p, ctypes.c_int)
    usuario.GetClassNameW.argtypes = (janela, ctypes.c_wchar_p, ctypes.c_int)
    usuario.GetWindowThreadProcessId.argtypes = (
        janela,
        ctypes.POINTER(wintypes.DWORD),
    )
    usuario.PostMessageW.argtypes = (
        janela,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )
    usuario.ShowWindowAsync.argtypes = (janela, ctypes.c_int)
    return usuario


def nome_do_arquivo(numero):
    """O nome do .exe de um processo, mesmo que ele seja do administrador."""
    kernel = processos.nucleo()
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.c_wchar_p,
        ctypes.POINTER(wintypes.DWORD),
    )
    aberto = kernel.OpenProcess(processos.CONSULTAR, False, numero)
    if not aberto:
        return ""
    texto, cabe = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    kernel.QueryFullProcessImageNameW(aberto, 0, texto, ctypes.byref(cabe))
    kernel.CloseHandle(aberto)
    return PureWindowsPath(texto.value).name.lower()


def dono_de(usuario, janela):
    dono = wintypes.DWORD()
    usuario.GetWindowThreadProcessId(janela, ctypes.byref(dono))
    return dono.value


def dono_verdadeiro(usuario, janela, dono):
    """Nos aplicativos da loja, o programa está dentro da janela de outro."""
    achados = []
    funcao = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @funcao
    def ver(dentro, _):
        achados.append(dono_de(usuario, dentro))
        return True

    usuario.EnumChildWindows.argtypes = (wintypes.HWND, funcao, wintypes.LPARAM)
    usuario.EnumChildWindows(janela, ver, 0)
    return next((um for um in achados if um != dono), dono)


def fantasma(janela):
    """O Windows guarda aplicativos da loja já fechados em janelas que ninguém vê."""
    oculta = ctypes.c_int()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(janela), 14, ctypes.byref(oculta), 4
    )
    return bool(oculta.value)


def ler(usuario, janela):
    """Devolve a janela, se ela for uma das que aparecem no Alt+Tab, ou None."""
    texto = ctypes.create_unicode_buffer(512)
    usuario.GetWindowTextW(janela, texto, 512)
    titulo = texto.value.strip()
    if not titulo or not usuario.IsWindowVisible(janela) or fantasma(janela):
        return None
    usuario.GetClassNameW(janela, texto, 512)
    aparencia = usuario.GetWindowLongW(janela, -20)
    # Uma janelinha de ferramentas, ou uma que pertence a outra, não é um programa.
    acessoria = aparencia & 0x80 or usuario.GetWindow(janela, 4)
    if texto.value in ESCONDIDAS or (acessoria and not aparencia & 0x40000):
        return None
    dono = dono_de(usuario, janela)
    exe = nome_do_arquivo(dono)
    if exe == MOLDURA:
        dono = dono_verdadeiro(usuario, janela, dono)
        exe = nome_do_arquivo(dono)
    return Janela(janela, titulo, dono, exe, bool(usuario.IsIconic(janela)))


def todas():
    """As janelas abertas, da frente para trás, com as do próprio Ultron."""
    if sys.platform != "win32":
        return []
    usuario, lista = preparar(), []
    funcao = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @funcao
    def anotar(janela, _):
        if lida := ler(usuario, janela):
            lista.append(lida)
        return True

    usuario.EnumWindows.argtypes = (funcao, wintypes.LPARAM)
    usuario.EnumWindows(anotar, 0)
    return lista


def do_ultron(janela):
    """A tela dele, a janela preta ou uma permissão.

    Só o título não basta: a janela do Claude mostra o nome da conversa, e um documento
    também pode se chamar Ultron. Sem saber de qual programa é, na dúvida, poupa.
    """
    return maos.do_ultron(janela.titulo) and (not janela.exe or janela.exe in CASAS)


def abertas():
    return [um for um in todas() if not do_ultron(um)]


def por_programa(lista):
    """Junta as janelas pelo nome do programa, na ordem em que aparecem."""
    grupos = {}
    for janela in lista:
        grupos.setdefault(janela.programa, []).append(janela)
    return grupos


def segundo_plano(grupos):
    """Os programas conhecidos que estão abertos sem nenhuma janela."""
    conhecidos = {**NOMES, **desempenho.PROGRAMAS}
    return [um for um in grupos if not um.janela and um.nome in conhecidos.values()]


def relatorio():
    """O que você vê: cada programa, com o título das janelas dele."""
    if sys.platform != "win32":
        return SO_WINDOWS
    lista = abertas()
    texto = ["Abertos no notebook agora:"] if lista else ["Nenhuma janela aberta."]
    for programa, janelas in por_programa(lista).items():
        texto.append(f"- {programa}")
        texto += [
            f"    {um.titulo}{' (minimizada)' if um.minimizada else ''}"
            for um in janelas
        ]
    if escondidos := segundo_plano(desempenho.abertos()):
        nomes = ", ".join(um.nome for um in escondidos)
        texto += ["", f"Em segundo plano, sem janela: {nomes}."]
    return "\n".join([*texto, "", "Para fechar um deles, escreva: fechar e o nome."])


def resumir():
    """O que o Gemini recebe: só os nomes dos programas. Os títulos ficam no notebook."""
    if sys.platform != "win32":
        return SO_WINDOWS
    texto = "; ".join(
        f"{programa} ({len(janelas)} janela{'s' if len(janelas) > 1 else ''})"
        for programa, janelas in por_programa(abertas()).items()
    )
    escondidos = ", ".join(um.nome for um in segundo_plano(desempenho.abertos()))
    return (
        f"Com janela: {texto or 'nenhum'}. Em segundo plano: {escondidos or 'nenhum'}. "
        "O usuário já viu na tela a lista completa, com os títulos."
    )


# --- Escolher e fechar ---


def limpar(nome):
    nome = atalhos.sem_acentos(nome).strip()
    for comeco in ("o ", "a ", "os ", "as "):
        nome = nome.removeprefix(comeco)
    return nome.strip()


def do_programa(nome, lista):
    """Devolve as janelas do programa com este nome. "Tudo" são todas."""
    nome = limpar(nome)
    if nome in TUDO:
        return lista
    if len(nome) < 2:
        return []
    programas = {um: atalhos.sem_acentos(um) for um in por_programa(lista)}
    iguais = [um for um, puro in programas.items() if puro == nome]
    if not iguais:
        # "Chrome" é o Google Chrome: vale a palavra inteira, e não um pedaço dela.
        iguais = [um for um, puro in programas.items() if nome in puro.split()]
    if not iguais:
        iguais = [um for um, puro in programas.items() if nome in puro]
    return [um for um in lista if um.programa in iguais]


def achar(nome, lista):
    """Devolve as janelas do programa com este nome ou, sem ele, as deste título."""
    puro = limpar(nome)
    return do_programa(nome, lista) or [
        um for um in lista if len(puro) > 1 and puro in atalhos.sem_acentos(um.titulo)
    ]


def aberto(nome):
    """Diz se há um programa aberto com este nome, com ou sem janela."""
    if sys.platform != "win32":
        return False
    return bool(do_programa(nome, abertas()) or achar_escondido(nome))


def achar_escondido(nome):
    """Um programa conhecido, aberto sem janela, com este nome. None se não houver."""
    nome = limpar(nome)
    if len(nome) < 2:
        return None
    for grupo in segundo_plano(desempenho.abertos()):
        if nome in atalhos.sem_acentos(grupo.nome):
            return grupo
    return None


def descrever(lista):
    linhas = [f"{um.programa}: {um.titulo}" for um in lista]
    return "\n".join(linhas)


def nomes_de(lista):
    return ", ".join(por_programa(lista))


def esperar_fechar(lista, segundos):
    """Espera as janelas fecharem. Devolve as que continuam abertas."""
    limite = time.monotonic() + segundos
    while True:
        # O Windows reaproveita os códigos: confere também de quem é a janela.
        agora = {(um.codigo, um.dono) for um in todas()}
        restam = [um for um in lista if (um.codigo, um.dono) in agora]
        if not restam or time.monotonic() >= limite:
            return restam
        time.sleep(0.3)


def pedir_para_fechar(lista):
    """Faz o mesmo que clicar no X de cada janela. Devolve as que continuam abertas."""
    usuario = preparar()
    for janela in lista:
        usuario.PostMessageW(janela.codigo, NO_MENU, FECHAR, 0)
    return esperar_fechar(lista, ESPERA)


def encerrar(donos):
    """Encerra processos à força. Os do Windows e os do Ultron ficam de fora."""
    poupados = {um.dono for um in todas() if do_ultron(um)}
    for processo in processos.listar():
        if (
            processo.numero in donos
            and processo.numero not in poupados
            and processo.nome not in DO_WINDOWS
        ):
            processos.encerrar(processo)


def tirar_do_segundo_plano(nomes):
    """Alguns, como o Spotify, continuam ao lado do relógio depois do X."""
    time.sleep(SOBRA)
    restos = [
        um
        for um in desempenho.abertos()
        if um.nome in nomes and um.nome in desempenho.CONHECIDOS and not um.janela
    ]
    return desempenho.fechar(restos)


def fechar(nome, autorizar):
    """Fecha um programa e conta o que aconteceu de verdade.

    "autorizar" mostra um pedido e devolve True ou False. Fechar à força, que perde o que
    não foi salvo, é sempre um segundo pedido.
    """
    if sys.platform != "win32":
        return SO_WINDOWS
    lista = achar(nome, abertas())
    if not lista:
        return fechar_escondido(nome, autorizar)
    if not autorizar(
        f"fechar no notebook: {nomes_de(lista)}",
        f"{descrever(lista)}\n\nÉ o mesmo que clicar no X. Se algo não estiver salvo, "
        "o próprio programa pergunta antes de fechar.",
    ):
        return ""
    restam = pedir_para_fechar(lista)
    fechadas = [um for um in lista if um not in restam]
    a_forca = [um for um in restam if um.exe not in DO_WINDOWS]
    if a_forca and autorizar(
        f"fechar à força: {nomes_de(a_forca)}",
        f"{descrever(a_forca)}\n\nATENÇÃO: continua aberto. Ele pode estar perguntando "
        "se quer salvar: olhe a tela do notebook. À força, o que não foi salvo se perde.",
    ):
        encerrar({um.dono for um in a_forca})
        restam = esperar_fechar(restam, 3)
        fechadas = [um for um in lista if um not in restam]
    tirar_do_segundo_plano(set(por_programa(fechadas)) - set(por_programa(restam)))
    texto = [f"Fechei: {nomes_de(fechadas)}."] if fechadas else []
    if restam:
        texto.append(
            f"Continua aberto: {nomes_de(restam)}. Ele pode estar esperando você "
            "salvar algo, ou foi aberto como administrador, e aí só você fecha."
        )
    return " ".join(texto)


def fechar_escondido(nome, autorizar):
    grupo = achar_escondido(nome)
    if grupo is None:
        abertos = nomes_de(abertas()) or "nenhuma janela"
        return f"Não achei {nome} aberto no notebook. Abertos agora: {abertos}."
    if not autorizar(
        f"fechar no notebook: {grupo.nome}",
        "Ele está em segundo plano, sem janela. Para usar de novo, é só abrir.",
    ):
        return ""
    encerrar({um.numero for um in grupo.processos})
    time.sleep(1)
    sobrou = any(um.nome == grupo.nome for um in desempenho.abertos())
    return (
        f"O Windows não deixou fechar: {grupo.nome}."
        if sobrou
        else f"Fechei: {grupo.nome}, que estava em segundo plano."
    )


def mexer(nome, acao):
    """Minimiza, maximiza ou traz para a frente. Nada é fechado."""
    if acao not in ACOES:
        return f"Use uma destas ações: {', '.join(ACOES)}."
    if sys.platform != "win32":
        return SO_WINDOWS
    lista = achar(nome, abertas())
    if not lista:
        return f"Não achei {nome} aberto no notebook."
    codigo, feito = ACOES[acao]
    if acao != "minimizar":
        lista = lista[:1]  # só uma cabe na frente
    if acao == "mostrar":
        if not maos.Windows().trazer(lista[0].codigo):
            return f"O Windows não deixou trazer para a frente: {nomes_de(lista)}."
    else:
        usuario = preparar()
        for janela in lista:
            usuario.ShowWindowAsync(janela.codigo, codigo)
    return f"{feito}: {nomes_de(lista)}."
