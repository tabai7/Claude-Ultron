"""A voz do Ultron: grave, calma e metálica.

O Windows lê o texto com uma das vozes dele, sem usar a internet. Depois, este arquivo
muda o som: repete cada pedaço milésimos de segundo mais tarde, como dentro de um tubo de
metal, faz o volume tremer bem rápido e toca tudo um pouco mais devagar, o que engrossa
a voz. O celular faz as mesmas contas em Metal.java.
"""

import array
import base64
import io
import itertools
import math
import re
import subprocess
import sys
import threading
import wave

import resumo
import seguranca
from notebook import SEM_JANELA

GRAVE = 0.86  # a velocidade em que o som é tocado
TUBO = 0.0053  # segundos entre uma repetição e outra
REPETICOES = (0.7, 0.5, 0.35, 0.24)  # o volume de cada uma
TREMOR = 60  # vezes por segundo
FORCA_DO_TREMOR = 0.3
VOLUME = 0.7
TETO = 30000  # o som mais alto possível é 32767

PEDACO = 220  # letras lidas de cada vez, para começar a falar logo
ESPERA = 20  # segundos para o Windows ler um pedaço
OCIOSO = 180  # segundos sem falar até devolver a memória ao notebook

# Fica aberto para não demorar a cada frase. Tudo entra e sai em base64: nada escrito em
# uma tarefa consegue virar uma ordem para o Windows.
LEITOR = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
$esperar = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$esperar = $esperar.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
$leitor = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$vozes = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices |
  Where-Object { $_.Language -like "$env:ULTRON_LINGUA*" })
