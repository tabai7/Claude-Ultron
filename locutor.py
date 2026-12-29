"""A voz do Ultron: grave, calma e com um leve som de metal.

O Windows lê o texto com uma das vozes dele, sem usar a internet. Depois, este arquivo
muda o som: repete cada pedaço baixinho, milésimos de segundo mais tarde, como dentro de
um tubo de metal, e toca tudo um pouco mais devagar, o que engrossa a voz. O celular faz
as mesmas contas em Metal.java.
"""

import array
import base64
import contextlib
import hashlib
import io
import re
import subprocess
import sys
import threading
import wave
from pathlib import Path

import resumo
import seguranca
from notebook import SEM_JANELA

GRAVE = 0.92  # a velocidade em que o som é tocado
GRAVE_DO_GEMINI = 0.97  # as vozes escolhidas dele já são graves
TUBO = 0.0053  # segundos entre uma repetição e outra
REPETICOES = (0.26, 0.11, 0.05)  # o volume de cada uma
VOLUME = 0.9
TETO = 30000  # o som mais alto possível é 32767

# O Ultron diz isto o tempo todo: depois da primeira vez, sai na hora.
PAUSA = (
    "Você está há uma hora no notebook. Beba água, olhe para longe e estique as pernas."
)
REPETIDAS = ("Pronto.", "Certo.", "Certo. Nada foi feito.", PAUSA)
PASTA_REPETIDAS = Path(__file__).parent / "falas"
guardados = {}

PEDACO = 220  # letras lidas de cada vez, para começar a falar logo
PEDACO_DO_GEMINI = 500  # maior, porque o limite gratuito conta os pedidos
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


