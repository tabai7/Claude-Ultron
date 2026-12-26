"""Rotinas: um nome que abre vários sites e programas de uma vez."""

import json
import re

import atalhos

LIMITE = 6  # abrir muita coisa junta pesa em um notebook com pouca memória


def criar_tabela(banco):
    """Cria a tabela de rotinas, se ela ainda não existir."""
    banco.execute(
        "CREATE TABLE IF NOT EXISTS rotinas (nome TEXT PRIMARY KEY, itens TEXT)"
    )


def listar(banco):
    """Devolve o nome e os itens de cada rotina."""
    consulta = "SELECT nome, itens FROM rotinas ORDER BY nome"
    return [(nome, json.loads(itens)) for nome, itens in banco.execute(consulta)]


def problema(nome, itens):
    """Diz por que a rotina não pode ser guardada, ou devolve um texto vazio."""
    if not re.fullmatch(r"\w[\w \-]{0,29}", nome):
        return "Use só letras, números e espaços no nome da rotina."
    if not 0 < len(itens) <= LIMITE:
        return f"Uma rotina tem de 1 a {LIMITE} itens."
    for item in itens:
        if item.lower() not in atalhos.nomes() and not atalhos.site_valido(item):
            return (
                f"Não posso abrir {item}. Use um endereço com https:// ou um destes: "
                + ", ".join(atalhos.nomes())
            )
    return ""


def guardar(banco, nome, itens):
    """Cria a rotina, ou troca os itens dela, e devolve uma frase com o resultado."""
    if motivo := problema(nome, itens):
        return f"Nada foi salvo. {motivo}"
    with banco:
        banco.execute(
            "INSERT OR REPLACE INTO rotinas VALUES (?, ?)",
            (atalhos.sem_acentos(nome), json.dumps(itens)),
        )
    return f"Rotina {nome} guardada: {', '.join(itens)}"


def apagar(banco, nome):
    """Apaga a rotina de vez. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "DELETE FROM rotinas WHERE nome = ?", (atalhos.sem_acentos(nome),)
        )
    return cursor.rowcount > 0


def abrir(banco, nome):
    """Abre tudo o que há na rotina e devolve uma frase com o resultado."""
    todas = dict(listar(banco))
    itens = todas.get(atalhos.sem_acentos(nome))
    if itens is None:
        return f"Não tenho a rotina {nome}. Rotinas: {', '.join(todas) or 'nenhuma'}"
    return "\n".join(
        atalhos.abrir(item)
        if item.lower() in atalhos.nomes()
        else atalhos.abrir_site(item)
        for item in itens
    )
