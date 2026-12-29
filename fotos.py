"""Guarda no notebook as fotos novas do celular, que ele envia no Wi-Fi de casa.

Só entram fotos, e nenhuma troca outra que já esteja aqui. No celular, nada muda.
"""

import contextlib
import os
import re
import secrets
from pathlib import Path

import arquivos
import notebook
import pastas

MAXIMA = 60_000_000  # bytes
DISCO_MINIMO = 3  # GB que sempre sobram no notebook
PARTE = 1 << 18
FINAIS = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp")
# O começo do arquivo mostra o que ele é, seja qual for o nome.
COMECOS = re.compile(
    rb"\xff\xd8\xff|\x89PNG\r\n|RIFF....WEBP|....ftyp(hei|hev|mif|msf|avi)", re.DOTALL
)


class SemLugar(Exception):
    """O disco do notebook está quase cheio, ou não há onde guardar."""


def pasta():
    """A pasta das fotos: PASTA_FOTOS, no .env, ou uma dentro de Imagens."""
    if escolhida := os.getenv("PASTA_FOTOS"):
        return Path(escolhida)
    imagens = pastas.achar(pastas.IMAGENS)
    if imagens is None:
        raise SemLugar("Não encontrei a pasta Imagens no notebook.")
    return imagens / "Fotos do celular"


def nome_seguro(nome):
    """Deixa só o nome do arquivo, sem nada que mude de pasta. None se não for foto."""
    nome = re.sub(r"[^\w.() -]", "_", nome).strip(" .")[-120:]
    caminho = Path(nome)
    if caminho.suffix.lower() not in FINAIS or arquivos.RESERVADOS.fullmatch(
        caminho.stem
    ):
        return None
    return nome


def guardar(nome, mes, tamanho, ler):
    """Recebe uma foto aos poucos, para não ocupar a memória do notebook.

    "ler" devolve a próxima parte. Devolve True se a foto é nova, e False se já estava
    aqui.
    """
    nome = nome_seguro(nome)
    if nome is None or not re.fullmatch(r"20\d\d-[01]\d", mes, re.ASCII):
        raise ValueError
    if notebook.espaco_livre() < DISCO_MINIMO:
        raise SemLugar("O disco do notebook está quase cheio.")
    destino = pasta() / mes / nome
    igual = destino.exists() and destino.stat().st_size == tamanho
    parcial = destino.with_name(f"{secrets.token_hex(6)}.parte")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        # Mesmo repetida, a foto é lida até o fim: a conexão continua servindo.
        with open(parcial, "wb") as arquivo:
            falta = tamanho
            while falta:
                parte = ler(min(PARTE, falta))
                if not parte:
                    raise ConnectionError("A foto não chegou inteira.")
                if falta == tamanho and not COMECOS.match(parte):
                    raise ValueError
                if not igual:
                    arquivo.write(parte)
                falta -= len(parte)
        if not igual:
            parcial.rename(pastas.livre(destino))
    finally:
        with contextlib.suppress(OSError):
            parcial.unlink(missing_ok=True)
    return not igual
