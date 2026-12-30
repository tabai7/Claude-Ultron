"""Entende datas e horários falados, como "amanhã às 15h", sem usar o Gemini.

Só aceita o que tem um sentido só. "Próxima sexta", por exemplo, pode ser esta ou a
outra: nesses casos, devolve None e a pergunta fica para o Gemini.

Os textos chegam aqui sem acentos e em letras minúsculas.
"""

import re
from datetime import date, datetime, timedelta

import tarefas

SEMANA = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
MESES = (
    "janeiro",
    "fevereiro",
    "marco",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3}
QUANTOS = rf"\d{{1,3}}|{'|'.join(NUMEROS)}"

DIA = (
    "hoje|amanha|depois de amanha"
    rf"|(?:{'|'.join(SEMANA)})(?:[- ]feira)?"
    rf"|dia \d{{1,2}}|(?:dia )?\d{{1,2}} de (?:{'|'.join(MESES)})(?: de \d{{4}})?"
    r"|(?:dia )?\d{1,2}/\d{1,2}(?:/\d{4})?"
    rf"|(?:daqui a|em) (?:{QUANTOS}) (?:dias?|semanas?)"
)
HORA = (
    r"\d{1,2}(?::\d\d|h\d\d|h)|\d{1,2}(?::\d\d|h\d\d|h)? da (?:manha|tarde|noite)"
    r"|meio[- ]dia"
)
DAQUI_A_POUCO = rf"(?:daqui a|em) (?:{QUANTOS}) ?(?:min|minutos?|h|horas?)"
QUANDO = (
    rf"(?:(?:n[ao]|em|para|pra) )?(?P<dia>{DIA})(?:,? (?:as|ao) (?P<hora>{HORA}))?"
    rf"|(?:as|ao) (?P<so_hora>{HORA})"
    rf"|(?P<pouco>{DAQUI_A_POUCO})"
)
SO_QUANDO = re.compile(QUANDO)
NO_FIM = re.compile(rf"(?P<texto>.+?),? (?:{QUANDO})")
NO_COMECO = re.compile(rf"(?:{QUANDO}),? (?P<texto>.+)")


def quantos(texto):
    return NUMEROS.get(texto) or int(texto)


def montar(ano, mes, dia):
    """Devolve a data, ou None se ela não existir ou estiver longe demais."""
    try:
        data = date(ano, mes, dia)
    except ValueError:
        return None
    return data if ano in tarefas.ANOS else None


def sem_ano(mes, dia, hoje):
    """Uma data sem ano é a próxima: neste ano ou, se já passou, no outro."""
    data = montar(hoje.year, mes, dia)
    return data if data and data >= hoje else montar(hoje.year + 1, mes, dia)


def ler_dia(texto, hoje=None):
    """Transforma "amanha" ou "15 de marco" em data. Devolve None se não der."""
    hoje = hoje or date.today()
    fixos = {"hoje": 0, "amanha": 1, "depois de amanha": 2}
    if texto in fixos:
        return hoje + timedelta(days=fixos[texto])
    nome = re.sub(r"[- ]feira$", "", texto)
    if nome in SEMANA:
        # "Sexta", dito em uma sexta, pode ser hoje ou daqui a uma semana.
        faltam = (SEMANA.index(nome) - hoje.weekday()) % 7
        return hoje + timedelta(days=faltam) if faltam else None
    if partes := re.fullmatch(
        rf"(?:daqui a|em) ({QUANTOS}) (dia|semana)s?", texto, re.ASCII
    ):
        vezes = 7 if partes[2] == "semana" else 1
        return hoje + timedelta(days=quantos(partes[1]) * vezes)
    texto = texto.removeprefix("dia ")
    if re.fullmatch(r"\d{1,2}", texto, re.ASCII):
        return proximo_dia(int(texto), hoje)
    if partes := re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", texto, re.ASCII):
        dia, mes, ano = int(partes[1]), int(partes[2]), partes[3]
    elif partes := re.fullmatch(
        rf"(\d{{1,2}}) de ({'|'.join(MESES)})(?: de (\d{{4}}))?", texto, re.ASCII
    ):
        dia, mes, ano = int(partes[1]), MESES.index(partes[2]) + 1, partes[3]
    else:
        return None
    return montar(int(ano), mes, dia) if ano else sem_ano(mes, dia, hoje)


def proximo_dia(dia, hoje):
    """O próximo "dia 31" pula os meses que não têm esse dia."""
    if not 1 <= dia <= 31:
        return None
    data = hoje
    while data.day != dia:
        data += timedelta(days=1)
    return data


def ler_hora(texto):
    """Transforma "8 da noite" em "20:00". Devolve None se não der."""
    if re.fullmatch(r"meio[- ]dia", texto):
        return "12:00"
    escrita, _, parte = texto.partition(" da ")
    if escrita.isdecimal():
        escrita += "h"
    hora = tarefas.ler_hora(escrita)
    if hora is None:
        return None
    numero = int(hora[:2])
    if parte:
        faixas = {"manha": range(1, 12), "tarde": range(1, 7), "noite": range(6, 12)}
        if numero in faixas[parte]:
            numero += 0 if parte == "manha" else 12
        elif parte == "manha" or numero not in range(12 + (parte == "noite"), 24):
            return None  # "12 da noite" e "15 da manhã" precisam de uma pergunta
    elif numero == 0:
        return None  # a meia-noite de um dia é o fim dele: o Gemini confirma
    return f"{numero:02}{hora[2:]}"


def interpretar(partes, agora=None):
    """Devolve a data e a hora do que foi achado, ou None se algo não servir."""
    agora = agora or datetime.now()
    if partes["pouco"]:
        numero, unidade = re.fullmatch(
            rf"(?:daqui a|em) ({QUANTOS}) ?(m|h)\w*", partes["pouco"]
        ).groups()
        minutos = quantos(numero) * (60 if unidade == "h" else 1)
        # O aviso toca no minuto cheio: arredonda para cima, para não tocar antes.
        quando = agora + timedelta(minutes=minutos, seconds=59)
        return quando.date(), f"{quando:%H:%M}"
    if partes["so_hora"]:
        hora = ler_hora(partes["so_hora"])
        if hora is None:
            return None
        passou = hora <= f"{agora:%H:%M}"
        return agora.date() + timedelta(days=passou), hora
    dia = ler_dia(partes["dia"], agora.date())
    hora = ler_hora(partes["hora"]) if partes["hora"] else None
    if dia is None or (partes["hora"] and hora is None):
        return None
    return dia, hora


def ler(simples, agora=None):
    """Lê um texto que é só uma data, como "sexta as 15h"."""
    partes = SO_QUANDO.fullmatch(simples)
    return interpretar(partes, agora) if partes else None


def separar(simples, agora=None):
    """Separa "pagar a luz amanha as 15h" no texto, na data e na hora.

    Devolve o começo e o fim do texto, a data e a hora, ou None se não houver data.
    """
    for forma in (NO_FIM, NO_COMECO):
        if (partes := forma.fullmatch(simples)) and (
            achado := interpretar(partes, agora)
        ):
            return *partes.span("texto"), *achado
    return None
