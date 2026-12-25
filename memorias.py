"""Guarda fatos que o Ultron deve lembrar depois de fechado."""


def criar_tabela(banco):
    """Cria a tabela de memórias, se ela ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS memorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texto TEXT NOT NULL
        )
        """
    )


def guardar(banco, texto):
    """Guarda um fato e devolve o número dele."""
    with banco:
        cursor = banco.execute("INSERT INTO memorias (texto) VALUES (?)", (texto,))
    return cursor.lastrowid


def listar(banco):
    """Devolve todos os fatos guardados."""
    return banco.execute("SELECT id, texto FROM memorias ORDER BY id").fetchall()


def esquecer(banco, numero):
    """Apaga um fato de vez. Devolve False se ele não existir."""
    with banco:
        cursor = banco.execute("DELETE FROM memorias WHERE id = ?", (numero,))
    return cursor.rowcount > 0
