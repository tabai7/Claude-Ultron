"""Guarda as tarefas do Ultron em um banco de dados SQLite."""

import calendar
import re
from datetime import date, datetime, time, timedelta

from atalhos import sem_acentos

FREQUENCIAS = ("diaria", "semanal", "mensal")
DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
COLUNAS = "id, descricao, concluida, prazo, repete, hora"

# Uma tarefa que termina assim é lembrada quando o celular volta para o Wi-Fi de casa.
EM_CASA = " (ao chegar em casa)"
CHEGAR = r"(?:quando (?:eu )?|assim que (?:eu )?|ao )chegar em casa"

# Uma tarefa com prazo e sem horário é lembrada de manhã.
HORA_PADRAO = "09:00"
LIMITE_LEMBRETES = 60

# Quantas concluídas aparecem na lista. As outras continuam guardadas.
CONCLUIDAS_VISIVEIS = 10
ACHADAS = 20  # quantas aparecem ao procurar
FILTROS = {
    "hoje": "Nada para hoje.",
    "amanha": "Nada para amanhã.",
    "semana": "Nada até domingo.",
    "atrasadas": "Nenhuma tarefa atrasada.",
    "sem prazo": "Todas as tarefas têm prazo.",
    "feitas hoje": "Nenhuma tarefa concluída hoje.",
}
ANOS = range(2000, 2101)


def criar_tabela(banco):
    """Cria a tabela de tarefas, se ela ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS tarefas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao TEXT NOT NULL,
            concluida INTEGER NOT NULL DEFAULT 0,
            prazo TEXT,
            repete TEXT,
            hora TEXT,
            proxima INTEGER,
            concluida_em TEXT
        )
        """
    )
    # Bancos criados em etapas anteriores ainda não têm estas colunas.
    existentes = [coluna[1] for coluna in banco.execute("PRAGMA table_info(tarefas)")]
    novas = {
        "prazo": "TEXT",
        "repete": "TEXT",
        "hora": "TEXT",
        "proxima": "INTEGER",
        "concluida_em": "TEXT",
    }
    for coluna, tipo in novas.items():
        if coluna not in existentes:
            banco.execute(f"ALTER TABLE tarefas ADD COLUMN {coluna} {tipo}")


def marcar_em_casa(descricao):
    """Transforma "ao chegar em casa, regar as plantas" em um lembrete de casa."""
    partes = re.fullmatch(
        rf"{CHEGAR},? (.+)|(.+?),? \(?{CHEGAR}\)?\.?", descricao, re.IGNORECASE
    )
    return (partes[1] or partes[2]) + EM_CASA if partes else descricao


def em_casa(banco):
    """Devolve o que você pediu para lembrar ao chegar em casa."""
    return [
        tarefa[1].removesuffix(EM_CASA)
        for tarefa in listar(banco, concluidas=0)
        if tarefa[1].endswith(EM_CASA)
    ]


def adicionar(banco, descricao, prazo=None, hora=None):
    """Guarda uma tarefa nova e devolve o número dela."""
    descricao = marcar_em_casa(descricao)
    if hora and not prazo:
        prazo = dia_para(hora)
    # "with banco" salva a mudança no arquivo.
    # O "?" trata o texto como dado, nunca como comando do banco.
    with banco:
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao, prazo, hora) VALUES (?, ?, ?)",
            (descricao, prazo.isoformat() if prazo else None, hora),
        )
    return cursor.lastrowid


def listar(banco, concluidas=CONCLUIDAS_VISIVEIS):
    """Devolve as pendentes e só as últimas concluídas, na ordem de criação."""
    return banco.execute(
        f"SELECT {COLUNAS} FROM tarefas WHERE concluida = 0 OR id IN "
        "(SELECT id FROM tarefas WHERE concluida = 1 "
        "ORDER BY COALESCE(concluida_em, '') DESC, id DESC LIMIT ?) "
        "ORDER BY id",
        (concluidas,),
    ).fetchall()


def concluidas_fora_da_lista(banco):
    """Conta as concluídas antigas, que listar() não devolve."""
    consulta = "SELECT COUNT(*) FROM tarefas WHERE concluida = 1"
    (total,) = banco.execute(consulta).fetchone()
    return max(0, total - CONCLUIDAS_VISIVEIS)