def metalizar(som, grave=GRAVE):
    """Recebe um arquivo WAV e devolve outro, com a voz do Ultron."""
    with wave.open(io.BytesIO(som)) as arquivo:
        if arquivo.getsampwidth() != 2 or arquivo.getnchannels() != 1:
            raise SemVoz("O Windows devolveu um som em formato desconhecido.")
        ritmo = arquivo.getframerate()
        pontos = array.array("h", arquivo.readframes(arquivo.getnframes()))
    atraso = int(ritmo * TUBO + 0.5)
    silencio = [0.0] * (atraso * len(REPETICOES))
    base = [*silencio, *pontos, *silencio]
    r1, r2, r3 = REPETICOES
    novo = [
        a + r1 * b + r2 * c + r3 * d
        for a, b, c, d in zip(
            *(base[atraso * n :] for n in range(len(REPETICOES), -1, -1)), strict=False
        )
    ]
    maior = max(map(abs, novo), default=0)
    volume = min(VOLUME, TETO / maior) if maior else VOLUME
    saida = io.BytesIO()
    with wave.open(saida, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(int(ritmo * grave + 0.5))
        arquivo.writeframes(
            array.array("h", [int(um * volume) for um in novo]).tobytes()
        )
    return saida.getvalue()


def dividir(texto, limite=PEDACO):
    """Separa em pedaços curtos, de preferência no fim de uma frase."""
    pedacos = []
    for frase in re.findall(r"[^.!?;\n]+[.!?;\n]*\s*", texto):
        if pedacos and len(pedacos[-1]) + len(frase) <= limite:
            pedacos[-1] += frase
            continue
        while len(frase) > limite:
            corte = frase.rfind(" ", 0, limite)
            corte = corte if corte > 0 else limite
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
        todas = [dict(zip(("id", "nome"), um.split("|"), strict=True)) for um in linhas]
        # O Ultron tem voz de homem. Sem nenhuma, usa a que houver, para não ficar mudo.
        homens = [um for um in todas if re.search("Daniel|Ant[oô]nio", um["nome"])]
        self.vozes = homens or todas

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
            partes = (voz if voz in ids else ids[0], texto)
            linha = b" ".join(base64.b64encode(um.encode()) for um in partes)
            self.programa.stdin.write(linha + b"\n")
            self.programa.stdin.flush()
            return self.receber()

        som = self.usar(pedir)
        if not som:
            raise SemVoz("O Windows não conseguiu ler este texto.")
        return metalizar(som)


leitor = Leitor()
# A tela coloca aqui o voz_gemini.Voz. Sem ela, só existem as vozes do Windows.
gemini = None
vozes_do_gemini = {}


def listar(dados):
    """As vozes que a página pode oferecer e qual está em uso."""
    if sys.platform != "win32":
        return {"vozes": [], "voz": ""}
    vozes = []
    with contextlib.suppress(SemVoz):
        vozes = leitor.listar()
    escolhida = resumo.ler_ajuste(dados, "voz", "")
    todas = [{**um, "nome": um["nome"].removeprefix("Microsoft ")} for um in vozes]
    todas += [
        {"id": codigo, "nome": nome, "grupo": "gemini"}
        for codigo, nome in vozes_do_gemini.items()
    ]
    if escolhida not in [um["id"] for um in todas]:
        escolhida = vozes[0]["id"] if vozes else ""
    return {"vozes": todas, "voz": escolhida}


def escolher(dados, voz, celular=False):
    resumo.guardar_ajuste(dados, "voz do celular" if celular else "voz", voz)


def listar_do_celular(dados):
    """As vozes que o notebook empresta ao celular e qual está em uso lá.

    Sem uma escolha feita no celular, vale a do notebook. O texto fica vazio quando quem
    fala é o próprio Android.
    """
    igual = resumo.ler_ajuste(dados, "voz", "")
    escolhida = resumo.ler_ajuste(dados, "voz do celular", igual)
    return {
        "vozes": [
            {"id": codigo, "nome": nome, "grupo": "gemini"}
            for codigo, nome in vozes_do_gemini.items()
        ],
        "voz": escolhida if escolhida in vozes_do_gemini else "",
    }


def ler_para_o_celular(dados, texto):
    """Só a voz do Gemini. Se ela falhar, quem assume é a voz do próprio celular."""
    voz = listar_do_celular(dados)["voz"]
    if not voz:
        raise SemVoz("O celular está com a voz dele.")
    try:
        return ler_no_gemini(texto, voz)
    except SemVoz as erro:
        print(f"A voz do Gemini falhou: {erro}")
        raise


def ler(dados, texto):
    """Devolve o som de um pedaço de texto e se precisou usar a voz do Windows."""
    if sys.platform != "win32":
        raise SemVoz("Só consigo falar em um notebook com Windows.")
    return gerar(texto, resumo.ler_ajuste(dados, "voz", ""))


def ler_no_gemini(texto, voz):
    if texto not in REPETIDAS:
        return metalizar(gemini.ler(texto, voz.partition(":")[2]), GRAVE_DO_GEMINI)
    if (texto, voz) in guardados:
        return guardados[texto, voz]
    # No disco, a frase sai na hora e não gasta o limite do dia, nem depois de reabrir.
    marca = hashlib.sha256(f"{voz}|{GRAVE_DO_GEMINI}|{texto}".encode()).hexdigest()
    arquivo = PASTA_REPETIDAS / f"{marca[:20]}.wav"
    try:
        som = arquivo.read_bytes()
        wave.open(io.BytesIO(som)).close()
    except (OSError, wave.Error, EOFError):
        som = metalizar(gemini.ler(texto, voz.partition(":")[2]), GRAVE_DO_GEMINI)
        with contextlib.suppress(OSError):
            PASTA_REPETIDAS.mkdir(exist_ok=True)
            arquivo.write_bytes(som)
    guardados[texto, voz] = som
    return som


def gerar(texto, voz):
    if voz not in vozes_do_gemini:
        return leitor.ler(texto, voz), False
    try:
        return ler_no_gemini(texto, voz), False
    except SemVoz as erro:
        print(f"A voz do Gemini falhou: {erro}")
        return leitor.ler(texto), True


def falar(dados, texto):
    """Lê o texto no alto-falante do notebook, sem fazer o Ultron esperar."""
    if sys.platform != "win32":
        return None

    voz = resumo.ler_ajuste(dados, "voz", "")
    limite = PEDACO_DO_GEMINI if voz in vozes_do_gemini else PEDACO

    def tocar():
        import winsound

        try:
            for pedaco in dividir(texto[:3000], limite):
                winsound.PlaySound(gerar(pedaco, voz)[0], winsound.SND_MEMORY)
        except (SemVoz, RuntimeError) as erro:
            print(f"Não consegui falar: {erro}")

    fala = threading.Thread(target=tocar, daemon=True)
    fala.start()
    return fala
