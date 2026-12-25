"""Pede a permissão do usuário antes de uma ação importante.

A trava fica aqui, no programa: o Gemini pode pedir uma ação, mas só a pessoa
no teclado pode autorizar. Cada "sim" vale para uma única ação.
"""

from datetime import datetime


def criar_tabela(banco):
    """Cria o registro de pedidos, se ele ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS permissoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quando TEXT NOT NULL,
            acao TEXT NOT NULL,
            autorizada INTEGER NOT NULL
        )
        """
    )


def limpar(texto):
    """Troca caracteres invisíveis, que poderiam disfarçar o pedido na tela."""
    return "".join(letra if letra.isprintable() else "?" for letra in texto)


def pedir(banco, acao, detalhes=""):
    """Mostra a ação e devolve True somente se o usuário digitar "sim"."""
    acao = limpar(acao)
    print(f"\n\n>>> PERMISSÃO: o Jarvis quer {acao}")
    for linha in detalhes.splitlines():
        print(f"    | {limpar(linha)}")
    try:
        resposta = input(">>> Digite 'sim' para autorizar (Enter recusa): ")
    except EOFError:
        resposta = ""
    autorizada = resposta.strip().lower() == "sim"

    with banco:
        banco.execute(
            "INSERT INTO permissoes (quando, acao, autorizada) VALUES (?, ?, ?)",
            (f"{datetime.now():%d/%m/%Y %H:%M}", acao, autorizada),
        )
    print("[Autorizado]" if autorizada else "[Recusado: nada foi feito]")
    return autorizada


def listar(banco, limite=20):
    """Devolve os pedidos mais recentes, do mais novo para o mais antigo."""
    return banco.execute(
        "SELECT quando, acao, autorizada FROM permissoes ORDER BY id DESC LIMIT ?",
        (limite,),
    ).fetchall()
