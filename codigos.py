"""Roda no notebook um código em Python escrito pelo Gemini, depois do seu "sim".

O código aparece inteiro no pedido, com um resumo do que ele pode fazer. Isto não é uma
jaula: autorizado, ele pode mexer nos mesmos arquivos que você. A trava é a sua leitura.
"""

import ast
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import arquivos
import permissoes
import seguranca

PASTA = Path(__file__).parent / "codigos"
TEMPO = 60  # segundos até ser encerrado
MAXIMO = 6000  # letras do código. Maior que isso, ninguém confere em um pedido.
SAIDA_MAXIMA = 8000

ESCREVE = "muda, move ou cria arquivos"
# O que cada nome costuma fazer, para quem não lê código saber o risco.
SINAIS = {
    "APAGA arquivos": {"remove", "unlink", "rmtree", "rmdir", "removedirs"},
    ESCREVE: {
        "write", "write_text", "write_bytes", "writelines", "rename", "renames",
        "move", "copy", "copy2", "copyfile", "copytree", "mkdir",
        "makedirs", "touch", "truncate", "extractall", "savefig", "save",
    },
    "abre outros programas ou comandos do Windows": {
        "subprocess", "system", "popen", "Popen", "startfile", "spawnl", "spawnv",
        "execv", "multiprocessing",
    },
    "usa a internet": {
        "urllib", "socket", "http", "httpx", "httpx2", "requests", "smtplib", "ftplib",
        "webbrowser", "urlopen", "asyncio",
    },
    "mexe em partes internas do Windows": {"ctypes", "winreg", "_winapi", "msvcrt"},
    "monta outro código na hora, que você não vê aqui": {
        "eval", "exec", "compile", "__import__", "importlib", "marshal", "pickle",
        "runpy", "getattr", "b64decode", "globals", "__builtins__",
    },
}  # fmt: skip
NUNCA = re.compile(r"\.env\b|\.pem\b|dados\.db|/proc/", re.IGNORECASE)


def conferir(codigo):
    """Devolve o motivo para nem mostrar o pedido, ou um texto vazio se puder."""
    if not codigo.strip():
        return "O código está vazio."
    if len(codigo) > MAXIMO:
        return (
            f"O código passa de {MAXIMO} letras. Faça um menor, para dar para conferir."
        )
    # O que você lê no pedido precisa ser igual ao que vai rodar.
    if any(permissoes.limpar(linha) != linha for linha in codigo.split("\n")):
        return "O código tem letras invisíveis."
    if seguranca.tem_chave(codigo):
        return seguranca.BLOQUEADO
    if NUNCA.search(codigo):
        return "O código fala dos arquivos com as suas chaves ou os dados do Ultron."
    try:
        ast.parse(codigo)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as erro:
        return f"O código tem um erro de escrita: {erro}"
    return ""


def abre_para_escrever(chamada):
    """Diz se é um open() que não seja só de leitura. Na dúvida, diz que sim."""
    funcao = chamada.func
    if isinstance(funcao, ast.Name) and funcao.id == "open":
        modos = chamada.args[1:2]
    elif isinstance(funcao, ast.Attribute) and funcao.attr == "open":
        modos = chamada.args[:1]
    else:
        return False
    modos += [um.value for um in chamada.keywords if um.arg in ("mode", None)]
    return any(
        not isinstance(um, ast.Constant) or set(str(um.value)) & set("wax+")
        for um in modos
    )


def riscos(codigo):
    """Lista o que o código parece fazer. Pode não perceber tudo."""
    nomes = set()
    nos = list(ast.walk(ast.parse(codigo)))
    for no in nos:
        if isinstance(no, ast.Name):
            nomes.add(no.id)
        elif isinstance(no, ast.Attribute):
            nomes.add(no.attr)
        elif isinstance(no, ast.Import):
            nomes.update(parte for um in no.names for parte in um.name.split("."))
        elif isinstance(no, ast.ImportFrom):
            nomes.update((no.module or "").split("."))
            nomes.update(um.name for um in no.names)
    achados = [frase for frase, sinais in SINAIS.items() if sinais & nomes]
    if any(isinstance(no, ast.Call) and abre_para_escrever(no) for no in nos):
        achados.append(ESCREVE)
    return list(dict.fromkeys(achados))


def pasta_de_trabalho():
    """Onde o código começa: a pasta do seu .env ou, sem ela, a dos códigos."""
    escolhida = os.getenv("PASTA_ARQUIVOS") and arquivos.pasta_escolhida()
    return escolhida or PASTA


def detalhar(codigo):
    """Monta o texto do pedido: primeiro o risco, depois o código inteiro."""
    achados = riscos(codigo)
    if achados:
        aviso = "ATENÇÃO, este código:\n" + "\n".join(f"- {um}" for um in achados)
    else:
        aviso = (
            "Não vi nada que apague, mude ou envie algo, mas posso não perceber tudo."
        )
    return (
        f"{aviso}\n\nNa dúvida, recuse. Pasta: {pasta_de_trabalho()}\n"
        f"Tempo máximo: {TEMPO} segundos\n\n{codigo}"
    )


def encerrar(processo):
    """Encerra o código e os programas que ele abriu."""
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(processo.pid)],
            capture_output=True,
            check=False,
            creationflags=0x08000000,
        )
    processo.kill()
    processo.wait()


def rodar(codigo):
    """Guarda uma cópia do código, roda e devolve o que ele escreveu."""
    PASTA.mkdir(exist_ok=True)
    arquivo = PASTA / f"{datetime.now():%Y-%m-%d_%H-%M-%S-%f}.py"
    arquivo.write_text(codigo, encoding="utf-8")
    # A saída vai para um arquivo: um programa que ficou aberto não prende o Ultron.
    with tempfile.TemporaryFile() as saida:
        # "-I" não deixa um arquivo da pasta se passar por uma biblioteca do Python.
        processo = subprocess.Popen(
            [sys.executable, "-I", "-X", "utf8", str(arquivo)],
            cwd=pasta_de_trabalho(),
            env=seguranca.ambiente_sem_segredos(),
            stdin=subprocess.DEVNULL,
            stdout=saida,
            stderr=subprocess.STDOUT,
            creationflags=0x08000000 if sys.platform == "win32" else 0,
        )
        try:
            codigo_final = processo.wait(TEMPO)
            fim = "Terminou." if codigo_final == 0 else "Terminou com erro."
        except subprocess.TimeoutExpired:
            encerrar(processo)
            fim = f"Passou de {TEMPO} segundos e foi encerrado."
        saida.seek(0)
        texto = saida.read(SAIDA_MAXIMA * 4).decode("utf-8", errors="replace")
    if len(texto) > SAIDA_MAXIMA:
        texto = f"{texto[:SAIDA_MAXIMA]}\n[o resto não coube]"
    return fim, texto.strip()
