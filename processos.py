"""Vê os programas abertos no Windows, quanta memória usam e se têm uma janela.

Só enxerga os do seu usuário: os do próprio Windows e o antivírus ficam de fora.
"""

import ctypes
import sys
from collections import defaultdict
from ctypes import wintypes
from dataclasses import dataclass, field

ANO_1601 = (
    11_644_473_600  # segundos entre o começo da contagem do Windows e a do Python
)
CONSULTAR, ENCERRAR = 0x1000, 0x0001
FOTO_DOS_PROCESSOS = 2
DEGRAUS = 10
JANELA_MINIMA = 100  # pontos: as menores costumam ser só enfeite


class Ficha(ctypes.Structure):
    """O que o Windows conta de cada processo na lista geral."""

    _fields_ = (
        ("tamanho", wintypes.DWORD),
        ("usos", wintypes.DWORD),
        ("numero", wintypes.DWORD),
        ("pilha", ctypes.c_size_t),
        ("modulo", wintypes.DWORD),
        ("linhas", wintypes.DWORD),
        ("pai", wintypes.DWORD),
        ("prioridade", wintypes.LONG),
        ("opcoes", wintypes.DWORD),
        ("nome", wintypes.WCHAR * 260),
    )


class Uso(ctypes.Structure):
    """A memória de um processo. A última é a que só ele usa."""

    _fields_ = (
        ("tamanho", wintypes.DWORD),
        ("falhas", wintypes.DWORD),
        *((f"parte{n}", ctypes.c_size_t) for n in range(8)),
        ("propria", ctypes.c_size_t),
    )


class Memoria(ctypes.Structure):
    _fields_ = (
        ("tamanho", wintypes.DWORD),
        ("usada", wintypes.DWORD),
        *(
            (nome, ctypes.c_uint64)
            for nome in ("total", "livre", "a", "b", "c", "d", "e")
        ),
    )


@dataclass
class Processo:
    numero: int
    pai: int
    nome: str
    nasceu: float = 0
    memoria: int = 0
    janela: bool = False


@dataclass
class Grupo:
    """Um programa e todos os processos dele."""

    nome: str
    processos: list = field(default_factory=list)

    @property
    def memoria(self):
        return sum(um.memoria for um in self.processos)

    @property
    def janela(self):
        return any(um.janela for um in self.processos)


def nucleo():
    """As funções do Windows, com os tipos certos para um Windows de 64 bits."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel.K32GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE, *[ctypes.c_void_p] * 4)
    for nome in ("Process32FirstW", "Process32NextW"):
        getattr(kernel, nome).argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    return kernel


def quando_nasceu(kernel, processo):
    datas = [ctypes.c_uint64() for _ in range(4)]
    if not kernel.GetProcessTimes(processo, *map(ctypes.byref, datas)):
        return 0
    return datas[0].value / 10_000_000 - ANO_1601


def com_janela():
    """Os números dos processos que têm uma janela à vista, mesmo minimizada."""
    usuario = ctypes.WinDLL("user32")
    funcao = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    usuario.EnumWindows.argtypes = (funcao, wintypes.LPARAM)
    usuario.EnumChildWindows.argtypes = (wintypes.HWND, funcao, wintypes.LPARAM)
    usuario.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    usuario.GetWindowRect.argtypes = (wintypes.HWND, ctypes.c_void_p)
    usuario.IsWindowVisible.argtypes = (wintypes.HWND,)
    usuario.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    )
    donos = set()

    def anotar(janela, _):
        dono = wintypes.DWORD()
        usuario.GetWindowThreadProcessId(janela, ctypes.byref(dono))
        donos.add(dono.value)
        return True

    dentro = funcao(anotar)

    def grande(janela):
        lugar = wintypes.RECT()
        usuario.GetWindowRect(janela, ctypes.byref(lugar))
        largura, altura = lugar.right - lugar.left, lugar.bottom - lugar.top
        return min(largura, altura) >= JANELA_MINIMA

    def ver(janela, _):
        if usuario.IsWindowVisible(janela) and (
            usuario.GetWindowTextLengthW(janela) or grande(janela)
        ):
            anotar(janela, 0)
            # Nos aplicativos da loja, a janela é do Windows, e o programa está dentro.
            usuario.EnumChildWindows(janela, dentro, 0)
        return True

    fora = funcao(ver)
    usuario.EnumWindows(fora, 0)
    return donos


def listar():
    """Devolve os processos que você pode abrir e fechar."""
    if sys.platform != "win32":
        return []
    kernel, janelas, lista = nucleo(), com_janela(), []
    foto = kernel.CreateToolhelp32Snapshot(FOTO_DOS_PROCESSOS, 0)
    ficha = Ficha(tamanho=ctypes.sizeof(Ficha))
    tem = kernel.Process32FirstW(foto, ctypes.byref(ficha))
    while tem:
        # Com o direito de encerrar, ficam de fora os que não são seus.
        aberto = kernel.OpenProcess(CONSULTAR | ENCERRAR, False, ficha.numero)
        if aberto:
            uso = Uso(tamanho=ctypes.sizeof(Uso))
            kernel.K32GetProcessMemoryInfo(aberto, ctypes.byref(uso), uso.tamanho)
            lista.append(
                Processo(
                    ficha.numero,
                    ficha.pai,
                    ficha.nome.lower(),
                    quando_nasceu(kernel, aberto),
                    uso.propria,
                    ficha.numero in janelas,
                )
            )
            kernel.CloseHandle(aberto)
        tem = kernel.Process32NextW(foto, ctypes.byref(ficha))
    kernel.CloseHandle(foto)
    return lista


def encerrar(processo):
    """Fecha um processo, se ainda for o mesmo. Devolve False se não conseguir."""
    kernel = nucleo()
    aberto = kernel.OpenProcess(CONSULTAR | ENCERRAR, False, processo.numero)
    if not aberto:
        return False
    try:
        # O Windows reaproveita os números: a hora em que nasceu mostra quem é.
        if quando_nasceu(kernel, aberto) != processo.nasceu:
            return False
        return bool(kernel.TerminateProcess(aberto, 0))
    finally:
        kernel.CloseHandle(aberto)


def memoria():
    """Devolve a memória total e a livre, em bytes."""
    if sys.platform != "win32":
        return 0, 0
    dados = Memoria(tamanho=ctypes.sizeof(Memoria))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(dados))
    return dados.total, dados.livre


def entrou_em():
    """Quando você entrou no Windows: é quando a barra de tarefas nasceu. None se não der."""
    datas = [um.nasceu for um in listar() if um.nome == "explorer.exe" and um.nasceu]
    return min(datas, default=None)


def agrupar(lista, nome_de):
    """Junta os processos por programa. "nome_de" dá o nome de um arquivo .exe."""
    por_numero = {um.numero: um for um in lista}
    grupos = defaultdict(list)
    for um in lista:
        dono = um
        # O WebView é o navegador que vários programas levam dentro: conta para eles.
        for _ in range(DEGRAUS):
            acima = por_numero.get(dono.pai)
            # Um "pai" mais novo que o filho é outro programa, com o número reaproveitado.
            if (
                dono.nome != "msedgewebview2.exe"
                or not acima
                or acima.nasceu > dono.nasceu
            ):
                break
            dono = acima
        grupos[nome_de(dono.nome)].append(um)
    juntos = [Grupo(nome, itens) for nome, itens in grupos.items()]
    return sorted(juntos, key=lambda um: um.memoria, reverse=True)
