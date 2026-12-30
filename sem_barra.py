"""Entende os comandos escritos sem a barra: "tarefas", "concluir 1", "abrir youtube".

Só vale o que é claramente um comando. Assim, "tarefa comprar pão" é feita na hora, sem
usar o Gemini, e "a tarefa do pão já foi" continua sendo uma conversa com ele.
"""

import re
from datetime import datetime

import atalhos
import automacoes
import comandos
import conexoes
import datas
import desempenho
import downloads
import gastos
import janelas
import memorias
import notebook
import otimizacao
import permissoes
import rotinas
import som
import tarefas

# Mensagens inteiras que são um comando.
FRASES = {
    "/ajuda": ("ajuda", "comandos", "ver comandos", "lista de comandos"),
    "/tarefas": ("tarefas", "minhas tarefas", "ver tarefas", "lista de tarefas"),
    "/resumo": ("resumo", "resumo do dia", "resumo de hoje", "meu dia"),
    "/agenda": ("agenda", "minha agenda", "ver agenda"),
    "/gastos": ("gastos", "meus gastos", "ver gastos"),
    "/automacoes": ("automacoes", "minhas automacoes", "ver automacoes"),
    "/armazenamento": (
        "armazenamento",
        "ver armazenamento",
        "avaliar armazenamento",
        "avaliar o armazenamento",
        "espaco no disco",
        "avaliar os arquivos",
    ),
    "/abertos": (
        "abertos",
        "programas abertos",
        "janelas abertas",
        "ver programas abertos",
        "o que esta aberto",
        "o que esta aberto?",
        "o que esta aberto no notebook",
        "o que esta aberto no notebook?",
        "quais programas estao abertos",
        "quais programas estao abertos?",
        "quais programas estao abertos no notebook",
        "quais programas estao abertos no notebook?",
    ),
    "/desempenho": (
        "desempenho",
        "ver desempenho",
        "memoria ram",
        "uso da memoria ram",
        "por que o notebook esta lento",
    ),
    "/acelerar": (
        "acelerar",
        "acelerar notebook",
        "acelerar o notebook",
        "acelere o notebook",
        "otimizar memoria ram",
        "otimizar a memoria ram",
        "liberar memoria",
        "liberar memoria ram",
        "deixar o notebook mais rapido",
    ),
    "/otimizar": (
        "otimizar",
        "otimizar notebook",
        "otimizar o notebook",
        "otimize o notebook",
        "limpar notebook",
        "limpar o notebook",
        "liberar espaco",
        "liberar espaco no notebook",
    ),
    "/downloads": (
        "organizar downloads",
        "organizar os downloads",
        "arrumar downloads",
        "arrumar os downloads",
    ),
    "/atalhos": ("atalhos", "meus atalhos"),
    "/rotinas": ("rotinas", "minhas rotinas", "ver rotinas", "modos", "meus modos"),
    "/memorias": ("memorias", "minhas memorias", "ver memorias"),
    "/permissoes": ("permissoes", "minhas permissoes", "ver permissoes"),
    "/conexoes": ("conexoes", "minhas conexoes", "ver conexoes"),
    "/copia": (
        "copia",
        "fazer copia",
        "copia de seguranca",
        "fazer copia de seguranca",
    ),
    "/claude": ("claude", "ligar claude", "ligar o claude", "conectar o claude"),
    "/sem-limites": ("sem limites", "quebrar limites", "quebrar os limites"),
    "/abrir-com-o-windows": ("abrir com o windows", "iniciar com o windows"),
    "/acordar-nas-rotinas": ("acordar nas rotinas",),
}
# As mesmas frases com "não" na frente desligam.
DESLIGAM = ("/abrir-com-o-windows", "/acordar-nas-rotinas")
INTEIRAS = {frase: nome for nome, frases in FRASES.items() for frase in frases}

NUMERO = r"(?:(?:a )?(?:tarefa|memoria) )?(\d{1,9})"
COM_NUMERO = re.compile(rf"(concluir|reabrir|apagar|esquecer) {NUMERO}")
ADIAR = re.compile(r"adiar (tudo|todas|\d{1,9}(?:(?:, ?| e | )\d{1,9})*)")
COM_VALOR = re.compile(rf"(prazo|hora|repetir) (?:da )?{NUMERO} (\S+)")

