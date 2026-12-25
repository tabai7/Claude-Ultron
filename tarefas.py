"""Guarda as tarefas do Jarvis em um banco de dados SQLite."""

import sqlite3
from datetime import date, datetime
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
            concluida INTEGER NOT NULL DEFAULT 0,
            prazo TEXT
        )
        """
    )
    # Bancos criados na etapa 2 ainda não têm a coluna "prazo".
    colunas = [coluna[1] for coluna in banco.execute("PRAGMA table_info(tarefas)")]
    if "prazo" not in colunas:
        banco.execute("ALTER TABLE tarefas ADD COLUMN prazo TEXT")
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
        "SELECT id, descricao, concluida, prazo FROM tarefas ORDER BY id"
    ).fetchall()


def concluir(banco, numero):
    """Marca a tarefa como feita. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "UPDATE tarefas SET concluida = 1 WHERE id = ?", (numero,)
        )
    return cursor.rowcount > 0


def apagar(banco, numero):
    """Apaga a tarefa de vez. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute("DELETE FROM tarefas WHERE id = ?", (numero,))
    return cursor.rowcount > 0


def definir_prazo(banco, numero, prazo):
    """Define o prazo (uma data) da tarefa. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "UPDATE tarefas SET prazo = ? WHERE id = ?", (prazo.isoformat(), numero)
        )
    return cursor.rowcount > 0


def ler_data(texto):
    """Transforma "27/12/2026" em data. Devolve None se o texto for inválido."""
    try:
        return datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        return None


def urgentes(banco):
    """Devolve as tarefas pendentes que estão atrasadas ou vencem hoje."""
    return banco.execute(
        "SELECT id, descricao, concluida, prazo FROM tarefas "
        "WHERE concluida = 0 AND prazo <= ? ORDER BY prazo, id",
        (date.today().isoformat(),),
    ).fetchall()


def formatar(tarefa):
    """Monta a linha que mostra uma tarefa na tela."""
    numero, descricao, concluida, prazo = tarefa
    linha = f"[{'x' if concluida else ' '}] {numero}. {descricao}"
    if prazo:
        data = date.fromisoformat(prazo)
        linha += f" (prazo: {data:%d/%m/%Y})"
        if data < date.today() and not concluida:
            linha += " ATRASADA"
        elif data == date.today() and not concluida:
            linha += " HOJE"
    return linha
