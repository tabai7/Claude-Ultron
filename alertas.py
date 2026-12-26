"""Avisos com hora certa que não são tarefas: um timer ou um problema do notebook.

O notebook e o celular mostram os dois. Eles somem sozinhos depois de um tempo.
"""

from datetime import datetime, timedelta

MAIOR_TIMER = 1440  # minutos: um dia


def criar_tabela(banco):
    """Cria a tabela de alertas, se ela ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quando TEXT NOT NULL,
            titulo TEXT NOT NULL,
            texto TEXT NOT NULL
        )
        """
    )


def criar(banco, quando, titulo, texto):
    """Guarda um alerta para a hora marcada e joga fora os antigos."""
    ontem = (datetime.now() - timedelta(days=1)).isoformat()
    with banco:
        banco.execute("DELETE FROM alertas WHERE quando < ?", (ontem,))
        banco.execute(
            "INSERT INTO alertas (quando, titulo, texto) VALUES (?, ?, ?)",
            (quando.isoformat(timespec="seconds"), titulo, texto),
        )


def timer(banco, minutos, nome=""):
    """Avisa daqui a alguns minutos. Devolve uma frase com o resultado."""
    if not 0 < minutos <= MAIOR_TIMER:
        return f"Diga quantos minutos, de 1 a {MAIOR_TIMER}. Exemplo: timer 25"
    quando = datetime.now() + timedelta(minutes=minutos)
    texto = f"{nome or 'O tempo'}: {minutos} min" if nome else f"Passaram {minutos} min"
    criar(banco, quando, "Timer terminou", texto)
    return f"Timer de {minutos} min. Aviso às {quando:%H:%M}."


def entre(banco, inicio, fim):
    """Devolve os alertas que tocaram entre dois momentos."""
    return banco.execute(
        "SELECT titulo, texto FROM alertas WHERE quando > ? AND quando <= ?",
        (inicio.isoformat(timespec="seconds"), fim.isoformat(timespec="seconds")),
    ).fetchall()


def proximos(banco):
    """Devolve os alertas da última hora em diante, no formato dos lembretes."""
    inicio = (datetime.now() - timedelta(hours=1)).isoformat()
    consulta = "SELECT id, quando, titulo, texto FROM alertas WHERE quando >= ?"
    return [
        # O número negativo não se confunde com o de uma tarefa.
        {
            "numero": -numero,
            "titulo": titulo,
            "texto": texto,
            "quando": quando,
            "marcado": True,
        }
        for numero, quando, titulo, texto in banco.execute(consulta, (inicio,))
    ]
