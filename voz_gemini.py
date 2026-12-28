"""As vozes do Gemini: as mais humanas, dirigidas para soar como uma IA de cinema.

São vozes prontas do Google com uma interpretação própria. Nenhum ator é imitado. O
texto de cada resposta vai para o Google, e a camada gratuita tem um limite por dia. Por
isso, elas só são usadas se você escolher uma. Quando falham, a voz do Windows assume.
"""

import io
import os
import re
import time
import wave

import httpx2
from google import genai
from google.genai import errors, types

import conversa
import locutor

VOZES = {
    "Charon": "calmo",
    "Algieba": "suave",
    "Orus": "firme",
    "Algenib": "rouco",
}
PREFIXO = "gemini:"
ESTILO = (
    "A inteligência artificial pessoal de um inventor. Homem maduro, voz grave e serena, "
    "português do Brasil. Elegante e preciso como um mordomo de confiança, caloroso sem "
    "exagero, com um humor seco quase imperceptível. Ritmo tranquilo e natural, pausas "
    "curtas. Nada de tom de locutor ou de propaganda."
)
# Cada modelo tem o próprio limite gratuito. Os dois primeiros recebem o estilo em um
# campo só dele; os outros, antes do texto.
MODELOS = (
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
)
COM_CAMPO_DE_ESTILO = MODELOS[:2]
ESPERA = 25_000  # milésimos de segundo por tentativa
PACIENCIA = 10  # segundos: depois disso, não começa outra tentativa
DESCANSO_CURTO = 60


class SemGemini(locutor.SemVoz):
    """O Gemini não conseguiu falar agora."""


class Voz:
    """Pede ao Gemini para ler um texto."""

    def __init__(self):
        self.cliente = None
        self.descansando = {}
        self.motivo = ""  # por que o último modelo falhou

    def ler(self, texto, voz):
        """Devolve o texto lido, em um arquivo WAV."""
        if self.cliente is None:
            self.cliente = genai.Client(
                api_key=os.getenv("GEMINI_API_KEY"),
                # A versão "v1", que a biblioteca usa sozinha, não aceita escolher a voz.
                http_options=types.HttpOptions(timeout=ESPERA, api_version="v1beta"),
            )
        inicio = time.monotonic()
        motivo = self.motivo
        for modelo in MODELOS:
            agora = time.monotonic()
            if self.descansando.get(modelo, 0) > agora:
                continue
            if agora - inicio > PACIENCIA:
                break
            try:
                som = montar_wav(self.pedir(modelo, texto, voz))
                conferir(som, texto)
                return som
            except SemGemini as erro:
                motivo, pausa = str(erro), DESCANSO_CURTO
            except httpx2.ConnectError as erro:
                # Foi a internet, e não o modelo: os outros também falhariam.
                raise SemGemini(conversa.explicar(erro)) from erro
            except httpx2.HTTPError as erro:
                motivo, pausa = conversa.explicar(erro), DESCANSO_CURTO
            except errors.APIError as erro:
                motivo = conversa.explicar(erro)
                longo = conversa.acabou_por_hoje(erro) or erro.code in (400, 404)
                pausa = conversa.DESCANSO if longo else DESCANSO_CURTO
            self.motivo = motivo
            self.descansando[modelo] = time.monotonic() + pausa
        raise SemGemini(motivo)

    def pedir(self, modelo, texto, voz):
        if modelo in COM_CAMPO_DE_ESTILO:
            parte = types.Part(
                text=texto, speech_metadata=types.SpeechMetadata(style=ESTILO)
            )
        else:
            parte = types.Part(
                text=f"{ESTILO} Leia em voz alta somente este texto:\n\n{texto}"
            )
        resposta = self.cliente.models.generate_content(
            model=modelo,
            contents=[types.Content(role="user", parts=[parte])],
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voz)
                    )
                ),
            ),
        )
        for candidato in resposta.candidates or []:
            partes = (candidato.content and candidato.content.parts) or []
            sons = [
                um.inline_data
                for um in partes
                if um.inline_data and um.inline_data.data
            ]
            if sons:
                return sons
        raise SemGemini("o Gemini não devolveu nenhum som")


def montar_wav(sons):
    """Junta os pedaços. Alguns modelos devolvem um WAV, e outros só os pontos do som."""
    if sons[0].data.startswith(b"RIFF"):
        return sons[0].data
    tipo = (sons[0].mime_type or "").lower()
    if not re.match(r"audio/(l16|pcm)", tipo):
        raise SemGemini(f"o Gemini devolveu um som em formato desconhecido: {tipo}")
    ritmo = re.search(r"rate=(\d+)", tipo)
    saida = io.BytesIO()
    with wave.open(saida, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(int(ritmo[1]) if ritmo else 24000)
        arquivo.writeframes(b"".join(um.data for um in sons))
    return saida.getvalue()


def conferir(som, texto):
    """Um som longo demais indica que ele leu também as instruções de estilo."""
    try:
        with wave.open(io.BytesIO(som)) as arquivo:
            # Em um WAV enviado aos poucos, o tamanho anotado pode estar errado.
            pontos = min(arquivo.getnframes(), len(som) // arquivo.getsampwidth())
            segundos = pontos / arquivo.getframerate()
    except (wave.Error, EOFError) as erro:
        raise SemGemini("o Gemini devolveu um som com defeito") from erro
    if not 0.2 < segundos < 6 + len(texto) / 6:
        raise SemGemini("o Gemini leu outra coisa")
