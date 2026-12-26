"""O resumo do dia: um aviso, uma vez por dia, com o que há para fazer.

O celular recebe os dos próximos dias de uma vez. Assim, o aviso toca mesmo com o
notebook desligado.
"""

from datetime import date, datetime, timedelta

import agenda
import tarefas

HORA_PADRAO = "08:00"
DIAS = 7
LINHAS = 10


def criar_tabela(banco):
    """Cria a tabela de ajustes, se ela ainda não existir."""
    banco.execute(
        "CREATE TABLE IF NOT EXISTS ajustes (nome TEXT PRIMARY KEY, valor TEXT)"
    )


def horario(banco):
    """Devolve a hora do resumo, ou None se ele estiver desligado."""
    ajuste = banco.execute("SELECT valor FROM ajustes WHERE nome = 'resumo'").fetchone()
    return ajuste[0] if ajuste else HORA_PADRAO


def definir(banco, hora):
    """Muda a hora do resumo. None desliga. Devolve uma frase com o resultado."""
    with banco:
        banco.execute("INSERT OR REPLACE INTO ajustes VALUES ('resumo', ?)", (hora,))
    if hora is None:
        return "O resumo do dia está desligado."
    return f"O resumo do dia vai chegar às {hora}."


def do_dia(banco, dia):
    """Monta o resumo de um dia. O texto fica vazio se não houver nada."""
    atrasadas = []
    # Os compromissos da agenda, se ela estiver ligada, entram junto com as tarefas.
    hoje = [
        (hora, f"{hora or 'Dia todo:'} {titulo}")
        for _, hora, titulo in agenda.guardados(dia, dia)
    ]
    for _, descricao, _, prazo, repete, hora in tarefas.listar(banco, concluidas=0):
        if not prazo:
            continue
        data = date.fromisoformat(prazo)
        if data < dia and repete:
            data = tarefas.proxima_data(data, repete, dia)
        if data == dia:
            # "~" vem depois dos números: o que não tem hora fica no fim.
            hoje.append((hora or "~", f"{hora} {descricao}" if hora else descricao))
        elif date.fromisoformat(prazo) < dia:
            atrasadas.append(f"Atrasada: {descricao}")
    linhas = [linha for _, linha in sorted(hoje)] + atrasadas
    if len(linhas) > LINHAS:
        linhas[LINHAS:] = [f"e mais {len(linhas) - LINHAS}"]
    return "\n".join(linhas)


def com_lembretes(banco):
    """Junta os lembretes das tarefas com os resumos, para o celular marcar."""
    resumos = avisos(banco)
    dias = {um["quando"][:10] for um in resumos}
    # O que não tem hora já está no resumo do dia: não precisa de outro aviso.
    return resumos + [
        um
        for um in tarefas.lembretes(banco)
        if um["marcado"] or um["quando"][:10] not in dias
    ]


def avisos(banco):
    """Devolve os resumos dos próximos dias, no formato dos lembretes."""
    hora = horario(banco)
    if hora is None:
        return []
    inicio = datetime.now() - timedelta(hours=1)
    lista = []
    for depois in range(DIAS):
        dia = date.today() + timedelta(days=depois)
        quando = tarefas.momento(dia, hora)
        texto = do_dia(banco, dia)
        if texto and quando >= inicio:
            lista.append(
                {
                    "numero": 0,
                    "titulo": "Seu dia",
                    "texto": texto,
                    "quando": quando.isoformat(timespec="minutes"),
                    "marcado": True,
                }
            )
    return lista