def feitas_em(banco, dia):
    """Devolve o que foi concluído em um dia, na ordem em que foi feito."""
    return banco.execute(
        f"SELECT {COLUNAS} FROM tarefas WHERE concluida = 1 "
        "AND substr(concluida_em, 1, 10) = ? ORDER BY concluida_em, id",
        (dia.isoformat(),),
    ).fetchall()


def filtrar(banco, qual):
    """Devolve só uma parte das tarefas. "qual" é um dos nomes de FILTROS."""
    hoje = date.today()
    if qual == "feitas hoje":
        return feitas_em(banco, hoje)
    pendentes = listar(banco, concluidas=0)
    if qual == "sem prazo":
        return [um for um in pendentes if not um[3]]
    if qual == "atrasadas":
        return [um for um in pendentes if situacao(um) == "ATRASADA"]
    # O que atrasou também precisa ser feito: entra em hoje e na semana, mas não em amanhã.
    amanha = (hoje + timedelta(days=1)).isoformat()
    inicio, fim = {
        "hoje": ("", hoje.isoformat()),
        "amanha": (amanha, amanha),
        "semana": ("", (hoje + timedelta(days=6 - hoje.weekday())).isoformat()),
    }[qual]
    escolhidas = [um for um in pendentes if um[3] and inicio <= um[3] <= fim]
    return sorted(escolhidas, key=lambda um: (um[3], um[5] or "", um[0]))


def procurar(banco, texto):
    """Devolve as tarefas, feitas ou não, que têm todas as palavras do texto."""
    palavras = sem_acentos(texto).split()
    todas = banco.execute(f"SELECT {COLUNAS} FROM tarefas ORDER BY concluida, id DESC")
    achadas = [
        um for um in todas if all(p in sem_acentos(um[1]) for p in palavras)
    ]
    return achadas[:ACHADAS]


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


def concluir(banco, numero, hoje=None):
    """Marca a tarefa como feita e devolve uma frase com o resultado.

    Se a tarefa se repete, cria a próxima. "hoje" é o dia em que ela foi concluída, que
    pode ser antes, se foi no celular longe do notebook.
    """
    tarefa = buscar(banco, numero)
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    _, descricao, concluida, prazo, repete, hora = tarefa
    if concluida:
        return f"A tarefa {numero} já estava concluída."

    # As duas mudanças são salvas juntas: ou acontecem ambas, ou nenhuma.
    with banco:
        feita = hoje.isoformat() if hoje else datetime.now().isoformat("T", "seconds")
        banco.execute(
            "UPDATE tarefas SET concluida = 1, concluida_em = ? WHERE id = ?",
            (feita, numero),
        )
        if not (repete and prazo):
            return f"Tarefa {numero} concluída."
        proxima = proxima_data(date.fromisoformat(prazo), repete, hoje or date.today())
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao, prazo, repete, hora) VALUES (?, ?, ?, ?)",
            (descricao, proxima.isoformat(), repete, hora),
        )
        # Guarda qual foi criada, para reabrir() poder desfazer tudo.
        banco.execute(
            "UPDATE tarefas SET proxima = ? WHERE id = ?", (cursor.lastrowid, numero)
        )
    return (
        f"Tarefa {numero} concluída. "
        f"A próxima é a {cursor.lastrowid}, com prazo {proxima:%d/%m/%Y}."
    )


def reabrir(banco, numero):
    """Desfaz a conclusão de uma tarefa e devolve uma frase com o resultado."""
    tarefa = buscar(banco, numero)
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    if not tarefa[2]:
        return f"A tarefa {numero} já está na lista."
    texto = f"Tarefa {numero} de volta à lista: {tarefa[1]}"
    with banco:
        # A repetição criada ao concluir sai, para a tarefa não ficar em dobro.
        saiu = banco.execute(
            "DELETE FROM tarefas WHERE concluida = 0 AND id = "
            "(SELECT proxima FROM tarefas WHERE id = ?)",
            (numero,),
        ).rowcount
        # Se você já mudou ou concluiu a repetição, ela fica, e só ela se repete.
        repete = tarefa[4] if saiu else None
        banco.execute(
            "UPDATE tarefas SET concluida = 0, concluida_em = NULL, proxima = NULL, "
            "repete = ? WHERE id = ?",
            (repete, numero),
        )
    if tarefa[4] and not saiu:
        texto += ". Esta não se repete mais, porque a próxima já é outra tarefa"
    return texto


