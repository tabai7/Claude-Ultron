"""O que o Ultron faz sozinho, se você ligar, e o "boa noite".

Tudo começa desligado. A chuva e os compromissos são calculados em resumo.py, porque o
celular também precisa deles. O resto acontece em vigia.py, com a janela aberta.
"""

import re
import sys
from datetime import datetime, timedelta

import agenda
import atalhos
import desempenho
import inicio
import notebook
import permissoes
import resumo
import tarefas

LISTA = {
    "chuva": f"às {resumo.HORA_DA_CHUVA}, avisa nos dias em que deve chover",
    "compromissos": f"avisa {resumo.ANTES_DO_COMPROMISSO} minutos antes de cada "
    "compromisso da agenda",
    "pausas": "depois de 1 hora seguida no notebook, fala para você descansar",
    "downloads": "uma vez por dia, separa em pastas o que está há mais de um dia em "
    "Downloads",
    "notebook esquecido": "à noite, com o notebook parado há 1 hora, pergunta no celular "
    "se pode suspender",
    "otimização": "uma vez por semana, avalia os seus arquivos e o disco, limpa a sobra "
    "temporária dos programas e conta o que é importante",
    "partida leve": "cada vez que o notebook liga, fecha programas em segundo plano que "
    "ocupam memória e limpa a sobra temporária",
    "bateria cheia": "avisa quando a bateria do notebook termina de carregar",
}
TODAS = ("tudo", "todas", "todas as automacoes", "as automacoes", "automacoes")
ENFEITE = re.compile(r"^(o |a |os |as |avisos? (de |da |do )?)+")
OUTROS_NOMES = {
    "otimizacao ao ligar": "partida leve",
    "otimizar ao ligar": "partida leve",
}
NOVO_DIA = timedelta(hours=5)  # até as 5 da manhã, "hoje" ainda é o dia anterior
ESPERA_BOA_NOITE = 30  # segundos até suspender
SUSPENDE = sys.platform == "win32"


def achar(nome):
    """Devolve as automações com este nome, ou uma lista vazia."""
    nome = atalhos.sem_acentos(nome)
    if nome in TODAS:
        return list(LISTA)
    nome = ENFEITE.sub("", nome).removesuffix(" semanal").removesuffix(" da semana")
    nome = OUTROS_NOMES.get(nome, nome)
    nomes = {um: atalhos.sem_acentos(um) for um in LISTA}
    return [um for um, puro in nomes.items() if nome in (puro, puro.removesuffix("s"))]


def detalhar(nomes):
    """O que cada uma faz, para o pedido de permissão."""
    linhas = [f"{um}: {LISTA[um]}" for um in nomes]
    if "partida leve" in nomes:
        linhas.append(
            "\nA partida leve só fecha estes, e só se não tiverem janela aberta: "
            f"{', '.join(desempenho.CONHECIDOS)}. Para poupar um: manter spotify"
        )
    return "\n".join(linhas)


def falta(nome):
    """Diz o que ainda falta para a automação funcionar, ou devolve um texto vazio."""
    if nome == "compromissos" and not agenda.ligada():
        return "Falta ligar a agenda: veja Google Agenda no README.md."
    if nome == "partida leve" and not inicio.abre_com_o_windows():
        return "Falta o Ultron abrir ao ligar. Escreva: abrir com o windows"
    return ""


def descrever(banco):
    linhas = []
    for nome, texto in LISTA.items():
        ligada = resumo.automacao(banco, nome)
        linhas.append(f"[{'ligada' if ligada else 'desligada'}] {nome}: {texto}")
        if ligada and (problema := problemas(banco, nome)):
            linhas.append(f"  {problema}")
    return "\n".join(
        [
            *linhas,
            "",
            "Para mudar: ligar pausas, desligar pausas ou ligar todas as automações.",
        ]
    )


def problemas(banco, nome):
    if nome == "chuva" and resumo.ler_ajuste(banco, "cidade") is None:
        return "Falta a sua cidade. Escreva, por exemplo: minha cidade é Recife"
    return falta(nome)


