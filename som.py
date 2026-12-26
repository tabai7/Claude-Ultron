"""Controla o volume e a música do notebook, e lê textos em voz alta.

O Ultron aperta as mesmas teclas de som que existem no teclado. Por isso, funciona com
qualquer programa de música, mas ele não consegue ver o volume nem o que está tocando.
"""

import ctypes
import os
import subprocess
import sys

# Os números que o Windows dá a cada tecla.
MUDO, DIMINUIR, AUMENTAR, PROXIMA, ANTERIOR = 0xAD, 0xAE, 0xAF, 0xB0, 0xB1
TOCAR_OU_PAUSAR = 0xB3
PASSO = 2  # cada toque muda o volume em 2%

# Lê com uma voz em português, se houver. O texto vai por uma variável, e nunca dentro do
# comando, para que nada escrito em uma tarefa possa virar uma ordem para o Windows.
LEITURA = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$leitor = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voz = $leitor.GetInstalledVoices() | Where-Object {
  $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $env:ULTRON_LINGUA
} | Select-Object -First 1
if (-not $voz) { exit 3 }
$leitor.SelectVoice($voz.VoiceInfo.Name)
if ($env:ULTRON_ARQUIVO) { $leitor.SetOutputToWaveFile($env:ULTRON_ARQUIVO) }
$leitor.Speak($env:ULTRON_TEXTO)
$leitor.Dispose()
"""
SEM_JANELA = 0x08000000  # não pisca uma janela preta na tela

ACOES = ("volume", "aumentar", "diminuir", "mudo", "pausar", "proxima", "anterior")


def apertar(tecla, vezes=1):
    """Aperta e solta uma tecla especial do Windows."""
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(tecla, 0, 1, 0)
        ctypes.windll.user32.keybd_event(tecla, 0, 1 | 2, 0)


def executar(acao, valor=0):
    """Faz a ação e devolve uma frase com o resultado."""
    if acao not in ACOES:
        return f"Use uma destas ações: {', '.join(ACOES)}."
    if sys.platform != "win32":
        return "Só consigo controlar o som em um notebook com Windows."
    valor = max(0, min(100, valor))
    if acao == "volume":
        # Sem ver o volume atual, o caminho certo é ir até zero e subir.
        apertar(DIMINUIR, 100 // PASSO)
        apertar(AUMENTAR, valor // PASSO)
        return f"Volume do notebook em cerca de {valor}%."
    if acao in ("aumentar", "diminuir"):
        valor = valor or 10
        apertar(AUMENTAR if acao == "aumentar" else DIMINUIR, max(1, valor // PASSO))
        feito = "aumentado" if acao == "aumentar" else "diminuído"
        return f"Volume do notebook {feito} em cerca de {valor}%."
    if acao == "mudo":
        apertar(MUDO)
        return "Apertei a tecla mudo do notebook. Aperte de novo para voltar o som."
    if acao == "pausar":
        apertar(TOCAR_OU_PAUSAR)
        return "Apertei a tecla de tocar e pausar do notebook."
    apertar(PROXIMA if acao == "proxima" else ANTERIOR)
    return f"Apertei a tecla de música {acao.replace('proxima', 'próxima')}."


def falar(texto, lingua="pt", arquivo=""):
    """Lê o texto em voz alta, sem esperar terminar. Devolve o processo, ou None."""
    if sys.platform != "win32":
        return None
    dados = {
        "ULTRON_TEXTO": texto[:3000],
        "ULTRON_LINGUA": lingua,
        "ULTRON_ARQUIVO": arquivo,
    }
    return subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", LEITURA],
        env={**os.environ, **dados},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=SEM_JANELA,
    )


def tocar_aviso():
    """Toca o som de aviso do Windows."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBeep(0x30)


def ler(texto):
    """Entende "30", "30%", "mais", "menos 20" ou "pausar". Devolve a ação e o valor."""
    palavra, _, numero = texto.lower().replace("%", "").strip().partition(" ")
    if palavra.isdecimal():
        palavra, numero = "volume", palavra
    acao = {
        "mais": "aumentar",
        "menos": "diminuir",
        "tocar": "pausar",
        "próxima": "proxima",
    }.get(palavra, palavra)
    numero = numero.strip()
    if acao not in ACOES or (numero and not numero.isdecimal()):
        return None
    if acao == "volume" and not numero:
        return None
    return acao, int(numero[:3] or 0)
