"""Lê os compromissos da sua agenda. Este arquivo só consulta: nunca muda nada.

Usa o "endereço secreto no formato iCal" do Google Agenda, que só permite leitura. Quem
tem esse endereço vê a sua agenda: por isso, ele fica no .env e nunca vai para o Gemini.
"""

import os
import re
import threading
import time
from datetime import date, datetime, timedelta

import httpx2

DIAS = 60  # até quantos dias à frente o Ultron enxerga
VALIDADE = 600  # segundos até buscar de novo
TAMANHO_MAXIMO = 20 * 1024 * 1024


class ErroAgenda(Exception):
    """A agenda não pôde ser lida. O texto explica o motivo ao usuário."""


class Guardada:
    """A última leitura da agenda. Fica só na memória do programa."""

    lista = ()
    quando = None
    trava = threading.Lock()


def ligada():
    """Diz se o endereço da agenda foi colocado no .env."""
    return bool(os.getenv("AGENDA_GOOGLE"))


def baixar():
    """Baixa a agenda. Nenhuma mensagem de erro mostra o endereço, que é secreto."""
    endereco = os.getenv("AGENDA_GOOGLE", "").strip()
    if not endereco.startswith("https://"):
        raise ErroAgenda("O AGENDA_GOOGLE, no .env, precisa começar com https://")
    try:
        resposta = httpx2.get(endereco, follow_redirects=True, timeout=30)
    except (httpx2.HTTPError, httpx2.InvalidURL):
        raise ErroAgenda("Não consegui buscar a agenda. Veja a internet.") from None
    if resposta.status_code != 200 or "BEGIN:VCALENDAR" not in resposta.text[:200]:
        raise ErroAgenda(
            "O endereço da agenda não funcionou. Copie de novo o endereço secreto no "
            "formato iCal e coloque em AGENDA_GOOGLE, no .env."
        )
    if len(resposta.content) > TAMANHO_MAXIMO:
        raise ErroAgenda("A agenda é grande demais para este programa.")
    return resposta.text


def sem_antigos(texto, desde):
    """Tira os eventos que já passaram. Ler uma agenda de anos demoraria demais."""

    def manter(evento):
        if re.search(r"^(RRULE|RDATE|RECURRENCE-ID)", evento[0], re.MULTILINE):
            return evento[0]
        datas = re.findall(r"^DT(?:START|END)[^:\n]*:(\d{8})", evento[0], re.MULTILINE)
        return evento[0] if not datas or max(datas) >= f"{desde:%Y%m%d}" else ""

    return re.sub(
        r"^BEGIN:VEVENT.*?^END:VEVENT\r?\n?",
        manter,
        texto,
        flags=re.DOTALL | re.MULTILINE,
    )


def limpar(texto, tamanho=120):
    """Deixa em uma linha só um texto que pode ter sido escrito por outra pessoa."""
    return " ".join(str(texto or "").split())[:tamanho]


def interpretar(texto, hoje):
    """Transforma a agenda em uma lista de (dia, hora, título e lugar), em ordem."""
    # Só são carregadas se a agenda estiver ligada, para não ocupar a memória à toa.
    import icalendar
    import recurring_ical_events

    fim_da_lista = hoje + timedelta(days=DIAS)
    calendario = icalendar.Calendar.from_ical(
        sem_antigos(texto, hoje - timedelta(days=1))
    )
    lista = []
    for evento in recurring_ical_events.of(calendario).between(hoje, fim_da_lista):
        if evento.get("STATUS") == "CANCELLED":
            continue
        inicio, fim = evento.start, evento.end
        if isinstance(inicio, datetime):
            # Passa para o horário deste computador.
            inicio, fim = inicio.astimezone(), fim.astimezone()
            dias, hora = [inicio.date()], f"{inicio:%H:%M}"
        else:
            # Um evento de dia inteiro aparece em cada um dos dias.
            total = max(1, (fim - inicio).days)
            dias, hora = [inicio + timedelta(days=n) for n in range(total)], ""
        titulo = limpar(evento.get("SUMMARY")) or "Compromisso sem nome"
        if lugar := limpar(evento.get("LOCATION")):
            titulo += f" ({lugar})"
        lista += [(dia, hora, titulo) for dia in dias if hoje <= dia < fim_da_lista]
    return sorted(lista)


def renovar():
    """Busca a agenda de novo e guarda na memória."""
    texto = baixar()
    try:
        lista = interpretar(texto, date.today())
    except Exception as erro:  # um evento estranho não pode parar o programa
        raise ErroAgenda("A agenda veio em um formato que não entendi.") from erro
    Guardada.lista, Guardada.quando = lista, time.monotonic()


def compromissos(inicio, fim):
    """Devolve os compromissos do período, buscando de novo se já faz tempo."""
    with Guardada.trava:
        if Guardada.quando is None or time.monotonic() - Guardada.quando > VALIDADE:
            renovar()
    return guardados(inicio, fim)


def guardados(inicio, fim):
    """Devolve os compromissos já lidos, sem usar a internet."""
    return [um for um in Guardada.lista if inicio <= um[0] <= fim]


def formatar(lista):
    """Monta o texto com um dia por bloco."""
    linhas = []
    for dia, hora, titulo in lista:
        cabecalho = f"{dia:%d/%m/%Y}"
        if cabecalho not in linhas:
            linhas.append(cabecalho)
        linhas.append(f"  {hora or 'dia todo'} {titulo}")
    return "\n".join(linhas)
