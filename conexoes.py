"""Liga o Ultron a outros serviços: servidores MCP e APIs comuns.

Cada conexão tem um nome e um endereço, guardados no banco. A chave, se houver, fica no
.env com o nome CHAVE_ e o nome da conexão, e nunca é enviada ao Gemini.
"""

import json
import os
import re
from urllib.parse import urlsplit

import httpx2

import atalhos

TAMANHO_MAXIMO = 20_000
METODOS = ("GET", "POST", "PUT", "PATCH", "DELETE")

# O MCP mudou em 2026. O Ultron tenta primeiro o jeito antigo, que quase todos aceitam.
MCP_ANTIGO, MCP_NOVO = "2025-11-25", "2026-07-28"
CAMPO = "io.modelcontextprotocol/"


class ErroConexao(Exception):
    """Um problema que pode ser explicado ao usuário."""


def criar_tabela(banco):
    """Cria a tabela de conexões, se ela ainda não existir."""
    banco.execute(
        "CREATE TABLE IF NOT EXISTS conexoes "
        "(nome TEXT PRIMARY KEY, tipo TEXT, endereco TEXT)"
    )


def listar(banco):
    """Devolve o nome, o tipo (mcp ou api) e o endereço de cada conexão."""
    consulta = "SELECT nome, tipo, endereco FROM conexoes ORDER BY nome"
    return banco.execute(consulta).fetchall()


def endereco_valido(endereco):
    """Aceita só conexões criptografadas, ou um programa neste mesmo computador."""
    if not atalhos.site_valido(endereco):
        return False
    partes = urlsplit(endereco)
    local = partes.hostname in ("127.0.0.1", "localhost")
    return (partes.scheme == "https" or local) and not (partes.query or partes.fragment)


def guardar(banco, nome, tipo, endereco):
    """Cria ou troca uma conexão e devolve uma frase com o resultado."""
    nome = atalhos.sem_acentos(nome)
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,29}", nome):
        return "Nada foi salvo. No nome, use só letras e números, sem espaços."
    if tipo not in ("mcp", "api") or not endereco_valido(endereco):
        return "Nada foi salvo. Exemplo: conectar clima api https://api.exemplo.com"
    with banco:
        banco.execute(
            "INSERT OR REPLACE INTO conexoes VALUES (?, ?, ?)", (nome, tipo, endereco)
        )
    return (
        f"Conexão {nome} guardada. Se ela precisar de uma chave, coloque no .env, "
        f"em {nome_da_chave(nome)}, e abra o Ultron de novo."
    )


def apagar(banco, nome):
    """Apaga a conexão. Devolve False se ela não existir."""
    with banco:
        cursor = banco.execute(
            "DELETE FROM conexoes WHERE nome = ?", (atalhos.sem_acentos(nome),)
        )
    return cursor.rowcount > 0


def buscar(banco, nome):
    """Devolve o nome, o tipo e o endereço da conexão."""
    for conexao in listar(banco):
        if conexao[0] == atalhos.sem_acentos(nome):
            return conexao
    raise ErroConexao(f"Não tenho a conexão {nome}. Para ver a lista, escreva conexões")


def nome_da_chave(nome):
    return f"CHAVE_{nome.upper()}"


def cabecalho_da_chave(nome):
    """Monta o cabeçalho com a chave. Ela pode ser "abc" ou "X-Api-Key: abc"."""
    chave = os.getenv(nome_da_chave(nome), "").strip()
    if not chave:
        return {}
    campo, separador, valor = chave.partition(": ")
    return {campo: valor} if separador else {"Authorization": f"Bearer {chave}"}


def pedir(nome, metodo, endereco, cabecalhos=None, **opcoes):
    """Faz o pedido. As mensagens de erro nunca mostram a chave."""
    try:
        # Sem seguir desvios: a chave iria junto para outro endereço.
        return httpx2.request(
            metodo,
            endereco,
            headers={**(cabecalhos or {}), **cabecalho_da_chave(nome)},
            follow_redirects=False,
            timeout=60,
            **opcoes,
        )
    except (httpx2.HTTPError, httpx2.InvalidURL, ValueError):
        raise ErroConexao(f"Não consegui falar com {nome}.") from None


