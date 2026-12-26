"""Prepara o que o aplicativo do celular deve fazer. Quem executa é o próprio celular.

Nada aqui liga ou envia mensagens sozinho: o celular abre a tela já preenchida, e quem
toca no botão final é você.
"""

import re

import tarefas

ACOES = ("alarme", "timer", "lanterna", "ligar", "whatsapp", "mapa", "aplicativo")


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
    if acao == "lanterna":
        if valor not in ("ligar", "desligar"):
            return None, "Em valor, use ligar ou desligar."
        return {"acao": acao, "valor": valor}, f"Lanterna: {valor}"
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
