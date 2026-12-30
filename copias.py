"""Faz cópias de segurança das tarefas e memórias."""

import os
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

QUANTIDADE = 7


def pasta_das_copias():
    """Usa PASTA_COPIAS, do .env, ou a pasta "copias" do projeto."""
    return Path(os.getenv("PASTA_COPIAS") or Path(__file__).with_name("copias"))


def listar():
    """Devolve as cópias, da mais antiga à mais nova, e nenhum outro arquivo."""
    return sorted(
        arquivo
        for arquivo in pasta_das_copias().glob("copia-*.db")
        if re.fullmatch(r"copia-\d{4}-\d\d-\d\d\.db", arquivo.name)
    )


def copiar(banco):
    """Cria (ou atualiza) a cópia de hoje e devolve o caminho dela."""
    pasta = pasta_das_copias()
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"copia-{date.today()}.db"
    # Copia para um arquivo provisório: se faltar luz, a cópia boa não se perde.
    provisorio = destino.with_suffix(".parcial")
    with closing(sqlite3.connect(provisorio)) as copia:
        banco.backup(copia)
        (estado,) = copia.execute("PRAGMA quick_check(1)").fetchone()
    if estado != "ok":
        # Uma cópia estragada não pode tomar o lugar das boas.
        provisorio.unlink()
        raise sqlite3.DatabaseError(f"o dados.db está com defeito: {estado}")
    os.replace(provisorio, destino)

    for antiga in listar()[:-QUANTIDADE]:
        antiga.unlink()
    return destino


def data_da_ultima():
    """Devolve a data da cópia mais nova, como "25/12", ou None."""
    try:
        copias = listar()
    except OSError:
        return None  # A pasta pode estar em um disco desligado.
    if not copias:
        return None
    _, _, mes, dia = copias[-1].stem.split("-")
    return f"{dia}/{mes}"


def copiar_se_preciso(banco):
    """Faz uma cópia por dia. Devolve um aviso se algo der errado."""
    try:
        if not (pasta_das_copias() / f"copia-{date.today()}.db").exists():
            copiar(banco)
    except (OSError, sqlite3.Error) as erro:
        return f"Atenção: não consegui fazer a cópia de segurança ({erro})."
    return ""
