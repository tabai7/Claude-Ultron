"""Controla o notebook com Windows: programas, tela e energia."""

import ctypes
import json
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import atalhos

SO_WINDOWS = "Só consigo fazer isso em um notebook com Windows."
ESPERA_DESLIGAR = 60  # segundos para você poder cancelar
ESPERA_FOTO = 5  # segundos para você deixar na frente o que quer mostrar
SEM_JANELA = 0x08000000  # não pisca uma janela preta na tela

ENERGIA = {
    "bloquear": "Notebook bloqueado.",
    "suspender": "O notebook vai suspender. O celular perde a conexão com ele.",
    "desligar": f"O notebook desliga em {ESPERA_DESLIGAR} segundos. "
    "Para desistir, escreva: notebook cancelar",
    "reiniciar": f"O notebook reinicia em {ESPERA_DESLIGAR} segundos. "
    "Para desistir, escreva: notebook cancelar",
    "cancelar": "Cancelado. O notebook continua ligado.",
}
PERDE = "Os programas abertos são fechados. Salve antes o que estiver fazendo."
CUIDADO = {"desligar": PERDE, "reiniciar": PERDE}


def programas():
    """Devolve o nome e o código de cada programa do menu Iniciar."""
    comando = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)"
    )
    resposta = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
        capture_output=True,
        check=False,
        timeout=30,
        creationflags=SEM_JANELA,
    )
    dados = json.loads(resposta.stdout.decode("utf-8-sig") or "[]")
    return [(um["Name"], um["AppID"]) for um in dados]


def achar_programa(nome, lista):
    """Devolve os programas com este nome. Um nome igual vale mais que um parecido."""
    nome = atalhos.sem_acentos(nome)
    iguais = [um for um in lista if atalhos.sem_acentos(um[0]) == nome]
    parecidos = [um for um in lista if nome and nome in atalhos.sem_acentos(um[0])]
    return iguais[:1] or parecidos


def procurar_programa(nome):
    """Devolve o programa, ou uma frase que explica por que não deu."""
    if sys.platform != "win32":
        return SO_WINDOWS
    try:
        achados = achar_programa(nome, programas())
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return "Não consegui ver a lista de programas do Windows."
    if not achados:
        return f"Não encontrei o programa {nome} no menu Iniciar."
    if len(achados) > 1:
        return "Qual deles? " + ", ".join(achado[0] for achado in achados[:10])
    return achados[0]


def abrir_programa(programa):
    """Abre um programa devolvido por procurar_programa()."""
    nome, codigo = programa
    try:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{codigo}"])
    except OSError:
        return f"Não consegui abrir: {nome}"
    return f"Abrindo: {nome}"


class Suspensao:
    """A suspensão que ainda não aconteceu, para você poder cancelar."""

    processo = None


def suspender(espera):
    # Em outro processo, para a resposta chegar ao celular antes.
    comando = (
        f"Start-Sleep {int(espera)}; Add-Type -AssemblyName System.Windows.Forms; "
        "[Windows.Forms.Application]::SetSuspendState('Suspend',$false,$false)"
    )
    Suspensao.processo = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-Command", comando],
        creationflags=SEM_JANELA,
    )


def cancelar_suspensao():
    """Desiste de suspender. Devolve False se não havia nada para cancelar."""
    processo, Suspensao.processo = Suspensao.processo, None
    if processo is None or processo.poll() is not None:
        return False
    processo.kill()
    return True


def energia(acao, espera=5):
    """Bloqueia, suspende, desliga ou reinicia o notebook.

    "espera" são os segundos até suspender. Uma rotina dá mais tempo para desistir.
    """
    if acao not in ENERGIA:
        return f"Use uma destas ações: {', '.join(ENERGIA)}."
    if sys.platform != "win32":
        return SO_WINDOWS
    if acao == "bloquear":
        funcionou = bool(ctypes.windll.user32.LockWorkStation())
    elif acao == "suspender":
        suspender(espera)
        if espera > 5:
            return (
                f"O notebook suspende em {espera} segundos. "
                "Para desistir, escreva: notebook cancelar"
            )
        funcionou = True
    elif acao == "cancelar" and cancelar_suspensao():
        funcionou = True
    else:
        opcoes = {
            "desligar": ["/s", "/t", str(ESPERA_DESLIGAR)],
            "reiniciar": ["/r", "/t", str(ESPERA_DESLIGAR)],
            "cancelar": ["/a"],
        }[acao]
        funcionou = not subprocess.run(
            ["shutdown.exe", *opcoes],
            capture_output=True,
            check=False,
            creationflags=SEM_JANELA,
        ).returncode
    if funcionou:
        return ENERGIA[acao]
    return (
        "Não havia o que cancelar." if acao == "cancelar" else "O Windows não deixou."
    )


