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


def copiar(banco):
    """Cria (ou atualiza) a cópia de hoje e devolve o caminho dela."""
    pasta = pasta_das_copias()
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"jarvis-{date.today()}.db"
    # Copia para um arquivo provisório: se faltar luz, a cópia boa não se perde.
    provisorio = destino.with_suffix(".parcial")
    with closing(sqlite3.connect(provisorio)) as copia:
        banco.backup(copia)
    os.replace(provisorio, destino)

    # Guarda só as mais novas. O filtro evita apagar qualquer outro arquivo.
    copias = sorted(
        arquivo
        for arquivo in pasta.iterdir()
        if re.fullmatch(r"jarvis-\d{4}-\d\d-\d\d\.db", arquivo.name)
    )
    for antiga in copias[:-QUANTIDADE]:
        antiga.unlink()
    return destino


def copiar_se_preciso(banco):
    """Faz uma cópia por dia. Devolve um aviso se algo der errado."""
    try:
        if not (pasta_das_copias() / f"jarvis-{date.today()}.db").exists():
            copiar(banco)
    except (OSError, sqlite3.Error) as erro:
        return f"Atenção: não consegui fazer a cópia de segurança ({erro})."
    return ""