def mudar(banco, numero, **campos):
    """Salva campos de uma tarefa. Os nomes deles vêm só deste arquivo."""
    nomes = ", ".join(f"{nome} = ?" for nome in campos)
    with banco:
        banco.execute(
            f"UPDATE tarefas SET {nomes} WHERE id = ?", (*campos.values(), numero)
        )
        # Se era a repetição de outra, reabrir a outra não pode mais apagar esta.
        banco.execute("UPDATE tarefas SET proxima = NULL WHERE proxima = ?", (numero,))


def apagar(banco, numero):
    """Apaga a tarefa de vez. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute("DELETE FROM tarefas WHERE id = ?", (numero,))
    return cursor.rowcount > 0


def impedimento(tarefa, numero):
    """Diz por que a tarefa não pode mudar, ou devolve um texto vazio."""
    if tarefa is None:
        return f"Não encontrei a tarefa {numero}."
    if tarefa[2]:
        return f"Nada mudou: a tarefa {numero} já está concluída."
    return ""


def alerta(tarefa):
    """Avisa se o lembrete não vai tocar, porque o horário já passou."""
    _, _, _, prazo, repete, hora = tarefa
    if repete or not (prazo and hora) or momento(prazo, hora) > datetime.now():
        return ""
    return ". Atenção: esse horário já passou"


def definir_prazo(banco, numero, prazo):
    """Define o prazo (uma data) e devolve uma frase com o resultado."""
    tarefa = buscar(banco, numero)
    if motivo := impedimento(tarefa, numero):
        return motivo
    repete = tarefa[4]
    if repete and repete.startswith("mensal"):
        repete = f"mensal:{prazo.day}"
    mudar(banco, numero, prazo=prazo.isoformat(), repete=repete)
    tarefa = buscar(banco, numero)
    return f"Prazo da tarefa {numero}: {detalhes(tarefa)}{alerta(tarefa)}"


def definir_hora(banco, numero, hora):
    """Define o horário do lembrete, ou tira o horário se "hora" for None."""
    tarefa = buscar(banco, numero)
    if motivo := impedimento(tarefa, numero):
        return motivo
    prazo = tarefa[3]
    if hora and not prazo:
        prazo = dia_para(hora).isoformat()
    mudar(banco, numero, hora=hora, prazo=prazo)
    if hora is None:
        return f"A tarefa {numero} não tem mais horário."
    tarefa = buscar(banco, numero)
    return f"Lembrete da tarefa {numero}: {detalhes(tarefa)}{alerta(tarefa)}"


def repetir(banco, numero, frequencia):
    """Faz a tarefa se repetir e devolve uma frase com o resultado."""
    frequencia = frequencia.strip().lower().replace("á", "a")
    if frequencia not in (*FREQUENCIAS, "nunca"):
        return "Use diaria, semanal, mensal ou nunca. Exemplo: repetir 1 mensal"
    tarefa = buscar(banco, numero)
    if motivo := impedimento(tarefa, numero):
        return motivo
    if frequencia == "nunca":
        repete = None
    elif not tarefa[3]:
        return f"Defina antes um prazo. Exemplo: prazo {numero} 05/01/2027"
    elif frequencia == "mensal":
        repete = f"mensal:{date.fromisoformat(tarefa[3]).day}"
    else:
        repete = frequencia
    mudar(banco, numero, repete=repete)
    if repete is None:
        return f"A tarefa {numero} não se repete mais."
    return f"A tarefa {numero} agora é {frequencia}."


def ler_data(texto):
    """Transforma "27/12/2026" em data. Devolve None se o texto for inválido."""
    try:
        data = datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        return None
    # Um ano digitado errado, como 9999, travaria a conta das repetições.
    return data if data.year in ANOS else None


def ler_hora(texto):
    """Transforma "15:30", "15h30" ou "15h" em "15:30". Devolve None se não der."""
    partes = re.fullmatch(r"(\d{1,2})[:h](\d{2})?", texto.strip().lower(), re.ASCII)
    if partes is None:
        return None
    try:
        return f"{time(int(partes[1]), int(partes[2] or 0)):%H:%M}"
    except ValueError:
        return None


def dia_para(hora):
    """Escolhe o dia de um horário sem data: hoje ou, se já passou, amanhã."""
    agora = datetime.now()
    return agora.date() + timedelta(days=hora <= f"{agora:%H:%M}")


def momento(prazo, hora):
    """Junta "2026-12-27" e "15:30" em uma data com horário."""
    return datetime.fromisoformat(f"{prazo}T{hora or HORA_PADRAO}")


def lembretes(banco):
    """Devolve os próximos avisos, do mais cedo para o mais tarde.

    Uma tarefa repetida já inclui as próximas vezes. Assim, o celular continua
    avisando mesmo que passe dias longe do notebook.
    """
    # Inclui a última hora, para o notebook mostrar o que venceu com a tela fechada.
    inicio = datetime.now() - timedelta(hours=1)
    avisos = []
    for numero, descricao, _, prazo, repete, hora in listar(banco, concluidas=0):
        if not prazo:
            continue
        dia = date.fromisoformat(prazo)
        vezes = 1
        if repete:
            vezes = LIMITE_LEMBRETES // 2
            if momento(dia, hora) < inicio:
                dia = proxima_data(dia, repete, inicio.date())
        for _ in range(vezes):
            quando = momento(dia, hora)
            if quando >= inicio:
                avisos.append(
                    {
                        "numero": numero,
                        "texto": descricao,
                        "quando": quando.isoformat(timespec="minutes"),
                        "marcado": bool(hora),
                    }
                )
            if repete:
                dia = proxima_data(dia, repete, dia)
    return sorted(avisos, key=lambda aviso: aviso["quando"])[:LIMITE_LEMBRETES]


def situacao(tarefa):
    """Devolve "ATRASADA", "HOJE" ou um texto vazio."""
    _, _, concluida, prazo, _, hora = tarefa
    if concluida or not prazo:
        return ""
    data = date.fromisoformat(prazo)
    if data > date.today():
        return ""
    passou = data < date.today() or (hora and momento(prazo, hora) < datetime.now())
    return "ATRASADA" if passou else "HOJE"


def contagem(tarefa):
    """Diz quanto falta para o prazo. O Gemini erra essa conta; o programa, não."""
    _, _, concluida, prazo, _, _ = tarefa
    if concluida or not prazo:
        return ""
    dias = (date.fromisoformat(prazo) - date.today()).days
    if dias < 0:
        return f"atrasada há {-dias} dia(s)"
    if dias:
        return f"vence em {dias} dia(s)"
    return (
        "era para hoje e o horário já passou"
        if situacao(tarefa) == "ATRASADA"
        else "vence hoje"
    )


def detalhes(tarefa):
    """Devolve prazo, horário e repetição, como "05/01/2027 às 15:30, toda terça"."""
    _, _, _, prazo, repete, hora = tarefa
    partes = []
    if prazo:
        texto = f"{date.fromisoformat(prazo):%d/%m/%Y}"
        partes.append(f"{texto} às {hora}" if hora else texto)
    if repete == "semanal":
        dia = date.fromisoformat(prazo).weekday()
        partes.append(f"{'todo' if dia > 4 else 'toda'} {DIAS[dia]}")
    elif repete:
        partes.append(repete.partition(":")[0])
    return ", ".join(partes)


def formatar(tarefa):
    """Monta a linha que mostra uma tarefa na tela."""
    linha = f"[{'x' if tarefa[2] else ' '}] {tarefa[0]}. {tarefa[1]}"
    if detalhes(tarefa):
        linha += f" (prazo: {detalhes(tarefa)})"
    return f"{linha} {situacao(tarefa)}".rstrip()
