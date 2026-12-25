"""Abre o banco de dados e cria as tabelas que ainda não existirem."""

import sqlite3
from pathlib import Path

import memorias
import permissoes
import tarefas

# O banco fica na mesma pasta do programa.
ARQUIVO = Path(__file__).with_name("jarvis.db")


def abrir(arquivo=None):
    """Abre o banco do Jarvis, pronto para uso."""
    conexao = sqlite3.connect(arquivo or ARQUIVO)
    for modulo in (tarefas, memorias, permissoes):
        modulo.criar_tabela(conexao)
    return conexao
