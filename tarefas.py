"""Guarda as tarefas do Ultron em um banco de dados SQLite."""

import calendar
from datetime import date, datetime, timedelta

FREQUENCIAS = ("diaria", "semanal", "mensal")
COLUNAS = "id, descricao, concluida, prazo, repete"


def criar_tabela(banco):
    """Cria a tabela de tarefas, se ela ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS tarefas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao TEXT NOT NULL,
            concluida INTEGER NOT NULL DEFAULT 0,
            prazo TEXT,
            repete TEXT
        )
        """
    )
    # Bancos criados em etapas anteriores ainda não têm estas colunas.
    existentes = [coluna[1] for coluna in banco.execute("PRAGMA table_info(tarefas)")]
    for coluna in ("prazo", "repete"):
        if coluna not in existentes:
            banco.execute(f"ALTER TABLE tarefas ADD COLUMN {coluna} TEXT")


def adicionar(banco, descricao, prazo=None):
    """Guarda uma tarefa nova e devolve o número dela."""
    # "with banco" salva a mudança no arquivo.
    # O "?" trata o texto como dado, nunca como comando do banco.
    with banco:
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao, prazo) VALUES (?, ?)",
            (descricao, prazo.isoformat() if prazo else None),
        )
    return cursor.lastrowid


def listar(banco):
    """Devolve todas as tarefas, na ordem em que foram criadas."""
    return banco.execute(f"SELECT {COLUNAS} FROM tarefas ORDER BY id").fetchall()


def buscar(banco, numero):
    """Devolve uma tarefa, ou None se ela não existir."""
    return banco.execute(
        f"SELECT {COLUNAS} FROM tarefas WHERE id = ?", (numero,)
    ).fetchone()


def urgentes(banco):
    """Devolve as tarefas pendentes que estão atrasadas ou vencem hoje."""
    return banco.execute(
        f"SELECT {COLUNAS} FROM tarefas "
        "WHERE concluida = 0 AND prazo <= ? ORDER BY prazo, id",
        (date.today().isoformat(),),
    ).fetchall()


def proxima_data(prazo, repete, hoje):
    """Calcula o próximo prazo de uma tarefa repetida, de hoje em diante."""
    frequencia, _, dia = repete.partition(":")
    proxima = prazo
    while proxima <= prazo or proxima < hoje:
        if frequencia == "mensal":
            ano, mes = proxima.year + proxima.month // 12, proxima.month % 12 + 1
            # Uma tarefa do dia 31 cai no último dia dos meses mais curtos.
            ultimo = calendar.monthrange(ano, mes)[1]
            proxima = date(ano, mes, min(int(dia), ultimo))
        else:
            proxima += timedelta(days=7 if frequencia == "semanal" else 1)
    return proxima


def concluir(banco, numero):
    """Marca a tarefa como feita e devolve uma frase com o resultado.

    Se a tarefa se repete, cria a próxima.
    """
    tarefa = buscar(banco, numero)
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    _, descricao, concluida, prazo, repete = tarefa
    if concluida:
        return f"A tarefa {numero} já estava concluída."

    # As duas mudanças são salvas juntas: ou acontecem ambas, ou nenhuma.
    with banco:
        banco.execute("UPDATE tarefas SET concluida = 1 WHERE id = ?", (numero,))
        if not (repete and prazo):
            return f"Tarefa {numero} concluída."
        proxima = proxima_data(date.fromisoformat(prazo), repete, date.today())
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao, prazo, repete) VALUES (?, ?, ?)",
            (descricao, proxima.isoformat(), repete),
        )
    return (
        f"Tarefa {numero} concluída. "
        f"A próxima é a {cursor.lastrowid}, com prazo {proxima:%d/%m/%Y}."
    )


def apagar(banco, numero):
    """Apaga a tarefa de vez. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute("DELETE FROM tarefas WHERE id = ?", (numero,))
    return cursor.rowcount > 0


def definir_prazo(banco, numero, prazo):
    """Define o prazo (uma data) e devolve uma frase com o resultado."""
    tarefa = buscar(banco, numero)
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    repete = tarefa[4]
    if repete and repete.startswith("mensal"):
        repete = f"mensal:{prazo.day}"
    with banco:
        banco.execute(
            "UPDATE tarefas SET prazo = ?, repete = ? WHERE id = ?",
            (prazo.isoformat(), repete, numero),
        )
    return f"Prazo da tarefa {numero}: {prazo:%d/%m/%Y}"


def repetir(banco, numero, frequencia):
    """Faz a tarefa se repetir e devolve uma frase com o resultado."""
    frequencia = frequencia.strip().lower().replace("á", "a")
    if frequencia not in (*FREQUENCIAS, "nunca"):
        return "Use diaria, semanal, mensal ou nunca. Exemplo: /repetir 1 mensal"
    tarefa = buscar(banco, numero)
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    if frequencia == "nunca":
        repete = None
    elif not tarefa[3]:
        return f"Defina antes um prazo. Exemplo: /prazo {numero} 05/01/2027"
    elif frequencia == "mensal":
        repete = f"mensal:{date.fromisoformat(tarefa[3]).day}"
    else:
        repete = frequencia
    with banco:
        banco.execute("UPDATE tarefas SET repete = ? WHERE id = ?", (repete, numero))
    if repete is None:
        return f"A tarefa {numero} não se repete mais."
    return f"A tarefa {numero} agora é {frequencia}."


def ler_data(texto):
    """Transforma "27/12/2026" em data. Devolve None se o texto for inválido."""
    try:
        return datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        return None


def situacao(tarefa):
    """Devolve "ATRASADA", "HOJE" ou um texto vazio."""
    _, _, concluida, prazo, _ = tarefa
    if concluida or not prazo:
        return ""
    data = date.fromisoformat(prazo)
    if data < date.today():
        return "ATRASADA"
    return "HOJE" if data == date.today() else ""


def contagem(tarefa):
    """Diz quanto falta para o prazo. O Gemini erra essa conta; o programa, não."""
    _, _, concluida, prazo, _ = tarefa
    if concluida or not prazo:
        return ""
    dias = (date.fromisoformat(prazo) - date.today()).days
    if dias < 0:
        return f"atrasada há {-dias} dia(s)"
    return f"vence em {dias} dia(s)" if dias else "vence hoje"


def detalhes(tarefa):
    """Devolve o prazo e a repetição em texto, como "05/01/2027, mensal"."""
    _, _, _, prazo, repete = tarefa
    partes = []
    if prazo:
        partes.append(f"{date.fromisoformat(prazo):%d/%m/%Y}")
    if repete:
        partes.append(repete.partition(":")[0])
    return ", ".join(partes)


def formatar(tarefa):
    """Monta a linha que mostra uma tarefa na tela."""
    linha = f"[{'x' if tarefa[2] else ' '}] {tarefa[0]}. {tarefa[1]}"
    if detalhes(tarefa):
        linha += f" (prazo: {detalhes(tarefa)})"
    return f"{linha} {situacao(tarefa)}".rstrip()
