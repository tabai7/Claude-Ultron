"""Procura, lê e cria arquivos de texto, sempre dentro de uma única pasta.

Nada aqui muda ou apaga um arquivo que já existe.
"""

import os
import re
from pathlib import Path

LIMITE = 20
TAMANHO_MAXIMO = 20_000
TIPOS_DE_TEXTO = (".txt", ".md", ".csv")
# O Windows usa estes nomes para aparelhos: o texto da nota se perderia.
RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)", re.IGNORECASE)


def pasta_escolhida():
    """Devolve a pasta definida no .env, ou None se ela não servir."""
    pasta = os.getenv("PASTA_ARQUIVOS")
    return Path(pasta).resolve() if pasta and Path(pasta).is_dir() else None


def procurar(pasta, texto):
    """Devolve até LIMITE arquivos cujo nome contém o texto."""
    encontrados = []
    # os.walk percorre as subpastas e pula as que não tiver permissão de abrir.
    for atual, _, nomes in os.walk(pasta):
        for nome in sorted(nomes):
            if texto.lower() in nome.lower():
                encontrados.append(Path(atual, nome))
                if len(encontrados) == LIMITE:
                    return encontrados
    return encontrados


def localizar(pasta, nome):
    """Devolve o caminho de um arquivo de texto da pasta, ou None."""
    pasta = pasta.resolve()
    # resolve() desfaz truques como "..", que tentariam sair da pasta.
    caminho = (pasta / nome).resolve()
    permitido = caminho.is_relative_to(pasta) and caminho.is_file()
    return caminho if permitido and caminho.suffix.lower() in TIPOS_DE_TEXTO else None


def ler(caminho):
    """Devolve o começo do texto, até TAMANHO_MAXIMO letras."""
    try:
        with open(caminho, encoding="utf-8-sig") as arquivo:
            return arquivo.read(TAMANHO_MAXIMO)
    except UnicodeDecodeError:
        # Alguns programas antigos do Windows salvam os acentos de outro jeito.
        with open(caminho, encoding="cp1252", errors="replace") as arquivo:
            return arquivo.read(TAMANHO_MAXIMO)


def nome_de_nota(nome):
    """Devolve um nome seguro terminado em .txt, ou None se for inválido."""
    nome = nome.strip().removesuffix(".txt").rstrip()
    valido = re.fullmatch(r"\w[\w \-]{0,79}", nome) and not RESERVADOS.fullmatch(nome)
    return f"{nome}.txt" if valido else None


def criar(pasta, nome, texto):
    """Cria um arquivo novo. Dá FileExistsError se o nome já estiver em uso."""
    caminho = pasta / nome
    # O modo "x" só cria: ele nunca substitui um arquivo existente.
    with open(caminho, "x", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    return caminho
