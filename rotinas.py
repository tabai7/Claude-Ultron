"""Rotinas, ou modos: um nome que faz várias coisas de uma vez, na hora que você quiser.

Uma rotina abre sites e programas e também pode mudar o som, ligar um timer, contar o seu
dia em voz alta ou bloquear o notebook. Com horário, começa sozinha.
"""

import json
import re
from datetime import date, datetime, timedelta

import alertas
import atalhos
import locutor
import notebook
import resumo
import som
import tarefas

LIMITE = 6  # abrir muita coisa junta pesa em um notebook com pouca memória
LIMITE_ITENS = 10
ATRASO = timedelta(minutes=15)  # depois disso, a rotina fica para o próximo dia
ACOES = "som 0 a 100, timer e os minutos, bom dia, bloquear, suspender, desligar ou reiniciar"
# Estas ações têm um minuto para você desistir. Se o notebook estava suspenso na hora
# delas, não acontecem depois, quando você já voltou a usar.
ENERGIA = ("suspender", "desligar", "reiniciar")
ATRASO_ENERGIA = timedelta(minutes=2)

# Os dias são guardados como números, em que segunda é 0, ou como uma data, se for só uma vez.
UTEIS, FIM_DE_SEMANA, TODOS = "01234", "56", "0123456"
UMA_VEZ = "uma vez"
NOMES_DOS_DIAS = {
    UTEIS: "dias úteis",
    FIM_DE_SEMANA: "fim de semana",
    TODOS: "todos os dias",
    UMA_VEZ: "uma vez",
}


def criar_tabela(banco):
    """Cria a tabela de rotinas, se ela ainda não existir."""
    banco.execute(
        "CREATE TABLE IF NOT EXISTS rotinas (nome TEXT PRIMARY KEY, itens TEXT, "
        "hora TEXT, dias TEXT, ultima TEXT)"
    )
    # Bancos criados em etapas anteriores ainda não têm estas colunas.
    existentes = [coluna[1] for coluna in banco.execute("PRAGMA table_info(rotinas)")]
    for coluna in ("hora", "dias", "ultima"):
        if coluna not in existentes:
            banco.execute(f"ALTER TABLE rotinas ADD COLUMN {coluna} TEXT")


def listar(banco):
    """Devolve o nome e os itens de cada rotina."""
    consulta = "SELECT nome, itens FROM rotinas ORDER BY nome"
    return [(nome, json.loads(itens)) for nome, itens in banco.execute(consulta)]


def descrever(banco):
    """Monta a lista das rotinas, com os itens e o horário de cada uma."""
    horarios = {
        nome: f" (sozinha às {hora}, {nome_dos_dias(dias)})"
        for nome, hora, dias in marcadas(banco)
    }
    return [
        f"{nome}: {', '.join(itens)}{horarios.get(nome, '')}"
        for nome, itens in listar(banco)
    ]


# --- O que cabe em uma rotina ---


def ler_acao(item):
    """Entende um item que não abre nada. Devolve o tipo e o valor, ou None."""
    texto = atalhos.sem_acentos(item)
    if texto in ("bom dia", "bloquear", *ENERGIA):
        return texto, None
    nome, _, valor = texto.partition(" ")
    minutos = re.fullmatch(r"(\d{1,4})( min| minutos?)?", valor)
    if nome == "timer" and minutos and 0 < int(minutos[1]) <= alertas.MAIOR_TIMER:
        return nome, int(minutos[1])
    if nome == "som" and (pedido := som.ler(valor)):
        return nome, pedido
    return None


def problema(nome, itens):
    """Diz por que a rotina não pode ser guardada, ou devolve um texto vazio."""
    if not re.fullmatch(r"\w[\w \-]{0,29}", nome):
        return "Use só letras, números e espaços no nome da rotina."
    abrem = [item for item in itens if not ler_acao(item)]
    if not 0 < len(itens) <= LIMITE_ITENS or len(abrem) > LIMITE:
        return f"Uma rotina abre até {LIMITE} coisas e tem de 1 a {LIMITE_ITENS} itens."
    for item in abrem:
        if item.lower() not in atalhos.nomes() and not atalhos.site_valido(item):
            return (
                f"Não conheço o item {item}. Use um endereço com https://, um destes: "
                f"{', '.join(atalhos.nomes())}; ou uma ação: {ACOES}."
            )
    return ""


def guardar(banco, nome, itens):
    """Cria a rotina, ou troca os itens dela, e devolve uma frase com o resultado."""
    if motivo := problema(nome, itens):
        return f"Nada foi salvo. {motivo}"
    with banco:
        # Trocar os itens não mexe no horário.
        banco.execute(
            "INSERT INTO rotinas (nome, itens) VALUES (?, ?) "
            "ON CONFLICT (nome) DO UPDATE SET itens = excluded.itens",
            (atalhos.sem_acentos(nome), json.dumps(itens)),
        )
    return f"Rotina {nome} guardada: {', '.join(itens)}"


