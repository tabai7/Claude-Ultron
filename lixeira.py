"""Usa a Lixeira do Windows: manda arquivos para lá, vê o que tem e tira o que é antigo."""

import contextlib
import ctypes
import functools
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from notebook import SEM_JANELA

LIGADA = sys.platform == "win32"
BALDE = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket"
PROIBIDA = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
ANO_1601 = (
    11_644_473_600  # segundos entre o começo da contagem do Windows e a do Python
)
TENTATIVAS, ESPERA = 5, 0.3  # segundos entre uma e outra
CAMINHO_MAXIMO = 250  # letras: acima disso, a Lixeira pode recusar


class Pedido(ctypes.Structure):
    """O que o Windows espera receber para mandar um arquivo para a Lixeira."""

    _fields_ = (
        ("janela", wintypes.HWND),
        ("acao", wintypes.UINT),
        ("origem", wintypes.LPCWSTR),
        ("destino", wintypes.LPCWSTR),
        ("opcoes", wintypes.WORD),
        ("cancelou", wintypes.BOOL),
        ("nomes", wintypes.LPVOID),
        ("titulo", wintypes.LPCWSTR),
    )


@functools.cache
def pasta():
    """A Lixeira desta pessoa no disco do Windows, ou None."""
    if not LIGADA:
        return None
    programa = Path(os.environ["SystemRoot"], "System32", "whoami.exe")
    resposta = subprocess.run(
        [programa, "/user", "/fo", "csv", "/nh"],
        capture_output=True,
        check=False,
        creationflags=SEM_JANELA,
    )
    codigo = re.search(rb"S-1-[\d-]+", resposta.stdout)
    if codigo is None:
        return None
    lugar = Path(f"{os.environ['SystemDrive']}\\", "$Recycle.Bin", codigo[0].decode())
    return lugar if lugar.is_dir() else None


def ler_ficha(dados):
    """Lê o que o Windows anotou sobre um item: tamanho, quando foi apagado e de onde."""
    versao, tamanho, quando = struct.unpack_from("<qqq", dados)
    nome = dados[28:] if versao == 2 else dados[24:]
    origem = nome.decode("utf-16-le", errors="replace").partition("\0")[0]
    return tamanho, quando / 10_000_000 - ANO_1601, Path(origem)


def listar(desde=0):
    """Devolve (ficha, tamanho, quando, origem) de cada item que está na Lixeira."""
    lugar, itens = pasta(), []
    if lugar is None:
        return itens
    for ficha in lugar.glob("$I*"):
        for vez in range(TENTATIVAS):
            try:
                if ficha.stat().st_mtime >= desde and conteudo(ficha).exists():
                    itens.append((ficha, *ler_ficha(ficha.read_bytes())))
            except FileNotFoundError:
                pass  # saiu da Lixeira agora mesmo
            except (OSError, struct.error):
                # Recém-criada, ela pode estar presa no antivírus ou pela metade.
                if vez < TENTATIVAS - 1:
                    time.sleep(ESPERA)
                    continue
            break
    return itens


def conteudo(ficha):
    return ficha.with_name("$R" + ficha.name[2:])


def apagar(ficha):
    """Tira um item da Lixeira de vez. Devolve False se não conseguir."""
    alvo = conteudo(ficha)
    try:
        if alvo.is_dir() and not alvo.is_symlink():
            shutil.rmtree(alvo)
        else:
            alvo.unlink()
        ficha.unlink()
    except OSError:
        return False
    return True


def funciona():
    """Diz se o que vai para a Lixeira fica mesmo nela. Dá para desligar isso no Windows."""
    if not LIGADA:
        return False
    import winreg

    def ler(raiz, chave, nome):
        with (
            contextlib.suppress(OSError),
            winreg.OpenKey(raiz, chave) as aberta,
        ):
            return winreg.QueryValueEx(aberta, nome)[0]
        return 0

    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        if ler(raiz, PROIBIDA, "NoRecycleFiles") or ler(raiz, BALDE, "NukeOnDelete"):
            return False
    discos = f"{BALDE}\\Volume"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, discos) as aberta:
            nomes = [
                winreg.EnumKey(aberta, n) for n in range(winreg.QueryInfoKey(aberta)[0])
            ]
    except OSError:
        return True
    return not any(
        ler(winreg.HKEY_CURRENT_USER, f"{discos}\\{nome}", "NukeOnDelete")
        for nome in nomes
    )


def guardar(caminho):
    """Manda um arquivo para a Lixeira. Devolve False se ele continua onde estava."""
    if not LIGADA or len(str(caminho)) > CAMINHO_MAXIMO:
        return False
    # 3 é apagar. As opções: pode desfazer, sem perguntas, sem janela e sem erros na tela.
    pedido = Pedido(None, 3, f"{caminho}\0", None, 0x40 | 0x10 | 0x4 | 0x400)
    falhou = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(pedido))
    return not falhou and not pedido.cancelou and not caminho.exists()


def chegou(caminho, desde):
    """Confere se o arquivo está mesmo na Lixeira."""
    nome = str(caminho).lower()
    for _ in range(TENTATIVAS):
        if any(str(origem).lower() == nome for *_, origem in listar(desde - 5)):
            return True
        time.sleep(ESPERA)
    return False
