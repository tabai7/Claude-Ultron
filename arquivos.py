"""Procura arquivos pelo nome em uma única pasta. Nunca lê, muda ou apaga nada."""

import os
from pathlib import Path

LIMITE = 20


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