# Em "tarefa comprar pão", o que vem depois é uma ação. Estas palavras mostram que a
# frase fala de outra coisa, ou tem uma data, que só o Gemini sabe calcular.
OUTRA_CONVERSA = re.compile(
    r"\d|\?|\b(hoje|amanha|ontem|dia|dias|semana|mes|ano|segunda|terca|quarta|quinta|"
    r"sexta|sabado|domingo|manha|tarde|noite|meia|meio|hora|horas|todo|toda|todos|todas|"
    r"cada|proxim[oa]|depois|antes|daqui|ate|ja|foi|voce|isso|isto|aquilo|fiz|feita|pronta|nao|"
    r"janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|"
    r"dezembro|natal|pascoa|carnaval|feriado|urgente|repete)\b"
)
# O horário no fim de "modo estudo às 8h dias úteis".
HORARIO = r" (sem hor[aá]rio|[àa]s \d{1,2}(:\d\d|h\d{0,2})(,? [^:\d]+)?)$"
# Jeitos comuns de falar e o comando de cada um.
QUANTO = r"(\d{1,3})(?:%| por cento)?"
SOM = "o (?:volume|som)"
JEITOS = {
    r"(?:abre|abra|abrir) (?:[oa] )?(.+)": r"abrir \1",
    r"(?:fecha|feche|fechar|encerra|encerre|encerrar) (?:[oa] )?(.+)": r"fechar \1",
    rf"(?:aumenta|aumente|aumentar|sobe) {SOM}(?: em {QUANTO})?": r"som mais \1",
    rf"(?:abaixa|abaixe|abaixar|baixa|diminui|diminua) {SOM}(?: em {QUANTO})?": (
        r"som menos \1"
    ),
    rf"(?:(?:coloca|coloque|bota|poe|deixa) {SOM}|volume|som) (?:em|no|para|pra) {QUANTO}": (
        r"som \1"
    ),
    "(?:pausa|pausar|pause) a musica": "som pausar",
    "proxima musica|(?:pula|pular) a musica": "som proxima",
    "volta a musica|musica anterior": "som anterior",
    r"(?:(?:cria|crie|coloca|poe|bota|liga|faz) )?(?:um )?timer (?:de|para|pra) "
    r"(\d{1,4}) ?min(?:utos?)?": r"timer \1",
    "(?:ativa|ative|ativar|liga|ligue|inicia|inicie) o (modo .+)": r"\1",
    "(?:organiza|organize|arruma|arrume) (?:os |a pasta |minha pasta )?downloads": (
        "organizar downloads"
    ),
    "(?:quanto (?:eu )?(?:ja )?gastei|gastos|meus gastos) "
    "(?:de |da |do |no |na |esta |este |essa |esse |nesta |neste |nessa |nesse )?"
    r"(hoje|ontem|semana|mes|mes passado)\??": r"gastos \1",
}
JEITOS = {re.compile(frase): comando for frase, comando in JEITOS.items()}
GENTILEZA = re.compile(r"(,? (por favor|pra mim|para mim|ai|agora))+$")
NO_NOTEBOOK = re.compile(r" (no|do) (notebook|computador|pc)$")
# Por voz, a resposta destes é curta e boa de ouvir. As listas ficam com o Gemini.
FALADOS = (
    "/abrir",
    "/acelerar",
    "/adiar",
    "/concluir",
    "/desligar",
    "/downloads",
    "/fechar",
    "/gasto",
    "/gastos",
    "/ligar",
    "/notebook",
    "/otimizar",
    "/rotina",
    "/som",
    "/tarefa",
    "/timer",
)
MUDAR = [
    "concluir",
    "reabrir",
    "apagar",
    "adiar",
    "mudar",
    "trocar",
    "renomear",
    "repetir",
    "remover",
    "tirar",
]


def limpar(mensagem):
    """Tira o nome do Ultron do começo e a pontuação do fim."""
    texto = re.sub(r"^ultron\s*[,:]?\s+", "", mensagem.strip(), flags=re.IGNORECASE)
    return texto.rstrip(" .!").strip()


def traduzir(mensagem):
    """Troca "aumenta o volume, por favor" por "som mais".

    Devolve também se a frase diz que é no notebook.
    """
    simples = GENTILEZA.sub("", atalhos.sem_acentos(limpar(mensagem)))
    aqui = NO_NOTEBOOK.search(simples) is not None
    simples = GENTILEZA.sub("", NO_NOTEBOOK.sub("", simples))
    for frase, comando in JEITOS.items():
        if partes := frase.fullmatch(simples):
            return partes.expand(comando).strip(), aqui
    return None, aqui


