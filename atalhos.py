"""Abre sites e programas, mas somente os que estão nas listas abaixo."""

import subprocess
import webbrowser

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
