"""Testa o aplicativo em um Android simulado, tocando na tela como uma pessoa.

Roda no GitHub, com o emulador já ligado. Não usa nenhuma chave verdadeira.
"""

import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FOTOS = RAIZ / "android" / "pronto" / "fotos"
SENHA = "senha-de-teste-123"
sys.path.insert(0, str(RAIZ))

import celular  # depois da linha acima, que mostra onde ele está


def adb(*comando):
    resposta = subprocess.run(
        ["adb", *comando], capture_output=True, check=False, timeout=60
    )
    return resposta.stdout


def elementos():
    """Lê o que está na tela: texto, tipo e posição de cada elemento."""
    adb("shell", "rm", "-f", "/sdcard/tela.xml")
    adb("shell", "uiautomator", "dump", "/sdcard/tela.xml")
    conteudo = adb("exec-out", "cat", "/sdcard/tela.xml")
    try:
        return list(ET.fromstring(conteudo).iter("node"))
    except ET.ParseError:
        return []


def esperar(procurado, tipo="", segundos=40):
    """Espera um texto (ou tipo) aparecer e devolve o elemento."""
    limite = time.time() + segundos
    nos = []
    while time.time() < limite:
        nos = elementos()
        for no in nos:
            texto = no.get("text") or no.get("content-desc") or ""
            if procurado in texto and no.get("class", "").endswith(tipo):
                return no
        time.sleep(1)
    foto("falha")
    print(f"FALHOU: não apareceu {procurado!r} {tipo}. Na tela:")
    for no in nos[:60]:
        dados = [no.get(campo) for campo in ("package", "class", "text", "bounds")]
        print("  ", *dados, no.get("content-desc"))
    janela = adb("shell", "dumpsys window | grep -E 'mCurrentFocus|mInputMethodWindow'")
    print(janela.decode())
    print(adb("logcat", "-d", "-t", "25", "*:E").decode(errors="replace"))
    raise SystemExit(1)


def tocar(no):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", no.get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(1)


def escrever(texto):
    adb("shell", "input", "text", texto.replace(" ", "%s"))
    time.sleep(1)


def foto(nome):
    FOTOS.mkdir(parents=True, exist_ok=True)
    (FOTOS / f"{nome}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def abrir_app():
    adb("shell", "am", "force-stop", "app.ultron")
    adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")


def ligar_notebook():
    ambiente = {
        **os.environ,
        "GEMINI_API_KEY": "chave-falsa",
        "CELULAR_SENHA": SENHA,
        "BROWSER": "true",
    }
    processo = subprocess.Popen([sys.executable, "tela.py"], cwd=RAIZ, env=ambiente)
    time.sleep(4)
    return processo


def main():
    notebook = ligar_notebook()
    try:
        abrir_app()
        esperar("Procurar meu notebook")
        time.sleep(2)
        foto("1-conectar")
        tocar(esperar("", tipo="EditText"))
        escrever("8.8.8.8")
        tocar(esperar("Conectar", tipo="Button"))
        esperar("Endereço inválido")
        print("ok: recusa endereço de fora da rede de casa")

        # Para o emulador, 10.0.2.2 é o computador onde ele está rodando.
        tocar(esperar("", tipo="EditText"))
        escrever("10.0.2.2")
        tocar(esperar("Conectar", tipo="Button"))
        esperar(celular.codigo())
        foto("2-codigo")
        print("ok: mostra o mesmo código do notebook")
        tocar(botao_igual())

        esperar("Senha do celular")
        tocar(esperar("", tipo="EditText"))
        escrever(SENHA)
        tocar(esperar("Entrar", tipo="Button"))
        esperar("Em espera")
        tocar(esperar("", tipo="EditText"))
        escrever("/tarefa comprar cafe")
        tocar(esperar("Enviar", tipo="Button"))
        esperar("Tarefa 1 adicionada")
        time.sleep(2)
        foto("3-ultron")
        print("ok: entra com a senha e cria uma tarefa no notebook")

        abrir_app()
        esperar("Em espera")
        print("ok: ao reabrir, entra direto")
    finally:
        notebook.terminate()
        notebook.wait()

    # Outro computador, no mesmo endereço, com outro certificado.
    celular.ARQUIVO.unlink()
    impostor = ligar_notebook()
    try:
        abrir_app()
        esperar("não é o seu notebook")
        time.sleep(1)
        foto("4-impostor")
        print("ok: bloqueia um notebook impostor")
    finally:
        impostor.terminate()


def botao_igual():
    """O Android pode mostrar os botões em maiúsculas."""
    for no in elementos():
        if (no.get("text") or "").lower() == "é igual":
            return no
    raise SystemExit("FALHOU: não achei o botão 'É igual'")


if __name__ == "__main__":
    main()
