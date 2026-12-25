"""Jarvis: um assistente de terminal. Conversa com o Gemini e guarda tarefas."""

import logging
import os
import sys
from datetime import date

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import tarefas

# Esconde o aviso técnico que a biblioteca mostra quando o Gemini usa uma ferramenta.
logging.getLogger("google_genai.types").setLevel(logging.ERROR)

INSTRUCOES = (
    "Você é o Jarvis, um assistente pessoal educado e prestativo. "
    "Responda em português do Brasil, de forma clara e curta. "
    "Escreva em texto simples, sem Markdown, pois a resposta aparece no terminal. "
    "Use as ferramentas para adicionar, listar, concluir e definir o prazo de "
    "tarefas. Só diga que fez algo se a ferramenta confirmar. "
    "Antes de concluir ou mudar uma tarefa, consulte a lista para achar o número. "
    "Você não consegue apagar tarefas: para isso, oriente a usar /apagar e o número."
)

DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")

AJUDA = """/tarefa comprar pão    adiciona uma tarefa
/tarefas               mostra a lista
/concluir 1            marca a tarefa 1 como feita
/prazo 1 27/12/2026    define o prazo da tarefa 1
/apagar 1              apaga a tarefa 1 de vez
/ajuda                 mostra esta ajuda
sair                   encerra o Jarvis"""


def criar_ferramentas(banco):
    """Cria as funções que o Gemini pode pedir para o programa executar.

    O Gemini lê o nome, os parâmetros e a descrição de cada função para
    decidir quando usá-la. Quem executa é sempre este programa.
    """

    def avisar(texto):
        # Mostra o que foi salvo de verdade, pois o Gemini pode se enganar.
        print(f"\n[{texto}]")
        return texto

    def adicionar_tarefa(descricao: str, prazo: str = "") -> str:
        """Adiciona uma tarefa. O prazo é opcional, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo) if prazo else None
        if prazo and data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        numero = tarefas.adicionar(banco, descricao)
        if data:
            tarefas.definir_prazo(banco, numero, data)
            return avisar(f"Tarefa {numero} adicionada: {descricao} (prazo: {prazo})")
        return avisar(f"Tarefa {numero} adicionada: {descricao}")

    def listar_tarefas() -> str:
        """Lista todas as tarefas. [x] é concluída e [ ] é pendente."""
        linhas = [tarefas.formatar(tarefa) for tarefa in tarefas.listar(banco)]
        return "\n".join(linhas) or "Nenhuma tarefa."

    def concluir_tarefa(numero: int) -> str:
        """Marca como concluída a tarefa com este número."""
        if tarefas.concluir(banco, numero):
            return avisar(f"Tarefa {numero} concluída")
        return f"A tarefa {numero} não existe."

    def definir_prazo(numero: int, prazo: str) -> str:
        """Define o prazo de uma tarefa, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo)
        if data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        if tarefas.definir_prazo(banco, numero, data):
            return avisar(f"Prazo da tarefa {numero}: {prazo}")
        return f"A tarefa {numero} não existe."

    return [adicionar_tarefa, listar_tarefas, concluir_tarefa, definir_prazo]


def criar_chat(banco):
    """Lê o arquivo .env e abre uma conversa com o Gemini."""
    load_dotenv()
    chave = os.getenv("GEMINI_API_KEY")
    modelo = os.getenv("GEMINI_MODEL") or "gemini-flash-lite-latest"

    if not chave or chave == "cole_sua_chave_aqui":
        sys.exit("Chave não encontrada. Coloque a GEMINI_API_KEY no arquivo .env.")

    cliente = genai.Client(api_key=chave)
    hoje = date.today()
    # O Gemini não sabe que dia é hoje, então o programa informa.
    data = f" Hoje é {DIAS[hoje.weekday()]}, {hoje:%d/%m/%Y}."
    configuracao = types.GenerateContentConfig(
        system_instruction=INSTRUCOES + data,
        tools=criar_ferramentas(banco),
    )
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
            print("\n[Limite gratuito atingido. Espere 1 minuto e tente de novo.]\n")
        else:
            print(f"\n[Erro {erro.code} do Gemini: {erro.message}]\n")
    except httpx2.HTTPError:
        print("\n[Falha de conexão. Verifique sua internet e tente de novo.]\n")


def ler_numero(texto):
    """Lê o número de uma tarefa. Devolve None se o texto for inválido."""
    # O limite de tamanho evita números grandes demais para o banco.
    if texto.isdecimal() and len(texto) <= 9:
        return int(texto)
    return None


def executar_comando(banco, mensagem):
    """Executa um comando de tarefas, sem enviar nada ao Gemini."""
    comando, _, texto = mensagem.partition(" ")
    comando = comando.lower()
    texto = texto.strip()

    if comando == "/ajuda":
        print(AJUDA)
    elif comando == "/tarefa":
        if texto:
            numero = tarefas.adicionar(banco, texto)
            print(f"Tarefa {numero} adicionada: {texto}")
        else:
            print("Escreva a tarefa. Exemplo: /tarefa comprar pão")
    elif comando == "/tarefas":
        lista = tarefas.listar(banco)
        for tarefa in lista:
            print(tarefas.formatar(tarefa))
        if not lista:
            print("Nenhuma tarefa ainda.")
    elif comando == "/concluir":
        numero = ler_numero(texto)
        if numero is None:
            print("Informe o número da tarefa. Exemplo: /concluir 1")
        elif tarefas.concluir(banco, numero):
            print(f"Tarefa {numero} concluída!")
        else:
            print(f"Não encontrei a tarefa {numero}.")
    elif comando == "/apagar":
        numero = ler_numero(texto)
        if numero is None:
            print("Informe o número da tarefa. Exemplo: /apagar 1")
        elif tarefas.apagar(banco, numero):
            print(f"Tarefa {numero} apagada.")
        else:
            print(f"Não encontrei a tarefa {numero}.")
    elif comando == "/prazo":
        parte_numero, _, parte_data = texto.partition(" ")
        numero = ler_numero(parte_numero)
        prazo = tarefas.ler_data(parte_data.strip())
        if numero is None or prazo is None:
            print("Informe o número e a data. Exemplo: /prazo 1 27/12/2026")
        elif tarefas.definir_prazo(banco, numero, prazo):
            print(f"Prazo da tarefa {numero}: {prazo:%d/%m/%Y}")
        else:
            print(f"Não encontrei a tarefa {numero}.")
    else:
        print("Comando desconhecido. Digite /ajuda para ver os comandos.")
    print()


def main():
    # "cliente" precisa continuar existindo enquanto o chat estiver em uso.
    banco = tarefas.abrir_banco()
    cliente, chat = criar_chat(banco)
    print("Jarvis pronto! Digite 'sair' para encerrar.")
    print("Digite /ajuda para ver os comandos de tarefas.\n")

    while True:
        mensagem = input("Você: ").strip()
        if not mensagem:
            continue
        if mensagem.lower() == "sair":
            break
        if mensagem.startswith("/"):
            executar_comando(banco, mensagem)
        else:
            responder(chat, mensagem)

    banco.close()
    print("Até logo!")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nAté logo!")