$lista = @($vozes | ForEach-Object { $_.Id + '|' + $_.DisplayName }) -join "`n"
[Console]::Out.WriteLine('ULTRON ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($lista)))
while ($linha = [Console]::In.ReadLine()) {
  try {
    $partes = $linha.Trim().Split(' ') | ForEach-Object {
      [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($_))
    }
    $leitor.Voice = $vozes | Where-Object { $_.Id -eq $partes[0] } | Select-Object -First 1
    $tarefa = $esperar.Invoke($null, @($leitor.SynthesizeTextToStreamAsync($partes[1])))
    $tarefa.Wait()
    $entrada = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($tarefa.Result)
    $som = New-Object System.IO.MemoryStream
    $entrada.CopyTo($som)
    $entrada.Dispose()
    [Console]::Out.WriteLine('ULTRON ' + [Convert]::ToBase64String($som.ToArray()))
  } catch {
    [Console]::Out.WriteLine('ULTRON')
  }
}
"""


class SemVoz(Exception):
    """O Windows não tem uma voz em português ou não conseguiu ler."""


# --- O som ---


def metalizar(som):
    """Recebe um arquivo WAV e devolve outro, com a voz do Ultron."""
    with wave.open(io.BytesIO(som)) as arquivo:
        if arquivo.getsampwidth() != 2 or arquivo.getnchannels() != 1:
            raise SemVoz("O Windows devolveu um som em formato desconhecido.")
        ritmo = arquivo.getframerate()
        pontos = array.array("h", arquivo.readframes(arquivo.getnframes()))
    volta = int(ritmo / TREMOR + 0.5)
    tremor = [
        1 - FORCA_DO_TREMOR + FORCA_DO_TREMOR * math.sin(2 * math.pi * i / volta)
        for i in range(volta)
    ]
    atraso = int(ritmo * TUBO + 0.5)
    silencio = [0.0] * (atraso * len(REPETICOES))
    tremido = [a * b for a, b in zip(pontos, itertools.cycle(tremor), strict=False)]
    base = silencio + tremido + silencio
    r1, r2, r3, r4 = REPETICOES
    novo = [
        a + r1 * b + r2 * c + r3 * d + r4 * e
        for a, b, c, d, e in zip(
            *(base[atraso * n :] for n in range(len(REPETICOES), -1, -1)), strict=False
        )
    ]
    maior = max(map(abs, novo), default=0)
    volume = min(VOLUME, TETO / maior) if maior else VOLUME
    saida = io.BytesIO()
    with wave.open(saida, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(int(ritmo * GRAVE + 0.5))
        arquivo.writeframes(
            array.array("h", [int(um * volume) for um in novo]).tobytes()
        )
    return saida.getvalue()


def dividir(texto):
    """Separa em pedaços curtos, de preferência no fim de uma frase."""
    pedacos = []
    for frase in re.findall(r"[^.!?;\n]+[.!?;\n]*\s*", texto):
        if pedacos and len(pedacos[-1]) + len(frase) <= PEDACO:
            pedacos[-1] += frase
            continue
        while len(frase) > PEDACO:
            corte = frase.rfind(" ", 0, PEDACO)
            corte = corte if corte > 0 else PEDACO
            pedacos.append(frase[:corte])
            frase = frase[corte:]
        pedacos.append(frase)
    return [um.strip() for um in pedacos if re.search(r"\w", um)]


# --- As vozes do Windows ---


class Leitor:
    """Conversa com o programa do Windows que transforma texto em som."""

    def __init__(self, lingua="pt-BR"):
        self.lingua = lingua
        self.uso = threading.Lock()
        self.programa = None
        self.descanso = None
        self.vozes = None

    def abrir(self):
        if self.programa and self.programa.poll() is None:
            return
        self.programa = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", LEITOR],
            env={**seguranca.ambiente_sem_segredos(), "ULTRON_LINGUA": self.lingua},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=SEM_JANELA,
        )
        linhas = self.receber().decode().splitlines()
        self.vozes = [
            dict(zip(("id", "nome"), um.split("|"), strict=True)) for um in linhas
        ]

    def receber(self):
        """Espera uma resposta. Se o Windows travar, encerra o programa e desiste."""
        relogio = threading.Timer(ESPERA, self.programa.kill)
        relogio.start()
        try:
            for linha in self.programa.stdout:
                if linha.startswith(b"ULTRON"):
                    return base64.b64decode(linha[6:])
        finally:
            relogio.cancel()
        raise SemVoz("O Windows não respondeu.")

    def usar(self, tarefa):
        """Faz uma tarefa por vez e marca a hora de fechar o programa."""
        with self.uso:
            if self.descanso:
                self.descanso.cancel()
            try:
                self.abrir()
                return tarefa()
            except (OSError, ValueError) as erro:
                raise SemVoz(str(erro)) from erro
            finally:
                self.descanso = threading.Timer(OCIOSO, self.fechar)
                self.descanso.daemon = True
                self.descanso.start()

    def fechar(self):
        with self.uso:
            if self.programa:
                self.programa.kill()
                self.programa.communicate()
                self.programa = None

    def listar(self):
        # Também deixa o programa aberto, para a primeira fala não demorar.
        return self.usar(lambda: self.vozes)

    def ler(self, texto, voz=""):
        """Devolve o som do texto, já com a voz do Ultron."""

        def pedir():
            ids = [um["id"] for um in self.vozes]
            if not ids:
                raise SemVoz("Falta uma voz em português do Brasil no Windows.")
            partes = (voz if voz in ids else preferida(self.vozes), texto)
            linha = b" ".join(base64.b64encode(um.encode()) for um in partes)
            self.programa.stdin.write(linha + b"\n")
            self.programa.stdin.flush()
            return self.receber()

        som = self.usar(pedir)
        if not som:
            raise SemVoz("O Windows não conseguiu ler este texto.")
        return metalizar(som)


def preferida(vozes):
    """O Ultron tem voz de homem. No Windows em português, é a do Daniel."""
    homem = [um["id"] for um in vozes if re.search("Daniel|Ant[oô]nio", um["nome"])]
    return (homem or [um["id"] for um in vozes])[0]


leitor = Leitor()


def listar(dados):
    """As vozes que a página pode oferecer e qual está em uso."""
    if sys.platform != "win32":
        return {"vozes": [], "voz": ""}
    try:
        vozes = leitor.listar()
    except SemVoz:
        return {"vozes": [], "voz": ""}
    escolhida = resumo.ler_ajuste(dados, "voz", "")
    if vozes and escolhida not in [um["id"] for um in vozes]:
        escolhida = preferida(vozes)
    nomes = [{**um, "nome": um["nome"].removeprefix("Microsoft ")} for um in vozes]
    return {"vozes": nomes, "voz": escolhida}


def escolher(dados, voz):
    resumo.guardar_ajuste(dados, "voz", voz)


def ler(dados, texto):
    """Devolve o som de um pedaço de texto."""
    if sys.platform != "win32":
        raise SemVoz("Só consigo falar em um notebook com Windows.")
    return leitor.ler(texto, resumo.ler_ajuste(dados, "voz", ""))


def falar(dados, texto):
    """Lê o texto no alto-falante do notebook, sem fazer o Ultron esperar."""
    if sys.platform != "win32":
        return None

    voz = resumo.ler_ajuste(dados, "voz", "")

    def tocar():
        import winsound

        try:
            for pedaco in dividir(texto[:3000]):
                winsound.PlaySound(leitor.ler(pedaco, voz), winsound.SND_MEMORY)
        except (SemVoz, RuntimeError) as erro:
            print(f"Não consegui falar: {erro}")

    fala = threading.Thread(target=tocar, daemon=True)
    fala.start()
    return fala
