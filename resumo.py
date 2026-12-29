"""O resumo do dia: um aviso, uma vez por dia, com o que há para fazer.

O celular recebe os dos próximos dias de uma vez. Assim, o aviso toca mesmo com o
notebook desligado.
"""

import contextlib
import json
import re
from datetime import date, datetime, timedelta

import agenda
import alertas
import clima
import tarefas

HORA_PADRAO = "08:00"
DIAS = 7
VALIDADE_CLIMA = timedelta(hours=3)
LINHAS = 10
HORA_DA_CHUVA = "07:00"
DEVE_CHOVER = 60  # % de chance
ANTES_DO_COMPROMISSO = 30  # minutos
MAIS_COMPROMISSOS = 20  # quantos o celular marca de uma vez


def criar_tabela(banco):
    """Cria a tabela de ajustes, se ela ainda não existir."""
    banco.execute(
        "CREATE TABLE IF NOT EXISTS ajustes (nome TEXT PRIMARY KEY, valor TEXT)"
    )


def ler_ajuste(banco, nome, padrao=None):
    """Devolve um ajuste guardado. Sem ele, devolve o padrão."""
    consulta = "SELECT valor FROM ajustes WHERE nome = ?"
    ajuste = banco.execute(consulta, (nome,)).fetchone()
    return ajuste[0] if ajuste else padrao


def guardar_ajuste(banco, nome, valor):
    with banco:
        banco.execute("INSERT OR REPLACE INTO ajustes VALUES (?, ?)", (nome, valor))


def horario(banco):
    """Devolve a hora do resumo, ou None se ele estiver desligado."""
    return ler_ajuste(banco, "resumo", HORA_PADRAO)


def definir(banco, hora):
    """Muda a hora do resumo. None desliga. Devolve uma frase com o resultado."""
    guardar_ajuste(banco, "resumo", hora)
    if hora is None:
        return "O resumo do dia está desligado."
    return f"O resumo do dia vai chegar às {hora}."


def falar_sozinho(banco, ligar):
    """Liga ou desliga a leitura do resumo em voz alta, no notebook."""
    guardar_ajuste(banco, "resumo_falado", "sim" if ligar else None)
    if not ligar:
        return "O resumo do dia não será mais lido em voz alta."
    hora = horario(banco)
    if hora is None:
        return "Vou ler o resumo em voz alta, mas ele está desligado. Escreva: resumo 08:00"
    return f"O notebook vai ler o resumo em voz alta às {hora}, se o Ultron estiver aberto."


def definir_cidade(banco, cidade):
    """Guarda a cidade do clima que entra no resumo. None tira o clima."""
    if cidade is None:
        guardar_ajuste(banco, "cidade", None)
        guardar_ajuste(banco, "clima", None)
        return "O resumo do dia não mostra mais o clima."
    try:
        onde = atualizar_clima(banco, cidade)
    except clima.ErroClima as erro:
        return f"Nada foi salvo. {erro}"
    guardar_ajuste(banco, "cidade", cidade)
    return f"O resumo do dia agora mostra o clima de {onde}."


def atualizar_clima(banco, cidade):
    """Consulta o clima da semana, para o celular ter o dos próximos dias também."""
    onde, _, semana = clima.consultar(cidade)
    dias = {dia.isoformat(): texto for dia, texto in semana.items()}
    guardado = {"quando": datetime.now().isoformat(), "dias": dias}
    guardar_ajuste(banco, "clima", json.dumps(guardado))
    return onde


def clima_se_preciso(banco):
    """Consulta de novo o clima da sua cidade, se o guardado já for antigo."""
    cidade = ler_ajuste(banco, "cidade")
    if cidade is None:
        return
    guardado = json.loads(ler_ajuste(banco, "clima") or '{"quando": "2000-01-01"}')
    if datetime.now() - datetime.fromisoformat(guardado["quando"]) > VALIDADE_CLIMA:
        # Sem internet, continua valendo o que já tinha sido lido.
        with contextlib.suppress(clima.ErroClima):
            atualizar_clima(banco, cidade)


def bom_dia(banco):
    """Conta como está o seu dia, para ler ou ouvir."""
    if agenda.ligada():
        with contextlib.suppress(agenda.ErroAgenda):
            agenda.compromissos(date.today(), date.today())
    hora = datetime.now().hour
    ola = (
        "Bom dia" if 4 <= hora < 12 else "Boa tarde" if 12 <= hora < 18 else "Boa noite"
    )
    return f"{ola}.\n{do_dia(banco, date.today()) or 'Nada para hoje.'}"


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
    guardado = json.loads(ler_ajuste(banco, "clima") or "{}").get("dias", {})
    if tempo := guardado.get(dia.isoformat()):
        linhas.insert(0, f"Tempo: {tempo}")
    return "\n".join(linhas)


def automacao(banco, nome):
    """Diz se você ligou esta automação. A lista delas está em automacoes.py."""
    return ler_ajuste(banco, f"automacao {nome}") is not None


def avisos_de_chuva(banco):
    """Um aviso de manhã em cada dia em que deve chover."""
    if not automacao(banco, "chuva"):
        return []
    inicio = datetime.now() - timedelta(hours=1)
    dias = json.loads(ler_ajuste(banco, "clima") or "{}").get("dias", {})
    lista = []
    for dia, texto in sorted(dias.items()):
        chance = re.search(r"(\d+)% de chance", texto)
        if (
            chance
            and int(chance[1]) >= DEVE_CHOVER
            and tarefas.momento(dia, HORA_DA_CHUVA) >= inicio
        ):
            lista.append(
                {
                    # Cada aviso tem um número só dele, sempre o mesmo e abaixo de zero.
                    "numero": -(90_000_000 + dias_ate(dia)),
                    "titulo": "Leve o guarda-chuva",
                    "texto": texto,
                    "quando": f"{dia}T{HORA_DA_CHUVA}",
                    "marcado": True,
                }
            )
    return lista


def avisos_da_agenda(banco):
    """Um aviso antes de cada compromisso com hora."""
    if not automacao(banco, "compromissos"):
        return []
    hoje = date.today()
    juntos = {}
    for dia, hora, titulo in agenda.guardados(hoje, hoje + timedelta(days=DIAS)):
        if hora and tarefas.momento(dia, hora) > datetime.now():
            juntos.setdefault((dia.isoformat(), hora), []).append(titulo)
    lista = []
    for (dia, hora), titulos in list(juntos.items())[:MAIS_COMPROMISSOS]:
        quando = tarefas.momento(dia, hora) - timedelta(minutes=ANTES_DO_COMPROMISSO)
        minutos = dias_ate(dia) * 1440 + int(hora[:2]) * 60 + int(hora[3:])
        lista.append(
            {
                "numero": -(100_000_000 + minutos),
                "titulo": f"Compromisso às {hora}",
                "texto": "\n".join(titulos),
                "quando": quando.isoformat(timespec="minutes"),
                "marcado": True,
            }
        )
    return lista


def dias_ate(dia):
    return (date.fromisoformat(dia) - date(2020, 1, 1)).days


def com_lembretes(banco):
    """Junta os resumos, os alertas e os lembretes das tarefas, para o celular marcar."""
    resumos = avisos(banco)
    dias = {um["quando"][:10] for um in resumos}
    # O que não tem hora já está no resumo do dia: não precisa de outro aviso.
    return (
        resumos
        + alertas.proximos(banco)
        + avisos_de_chuva(banco)
        + avisos_da_agenda(banco)
        + [
            um
            for um in tarefas.lembretes(banco)
            if um["marcado"] or um["quando"][:10] not in dias
        ]
    )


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
