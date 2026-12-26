"""Lê seus repositórios do GitHub e propõe mudanças, que só você aceita.

Uma mudança em um arquivo nunca vai direto para o projeto: ela vira um pull request, e
quem decide juntar é você, no site do GitHub.

A chave fica no .env, em GITHUB_TOKEN, e nunca é enviada ao Gemini.
"""

import base64
import os
import re
import time
from urllib.parse import quote

import httpx2

API = "https://api.github.com"
TAMANHO_MAXIMO = 20_000


class ErroGitHub(Exception):
    """Um problema que pode ser explicado ao usuário."""

    codigo = 0


def nome_valido(repositorio):
    """Aceita só o formato dono/nome."""
    return re.fullmatch(r"[\w-]+/(?!\.+$)[\w.-]+", repositorio, re.ASCII) is not None


def pedir(caminho, filtros=None, metodo="GET", dados=None):
    """Faz um pedido ao GitHub e devolve a resposta."""
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        raise ErroGitHub("Falta o GITHUB_TOKEN no arquivo .env.")
    try:
        resposta = httpx2.request(
            metodo,
            API + caminho,
            params=filtros,
            json=dados,
            follow_redirects=metodo == "GET",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=30,
        )
    except httpx2.HTTPError:
        raise ErroGitHub("Não consegui falar com o GitHub.") from None
    if resposta.status_code not in (200, 201):
        motivos = {
            401: "O GitHub recusou o token. Ele pode ter vencido.",
            403: "O token não tem essa permissão, ou o limite de uso acabou.",
            404: "Não encontrei, ou o token não tem acesso.",
            410: "Este repositório está com os problemas (issues) desligados.",
            422: "O GitHub não aceitou os dados.",
        }
        padrao = f"O GitHub respondeu com o erro {resposta.status_code}."
        erro = ErroGitHub(motivos.get(resposta.status_code, padrao))
        erro.codigo = resposta.status_code
        raise erro
    return resposta


def consultar(caminho, **filtros):
    """Devolve os dados de uma consulta."""
    return pedir(caminho, filtros).json()


def baixar(caminho):
    """Devolve o conteúdo de um arquivo."""
    return pedir(caminho).content


def listar():
    """Lista os repositórios que o token alcança, do mais recente ao mais antigo."""
    return "\n".join(
        f"{item['full_name']} ({'privado' if item['private'] else 'público'})"
        f" {item['description'] or ''}".rstrip()
        for item in consultar("/user/repos", sort="updated", per_page=30)
    )


def ver(repositorio, caminho=""):
    """Mostra uma pasta do repositório ou o texto de um arquivo."""
    # ".." poderia desviar a consulta para outra parte do GitHub.
    if ".." in caminho.split("/"):
        raise ErroGitHub("Caminho inválido.")
    endereco = f"/repos/{repositorio}/contents/{quote(caminho.strip('/'))}"
    dados = consultar(endereco.rstrip("/"))
    if isinstance(dados, list):
        return "\n".join(
            item["name"] + ("/" if item["type"] == "dir" else "") for item in dados
        )
    if dados.get("encoding") != "base64":
        raise ErroGitHub("Esse arquivo é grande demais ou não é de texto.")
    try:
        texto = base64.b64decode(dados["content"]).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ErroGitHub("Esse arquivo não é de texto.") from None
    return texto[:TAMANHO_MAXIMO]


def problemas(repositorio):
    """Lista os problemas (issues) e pull requests abertos."""
    return "\n".join(
        f"#{item['number']} {'[PR] ' if 'pull_request' in item else ''}{item['title']}"
        for item in consultar(f"/repos/{repositorio}/issues", per_page=20)
    )


def criar_problema(repositorio, titulo, texto):
    """Abre um problema (issue) e devolve o endereço dele."""
    dados = {"title": titulo, "body": texto}
    caminho = f"/repos/{repositorio}/issues"
    return pedir(caminho, metodo="POST", dados=dados).json()["html_url"]


def comentar(repositorio, numero, texto):
    """Comenta em um problema ou pull request e devolve o endereço do comentário."""
    caminho = f"/repos/{repositorio}/issues/{int(numero)}/comments"
    return pedir(caminho, metodo="POST", dados={"body": texto}).json()["html_url"]


def propor_arquivo(repositorio, caminho, conteudo, explicacao):
    """Cria ou troca um arquivo em um ramo novo e abre um pull request com a mudança."""
    caminho = caminho.strip("/")
    if not caminho or any(parte in ("", ".", "..") for parte in caminho.split("/")):
        raise ErroGitHub("Caminho inválido.")
    raiz = f"/repos/{repositorio}"
    principal = consultar(raiz)["default_branch"]
    ponta = consultar(f"{raiz}/git/ref/heads/{quote(principal)}")["object"]["sha"]
    dados = {
        "message": explicacao,
        "content": base64.b64encode(conteudo.encode()).decode(),
        "branch": f"ultron/{int(time.time())}",
    }
    arquivo = f"{raiz}/contents/{quote(caminho)}"
    try:
        # Para trocar um arquivo, o GitHub exige dizer qual versão está sendo trocada.
        dados["sha"] = consultar(arquivo, ref=principal)["sha"]
    except TypeError:
        raise ErroGitHub("Esse caminho é uma pasta, e não um arquivo.") from None
    except ErroGitHub as erro:
        if erro.codigo != 404:
            raise
    ramo = {"ref": f"refs/heads/{dados['branch']}", "sha": ponta}
    pedir(f"{raiz}/git/refs", metodo="POST", dados=ramo)
    pedir(arquivo, metodo="PUT", dados=dados)
    pedido = {"title": explicacao, "head": dados["branch"], "base": principal}
    pedido["body"] = "Mudança proposta pelo Ultron, com a sua autorização."
    return pedir(f"{raiz}/pulls", metodo="POST", dados=pedido).json()["html_url"]