def ligar(banco, nome, sim=True):
    """Liga ou desliga e devolve uma frase com o resultado."""
    nomes = achar(nome)
    if not nomes:
        return f"Não conheço essa automação. Use uma destas: {', '.join(LISTA)}."
    for um in nomes:
        resumo.guardar_ajuste(banco, f"automacao {um}", "sim" if sim else None)
    if not sim:
        return f"Desligado: {', '.join(nomes)}."
    avisos = [problema for um in nomes if (problema := problemas(banco, um))]
    return "\n".join(
        [f"Ligado: {um}. Ele {LISTA[um]}." for um in nomes]
        if len(nomes) == 1
        else [f"Ligado: {', '.join(nomes)}."]
    ) + "".join(f"\n{aviso}" for aviso in avisos)


# --- Boa noite ---


def noite_de(agora=None):
    """O dia que está acabando. Depois da meia-noite, ainda é o de ontem."""
    return ((agora or datetime.now()) - NOVO_DIA).date()


def pendentes(banco, agora=None):
    """O que era para hoje ou antes e não foi feito. As repetidas já têm outra vez."""
    agora = agora or datetime.now()
    dia = noite_de(agora).isoformat()
    return [
        tarefa
        for tarefa in tarefas.listar(banco, concluidas=0)
        if tarefa[3]
        and tarefa[3] <= dia
        and not tarefa[4]
        and not (tarefa[5] and tarefas.momento(tarefa[3], tarefa[5]) > agora)
    ]


def adiar(banco, numeros, agora=None):
    """Passa tarefas para amanhã. Uma lista vazia quer dizer todas as pendentes."""
    # À noite ou de madrugada, amanhã é o dia depois do que está acabando.
    amanha = noite_de(agora) + timedelta(days=1)
    numeros = numeros or [tarefa[0] for tarefa in pendentes(banco, agora)]
    if not numeros:
        return "Nada ficou pendente."
    linhas, feitas = [], []
    for numero in dict.fromkeys(numeros):
        tarefa = tarefas.buscar(banco, numero)
        if motivo := tarefas.impedimento(tarefa, numero):
            linhas.append(motivo)
        elif tarefa[4]:
            linhas.append(f"A tarefa {numero} se repete, então não mudei o dia dela.")
        else:
            tarefas.definir_prazo(banco, numero, amanha)
            feitas.append(tarefa[1])
    if feitas:
        dia = tarefas.DIAS[amanha.weekday()]
        linhas.insert(0, f"Para {dia}, {amanha:%d/%m}: {'; '.join(feitas)}.")
    return "\n".join(linhas)


def boa_noite(banco, perguntar, agora=None):
    """Fecha o dia: o que ficou, o que vem amanhã e, se você quiser, suspende."""
    amanha = noite_de(agora) + timedelta(days=1)
    linhas = ["Boa noite."]
    if lista := pendentes(banco, agora):
        nomes = "\n".join(f"{tarefa[0]}. {tarefa[1]}" for tarefa in lista)
        dica = (
            f"{nomes}\n\nPara passar só algumas, recuse e escreva: adiar {lista[0][0]}"
        )
        if permissoes.pedir(
            banco, perguntar, "passar para amanhã o que ficou pendente", dica
        ):
            linhas.append(adiar(banco, [], agora))
        else:
            linhas.append(f"Ficou pendente: {'; '.join(um[1] for um in lista)}.")
    linhas.append(f"Amanhã:\n{resumo.do_dia(banco, amanha) or 'Nada marcado.'}")
    if SUSPENDE and permissoes.pedir(
        banco,
        perguntar,
        "suspender o notebook",
        f"Ele suspende {ESPERA_BOA_NOITE} segundos depois, sem fechar nada. O celular "
        "fica sem o notebook até você ligar de novo.",
    ):
        linhas.append(notebook.energia("suspender", ESPERA_BOA_NOITE))
    return "\n".join(linhas)