def conferir(nome, resposta):
    """Explica os erros mais comuns."""
    codigo = resposta.status_code
    if codigo in (401, 403):
        raise ErroConexao(
            f"{nome} recusou o acesso. Confira {nome_da_chave(nome)} no .env."
        )
    if not 200 <= codigo < 300:
        raise ErroConexao(
            f"{nome} respondeu com o erro {codigo}: {resposta.text[:300]}"
        )


def ler_dados(texto):
    """Transforma o texto do Gemini, em JSON, em um conjunto de dados."""
    try:
        dados = json.loads(texto or "{}")
    except ValueError:
        dados = None
    if not isinstance(dados, dict):
        raise ErroConexao("Os dados precisam estar em JSON, entre chaves.")
    return dados


# --- APIs comuns ---


def chamar_api(conexao, pedido, dados):
    """Faz um pedido como "GET /clima" a uma API e devolve o texto da resposta."""
    nome, _, base = conexao
    metodo, _, caminho = pedido.strip().partition(" ")
    metodo, caminho = metodo.upper(), caminho.strip()
    suspeito = ".." in caminho or "\\" in caminho or "%" in caminho or "//" in caminho
    if metodo not in METODOS or not caminho.startswith("/") or suspeito:
        raise ErroConexao("Use um método e um caminho, como GET /clima.")
    endereco = base.rstrip("/") + caminho
    if not endereco_valido(endereco):
        raise ErroConexao("Caminho inválido. Os filtros vão nos dados, em JSON.")
    if metodo in ("GET", "DELETE"):
        resposta = pedir(nome, metodo, endereco, params=dados)
    else:
        resposta = pedir(nome, metodo, endereco, json=dados)
    conferir(nome, resposta)
    return (
        resposta.text[:TAMANHO_MAXIMO] or "Feito. O serviço não devolveu nenhum texto."
    )


# --- Servidores MCP ---