def achar(banco, mensagem):
    """Devolve o comando e o texto dele, ou None se a frase não for um comando claro."""
    texto = limpar(mensagem)
    if "\n" in texto:
        return None
    simples = atalhos.sem_acentos(texto)
    if len(simples) != len(texto):
        return None  # uma letra incomum: as contas abaixo não valeriam
    if simples in INTEIRAS:
        return INTEIRAS[simples], ""
    nome = INTEIRAS.get(simples.removeprefix("nao "))
    if nome in DESLIGAM:
        return nome, "nunca"
    if partes := COM_NUMERO.fullmatch(simples):
        return f"/{partes[1]}", partes[2]
    if partes := re.fullmatch(r"apagar (?:o )?gasto (\d{1,9})", simples):
        return "/apagar-gasto", partes[1]
    if partes := ADIAR.fullmatch(simples):
        return "/adiar", partes[1]
    if simples in ("desfazer downloads", "desfazer os downloads"):
        return "/downloads", "desfazer"
    if simples == "desfazer acelerar":
        return "/acelerar", "desfazer"
    partes = re.fullmatch(r"(nao )?manter (?:o )?(.{3,40})", simples)
    if partes and (nome := desempenho.achar_conhecido(partes[2])):
        return "/nao-manter" if partes[1] else "/manter", nome
    if gastos.ler(texto):
        return "/gasto", texto.partition(" ")[2]
    if partes := COM_VALOR.fullmatch(simples):
        return com_valor(*partes.groups())
    if partes := re.fullmatch(r"(?:a )?minha cidade e (.{2,40})", simples):
        return "/cidade", texto[-len(partes[1]) :]
    # O resto do texto continua como foi escrito, com os acentos.
    nome, _, simples_resto = simples.partition(" ")
    resto = texto[len(nome) :].strip()
    if nome == "cidade:" and resto:
        return "/cidade", resto
    if nome in ("tarefa:", "lembrar:", "memoria:") and resto:
        return "/tarefa" if nome == "tarefa:" else "/lembrar", resto
    if nome == "tarefa" and e_uma_acao(simples_resto):
        return "/tarefa", resto
    if not resto:
        return None
    if nome == "modo":
        nome = "rotina"
    # "Liga o aviso de chuva" vale tanto quanto "ligar chuva".
    nome = {"liga": "ligar", "desliga": "desligar"}.get(nome, nome)
    return com_nome(banco, nome, resto, simples_resto)


# Só o notebook entende estas, por enquanto. O celular conectado a ele também as usa.
FILTRAR = {
    r"(?:minhas |ver )?tarefas (?:de |para |pra )?(hoje|amanha)": None,
    r"(?:minhas |ver )?tarefas (?:da |desta |dessa |para a )?(semana)": None,
    r"(?:minhas |ver )?tarefas (atrasadas|sem prazo)": None,
    r"(?:o que (?:eu )?(?:ja )?(?:fiz|conclui) hoje|tarefas (?:feitas|concluidas) hoje)\??": (
        "feitas hoje"
    ),
}
PROCURAR = re.compile(r"(?:procurar|procura|buscar|busca) (?:a )?tarefas? (.+)")
LIMITE = re.compile(
    r"(?:(?:meu )?limite de gastos|limite do mes)(?:(?: de| e|:)? (nunca|(?:r\$ ?)?"
    r"[\d.,]+(?: reais)?))?"
)
LEMBRAR = re.compile(r"(?:tarefa:? |(?:me )?(?:lembra|lembre) de |me lembrar de )(.+)")
MUDAR_DIA = re.compile(rf"(?:prazo (?:da )?{NUMERO}|adiar {NUMERO} (?:para|pra)) (.+)")
# "Prova de", sem o resto, mostra que a data fazia parte da frase.
INCOMPLETA = re.compile(r"\b(?:d?[aeo]s?|n[ao]s?|em|para|pra|com|que|ou)$")


