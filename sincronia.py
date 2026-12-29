"""Junta o que o celular fez sozinho com o que está no notebook.

Longe do notebook, o celular trabalha em uma cópia das tarefas e guarda cada mudança em
uma fila. Quando o encontra, entrega a fila e recebe a cópia nova. Cada mudança tem um
código próprio: se a conexão cair no meio e ela vier de novo, não é feita duas vezes.
"""

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, timedelta

import agenda
import alertas
import gastos
import memorias
import resumo
import tarefas

CONCLUIDAS = 40  # quantas das últimas o celular leva, para poder reabrir
DIAS = 7  # quantos dias de agenda o celular leva com ele
MUDANCAS = 500  # por entrega
TEXTO_MAXIMO = 4000
ESTRAGADA = (  # os erros que uma mudança mal escrita pode causar
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    OverflowError,
    sqlite3.Error,
)


def criar_tabela(banco):
    """Cria o registro das mudanças que já vieram do celular."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS do_celular (
            codigo TEXT PRIMARY KEY,
            numero INTEGER,
            quando TEXT NOT NULL
        )
        """
    )


def espelho(banco):
    """Monta a cópia que o celular leva: o que ele precisa para funcionar sozinho."""
    campos = "id, descricao, concluida, prazo, repete, hora, proxima"
    visiveis = {tarefa[0] for tarefa in tarefas.listar(banco, CONCLUIDAS)}
    contar_feitas = "SELECT COUNT(*) FROM tarefas WHERE concluida = 1"
    (feitas,) = banco.execute(contar_feitas).fetchone()
    hoje = date.today()
    guardado = json.loads(resumo.ler_ajuste(banco, "clima") or "{}")
    # O SQLite guarda aqui o último número usado em cada tabela, mesmo se foi apagado.
    ultimos = dict(banco.execute("SELECT name, seq FROM sqlite_sequence"))
    return {
        "ultimos": {
            nome: ultimos.get(nome, 0) for nome in ("tarefas", "memorias", "gastos")
        },
        "tarefas": [
            dict(zip(("numero", *campos.split(", ")[1:]), tarefa, strict=True))
            for tarefa in banco.execute(f"SELECT {campos} FROM tarefas ORDER BY id")
            if tarefa[0] in visiveis
        ],
        "antigas": max(0, feitas - CONCLUIDAS),
        "memorias": [
            {"numero": numero, "texto": texto}
            for numero, texto in memorias.listar(banco)
        ],
        "resumo": resumo.horario(banco),
        "agenda": [
            [dia.isoformat(), hora, titulo]
            for dia, hora, titulo in agenda.guardados(hoje, hoje + timedelta(days=DIAS))
        ],
        "clima": guardado.get("dias", {}),
        "alertas": alertas.proximos(banco),
        "avisa": {
            nome: resumo.automacao(banco, nome) for nome in ("chuva", "compromissos")
        },
        "gastos": [
            dict(zip(("numero", "dia", "valor", "descricao"), gasto, strict=True))
            for gasto in gastos.entre(banco, gastos.desde(), hoje)
        ],
    }


def para_o_celular(banco, marca=""):
    """Devolve tudo o que o celular guarda, ou só um aviso de que nada mudou."""
    dados = {
        "espelho": espelho(banco),
        "lembretes": resumo.com_lembretes(banco),
        "em_casa": tarefas.em_casa(banco),
    }
    nova = hashlib.sha256(json.dumps(dados).encode()).hexdigest()[:16]
    return {"igual": True} if nova == marca else {**dados, "marca": nova}


def receber(banco, mudancas):
    """Faz as mudanças do celular, na ordem. Devolve os códigos e os problemas."""
    if len(mudancas) > MUDANCAS:
        raise ValueError
    recebidas, feitas, problemas = [], 0, []
    for mudanca in mudancas:
        codigo = mudanca["codigo"]
        if not re.fullmatch(r"[\w-]{8,40}", codigo):
            raise ValueError
        recebidas.append(codigo)
        if ja_feita(banco, codigo):
            continue
        # O registro é salvo junto com a mudança: ou os dois, ou nenhum.
        anotar(banco, codigo)
        try:
            problema = fazer(banco, mudanca)
        except sqlite3.OperationalError:
            raise  # O banco está ocupado ou sem espaço: o celular tenta de novo.
        except ESTRAGADA:
            # Se ela parasse a entrega, as outras mudanças nunca mais chegariam.
            problema = "Uma mudança do celular veio com um formato que não entendi."
        banco.commit()
        if problema:
            problemas.append(problema)
        else:
            feitas += 1
    antigas = (datetime.now() - timedelta(days=90)).isoformat()
    with banco:
        banco.execute("DELETE FROM do_celular WHERE quando < ?", (antigas,))
    return recebidas, feitas, problemas


def ja_feita(banco, codigo):
    consulta = "SELECT 1 FROM do_celular WHERE codigo = ?"
    return banco.execute(consulta, (codigo,)).fetchone() is not None


