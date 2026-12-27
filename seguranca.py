"""Reconhece chaves e senhas, para que elas não sejam enviadas ao Gemini."""

import os
import re

# Formatos mais comuns. Uma chave de outro formato pode passar despercebida.
FORMATOS = re.compile(
    r"AIza[\w-]{30,}"  # Google
    r"|\bAQ\.[\w-]{20,}"  # Google, formato novo
    r"|\bgh[pousr]_\w{30,}|github_pat_\w{30,}"  # GitHub
    r"|\bsk-[\w-]{20,}"  # OpenAI e Anthropic
    r"|\bAKIA[A-Z0-9]{16}\b"  # Amazon
    r"|\bxox[a-z]-[\w-]{10,}"  # Slack
    r"|\beyJ[\w-]{10,}\.[\w-]{10,}\."  # tokens de login (JWT)
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|/private-[0-9a-f]{20,}"  # endereço secreto do Google Agenda
)
SEGREDOS_DO_ENV = (
    "GEMINI_API_KEY",
    "GITHUB_TOKEN",
    "CELULAR_SENHA",
    "AGENDA_GOOGLE",
)

PREFIXOS_DO_ENV = ("GEMINI_", "GITHUB_", "CELULAR_", "PASTA_", "AGENDA_", "CHAVE_")

BLOQUEADO = (
    "Bloqueado: o texto parece ter uma chave ou senha. Nada foi enviado nem salvo. "
    "Chaves ficam só no arquivo .env."
)


def ambiente_sem_segredos():
    """Devolve as variáveis do sistema sem as do seu .env, para rodar outro programa."""
    return {
        nome: valor
        for nome, valor in os.environ.items()
        if not nome.startswith(PREFIXOS_DO_ENV)
    }


def tem_chave(texto):
    """Diz se o texto parece conter uma chave ou um segredo do seu .env."""
    segredos = [os.getenv(nome, "") for nome in SEGREDOS_DO_ENV]
    # As chaves das conexões. "X-Api-Key: abc" guarda também o nome do campo.
    segredos += [
        valor.split(": ")[-1]
        for nome, valor in os.environ.items()
        if nome[:6] == "CHAVE_"
    ]
    if any(len(segredo) >= 8 and segredo in texto for segredo in segredos):
        return True
    return FORMATOS.search(texto) is not None
