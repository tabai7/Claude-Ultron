"""Os seus gastos, anotados em uma frase: "gastei 30 no mercado".

Ficam só no notebook e no seu celular. Os valores são guardados em centavos, porque o
computador erra contas com vírgula.
"""

import re
from datetime import date, timedelta

import atalhos
import resumo

MAIOR = 100_000_000  # centavos: um milhão de reais
MOSTRAR = 5
PERTO = 80  # % do limite do mês em que ele começa a avisar
SEM_NOME = "sem descrição"
PERIODOS = {
    "hoje": "Hoje",
    "ontem": "Ontem",
    "semana": "Nesta semana",
    "mes": "Neste mês",
    "mes passado": "No mês passado",
}

VALOR = r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d{1,7}(?:[.,]\d{1,2})?"
# Depois do valor vem "reais", uma palavra como "no", ou o fim. Sem isso, "gastei 2 horas
# no trânsito" viraria um gasto.
FRASE = re.compile(
    rf"(?:gastei|paguei) (?:(hoje|ontem) )?(r\$ ?)?({VALOR})"
    r"( reais| real| conto| contos)?(?: e (\d{1,2})(?: centavos)?)?"
    r"(?:,? (no|na|nos|nas|com|em|de|do|da|pro|pra|para) (?:(?:o|a|os|as) )?([^\d?]+?))?"
    r"(?:,? (hoje|ontem))?"
)


def criar_tabela(banco):
    """Cria a tabela de gastos, se ela ainda não existir."""
    banco.execute(
        """
        CREATE TABLE IF NOT EXISTS gastos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dia TEXT NOT NULL,
            valor INTEGER NOT NULL,
            descricao TEXT NOT NULL
        )
        """
    )


def ler_valor(texto):
    """Transforma "1.200,50", "12.5" ou "30" em centavos. Devolve None se não der."""
    texto = re.sub(r"^r\$ ?", "", texto.strip().lower())
    if not re.fullmatch(VALOR, texto, re.ASCII):
        return None
    if re.search(r"\.\d{3}(?!\d)", texto):
        texto = texto.replace(".", "")
    reais, _, centavos = texto.replace(",", ".").partition(".")
    valor = int(reais) * 100 + int(centavos.ljust(2, "0"))
    return valor if 0 < valor < MAIOR else None


def ler(texto):
    """Entende uma frase como "gastei 30 no mercado ontem".

    Devolve os centavos, a descrição e o dia, ou None se a frase for outra coisa.
    """
    texto = " ".join(texto.split())
    simples = atalhos.sem_acentos(texto)
    partes = FRASE.fullmatch(simples)
    if partes is None or len(simples) != len(texto):
        return None
    antes, _, escrito, _, centavos, _, _, depois = partes.groups()
    valor = ler_valor(escrito)
    if valor and centavos:
        valor = None if valor % 100 else valor + int(centavos)
    if valor is None:
        return None
    # A descrição continua como foi escrita, com os acentos.
    descricao = texto[partes.start(7) : partes.end(7)] if partes[7] else SEM_NOME
    dia = date.today() - timedelta(days="ontem" in (antes, depois))
    return valor, descricao, dia


def dinheiro(centavos):
    inteiro = f"{centavos // 100:,}".replace(",", ".")
    return f"R$ {inteiro},{centavos % 100:02}"


def anotar(banco, valor, descricao, dia=None):
    """Guarda um gasto e devolve o número dele."""
    with banco:
        cursor = banco.execute(
            "INSERT INTO gastos (dia, valor, descricao) VALUES (?, ?, ?)",
            ((dia or date.today()).isoformat(), valor, descricao),
        )
    return cursor.lastrowid


def confirmar(banco, numero):
    """A frase que confirma um gasto guardado, com o total da semana."""
    _, dia, valor, descricao = buscar(banco, numero)
    total = somar(entre(banco, *periodo("semana")))
    quando = "" if dia == date.today().isoformat() else f" em {por_extenso(dia)}"
    texto = (
        f"Gasto anotado: {dinheiro(valor)}, {descricao}{quando}. "
        f"Nesta semana: {dinheiro(total)}."
    )
    deste_mes = dia >= periodo("mes")[0].isoformat()
    aviso = aviso_do_limite(banco) if deste_mes else ""
    return f"{texto} {aviso}".rstrip()


def limite(banco):
    """Devolve o limite do mês, em centavos, ou None se não houver."""
    guardado = resumo.ler_ajuste(banco, "limite_gastos")
    return int(guardado) if guardado else None


def definir_limite(banco, valor):
    resumo.guardar_ajuste(banco, "limite_gastos", str(valor) if valor else None)
    if valor is None:
        return "Os gastos não têm mais limite."
    return f"Limite do mês: {dinheiro(valor)}. {descrever_limite(banco)}"


