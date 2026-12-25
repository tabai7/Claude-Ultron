"""Guarda as tarefas do Jarvis em um banco de dados SQLite."""

import sqlite3
from pathlib import Path

# O banco fica na mesma pasta do programa.
ARQUIVO = Path(__file__).with_name("jarvis.db")


def abrir_banco(arquivo=ARQUIVO):
    """Abre o banco e cria a tabela de tarefas, se ela ainda não existir."""
    banco = sqlite3.connect(arquivo)
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS tarefas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao TEXT NOT NULL,
            concluida INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    return banco


def adicionar(banco, descricao):
    """Guarda uma tarefa nova e devolve o número dela."""
    # "with banco" salva a mudança no arquivo.
    # O "?" trata o texto como dado, nunca como comando do banco.
    with banco:
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao) VALUES (?)", (descricao,)
        )
    return cursor.lastrowid


def listar(banco):
    """Devolve todas as tarefas, na ordem em que foram criadas."""
    return banco.execute(
        "SELECT id, descricao, concluida FROM tarefas ORDER BY id"
    ).fetchall()


def concluir(banco, numero):
    """Marca a tarefa como feita. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "UPDATE tarefas SET concluida = 1 WHERE id = ?", (numero,)
        )
    return cursor.rowcount > 0