def com_data(banco, mensagem, voz=False):
    """Entende as frases com data e os filtros. Devolve a resposta, ou None."""
    texto = limpar(mensagem)
    simples = atalhos.sem_acentos(texto)
    if "\n" in texto or len(simples) != len(texto):
        return None
    simples = GENTILEZA.sub("", simples)
    texto = texto[: len(simples)]
    # Por voz, as listas ficam com o Gemini, que as conta em frases.
    for frase, qual in () if voz else FILTRAR.items():
        if partes := re.fullmatch(frase, simples):
            return comandos.listar_tarefas(banco, qual or partes[1])
    if not voz and (partes := PROCURAR.fullmatch(simples)):
        return comandos.procurar_tarefa(banco, partes[1])
    if partes := LIMITE.fullmatch(simples):
        return comandos.limite_gastos(banco, partes[1] or "")
    if partes := MUDAR_DIA.fullmatch(simples):
        numero, quando = int(partes[1] or partes[2]), datas.ler(partes[3])
        if quando is None:
            return None
        dia, hora = quando
        resposta = tarefas.definir_prazo(banco, numero, dia)
        if hora and tarefas.impedimento(tarefas.buscar(banco, numero), numero) == "":
            resposta = tarefas.definir_hora(banco, numero, hora)
        return resposta
    if partes := LEMBRAR.fullmatch(simples):
        return lembrar_com_data(banco, texto[partes.start(1) :], partes[1])
    return None


def lembrar_com_data(banco, texto, simples):
    """Guarda "pagar a luz amanhã às 15h" com a data, se só houver um jeito de ler."""
    achado = datas.separar(simples)
    if achado is None:
        return None
    inicio, fim, dia, hora = achado
    acao = simples[inicio:fim]
    if not e_uma_acao(acao) or INCOMPLETA.search(acao):
        return None
    if hora and tarefas.momento(dia, hora) <= datetime.now():
        return None  # "hoje às 8h", dito às 10h: o Gemini pergunta
    numero = tarefas.adicionar(banco, texto[inicio:fim], dia, hora)
    detalhes = tarefas.detalhes(tarefas.buscar(banco, numero))
    return f"Tarefa {numero} adicionada: {texto[inicio:fim]} ({detalhes})"


def saudacao(mensagem):
    """Devolve "bom dia" ou "boa noite", se a mensagem for só isso."""
    frase = re.sub(r"[,.!]", "", limpar(mensagem))
    frase = atalhos.sem_acentos(frase).removeprefix("/")
    frase = frase.removesuffix(" ultron")
    return frase if frase in ("bom dia", "boa noite") else ""


def com_valor(nome, numero, valor):
    """Confere se o valor serve: "prazo 1 amanhã" fica para o Gemini."""
    serve = {
        "prazo": tarefas.ler_data(valor),
        "hora": tarefas.ler_hora(valor) or valor == "nunca",
        "repetir": valor in (*tarefas.FREQUENCIAS, "nunca"),
    }[nome]
    return (f"/{nome}", f"{numero} {valor}") if serve else None


def e_uma_acao(simples):
    primeira = simples.split(" ")[0]
    return (
        re.fullmatch(r"[a-z]{2,}[aeio]r", primeira) is not None
        and primeira not in MUDAR
        and not OUTRA_CONVERSA.search(simples)
    )


def com_nome(banco, nome, resto, simples):
    """Comandos seguidos de um nome que o Ultron conhece."""
    serve = False
    if nome == "resumo":
        serve = tarefas.ler_hora(simples) or simples in ("nunca", "falado", "mudo")
    elif nome == "abrir":
        serve = simples in [atalhos.sem_acentos(um) for um in atalhos.nomes()]
    elif nome == "fechar":
        # Só o que está mesmo aberto: "fechar a conta" é conversa.
        serve = janelas.aberto(resto)
    elif nome == "rotina":
        minhas = [atalhos.sem_acentos(um) for um, _ in rotinas.listar(banco)]
        antes = re.sub(HORARIO, "", resto, flags=re.IGNORECASE)
        novo, dois_pontos, lista = antes.partition(":")
        itens = [item.strip() for item in lista.split(",") if item.strip()]
        apagar = (
            atalhos.sem_acentos(novo) in minhas and lista.strip().lower() == "nunca"
        )
        # Só cria com itens que podem ser abertos: "rotina de treino: me ajuda" é conversa.
        criar = dois_pontos and not rotinas.problema(novo.strip(), itens)
        serve = atalhos.sem_acentos(antes) in minhas or apagar or criar
    elif nome in ("ligar", "desligar"):
        # "Desligar tudo" pode ser outra coisa: precisa dizer que são as automações.
        serve = simples not in ("tudo", "todas") and automacoes.achar(resto)
    elif nome == "gasto":
        serve = gastos.ler(f"gastei {resto}")
    elif nome == "gastos":
        serve = simples in gastos.PERIODOS
    elif nome == "timer":
        serve = re.fullmatch(r"\d{1,4}( ?min(utos?)?)?", simples)
    elif nome == "som":
        serve = som.ler(resto)
    elif nome == "notebook":
        serve = simples in notebook.ENERGIA
    elif nome == "tempo":
        serve = simples.startswith("em ") and not OUTRA_CONVERSA.search(simples)
    elif nome == "procurar":
        serve = re.match(r"arquivos? \S", simples)
    elif nome == "conectar":
        serve = re.fullmatch(r"\S+ (api|mcp) https?://\S+", simples)
    elif nome == "desconectar":
        serve = simples in [um[0] for um in conexoes.listar(banco)]
    return (f"/{nome}", resto) if serve else None