class ServidorMCP:
    """Conversa com um servidor MCP pela internet, uma pergunta por vez."""

    def __init__(self, conexao):
        self.nome, _, self.endereco = conexao
        self.numero = 0
        self.sessao = ""
        self.versao = MCP_ANTIGO
        self.iniciar()

    def iniciar(self):
        """Combina com o servidor qual versão do MCP usar."""
        eu = {"name": "ultron", "version": "1"}
        dados = {"protocolVersion": MCP_ANTIGO, "capabilities": {}, "clientInfo": eu}
        self.versao = ""  # ainda não combinada
        resposta = self.enviar("initialize", dados)
        if resposta.status_code in (401, 403):
            conferir(self.nome, resposta)
        try:
            self.versao = self.resultado(resposta)["protocolVersion"]
        except (ErroConexao, KeyError):
            self.versao = MCP_NOVO  # só aceita o jeito novo, que não tem essa conversa
            return
        self.sessao = resposta.headers.get("mcp-session-id", "")
        self.enviar("notifications/initialized", aviso=True)

    def enviar(self, metodo, dados=None, aviso=False):
        cabecalhos = {"Accept": "application/json, text/event-stream"}
        dados = dict(dados or {})
        if self.versao:
            cabecalhos["MCP-Protocol-Version"] = self.versao
        if self.sessao:
            cabecalhos["Mcp-Session-Id"] = self.sessao
        if self.versao == MCP_NOVO:
            cabecalhos["Mcp-Method"] = metodo
            if "name" in dados:
                cabecalhos["Mcp-Name"] = dados["name"]
            dados["_meta"] = {
                f"{CAMPO}protocolVersion": MCP_NOVO,
                f"{CAMPO}clientInfo": {"name": "ultron", "version": "1"},
                f"{CAMPO}clientCapabilities": {},
            }
        mensagem = {"jsonrpc": "2.0", "method": metodo}
        if dados:
            mensagem["params"] = dados
        if not aviso:
            self.numero += 1
            mensagem["id"] = self.numero
        return pedir(self.nome, "POST", self.endereco, cabecalhos, json=mensagem)

    def resultado(self, resposta):
        """Acha a resposta, que pode vir sozinha ou no meio de outros avisos."""
        if resposta.headers.get("content-type", "").startswith("text/event-stream"):
            blocos = re.split(r"\r?\n\r?\n", resposta.text)
            partes = [
                "\n".join(
                    linha[5:].strip()
                    for linha in bloco.splitlines()
                    if linha.startswith("data:")
                )
                for bloco in blocos
            ]
        else:
            partes = [resposta.text]
        for parte in partes:
            try:
                mensagem = json.loads(parte)
            except ValueError:
                continue
            if not isinstance(mensagem, dict) or mensagem.get("id") != self.numero:
                continue
            if "error" in mensagem:
                motivo = str(mensagem["error"].get("message", ""))[:300]
                raise ErroConexao(f"{self.nome} respondeu com um erro: {motivo}")
            if isinstance(mensagem.get("result"), dict):
                return mensagem["result"]
        conferir(self.nome, resposta)
        raise ErroConexao(f"Não entendi a resposta de {self.nome}. É um servidor MCP?")

    def ferramentas(self):
        """Lista tudo o que o servidor sabe fazer."""
        lista, pagina = [], {}
        for _ in range(10):
            resultado = self.resultado(self.enviar("tools/list", pagina))
            lista += resultado.get("tools", [])
            if not resultado.get("nextCursor"):
                break
            pagina = {"cursor": resultado["nextCursor"]}
        return lista

    def usar(self, ferramenta, dados):
        """Usa uma ferramenta e devolve o texto da resposta."""
        pedido = {"name": ferramenta, "arguments": dados}
        resultado = self.resultado(self.enviar("tools/call", pedido))
        textos = [
            parte["text"]
            if parte.get("type") == "text"
            else f"[{parte.get('type', 'conteúdo')} que não consigo mostrar]"
            for parte in resultado.get("content", [])
        ]
        texto = "\n".join(textos) or json.dumps(
            resultado.get("structuredContent", {}), ensure_ascii=False
        )
        if resultado.get("isError"):
            raise ErroConexao(f"{self.nome} não conseguiu: {texto[:500]}")
        return texto[:TAMANHO_MAXIMO]


def descrever(conexao):
    """Conta o que dá para pedir a uma conexão."""
    nome, tipo, endereco = conexao
    if tipo == "api":
        return f'{nome} é uma API em {endereco}. Em ferramenta, use "GET /caminho".'
    linhas = []
    for um in ServidorMCP(conexao).ferramentas():
        campos = um.get("inputSchema", {})
        obrigatorios = campos.get("required", [])
        partes = [
            f"{campo}{'' if campo in obrigatorios else ' (opcional)'}"
            for campo in campos.get("properties", {})
        ]
        explicacao = " ".join(str(um.get("description", "")).split())[:200]
        linhas.append(
            f"{um['name']}: {explicacao} Dados: {', '.join(partes) or 'nenhum'}"
        )
    return (
        "\n".join(linhas)[:TAMANHO_MAXIMO] or f"{nome} não oferece nenhuma ferramenta."
    )


def preparar(conexao, ferramenta):
    """Confere se dá para fazer o pedido e devolve a função que o faz, com os dados.

    Em um servidor MCP, a ferramenta precisa existir: o Gemini às vezes inventa o nome, e
    você autorizaria à toa.
    """
    if conexao[1] == "api":
        return lambda dados: chamar_api(conexao, ferramenta, dados)
    servidor = ServidorMCP(conexao)
    if ferramenta not in [uma["name"] for uma in servidor.ferramentas()]:
        lista = descrever(conexao)
        raise ErroConexao(f"{ferramenta} não existe em {conexao[0]}. Existem: {lista}")
    return lambda dados: servidor.usar(ferramenta, dados)
