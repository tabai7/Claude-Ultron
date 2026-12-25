"""O assistente no terminal. Para abrir com botões e janela, use tela.py."""

import banco
import comandos
import conversa
import copias
import permissoes
import seguranca
import tarefas
from personalidade import NOME


def main():
    # "_cliente" precisa continuar existindo enquanto o chat estiver em uso.
    _cliente, chat = conversa.criar_chat()
    dados = banco.abrir()
    print(f"{NOME} online. Digite 'sair' para encerrar.")
    print("Digite /ajuda para ver os comandos.\n")

    aviso = copias.copiar_se_preciso(dados)
    if aviso:
        print(aviso + "\n")
    urgentes = tarefas.urgentes(dados)
    if urgentes:
        print("Atenção a estas tarefas:")
        for tarefa in urgentes:
            print(tarefas.formatar(tarefa))
        print()

    while True:
        mensagem = input("Você: ").strip()
        if not mensagem:
            continue
        if mensagem.lower() == "sair":
            break
        if seguranca.tem_chave(mensagem):
            print(f"[{seguranca.BLOQUEADO}]\n")
        elif mensagem.startswith("/"):
            print(comandos.executar(dados, mensagem) + "\n")
        else:
            print(f"{NOME}: ", end="", flush=True)
            configuracao = conversa.criar_configuracao(
                dados,
                avisar=lambda texto: print(f"\n[{texto}]"),
                perguntar=permissoes.perguntar_no_terminal,
            )
            for pedaco in conversa.conversar(chat, mensagem, configuracao):
                print(pedaco, end="", flush=True)
            print("\n")

    dados.close()
    print("Até logo!")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nAté logo!")
