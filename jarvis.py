"""Jarvis: um assistente de terminal. Etapa 1: apenas o chat."""

import os
import sys

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

INSTRUCOES = (
    "Você é o Jarvis, um assistente pessoal educado e prestativo. "
    "Responda em português do Brasil, de forma clara e curta. "
    "Escreva em texto simples, sem Markdown, pois a resposta aparece no terminal."
)


def criar_chat():
    """Lê o arquivo .env e abre uma conversa com o Gemini."""
    load_dotenv()
    chave = os.getenv("GEMINI_API_KEY")
    modelo = os.getenv("GEMINI_MODEL") or "gemini-flash-lite-latest"

    if not chave or chave == "cole_sua_chave_aqui":
        sys.exit("Chave não encontrada. Coloque a GEMINI_API_KEY no arquivo .env.")

    cliente = genai.Client(api_key=chave)
    configuracao = types.GenerateContentConfig(system_instruction=INSTRUCOES)
    # O chat guarda o histórico na memória enquanto o programa está aberto.
    return cliente, cliente.chats.create(model=modelo, config=configuracao)


def responder(chat, mensagem):
    """Envia a mensagem e mostra a resposta conforme ela vai chegando."""
    print("Jarvis: ", end="", flush=True)
    try:
        for pedaco in chat.send_message_stream(mensagem):
            print(pedaco.text or "", end="", flush=True)
        print("\n")
    except errors.APIError as erro:
        if erro.code == 429:
            print("\n[Limite gratuito atingido. Espere um pouco e tente de novo.]\n")
        else:
            print(f"\n[Erro {erro.code} do Gemini: {erro.message}]\n")
    except httpx2.HTTPError:
        print("\n[Falha de conexão. Verifique sua internet e tente de novo.]\n")


def main():
    # "cliente" precisa continuar existindo enquanto o chat estiver em uso.
    cliente, chat = criar_chat()
    print("Jarvis pronto! Digite 'sair' para encerrar.\n")

    while True:
        mensagem = input("Você: ").strip()
        if not mensagem:
            continue
        if mensagem.lower() == "sair":
            break
        responder(chat, mensagem)

    print("Até logo!")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nAté logo!")