def ficar_acordado():
    """Pede ao Windows para não suspender agora. Vale só por alguns minutos."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(1)


def parado():
    """Devolve há quantos segundos ninguém mexe no mouse ou no teclado, ou None."""
    if sys.platform != "win32":
        return None
    dados = (ctypes.c_uint32 * 2)(8, 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(dados)):
        return None
    # O relógio do Windows volta a zero a cada 49 dias. O "&" faz a conta dar certo.
    agora = ctypes.windll.kernel32.GetTickCount()
    return ((agora - dados[1]) & 0xFFFFFFFF) / 1000


def ocupado():
    """Diz se um programa pediu ao Windows para não suspender, como em um filme."""
    if sys.platform != "win32":
        return False
    estado = ctypes.c_uint32()
    # 16 é o estado de execução: 1 é "não suspenda" e 2 é "não apague a tela".
    falhou = ctypes.windll.powrprof.CallNtPowerInformation(
        16, None, 0, ctypes.byref(estado), 4
    )
    return not falhou and bool(estado.value & 3)


def bateria():
    """Devolve quanto resta de bateria, em %, e se está na tomada. None se não souber."""
    if sys.platform != "win32":
        return None
    dados = (ctypes.c_ubyte * 12)()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(dados)):
        return None
    tomada, resta = dados[0], dados[2]
    # 255 é como o Windows diz "não sei". É o caso de um computador sem bateria.
    return None if resta > 100 or tomada > 1 else (resta, tomada == 1)


def espaco_livre():
    """Devolve quantos GB ainda cabem no disco do Ultron."""
    return shutil.disk_usage(Path(__file__).parent).free / 1024**3


def montar_png(largura, altura, pontos):
    """Monta uma imagem PNG com os pontos que o Windows devolve (azul, verde, vermelho)."""
    cores = bytearray(largura * altura * 3)
    cores[0::3], cores[1::3], cores[2::3] = pontos[2::4], pontos[1::4], pontos[0::4]
    passo = largura * 3
    linhas = b"".join(b"\0" + cores[y * passo : (y + 1) * passo] for y in range(altura))

    def bloco(tipo, dados):
        soma = struct.pack(">I", zlib.crc32(tipo + dados))
        return struct.pack(">I", len(dados)) + tipo + dados + soma

    cabecalho = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", cabecalho)
        + bloco(b"IDAT", zlib.compress(linhas, 6))
        + bloco(b"IEND", b"")
    )


def fotografar_tela():
    """Devolve uma imagem PNG da tela principal, ou None se não der."""
    if sys.platform != "win32":
        return None
    usuario, desenho = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    ponteiro = ctypes.c_void_p
    # Sem isto, o Python cortaria os códigos do Windows de 64 bits pela metade.
    usuario.GetDC.restype = desenho.CreateCompatibleDC.restype = ponteiro
    desenho.CreateCompatibleBitmap.restype = desenho.SelectObject.restype = ponteiro
    usuario.SetProcessDPIAware()
    largura, altura = usuario.GetSystemMetrics(0), usuario.GetSystemMetrics(1)
    tela = ponteiro(usuario.GetDC(None))
    memoria = ponteiro(desenho.CreateCompatibleDC(tela))
    imagem = ponteiro(desenho.CreateCompatibleBitmap(tela, largura, altura))
    try:
        anterior = ponteiro(desenho.SelectObject(memoria, imagem))
        copiou = desenho.BitBlt(
            memoria, 0, 0, largura, altura, tela, 0, 0, ctypes.c_uint32(0x00CC0020)
        )
        desenho.SelectObject(memoria, anterior)
        # A altura negativa pede as linhas de cima para baixo.
        formato = struct.pack("<IiiHHIIiiII", 40, largura, -altura, 1, 32, *[0] * 6)
        pontos = ctypes.create_string_buffer(largura * altura * 4)
        linhas = desenho.GetDIBits(memoria, imagem, 0, altura, pontos, formato, 0)
    finally:
        desenho.DeleteObject(imagem)
        desenho.DeleteDC(memoria)
        usuario.ReleaseDC(None, tela)
    return montar_png(largura, altura, pontos.raw) if copiou and linhas else None
