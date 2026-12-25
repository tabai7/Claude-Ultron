"""Abre sites e programas.

Os das listas abaixo abrem direto. Outros sites precisam da sua permissão.
"""

import subprocess
import webbrowser
from urllib.parse import urlsplit

# Para adicionar um atalho, copie uma linha e troque o nome e o endereço.
# Escreva os nomes em letras minúsculas.
SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "agenda": "https://calendar.google.com",
}

# Programas do Windows.
PROGRAMAS = {
    "calculadora": "calc.exe",
    "bloco de notas": "notepad.exe",
    "explorador": "explorer.exe",
}


def nomes():
    """Devolve os nomes de todos os atalhos."""
    return [*SITES, *PROGRAMAS]


def abrir(nome):
    """Abre um atalho da lista e devolve uma frase com o resultado."""
    nome = nome.strip().lower()
    try:
        if nome in SITES:
            abriu = webbrowser.open(SITES[nome])
        elif nome in PROGRAMAS:
            subprocess.Popen([PROGRAMAS[nome]])
            abriu = True
        else:
            return f"Não tenho esse atalho. Disponíveis: {', '.join(nomes())}"
    except OSError:
        abriu = False
    return f"Abrindo: {nome}" if abriu else f"Não consegui abrir: {nome}"


def site_valido(endereco):
    """Aceita só endereços comuns da internet, sem truques que os disfarcem."""
    try:
        partes = urlsplit(endereco)
        return (
            partes.scheme in ("http", "https")
            and bool(partes.hostname)
            and "@" not in partes.netloc
            and endereco.isascii()
            and endereco.isprintable()
            and " " not in endereco
        )
    except ValueError:
        return False


def abrir_site(endereco):
    """Abre um site no navegador e devolve uma frase com o resultado."""
    abriu = webbrowser.open(endereco)
    return f"Abrindo: {endereco}" if abriu else f"Não consegui abrir: {endereco}"
