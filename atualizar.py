"""Procura uma versão nova do Ultron no GitHub e troca os arquivos, se você permitir.

A versão nova é baixada em uma pasta temporária e testada ali. Os arquivos só são
trocados se os testes passarem. O .env, as tarefas, as cópias e as chaves nunca mudam.
"""

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv

import banco
import permissoes
import repositorios
import seguranca
from personalidade import NOME

REPOSITORIO = "tabai7/Claude-Ultron"
RAMO = "claude/sleepy-feynman-jdg7oo"  # onde ficam as versões novas
PASTA = Path(__file__).parent
ESPERA = 1200  # segundos: a internet ou o notebook podem estar lentos
REGISTRO = "atualizacao.txt"  # o que os testes disseram, quando algo falha
PESSOAIS = {REGISTRO, ".env", "dados.db", "copias", ".venv", "versao_anterior"}


def versao_instalada(pasta):
    """Devolve o código da versão. O GitHub o escreve em versao.txt ao criar o ZIP."""
    versao = (pasta / "versao.txt").read_text(encoding="utf-8").strip()
    return versao if re.fullmatch(r"[0-9a-f]{40}", versao) else None


def procurar(atual):
    """Devolve a versão nova e a lista do que mudou, ou None se não houver novidade."""
    ultima = repositorios.consultar(
        f"/repos/{REPOSITORIO}/commits", sha=RAMO, per_page=1
    )
    nova = ultima[0]["sha"]
    if nova == atual:
        return None
    try:
        diferenca = repositorios.consultar(
            f"/repos/{REPOSITORIO}/compare/{atual}...{nova}"
        )
        mudancas = [
            item["commit"]["message"].splitlines()[0] for item in diferenca["commits"]
        ]
    except repositorios.ErroGitHub:
        mudancas = []  # A lista é só um extra: sem ela, ainda dá para atualizar.
    return nova, mudancas[-10:]


def rodar(pasta, *comando):
    """Roda o Python em uma pasta, sem as chaves do .env.

    Devolve se deu certo e o que ele escreveu.
    """
    try:
        resultado = subprocess.run(
            [sys.executable, *comando],
            cwd=pasta,
            env=seguranca.ambiente_sem_segredos(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=ESPERA,
        )
    except subprocess.TimeoutExpired:
        return False, "Demorou demais."
    return resultado.returncode == 0, resultado.stdout.decode("utf-8", "replace")


def testar(nova, pasta):
    """Roda os testes da versão nova. Devolve o motivo se ela não puder entrar.

    O antivírus às vezes segura um arquivo por um instante. Por isso, até 3 testes que
    falharem têm uma segunda chance, e só ela decide.
    """
    passou, escrito = rodar(nova, "-m", "unittest")
    if passou:
        return None
    (pasta / REGISTRO).write_text(escrito, encoding="utf-8")
    nomes = sorted(
        set(
            re.findall(r"^(?:ERROR|FAIL): \w+ \((test_[\w.]+)\)", escrito, re.MULTILINE)
        )
    )
    lista = ", ".join(um.rsplit(".", 1)[-1] for um in nomes[:3]) or "nenhum terminou"
    if 0 < len(nomes) <= 3 and rodar(nova, "-m", "unittest", *nomes)[0]:
        print(f"Um teste falhou e passou na segunda vez: {lista}")
        return None
    return f"a versão nova não passou nos testes ({lista}). Detalhes em {REGISTRO}."


def copiar(origem, destino, arquivos):
    for arquivo in arquivos:
        if (origem / arquivo).is_file():
            (destino / arquivo).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origem / arquivo, destino / arquivo)


def instalar(conteudo, versao, pasta):
    """Testa a versão baixada e troca os arquivos. Devolve o motivo se não der."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporaria:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
            pacote.extractall(temporaria)
        (nova,) = Path(temporaria).iterdir()
        if versao_instalada(nova) != versao:
            return "o arquivo baixado não é o esperado"

        bibliotecas = ("-m", "pip", "install", "--no-cache-dir", "-r")
        antigas = (pasta / "requirements.txt").read_text(encoding="utf-8")
        mudou = (nova / "requirements.txt").read_text(encoding="utf-8") != antigas
        if mudou and not rodar(nova, *bibliotecas, "requirements.txt")[0]:
            return "não consegui instalar as bibliotecas"
        print("Testando a versão nova...")
        if problema := testar(nova, pasta):
            if mudou:
                rodar(pasta, *bibliotecas, "requirements.txt")
            return problema

        arquivos = [
            caminho.relative_to(nova)
            for caminho in nova.rglob("*")
            if caminho.is_file()
            and "__pycache__" not in caminho.parts
            and caminho.relative_to(nova).parts[0] not in PESSOAIS
            and caminho.suffix != ".pem"
        ]
        # versao.txt vai por último: se faltar luz no meio, a troca recomeça depois.
        arquivos.sort(key=lambda arquivo: arquivo.name == "versao.txt")
        shutil.rmtree(pasta / "versao_anterior", ignore_errors=True)
        copiar(pasta, pasta / "versao_anterior", arquivos)
        copiar(nova, pasta, arquivos)
    return None


def novidade():
    """Diz, sem instalar nada, se há uma versão nova. Usado quando ele abre sozinho."""
    try:
        atual = versao_instalada(PASTA)
        if atual is None or not os.getenv("GITHUB_TOKEN") or not procurar(atual):
            return ""
    except (repositorios.ErroGitHub, OSError):
        return ""
    return (
        f"Há uma versão nova do {NOME}. Para instalar, feche a janela preta e abra o "
        "iniciar.bat."
    )


def main():
    load_dotenv()
    atual = versao_instalada(PASTA)
    if atual is None:
        return  # Cópia de desenvolvimento, criada com o git.
    if not os.getenv("GITHUB_TOKEN"):
        print("Para receber versões novas, coloque o GITHUB_TOKEN no arquivo .env.")
        return
    try:
        novidade = procurar(atual)
        if novidade is None:
            print(f"O {NOME} está atualizado.")
            return
        versao, mudancas = novidade
        with closing(banco.abrir()) as dados:
            autorizado = permissoes.pedir(
                dados,
                permissoes.perguntar_no_terminal,
                f"instalar a versão nova {versao[:7]}",
                "\n".join(mudancas),
            )
        if not autorizado:
            return
        print("Baixando...")
        conteudo = repositorios.baixar(f"/repos/{REPOSITORIO}/zipball/{versao}")
        problema = instalar(conteudo, versao, PASTA)
    except (repositorios.ErroGitHub, OSError, zipfile.BadZipFile) as erro:
        problema = str(erro)
    if problema:
        print(f"Não atualizei: {problema} A versão atual continua funcionando.")
    else:
        print(f"Pronto: versão {versao[:7]} instalada.")


if __name__ == "__main__":
    main()