def apagar(banco, nome):
    """Apaga a rotina de vez. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "DELETE FROM rotinas WHERE nome = ?", (atalhos.sem_acentos(nome),)
        )
    return cursor.rowcount > 0


def abrir(banco, nome):
    """Faz tudo o que há na rotina e devolve uma frase com o resultado."""
    todas = dict(listar(banco))
    itens = todas.get(atalhos.sem_acentos(nome))
    if itens is None:
        return f"Não tenho a rotina {nome}. Rotinas: {', '.join(todas) or 'nenhuma'}"
    return "\n".join(fazer(banco, item) for item in itens)


def fazer(banco, item):
    acao = ler_acao(item)
    if acao is None:
        if item.lower() in atalhos.nomes():
            return atalhos.abrir(item)
        return atalhos.abrir_site(item)
    tipo, valor = acao
    if tipo == "timer":
        return alertas.timer(banco, valor)
    if tipo == "som":
        return som.executar(*valor)
    if tipo == "bloquear":
        return notebook.energia("bloquear")
    if tipo in ENERGIA:
        texto = notebook.energia(tipo, notebook.ESPERA_DESLIGAR)
        alertas.criar(banco, datetime.now(), f"Rotina: {tipo} o notebook", texto)
        return texto
    texto = resumo.bom_dia(banco)
    locutor.falar(banco, texto)
    return texto


# --- Horários ---


def ler_dias(texto):
    """Transforma "dias úteis" ou "segunda e quarta" em "02". Devolve None se não der."""
    texto = re.sub(
        r"\b(de|nos?|nas?|aos?|as|os|e)\b|-feira|,", " ", atalhos.sem_acentos(texto)
    )
    texto = " ".join(texto.split())
    if texto in ("", "todo dia", "todos dias", "diaria", "diariamente"):
        return TODOS
    if texto in ("dia util", "dias uteis", "todo dia util", "todos dias uteis"):
        return UTEIS
    if texto in ("fim semana", "fins semana", "todo fim semana"):
        return FIM_DE_SEMANA
    if texto in (UMA_VEZ, "so uma vez"):
        return UMA_VEZ
    if texto in ("hoje", "so hoje", "amanha", "so amanha"):
        return (date.today() + timedelta(days="amanha" in texto)).isoformat()
    nomes = [atalhos.sem_acentos(dia) for dia in tarefas.DIAS]
    dias = set()
    for palavra in texto.split():
        if palavra in ("toda", "todo", "todas", "todos"):
            continue
        singular = palavra.removesuffix("s")
        if singular not in nomes:
            return None
        dias.add(str(nomes.index(singular)))
    return "".join(sorted(dias)) or None


def nome_dos_dias(dias):
    if "-" in dias:
        return f"só em {date.fromisoformat(dias):%d/%m}"
    return NOMES_DOS_DIAS.get(dias) or ", ".join(tarefas.DIAS[int(um)] for um in dias)


def marcadas(banco):
    """Devolve o nome, a hora e os dias das rotinas que começam sozinhas."""
    return banco.execute(
        "SELECT nome, hora, dias FROM rotinas WHERE hora IS NOT NULL"
    ).fetchall()


def desliga(banco, nome):
    """Diz se a rotina suspende, desliga ou reinicia o notebook."""
    itens = dict(listar(banco)).get(nome, [])
    return any(atalhos.sem_acentos(item) in ENERGIA for item in itens)


def so_energia(banco, nome):
    """Diz se não vale a pena acordar o notebook para esta rotina."""
    itens = dict(listar(banco)).get(nome, [])
    return all(atalhos.sem_acentos(item) in (*ENERGIA, "bloquear") for item in itens)


def ja_passou(hora, dias):
    """Diz se o pedido era só para hoje, em uma hora que já foi."""
    agora = datetime.now()
    return bool(hora) and dias == f"{agora:%Y-%m-%d}" and hora <= f"{agora:%H:%M}"


def marcar(banco, nome, hora, dias=TODOS):
    """Faz a rotina começar sozinha, ou deixa de fazer isso se "hora" for None."""
    chave = atalhos.sem_acentos(nome)
    if chave not in dict(listar(banco)):
        return f"Não tenho a rotina {nome}."
    agora = datetime.now()
    hoje = f"{agora:%Y-%m-%d}"
    passou = hora is not None and hora <= f"{agora:%H:%M}"
    if ja_passou(hora, dias):
        return f"Nada mudou: hoje já passou das {hora}."
    if hora and dias == UMA_VEZ:
        dias = (agora + timedelta(days=passou)).date().isoformat()
    # Se a hora de hoje já passou, a primeira vez é no próximo dia.
    ultima = hoje if passou else None
    with banco:
        banco.execute(
            "UPDATE rotinas SET hora = ?, dias = ?, ultima = ? WHERE nome = ?",
            (hora, dias if hora else None, ultima, chave),
        )
    if hora is None:
        return f"A rotina {nome} não começa mais sozinha."
    return (
        f"A rotina {nome} vai começar sozinha às {hora}, {nome_dos_dias(dias)}. "
        "O Ultron precisa estar aberto no notebook. Para ele cuidar disso, escreva: "
        "sem limites"
    )


def na_hora(banco, agora):
    """Devolve as rotinas que devem começar agora e anota que elas já começaram."""
    hoje = f"{agora:%Y-%m-%d}"
    consulta = (
        "SELECT nome, hora FROM rotinas WHERE hora IS NOT NULL "
        "AND (dias = ? OR dias NOT LIKE '%-%' AND instr(dias, ?)) AND ultima IS NOT ?"
    )
    prontas = [
        nome
        for nome, hora in banco.execute(consulta, (hoje, str(agora.weekday()), hoje))
        if timedelta(0)
        <= agora - tarefas.momento(hoje, hora)
        <= (ATRASO_ENERGIA if desliga(banco, nome) else ATRASO)
    ]
    with banco:
        for nome in prontas:
            banco.execute("UPDATE rotinas SET ultima = ? WHERE nome = ?", (hoje, nome))
        # As de uma vez só perdem o horário depois de começar ou de o dia passar.
        banco.execute(
            "UPDATE rotinas SET hora = NULL, dias = NULL "
            "WHERE dias LIKE '%-%' AND (dias < ? OR dias = ultima)",
            (hoje,),
        )
    return prontas
