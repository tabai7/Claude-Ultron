"""Abre o banco de dados e cria as tabelas que ainda não existirem."""

import sqlite3
from pathlib import Path

import alertas
import conexoes
import gastos
import memorias
import permissoes
import resumo
import rotinas
import sincronia
import tarefas

# O banco fica na mesma pasta do programa.
ARQUIVO = Path(__file__).with_name("dados.db")


MODULOS = (
    tarefas,
    memorias,
    permissoes,
    resumo,
    rotinas,
    conexoes,
    gastos,
    alertas,
    sincronia,
)


def abrir(arquivo=None):
    """Abre o banco do Ultron, pronto para uso."""
    conexao = sqlite3.connect(arquivo or ARQUIVO)
    for modulo in MODULOS:
        modulo.criar_tabela(conexao)
    return conexao
