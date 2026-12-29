"""Prepara o que o aplicativo do celular deve fazer. Quem executa é o próprio celular.

Nada aqui liga ou envia mensagens sozinho: o celular abre a tela já preenchida, e quem
toca no botão final é você.
"""

import re

import atalhos
import tarefas

ACOES = (
    "alarme", "timer", "lanterna", "ligar", "whatsapp", "mapa", "aplicativo", "volume",
    "som", "nao_perturbe", "brilho", "girar_tela", "tela_acesa", "musica", "bateria",
    "configuracao", "mensagens", "notificacoes", "foto",
)  # fmt: skip
CANAIS = {
    "midia": "da mídia",
    "toque": "do toque",
    "notificacao": "das notificações",
    "alarme": "do alarme",
    "ligacao": "das ligações",
}
OUTROS_NOMES = {
    "": "midia",
    "musica": "midia",
    "celular": "midia",
    "chamada": "ligacao",
    "notificacoes": "notificacao",
    "ligacoes": "ligacao",
}
CONFIGURACOES = (
    "wi-fi", "internet", "bluetooth", "localizacao", "aviao", "som", "tela", "bateria",
    "aplicativos", "armazenamento", "data e hora", "acessibilidade", "seguranca",
    "idioma", "roteador", "geral",
)  # fmt: skip
# As que só aceitam uma destas palavras, com a frase de cada uma.
PALAVRAS = {
    "lanterna": {"ligar": "Lanterna: ligar", "desligar": "Lanterna: desligar"},
    "som": {
        "normal": "Celular tocando normalmente",
        "vibrar": "Celular só vibrando",
        "silencioso": "Celular no silencioso",
    },
    "nao_perturbe": {
        "ligar": "Não perturbe ligado no celular",
        "desligar": "Não perturbe desligado no celular",
    },
    "girar_tela": {
        "ligar": "A tela do celular gira sozinha",
        "desligar": "A tela do celular não gira mais",
    },
    "musica": {
        "tocar": "Pedi ao celular para tocar a música",
        "pausar": "Pedi ao celular para pausar a música",
        "proxima": "Pedi ao celular a próxima música",
        "anterior": "Pedi ao celular a música anterior",
    },
}
# Jeitos comuns de pedir, que o celular faz na hora, sem esperar o Gemini.
QUANTO = r"(\d{1,3})(?:%| por cento)?"
LER = r"(?:(?:le|leia|ler|ve|ver|veja|mostra|mostre|quais sao) )?(?:as )?(?:minhas )?(?:ultimas )?(?:novas )?"
FRASES = {
    rf"{LER}mensagens(?: (?:da|do|de) (.{{2,40}}))?": ("mensagens", r"\1", ""),
    rf"{LER}notificacoes(?: (?:da|do|de) (.{{2,40}}))?": ("notificacoes", r"\1", ""),
    "(?:(?:ve|ver|veja|quanto tem de|qual e?) )?(?:a )?bateria do celular": (
        "bateria", "", "",
    ),
    "(?:liga|ligue|ligar|acende|acenda|acender) a lanterna": ("lanterna", "ligar", ""),
    "(?:desliga|desligue|desligar|apaga|apague|apagar) a lanterna": (
        "lanterna", "desligar", "",
    ),
    "(?:liga|ligue|ligar|ativa|ative|ativar) o nao perturbe": (
        "nao_perturbe", "ligar", "",
    ),
    "(?:desliga|desligue|desligar|desativa|desative|desativar) o nao perturbe": (
        "nao_perturbe", "desligar", "",
    ),
    "(?:(?:coloca|coloque|poe|bota|deixa|deixe) o )?celular (?:no |em |para |pra )?"
    "(silencioso|vibrar|normal)": ("som", r"\1", ""),
    "(?:(?:coloca|coloque|poe|bota|deixa|deixe) o )?volume d[oae] "
    f"(celular|toque|midia|alarme|notificacao|ligacao) (?:em |no |para |pra )?{QUANTO}": (
        "volume", r"\2", r"\1",
    ),
    "(?:aumenta|aumente|aumentar|sobe) o (?:volume|som) d[oa] (celular|toque|alarme)": (
        "volume", "aumentar", r"\1",
    ),
    "(?:abaixa|abaixe|abaixar|baixa|diminui|diminua) o (?:volume|som) d[oa] "
    "(celular|toque|alarme)": ("volume", "diminuir", r"\1"),
    f"(?:(?:coloca|coloque|poe|bota|deixa|deixe) o )?brilho do celular (?:em |no )?{QUANTO}": (
        "brilho", r"\1", "",
    ),
}  # fmt: skip
FRASES = {re.compile(frase): ordem for frase, ordem in FRASES.items()}


def ler_frase(mensagem):
    """Devolve (ação, valor, texto) de um pedido claro ao celular, ou None."""
    simples = atalhos.sem_acentos(mensagem).strip().rstrip(" .!?")
    simples = re.sub(r"^ultron\s*[,:]?\s+", "", simples)
    simples = re.sub(r"(,? (por favor|pra mim|para mim|ai|agora))+$", "", simples)
    for frase, ordem in FRASES.items():
        if partes := frase.fullmatch(simples):
            return tuple(partes.expand(uma) for uma in ordem)
    return None


def ate(valor, maximo, minimo=0):
    """Lê um número inteiro dentro dos limites. Devolve None se não servir."""
    valor = valor.removesuffix("%").strip()
    certo = re.fullmatch(r"\d{1,4}", valor) and minimo <= int(valor) <= maximo
    return str(int(valor)) if certo else None