def anotar(banco, codigo, numero=None):
    banco.execute(
        "INSERT OR REPLACE INTO do_celular VALUES (?, ?, ?)",
        (codigo, numero, datetime.now().isoformat()),
    )


def achar(banco, alvo):
    """Acha o número de uma tarefa ou memória. O celular não sabe o das que ele criou."""
    if "codigo" in alvo:
        consulta = "SELECT numero FROM do_celular WHERE codigo = ?"
        achado = banco.execute(consulta, (alvo["codigo"],)).fetchone()
        return achado[0] if achado else None
    return int(alvo["numero"])


def texto_de(valor):
    if not isinstance(valor, str) or not 0 < len(valor) <= TEXTO_MAXIMO:
        raise ValueError
    return valor


def campos_de(mudanca):
    """Confere o prazo, a hora e a repetição, e devolve só os que vieram."""
    campos = {
        nome: mudanca[nome] or None
        for nome in ("prazo", "hora", "repete")
        if nome in mudanca
    }
    prazo = campos.get("prazo")
    if prazo and date.fromisoformat(prazo).year not in tarefas.ANOS:
        raise ValueError
    if (hora := campos.get("hora")) and tarefas.ler_hora(hora) != hora:
        raise ValueError
    repete = campos.get("repete")
    if repete and not re.fullmatch(
        r"diaria|semanal|mensal:([1-9]|[12]\d|3[01])", repete
    ):
        raise ValueError
    return campos


def fazer(banco, mudanca):
    """Faz uma mudança. Devolve um texto vazio ou o motivo de não ter feito."""
    tipo = mudanca["tipo"]
    if tipo == "adicionar":
        campos = {"prazo": None, "hora": None, "repete": None, **campos_de(mudanca)}
        cursor = banco.execute(
            "INSERT INTO tarefas (descricao, prazo, hora, repete) VALUES (?, ?, ?, ?)",
            (
                texto_de(mudanca["descricao"]),
                campos["prazo"],
                campos["hora"],
                campos["repete"] if campos["prazo"] else None,
            ),
        )
        anotar(banco, mudanca["codigo"], cursor.lastrowid)
        return ""
    if tipo == "lembrar":
        cursor = banco.execute(
            "INSERT INTO memorias (texto) VALUES (?)", (texto_de(mudanca["texto"]),)
        )
        anotar(banco, mudanca["codigo"], cursor.lastrowid)
        return ""
    if tipo == "gasto":
        valor, dia = mudanca["valor"], date.fromisoformat(mudanca["dia"])
        if type(valor) is not int or not 0 < valor < gastos.MAIOR:
            raise ValueError
        if dia.year not in tarefas.ANOS:
            raise ValueError
        numero = gastos.anotar(banco, valor, texto_de(mudanca["descricao"]), dia)
        anotar(banco, mudanca["codigo"], numero)
        return ""
    if tipo == "resumo":
        hora = mudanca["hora"]
        if hora is not None and tarefas.ler_hora(hora) != hora:
            raise ValueError
        resumo.definir(banco, hora)
        return ""

    numero, nome = achar(banco, mudanca["alvo"]), str(mudanca["alvo"].get("nome"))[:200]
    if tipo == "apagar-gasto":
        gasto = gastos.buscar(banco, numero) if numero else None
        if gasto and gasto[3][:200] == nome:
            gastos.apagar(banco, numero)
        return ""
    if tipo == "esquecer":
        if dict(memorias.listar(banco)).get(numero) == nome:
            memorias.esquecer(banco, numero)
        return ""
    tarefa = tarefas.buscar(banco, numero) if numero else None
    # O nome confere se esta ainda é a tarefa que você viu no celular.
    if tarefa is None or tarefa[1][:200] != nome:
        return "" if tipo == "apagar" else f"Não encontrei mais a tarefa: {nome}"
    if tipo == "apagar":
        tarefas.apagar(banco, numero)
        return ""
    if tipo == "reabrir":
        if tarefa[2]:
            tarefas.reabrir(banco, numero)
        return ""
    if tarefa[2]:
        # Você também a concluiu no notebook. Só uma mudança nela seria perdida.
        return "" if tipo == "concluir" else f"Já estava concluída: {nome}"
    if tipo == "concluir":
        tarefas.concluir(banco, numero, date.fromisoformat(mudanca["hoje"]))
        if proxima := mudanca.get("proxima"):
            consulta = "SELECT proxima FROM tarefas WHERE id = ?"
            (criada,) = banco.execute(consulta, (numero,)).fetchone()
            anotar(banco, proxima, criada)
        return ""
    if tipo == "mudar":
        tarefas.mudar(banco, numero, **campos_de(mudanca))
        return ""
    raise ValueError


def contar(feitas, problemas):
    """Monta o recado que aparece na conversa depois da entrega."""
    linhas = []
    if feitas:
        s = "s" if feitas > 1 else ""
        linhas.append(
            f"O celular entregou {feitas} mudança{s} feita{s} longe do notebook."
        )
    return "\n".join([*linhas, *problemas])