def descrever_limite(banco):
    """Diz quanto ainda cabe no mês."""
    maximo = limite(banco)
    if maximo is None:
        return "Os gastos não têm limite. Exemplo: limite de gastos 1500"
    usado = somar(entre(banco, *periodo("mes")))
    if usado > maximo:
        return f"Você passou {dinheiro(usado - maximo)} do limite do mês."
    return (
        f"Você usou {usado * 100 // maximo}% do limite do mês. "
        f"Ainda cabem {dinheiro(maximo - usado)}."
    )


def aviso_do_limite(banco):
    """Só fala do limite quando ele está perto ou já passou."""
    maximo = limite(banco)
    if maximo is None:
        return ""
    usado = somar(entre(banco, *periodo("mes")))
    return descrever_limite(banco) if usado * 100 >= maximo * PERTO else ""


def buscar(banco, numero):
    consulta = "SELECT id, dia, valor, descricao FROM gastos WHERE id = ?"
    return banco.execute(consulta, (numero,)).fetchone()


def apagar(banco, numero):
    """Apaga o gasto de vez. Devolve False se ele não existir."""
    with banco:
        cursor = banco.execute("DELETE FROM gastos WHERE id = ?", (numero,))
    return cursor.rowcount > 0


def entre(banco, inicio, fim):
    """Devolve os gastos de um período, do mais antigo para o mais novo."""
    return banco.execute(
        "SELECT id, dia, valor, descricao FROM gastos WHERE dia BETWEEN ? AND ? "
        "ORDER BY dia, id",
        (inicio.isoformat(), fim.isoformat()),
    ).fetchall()


def periodo(nome, hoje=None):
    """Devolve o primeiro e o último dia. A semana começa na segunda-feira."""
    hoje = hoje or date.today()
    mes = hoje.replace(day=1)
    ontem = hoje - timedelta(days=1)
    return {
        "hoje": (hoje, hoje),
        "ontem": (ontem, ontem),
        "semana": (hoje - timedelta(days=hoje.weekday()), hoje),
        "mes": (mes, hoje),
        "mes passado": (
            (mes - timedelta(days=1)).replace(day=1),
            mes - timedelta(days=1),
        ),
    }[nome]


def desde():
    """O primeiro dia que o celular precisa levar para responder sozinho."""
    return periodo("mes passado")[0]


def por_extenso(dia):
    return f"{date.fromisoformat(dia):%d/%m}"


def somar(lista):
    return sum(valor for _, _, valor, _ in lista)


def por_descricao(lista):
    """Soma o que tem o mesmo nome, do maior para o menor."""
    totais = {}
    for _, _, valor, descricao in lista:
        nome, total = totais.get(atalhos.sem_acentos(descricao), (descricao, 0))
        totais[atalhos.sem_acentos(descricao)] = nome, total + valor
    return sorted(totais.values(), key=lambda um: (-um[1], um[0]))


def contar(banco, nome):
    """Responde em uma frase, boa de ouvir, quanto você gastou em um período."""
    lista = entre(banco, *periodo(nome))
    if not lista:
        return f"{PERIODOS[nome]}, nenhum gasto anotado."
    maiores = por_descricao(lista)
    texto = f"{PERIODOS[nome]}, você gastou {dinheiro(somar(lista))}."
    if len(maiores) > 1:
        texto += f" O maior foi {maiores[0][0]}, com {dinheiro(maiores[0][1])}."
    return texto


def relatorio(banco):
    """Os totais, onde você gastou mais neste mês e os últimos gastos."""
    ultimos = banco.execute(
        "SELECT id, dia, valor, descricao FROM gastos ORDER BY id DESC LIMIT ?",
        (MOSTRAR,),
    ).fetchall()
    if not ultimos:
        return "Nenhum gasto anotado. Exemplo: gastei 30 no mercado"
    linhas = [
        f"{PERIODOS[nome]}: {dinheiro(somar(entre(banco, *periodo(nome))))}"
        for nome in ("hoje", "semana", "mes")
    ]
    if limite(banco):
        linhas.append(descrever_limite(banco))
    if maiores := por_descricao(entre(banco, *periodo("mes")))[:MOSTRAR]:
        linhas += ["", "Neste mês, por nome:"]
        linhas += [f"{nome}: {dinheiro(total)}" for nome, total in maiores]
    linhas += ["", "Últimos:"]
    linhas += [
        f"{numero}. {por_extenso(dia)} {descricao}: {dinheiro(valor)}"
        for numero, dia, valor, descricao in ultimos
    ]
    return "\n".join([*linhas, "", f"Para apagar um: apagar gasto {ultimos[0][0]}"])