def telefone(texto):
    """Deixa só os números. Devolve um texto vazio se não parecer um telefone."""
    numeros = re.sub(r"[\s().-]", "", texto).removeprefix("+")
    return numeros if re.fullmatch(r"\d{3,15}", numeros) else ""


def montar(acao, valor="", texto=""):
    """Devolve a ordem para o celular e a frase que explica o que vai acontecer.

    Se algo estiver errado, a ordem é None e a frase diz o motivo.
    """
    valor, texto = str(valor).strip(), texto.strip()[:1000]
    if acao == "alarme":
        hora = tarefas.ler_hora(valor)
        if hora is None:
            return None, "Diga a hora do alarme em HH:MM."
        return {"acao": acao, "valor": hora, "texto": texto}, f"Alarme às {hora}"
    if acao == "timer":
        if not valor.isdecimal() or not 0 < int(valor) <= 1440:
            return None, "Diga quantos minutos, de 1 a 1440."
        return {"acao": acao, "valor": valor, "texto": texto}, f"Timer de {valor} min"
    if acao in PALAVRAS:
        valor = atalhos.sem_acentos(valor)
        if valor not in PALAVRAS[acao]:
            return None, f"Em valor, use: {', '.join(PALAVRAS[acao])}."
        return {"acao": acao, "valor": valor}, PALAVRAS[acao][valor]
    if acao in ("volume", "brilho", "tela_acesa"):
        return montar_nivel(acao, atalhos.sem_acentos(valor), texto)
    if acao == "bateria":
        return {"acao": acao, "valor": ""}, "Bateria do celular"
    if acao == "configuracao":
        valor = atalhos.sem_acentos(valor).replace("wifi", "wi-fi") or "geral"
        if valor not in CONFIGURACOES:
            return None, f"Em valor, use: {', '.join(CONFIGURACOES)}."
        return {"acao": acao, "valor": valor}, f"Abri as configurações: {valor}"
    if acao in ("mensagens", "notificacoes"):
        nome = "Mensagens" if acao == "mensagens" else "Notificações"
        frase = f"{nome} do celular{f': {valor[:60]}' if valor else ''}"
        return {"acao": acao, "valor": valor[:60]}, frase
    if acao == "foto":
        partes = re.fullmatch(
            r"(camera|captura|whatsapp|qualquer|) ?(\d{1,3})?",
            atalhos.sem_acentos(valor),
        )
        if not partes or partes[2] and int(partes[2]) == 0:
            return None, (
                "Em valor, use camera, captura, whatsapp ou qualquer, e o número: 1 é a "
                "mais nova."
            )
        qual = f"{partes[1] or 'qualquer'} {int(partes[2] or 1)}"
        frase = "Foto do celular pronta: confira e toque em enviar"
        return {"acao": acao, "valor": qual, "texto": texto}, frase
    if acao == "ligar":
        numero = telefone(valor)
        if not numero:
            return None, "Peça o número do telefone ao usuário."
        return {"acao": acao, "valor": numero}, f"Discador aberto com {numero}"
    if acao == "whatsapp":
        numero = telefone(valor) if valor else ""
        if valor and not numero:
            return None, "O número não parece certo. Deixe vazio para ele escolher."
        if len(numero) in (10, 11):
            numero = f"55{numero}"  # o WhatsApp exige o código do país
        frase = "Mensagem pronta no WhatsApp: falta escolher o contato e enviar"
        if numero:
            frase = f"Mensagem pronta no WhatsApp para {numero}: falta tocar em enviar"
        return {"acao": acao, "valor": numero, "texto": texto}, frase
    if acao in ("mapa", "aplicativo"):
        if not valor:
            return None, "Diga em valor o que abrir."
        nome = "Mapa" if acao == "mapa" else "Aplicativo"
        return {"acao": acao, "valor": valor[:200]}, f"{nome}: {valor[:200]}"
    return None, f"Use uma destas ações: {', '.join(ACOES)}."


def montar_nivel(acao, valor, texto):
    """As ações que recebem um número."""
    if acao == "tela_acesa":
        minutos = ate(valor, 30, 1)
        if minutos is None:
            return None, "Diga quantos minutos, de 1 a 30."
        return {"acao": acao, "valor": minutos}, (
            f"A tela do celular apaga depois de {minutos} min"
        )
    if acao == "brilho":
        nivel = "automatico" if valor == "automatico" else ate(valor, 100)
        if nivel is None:
            return None, "Diga o brilho de 0 a 100, ou automatico."
        mostra = "automático" if nivel == "automatico" else f"em {nivel}%"
        return {"acao": acao, "valor": nivel}, f"Brilho do celular {mostra}"
    canal = atalhos.sem_acentos(texto)
    canal = OUTROS_NOMES.get(canal, canal)
    if canal not in CANAIS:
        return None, f"Em texto, use: {', '.join(CANAIS)}."
    muda = valor in ("aumentar", "diminuir")
    nivel = valor if muda else ate(valor, 100)
    if nivel is None:
        return None, "Diga o volume de 0 a 100, aumentar ou diminuir."
    frase = f"Volume {CANAIS[canal]} do celular"
    return {"acao": acao, "valor": nivel, "texto": canal}, (
        f"{frase}: {nivel}" if muda else f"{frase} em {nivel}%"
    )
