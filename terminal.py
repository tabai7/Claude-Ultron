"""O assistente no terminal. Para abrir com botões e janela, use tela.py."""

import automacoes
import banco
import comandos
import conversa
import copias
import permissoes
import resumo
import seguranca
import sem_barra
import tarefas
from personalidade import NOME


def responder(gemini, dados, mensagem):
    """Executa um comando ou mostra a resposta do Gemini, conforme ela chega."""
    if seguranca.tem_chave(mensagem):
        print(f"[{seguranca.BLOQUEADO}]\n")
    elif sem_barra.saudacao(mensagem) == "bom dia":
        print(resumo.bom_dia(dados) + "\n")
    elif sem_barra.saudacao(mensagem) == "boa noite":
        texto = automacoes.boa_noite(dados, permissoes.perguntar_no_terminal)
        print(texto + "\n")
    elif mensagem.startswith("/"):
        print(comandos.executar(dados, mensagem) + "\n")
    elif (
        texto := sem_barra.executar(dados, mensagem, permissoes.perguntar_no_terminal)
    ) is not None:
        print(texto + "\n")
    else:
        print(f"{NOME}: ", end="", flush=True)
        for pedaco in gemini.enviar(
            dados,
            mensagem,
            avisar=lambda texto: print(f"\n[{texto}]"),
            perguntar=permissoes.perguntar_no_terminal,
        ):
            print(pedaco, end="", flush=True)
        print("\n")


def main():
    gemini = conversa.Conversa()
    dados = banco.abrir()
    print(f"{NOME} online. Digite 'sair' para encerrar.")
    print("Escreva do seu jeito, ou ajuda para ver os comandos.\n")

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
        try:
            responder(gemini, dados, mensagem)
        except Exception as erro:  # noqa: BLE001 - um defeito não deve fechar o programa
            print(
                f"\n[Algo deu errado: {erro!r}. Confira as tarefas antes de repetir.]\n"
            )

    dados.close()
    print("Até logo!")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nAté logo!")
