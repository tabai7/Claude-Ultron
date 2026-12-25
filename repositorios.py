"""Lê seus repositórios do GitHub. Este arquivo só consulta: nunca muda nada.

A chave fica no .env, em GITHUB_TOKEN, e nunca é enviada ao Gemini.
"""

import base64
import os
import re
from urllib.parse import quote

import httpx2

API = "https://api.github.com"
TAMANHO_MAXIMO = 20_000


class ErroGitHub(Exception):
    """Um problema que pode ser explicado ao usuário."""


def nome_valido(repositorio):
    """Aceita só o formato dono/nome."""
    return re.fullmatch(r"[\w-]+/(?!\.+$)[\w.-]+", repositorio, re.ASCII) is not None


def pedir(caminho, filtros=None):
    """Faz um pedido de leitura (GET) ao GitHub e devolve a resposta."""
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        raise ErroGitHub("Falta o GITHUB_TOKEN no arquivo .env.")
    try:
        resposta = httpx2.get(
            API + caminho,
            params=filtros,
            follow_redirects=True,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=30,
        )
    except httpx2.HTTPError:
        raise ErroGitHub("Não consegui falar com o GitHub.") from None
    if resposta.status_code != 200:
        motivos = {
            401: "O GitHub recusou o token. Ele pode ter vencido.",
            403: "O token não tem essa permissão, ou o limite de uso acabou.",
            404: "Não encontrei, ou o token não tem acesso.",
        }
        padrao = f"O GitHub respondeu com o erro {resposta.status_code}."
        raise ErroGitHub(motivos.get(resposta.status_code, padrao))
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