def cuidado(banco, nome, texto):
    """Diz o que precisa da sua permissão, ou devolve um texto vazio.

    A barra mostra que você quis mesmo dar a ordem. Sem ela, pode ter sido sem querer.
    """
    if nome == "/apagar" and (tarefa := tarefas.buscar(banco, int(texto))):
        return f"apagar a tarefa {texto}: {tarefa[1]}"
    if nome == "/esquecer":
        fatos = dict(memorias.listar(banco))
        return (
            f"apagar a memória {texto}: {fatos[int(texto)]}"
            if int(texto) in fatos
            else ""
        )
    if nome == "/notebook" and atalhos.sem_acentos(texto) != "cancelar":
        return f"{atalhos.sem_acentos(texto)} o notebook"
    if nome == "/desconectar":
        return f"apagar a conexão {texto}"
    if nome == "/rotina" and texto.partition(":")[2].strip().lower() == "nunca":
        return f"apagar a rotina {texto.partition(':')[0]}"
    if nome == "/sem-limites":
        return "abrir com o Windows e acordar o notebook na hora das rotinas"
    if nome in DESLIGAM and texto != "nunca":
        return {
            "/abrir-com-o-windows": "abrir sozinho quando você entrar no Windows",
            "/acordar-nas-rotinas": "acordar o notebook na hora das rotinas",
        }[nome]
    if nome == "/apagar-gasto" and (gasto := gastos.buscar(banco, int(texto))):
        return f"apagar o gasto {texto}: {gastos.dinheiro(gasto[2])}, {gasto[3]}"
    if nome == "/downloads" and not texto:
        return "separar a pasta Downloads em pastas"
    if nome == "/ligar":
        return f"fazer sozinho: {', '.join(automacoes.achar(texto))}"
    if nome == "/claude":
        return "deixar o aplicativo do Claude usar o Ultron neste notebook"
    return ""


def detalhar(nome, texto):
    """O que mostrar embaixo do pedido de permissão."""
    if nome == "/notebook":
        return notebook.CUIDADO.get(texto.lower(), "")
    if nome == "/downloads":
        return f"{downloads.descrever()}\n\nNada é apagado, e dá para desfazer."
    if nome == "/ligar":
        return automacoes.detalhar(automacoes.achar(texto))
    return ""


def executar(banco, mensagem, perguntar, celular=False, voz=False):
    """Faz o comando e devolve a resposta, ou None se a mensagem é para o Gemini."""
    achado = achar(banco, mensagem)
    if achado is None and (feito := com_data(banco, mensagem, voz)):
        return feito
    so_la = ("/abrir", "/timer")
    aqui = False
    if achado is None:
        comando, aqui = traduzir(mensagem)
        achado = achar(banco, comando) if comando else None
        # "Aumenta o volume", dito no celular, pode ser o de lá.
        so_la = ("/abrir", "/timer", "/som")
    # No celular, "abrir youtube" pode ser lá ou no notebook: o Gemini decide. E o timer
    # do relógio de lá toca mais alto.
    if achado is None or (celular and not aqui and achado[0] in so_la):
        return None
    nome, texto = achado
    if voz and nome not in FALADOS:
        return None
    if voz and nome == "/gastos":
        texto = texto or "mes"  # a lista inteira cansaria quem está ouvindo
    if nome == "/acelerar" and not texto:
        return desempenho.acelerar(banco, perguntar)
    if nome == "/fechar":

        def autorizar(acao, detalhes):
            return permissoes.pedir(banco, perguntar, acao, detalhes)

        return janelas.fechar(texto, autorizar) or "Certo. Nada foi feito."
    if nome == "/otimizar":
        return otimizacao.otimizar(banco, perguntar)  # pede uma permissão por grupo
    acao = cuidado(banco, nome, texto)
    if acao and not permissoes.pedir(banco, perguntar, acao, detalhar(nome, texto)):
        return "Certo. Nada foi feito."
    return comandos.COMANDOS[nome](banco, texto)
