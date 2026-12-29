"""Testa o aplicativo em um Android simulado, tocando na tela como uma pessoa.

Roda no GitHub, com o emulador já ligado. Não usa nenhuma chave verdadeira.
"""

import base64
import http.client
import json
import os
import re
import socket
import ssl
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FOTOS = RAIZ / "android" / "pronto" / "fotos"
SENHA = "senha-de-teste-123"
FORA_DE_CASA = "100.101.102.103"  # criado em .github/workflows/android.yml
VOZ_DO_GOOGLE = (
    "com.google.android.tts/com.google.android.apps.speech.tts.googletts.service"
    ".GoogleTTSRecognitionService"
)
sys.path.insert(0, str(RAIZ))

# Só funciona depois da linha acima, que mostra onde eles estão.
import alertas
import assinar
import banco
import celular
import voz_gemini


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


def mostrar_voz():
    """Mostra qual serviço de voz o Android usa e o que ele anotou sobre isso."""
    for comando in (
        "settings get secure voice_recognition_service",
        "cmd package query-services --brief -a android.speech.RecognitionService",
        "dumpsys package app.vozfalsa | grep -E 'RECORD_AUDIO|enabled='",
        "dumpsys package app.ultron | grep RECORD_AUDIO",
        "appops get app.vozfalsa RECORD_AUDIO",
        "appops get app.ultron RECORD_AUDIO",
        "logcat -d | grep -iE 'recogni|speech|Microfone' | grep -v 'Recognizer choice' | tail -40",
    ):
        print(f"$ {comando}\n" + adb("shell", comando).decode(errors="replace")[:6000])


def mostrar_registro():
    """Mostra o que o Android anotou sobre o aplicativo e a tela da frente."""
    registro = adb("logcat", "-d", "-b", "main,system,crash").decode(errors="replace")
    assuntos = (
        "app.ultron",
        "app.vozfalsa",
        "FATAL",
        "Process: ",
        "AltoFalante",
        "CONSOLE",
    )
    linhas = [n for n in registro.splitlines() if any(a in n for a in assuntos)]
    print("REGISTRO:", *(linha[:230] for linha in linhas[-70:]), sep="\n  ")


def textos():
    return [no.get("text") for no in elementos() if no.get("text")]


def reler_tela():
    """Faz o leitor de tela do Android simulado olhar de novo.

    Com a página parada, ele às vezes guarda só um pedaço dela. A tela fica um pouco mais
    baixa e volta, o que não recarrega nada. A foto mostra como estava antes disso.
    """
    print("aviso: o leitor de tela pode ter visto só um pedaço; olhando de novo")
    foto_no_registro()
    adb("shell", "wm", "size", "720x1560")
    time.sleep(2)
    adb("shell", "wm", "size", "720x1600")
    time.sleep(2)


def esperar(procurado, tipo="", segundos=40):
    """Espera um texto (ou tipo) aparecer e devolve o elemento."""
    limite = time.time() + segundos
    nos = []
    vezes = 0
    while time.time() < limite:
        nos = elementos()
        for no in nos:
            texto = no.get("text") or no.get("content-desc") or ""
            if procurado in texto and no.get("class", "").endswith(tipo):
                return no
        do_ultron = any(no.get("package") == "app.ultron" for no in nos)
        if do_ultron and vezes < 3 and time.time() > limite - segundos / 2:
            vezes += 1
            reler_tela()
            if vezes > 1:
                # Ainda falta: sai e volta ao aplicativo, que continua na mesma página.
                adb("shell", "input", "keyevent", "HOME")
                time.sleep(2)
                adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")
                # Cada olhada liga e desliga o leitor. Um tempo sem olhar deixa a página
                # montar de novo, do começo, o que mostra a ele.
                time.sleep(12)
            limite = max(limite, time.time() + 15)
        time.sleep(1)
    foto("falha")
    foto_no_registro()
    print(f"FALHOU: não apareceu {procurado!r} {tipo}. Na tela:")
    for no in nos[:60]:
        dados = [no.get(campo) for campo in ("package", "class", "text", "bounds")]
        print("  ", *dados, no.get("content-desc"))
    janela = adb("shell", "dumpsys window | grep -E 'mCurrentFocus|mInputMethodWindow'")
    print(janela.decode())
    mostrar_registro()
    mostrar_voz()
    raise SystemExit(1)


def tocar(no):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", no.get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(1)


DISCO = ["Notebook", "Tarefas", "Início", "Conversa", "Ajustes"]


def girar_disco(lugar):
    """Gira o disco até um lugar. Se o nome não couber na tela, passa pelo vizinho."""
    for _ in range(12):
        botoes = [n for n in elementos() if n.get("class", "").endswith("Button")]
        nomes = [
            (n.get("text") or n.get("content-desc") or "").split(" ")[0] for n in botoes
        ]
        visiveis = {um: no for um, no in zip(nomes, botoes, strict=True) if um in DISCO}
        if visiveis:
            perto = min(
                visiveis, key=lambda um: abs(DISCO.index(um) - DISCO.index(lugar))
            )
            tocar(visiveis[perto])
            if perto == lugar:
                return
        time.sleep(1)
    foto("falha")
    raise SystemExit(f"FALHOU: {lugar} não está no disco")


def conversar():
    """Vai para a conversa, onde ficam o campo e o botão da foto."""
    if not [n for n in elementos() if n.get("text") == "Foto"]:
        girar_disco("Conversa")


def tocar_no_globo():
    """Toca no meio do holograma, que faz o mesmo que o botão "Falar"."""
    pagina = next(n for n in elementos() if n.get("class", "").endswith("WebView"))
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", pagina.get("bounds")))
    # O lugar do globo vem de "#palco", em estilo.css.
    ponto = str((x1 + x2) // 2), str(y1 + (y2 - y1) * 35 // 100)
    adb("shell", "input", "tap", *ponto)
    time.sleep(1)


def escrever(texto):
    adb("shell", "input", "text", texto.replace(" ", "%s"))
    time.sleep(1)


def foto(nome):
    FOTOS.mkdir(parents=True, exist_ok=True)
    (FOTOS / f"{nome}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def foto_no_registro():
    """Escreve uma foto reduzida no registro, para ver uma falha sem baixar nada."""
    dados = adb("exec-out", "screencap")
    if len(dados) < 16:
        return
    largura, altura = struct.unpack_from("<II", dados)
    pontos = (
        16 + (y * largura + x) * 4
        for y in range(0, altura, 4)
        for x in range(0, largura, 4)
    )
    reduzida = b"".join(dados[ponto : ponto + 3] for ponto in pontos)
    texto = base64.b64encode(zlib.compress(reduzida, 9)).decode()
    print(f"FOTO {largura // 4}x{altura // 4} {texto}")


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
    processo = subprocess.Popen(
        [sys.executable, "android/teste/notebook.py"], cwd=RAIZ, env=ambiente
    )
    time.sleep(4)
    return processo


def sudo(*comando):
    subprocess.run(["sudo", *comando], check=True, timeout=20)


def caminho_de_casa(aberto):
    """Abre ou corta o Wi-Fi de casa. Sem ele, só resta a rede particular."""
    regra = f"INPUT -p tcp --dport {celular.PORTA} ! -d {FORA_DE_CASA} -j DROP"
    sudo("iptables", "-D" if aberto else "-I", *regra.split())
    try:
        socket.create_connection(("127.0.0.1", celular.PORTA), timeout=2).close()
        passou = True
    except OSError:
        passou = False
    assert passou == aberto, "o corte do Wi-Fi simulado não funcionou"


def receber(texto, endereco="127.0.0.1"):
    """Cria uma tarefa no notebook, espera aparecer no celular e devolve a demora."""
    inicio = time.time()
    dizer_no_notebook(f"/tarefa {texto}", endereco)
    esperar(f"adicionada: {texto}", segundos=60)
    return f"{time.time() - inicio:.0f} s"


def dizer_no_notebook(texto, endereco="127.0.0.1"):
    """Envia uma mensagem como se fosse a janela do notebook."""
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE  # É o próprio computador de teste.
    conexao = http.client.HTTPSConnection(
        endereco, celular.PORTA, timeout=20, context=contexto
    )
    dados = json.dumps({"texto": texto, "origem": "notebook"})
    conexao.request("POST", "/api/mensagem", dados, {"X-Acesso": SENHA})
    assert conexao.getresponse().status == 200


def falas_do_notebook():
    """Lê a conversa como a janela do notebook, para saber o que chegou."""
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE  # É o próprio computador de teste.
    conexao = http.client.HTTPSConnection(
        "127.0.0.1", celular.PORTA, timeout=20, context=contexto
    )
    conexao.request("GET", "/api/estado?desde=0", headers={"X-Acesso": SENHA})
    return json.loads(conexao.getresponse().read())["falas"]


def fotos_recebidas():
    falas = falas_do_notebook()
    return sum(fala["texto"].startswith("Foto enviada.") for fala in falas)


def enviar_foto(nome):
    """Com a foto já escolhida, confere a prévia, envia e vê se o notebook recebeu."""
    esperar("Esta foto será enviada")
    foto(nome)
    antes = fotos_recebidas()
    tocar(esperar("Enviar", tipo="Button"))
    esperar_que(lambda: fotos_recebidas() > antes, "a foto não chegou ao notebook")
    esperar("Em espera")


def na_tela():
    """Resume a tela: o texto ou a descrição de cada elemento."""
    nomes = [no.get("text") or no.get("content-desc") for no in elementos()]
    return [nome for nome in nomes if nome]


def usar_camera():
    """Passa pelas perguntas do aplicativo de câmera, tira a foto e confirma."""
    perguntas = ("While using the app", "Allow", "Next", "No thanks", "OK", "Got it")
    tirou = False
    for _ in range(20):
        nos = {
            (n.get("text") or n.get("content-desc") or "").lower(): n
            for n in elementos()
        }
        print("câmera:", [nome for nome in nos if nome])
        if any(n.get("package") == "app.ultron" for n in nos.values()) and tirou:
            return
        pergunta = next((nos[p.lower()] for p in perguntas if p.lower() in nos), None)
        pronto = next(
            (no for nome, no in nos.items() if nome in ("done", "review done")), None
        )
        if pronto is not None and tirou:
            tocar(pronto)
        elif pergunta is not None:
            tocar(pergunta)
        else:
            adb("shell", "input", "keyevent", "CAMERA")
            tirou = True
        time.sleep(2)
    foto_no_registro()
    raise SystemExit("FALHOU: a câmera não terminou")


def testar_fotos():
    # Uma foto que já está no celular.
    FOTOS.mkdir(parents=True, exist_ok=True)
    (FOTOS / "papel.png").write_bytes(adb("exec-out", "screencap", "-p"))
    adb("shell", "mkdir", "-p", "/sdcard/DCIM/Camera")
    adb("push", str(FOTOS / "papel.png"), "/sdcard/DCIM/Camera/papel.png")
    procurar = "content call --method scan_volume --uri content://media"
    adb("shell", f"{procurar} --arg external_primary")
    conversar()
    tocar(esperar("Foto", tipo="Button"))
    esperar("Camera")
    foto("5-escolha")
    tocar(esperar("Media"))
    time.sleep(3)
    print("galeria:", na_tela())
    tocar(esperar("taken on"))
    enviar_foto("5-previa")
    sobra = adb("shell", "su 0 ls /data/data/app.ultron/cache").decode()
    assert "foto.jpg" not in sobra, sobra
    print("ok: enviou uma foto que já estava no celular")

    # Uma foto nova, com o aplicativo de câmera do Android.
    conversar()
    tocar(esperar("Foto", tipo="Button"))
    tocar(esperar("Camera"))
    time.sleep(4)
    usar_camera()
    enviar_foto("5-previa-camera")
    sobra = adb("shell", "su 0 ls /data/data/app.ultron/cache").decode()
    assert "foto.jpg" not in sobra, sobra
    print("ok: tirou uma foto, enviou e não deixou cópia no celular")

    # Desistir da escolha não pode deixar o botão preso.
    for _ in range(2):
        conversar()
        tocar(esperar("Foto", tipo="Button"))
        esperar("Media")
        adb("shell", "input", "keyevent", "BACK")
        esperar("Em espera")
    print("ok: desistir da foto não prende o botão")


def tela_aberta():
    """Devolve o aplicativo que está na frente."""
    registro = adb("shell", "dumpsys activity activities").decode(errors="replace")
    achado = re.search(r"(?:topR|mR|R)esumedActivity[:=].*? (\S+)/", registro)
    return achado.group(1) if achado else ""


def pedir_ao_celular(ordem, resultado, espera_abrir=""):
    """Pede algo ao celular e volta ao Ultron para ler o que ele contou."""
    conversar()
    tocar(esperar("", tipo="EditText"))
    escrever(f"celular {ordem}")
    tocar(esperar("Enviar", tipo="Button"))
    time.sleep(4)
    aberto = tela_aberta()
    print(f"{ordem}: abriu {aberto}")
    foto(f"5-celular-{ordem.split()[0]}")
    adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")
    esperar(resultado)
    esperar("Em espera")
    assert espera_abrir in aberto, aberto


def testar_acoes():
    pedir_ao_celular("alarme 06:45", "Alarme às 06:45")
    proximo = adb("shell", "settings get system next_alarm_formatted").decode()
    print("próximo alarme do Android:", proximo.strip())
    assert "6:45" in proximo, "o alarme não foi criado"
    print("ok: criou um alarme no relógio do celular")
    # Longo, para não tocar no meio dos outros testes e cobrir a tela.
    pedir_ao_celular("timer 90", "Timer de 90 min")
    print("ok: criou um timer")
    pedir_ao_celular("ligar 11 3333-4444", "Discador aberto com 1133334444", "dialer")
    print("ok: abriu o discador, sem ligar")
    pedir_ao_celular("aplicativo settings", "Aplicativo: settings", "settings")
    print("ok: abriu um aplicativo pelo nome")
    pedir_ao_celular("aplicativo xyzw", "Não encontrei esse aplicativo", "app.ultron")
    pedir_ao_celular("whatsapp", "Não encontrei o WhatsApp", "app.ultron")
    print("ok: explica quando o aplicativo não está instalado")
    pedir_ao_celular("mapa Avenida Paulista", "Mapa: Avenida Paulista")
    testar_ajustes_do_celular()
    pedir_ao_celular("lanterna ligar", "anterna", "app.ultron")
    print("lanterna:", [texto for texto in textos() if "anterna" in texto][-1])


def volume(canal):
    """O volume que o Android diz ter em um canal: 2 é o toque e 3 é a mídia."""
    texto = adb("shell", f"cmd media_session volume --stream {canal} --get").decode()
    achado = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", texto)
    assert achado, texto
    return round(100 * int(achado[1]) / int(achado[3]))


def ajuste(nome):
    return adb("shell", f"settings get system {nome}").decode().strip()


def testar_ajustes_do_celular():
    """Volume, toque, brilho e bateria, com e sem as permissões do Android."""
    dizer("volume da midia em 40", "Volume da mídia do celular em 40%")
    assert abs(volume(3) - 40) <= 6, volume(3)
    dizer("volume do toque em 100", "Volume do toque do celular em 100%")
    assert volume(2) == 100, volume(2)
    dizer("abaixa o volume do toque", "Volume do celular agora em")
    assert 0 < volume(2) < 100, volume(2)
    print("ok: mudou o volume da mídia e o do toque")
    dizer("bateria do celular", "Bateria do celular: 100%")

    # Sem a permissão, ele abre a tela certa do Android e explica.
    for frase, pergunta in (
        ("celular no silencioso", "Falta uma permissão"),
        ("brilho do celular em 40", "Permitir modificar"),
    ):
        conversar()
        tocar(esperar("", tipo="EditText"))
        escrever(frase)
        tocar(esperar("Enviar", tipo="Button"))
        time.sleep(4)
        aberto = tela_aberta()
        assert "settings" in aberto, aberto
        foto(f"5-permissao-{frase.split()[0]}")
        adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")
        esperar(pergunta)
    print("ok: sem a permissão, abre a tela certa e explica")
    adb("shell", "cmd notification allow_dnd app.ultron")
    adb("shell", "appops set app.ultron WRITE_SETTINGS allow")
    dizer("celular no silencioso", "Celular no silencioso")
    time.sleep(1)
    modo = adb("shell", "settings get global mode_ringer").decode().strip()
    assert modo == "0", modo
    dizer("volume do toque em 60", "Volume do toque do celular em 60%")
    assert abs(volume(2) - 60) <= 8, volume(2)
    dizer("ligar o nao perturbe", "Não perturbe ligado")
    assert adb("shell", "settings get global zen_mode").strip() == b"1"
    dizer("desligar o nao perturbe", "Não perturbe desligado")
    assert adb("shell", "settings get global zen_mode").strip() == b"0"
    dizer("brilho do celular em 40", "Brilho do celular em 40%")
    assert ajuste("screen_brightness") == "102", ajuste("screen_brightness")
    pedir_ao_celular("girar_tela desligar", "A tela do celular não gira mais")
    assert ajuste("accelerometer_rotation") == "0"
    pedir_ao_celular("tela_acesa 10", "apaga depois de 10 min")
    assert ajuste("screen_off_timeout") == "600000", ajuste("screen_off_timeout")
    pedir_ao_celular("configuracao bluetooth", "Abri as configurações", "settings")
    print("ok: silencioso, Não perturbe, brilho e tela mudaram de verdade")


def testar_foto_pedida():
    """O Ultron pega a foto, e só a envia depois do seu toque."""
    antes = fotos_recebidas()
    conversar()
    tocar(esperar("", tipo="EditText"))
    escrever("celular foto camera 1")
    tocar(esperar("Enviar", tipo="Button"))
    tocar(esperar("Allow all"))
    esperar("Já posso pegar as suas fotos")
    print("ok: pediu a permissão das fotos")
    dizer("celular foto camera 1", "Confira e toque em enviar")
    esperar("Esta foto será enviada")
    foto("5-foto-pedida")
    assert fotos_recebidas() == antes, "enviou sem o toque"
    tocar(esperar("Enviar", tipo="Button"))
    esperar_que(lambda: fotos_recebidas() > antes, "a foto não chegou ao notebook")
    esperar("Em espera")
    dizer("celular foto captura 90", "Não achei essa foto")
    print("ok: pegou a última foto e só a enviou com o toque")


def rolar_limites():
    adb("shell", "input", "swipe", "300", "1100", "300", "300", "300")
    time.sleep(1)


def notificar(etiqueta, texto, opcoes):
    """Cria uma notificação de mentira, de outro aplicativo."""
    adb("shell", f"cmd notification post {opcoes} {etiqueta} '{texto}'")


def testar_mensagens():
    """Instala o aplicativo opcional, libera e lê as mensagens que chegarem."""
    dizer("mensagens", "falta instalar o Ultron Mensagens")
    abrir_limites()
    esperar("Avisos em segundos")
    rolar_limites()
    foto("5-limites-acessos")
    tocar(esperar("Instalar", tipo="Button"))
    # A pergunta é do Android. Se ele não confiar no Ultron para instalar, falha aqui.
    tocar(esperar("Install", segundos=60))
    esperar_que(
        lambda: b"app.ultron.mensagens" in adb("shell", "pm list packages app.ultron"),
        "não instalou",
    )
    adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")
    esperar("Em espera")
    permissoes = adb("shell", "dumpsys package app.ultron.mensagens").decode()
    assert "android.permission.INTERNET" not in permissoes
    print("ok: instalou o Ultron Mensagens pelo notebook, sem acesso à internet")

    conversar()
    tocar(esperar("", tipo="EditText"))
    escrever("mensagens")
    tocar(esperar("Enviar", tipo="Button"))
    time.sleep(4)
    aberto = tela_aberta()
    assert "settings" in aberto, aberto
    foto("5-permissao-mensagens")
    ouvinte = "app.ultron.mensagens/app.ultron.mensagens.Ouvinte"
    adb("shell", f"cmd notification allow_listener {ouvinte}")
    adb("shell", "am", "start", "-W", "-n", "app.ultron/.Principal")
    esperar("permita o Ultron Mensagens")
    time.sleep(3)
    conversa = "-S messaging --conversation Ana --message 'Ana:chego as oito'"
    notificar("conversa", "nova", conversa)
    notificar("loja", "tudo pela metade", "-t Promocao")
    time.sleep(3)
    foto("5-notificacoes")
    dizer("mensagens da ana", "chego as oito")
    assert not any("pela metade" in um for um in textos())
    dizer("notificacoes", "Promocao")
    foto("5-mensagens")
    # O que foi lido fica só no celular.
    falas = [fala["texto"] for fala in falas_do_notebook()]
    assert not any("chego as oito" in fala for fala in falas), falas
    # Outro aplicativo não consegue pedir as mensagens: nem o próprio Android de testes.
    uri = "--uri content://app.ultron.mensagens --method ler"
    resposta = subprocess.run(
        ["adb", "shell", f"content call {uri}"], capture_output=True, check=False
    )
    assert b"chego as oito" not in resposta.stdout, resposta.stdout
    print("ok: leu as mensagens, que não saem do celular nem vão a outro aplicativo")


def guardado(nome):
    """Lê um dado que o aplicativo guardou no celular."""
    arquivo = "/data/data/app.ultron/shared_prefs/ultron.xml"
    texto = adb("shell", "su", "0", "cat", arquivo).decode()
    achado = re.search(rf'name="{nome}"(?: value="(\w+)"|>([^<]*)<)', texto)
    return (achado[1] or achado[2]) if achado else None


def vigiar_agora():
    """Adianta a olhada que o celular dá sozinho a cada 15 minutos."""
    print(adb("shell", "cmd jobscheduler run -f app.ultron 1").decode().strip())


def testar_automacoes():
    """Tudo com o aplicativo fechado, e o notebook aberto."""
    sudo("ip", "link", "set", "particular", "up")
    aviso = RAIZ / "bateria_fraca"
    adb("shell", "input", "keyevent", "HOME")
    time.sleep(2)
    esperar_que(app_fechado, "o aplicativo não fechou")
    dizer_no_notebook("/tarefa regar as plantas ao chegar em casa")
    dizer_no_notebook("/timer 1")
    aviso.touch()
    time.sleep(75)  # o notebook confere a bateria uma vez por minuto
    aviso.unlink()
    # O aplicativo foi fechado lá em cima. Se o aviso já chegou, foi a olhada de cada 15
    # minutos, que caiu neste minuto.
    if aviso_na_tela("Bateria do notebook fraca"):
        print("o celular olhou sozinho, antes da hora do teste")
    vigiar_agora()
    esperar_que(
        lambda: aviso_na_tela("Bateria do notebook fraca"), "sem o aviso da bateria"
    )
    esperar_que(lambda: aviso_na_tela("Timer terminou"), "o timer não avisou")
    print("ok: a bateria fraca e o timer do notebook avisam com o aplicativo fechado")

    adb("shell", "cmd", "statusbar", "expand-notifications")
    time.sleep(1)
    foto("5-avisos-do-notebook")
    adb("shell", "cmd", "statusbar", "collapse")

    # Um timer que ainda vai tocar, criado depois de o aplicativo fechar.
    antes = marcados()
    dizer_no_notebook("/timer 30")
    vigiar_agora()
    esperar_que(lambda: marcados() == antes + 1, "o timer novo não foi marcado")
    print("ok: um timer criado no notebook chega ao celular fechado")

    # Em casa o tempo todo: não pode dizer que você chegou.
    assert guardado("saiu_em") is None
    assert "regar as plantas" in guardado("em_casa"), guardado("em_casa")
    caminho_de_casa(aberto=False)
    vigiar_agora()
    esperar_que(lambda: guardado("saiu_em"), "não percebeu que saiu de casa")
    print("ok: percebeu que saiu de casa")
    # Uma volta rápida não conta.
    caminho_de_casa(aberto=True)
    vigiar_agora()
    esperar_que(lambda: guardado("saiu_em") is None, "não percebeu a volta")
    assert not aviso_na_tela("chegou em casa")
    print("ok: uma queda rápida do Wi-Fi não conta como chegar em casa")

    # Agora sai do Wi-Fi de verdade. No modo avião, não conta.
    adb("shell", "svc wifi disable")
    time.sleep(5)
    adb("shell", "settings put global airplane_mode_on 1")
    vigiar_agora()
    time.sleep(5)
    assert guardado("saiu_em") is None
    adb("shell", "settings put global airplane_mode_on 0")
    vigiar_agora()
    esperar_que(lambda: guardado("saiu_em"), "não percebeu a segunda saída")
    esperar_que(app_fechado, "o aplicativo não fechou")
    # Finge que você saiu faz tempo.
    troca = 's/name=.saiu_em. value=.[0-9]*./name="saiu_em" value="1"/'
    arquivo = "/data/data/app.ultron/shared_prefs/ultron.xml"
    adb("shell", f"su 0 sed -i '{troca}' {arquivo}")
    assert guardado("saiu_em") == "1", guardado("saiu_em")
    # Daqui em diante, ninguém adianta nada: o celular precisa perceber sozinho.
    adb("shell", "svc wifi enable")
    inicio = time.time()
    esperar_que(lambda: aviso_na_tela("chegou em casa"), "não avisou em casa", 120)
    assert aviso_na_tela("regar as plantas")
    print(f"ok: lembrou ao entrar no Wi-Fi de casa, em {time.time() - inicio:.0f} s")
    sudo("ip", "link", "set", "particular", "down")
    abrir_app()
    esperar("Em espera")


def dizer(texto, resposta):
    """Escreve no aplicativo e espera a resposta."""
    conversar()
    tocar(esperar("", tipo="EditText"))
    escrever(texto)
    tocar(esperar("Enviar", tipo="Button"))
    esperar(resposta)


def abrir_limites():
    """Tira da frente um aviso que cubra o botão e abre o painel."""
    adb("shell", "input", "swipe", "360", "160", "360", "5", "150")
    time.sleep(1)
    girar_disco("Ajustes")
    tocar(esperar("Sem limites", tipo="Button"))


def testar_sem_nunca_ter_conectado():
    """O celular funciona antes mesmo de conhecer o notebook."""
    tocar(esperar("Usar sem o notebook", tipo="Button"))
    esperar("Sem o notebook")
    dizer("lembrar: gosto de cafe", "Memória 1 guardada")
    foto("1-sozinho")
    print("ok: funciona sem nunca ter visto o notebook")

    # Uma chave falsa, enviada ao Gemini de verdade: ele precisa recusar.
    girar_disco("Ajustes")
    tocar(esperar("Sem limites", tipo="Button"))
    campos = [n for n in elementos() if n.get("class", "").endswith("EditText")]
    tocar(campos[-1])
    escrever("chave-falsa-para-o-teste-123")
    tocar(esperar("Guardar", tipo="Button"))
    esperar("Apagar a chave")
    foto("1-sem-limites")
    guardada = guardado("chave")
    assert guardada and "falsa" not in guardada, guardada
    tocar(esperar("Fechar", tipo="Button"))
    dizer("oi", "recusou a chave")
    print("ok: guardou a chave criptografada e falou direto com o Gemini")
    tocar(esperar("Buscar notebook", tipo="Button"))
    esperar("Procurar meu notebook")


def testar_ligacao():
    """Com a ligação aberta, uma novidade chega sozinha, com o aplicativo escondido."""
    abrir_limites()
    tocar(esperar("Ligar", tipo="Button"))
    esperar("Desligar", tipo="Button")
    foto("5-limites-ligado")
    tocar(esperar("Fechar", tipo="Button"))
    adb("shell", "input", "keyevent", "HOME")
    esperar_que(lambda: aviso_na_tela("Ligado ao notebook"), "a ligação não começou")
    time.sleep(5)
    demoras = []
    for vez in range(3):
        antes = marcados()
        inicio = time.time()
        dizer_no_notebook(f"/timer {40 + vez}")
        esperar_que(lambda antes=antes: marcados() > antes, "a novidade não chegou")
        demoras.append(time.time() - inicio)
    print(
        "ok: novidades com o aplicativo escondido em", [f"{d:.0f} s" for d in demoras]
    )
    assert max(demoras) < 15, demoras

    # Se o Android encerrar o aplicativo, a ligação volta sozinha.
    adb("shell", "su", "0", "kill", "-9", processo())
    esperar_que(lambda: aviso_na_tela("Ligado ao notebook"), "não voltou", 90)
    antes = marcados()
    dizer_no_notebook("/timer 50")
    esperar_que(lambda: marcados() > antes, "não chegou depois de voltar", 30)
    print("ok: a ligação volta sozinha se o Android encerrar o aplicativo")
    abrir_app()
    esperar("Em espera")
    abrir_limites()
    tocar(esperar("Desligar", tipo="Button"))
    esperar("Avisos em segundos")
    tocar(esperar("Fechar", tipo="Button"))
    esperar_que(lambda: not aviso_na_tela("Ligado ao notebook"), "não desligou")
    print("ok: a ligação desliga quando você pede")


def testar_botao_suspender():
    """O aviso de que o notebook ficou ligado tem um botão que o suspende."""
    with banco.abrir() as dados:
        alertas.criar(
            dados,
            datetime.now(),
            "O notebook ficou ligado",
            "Posso suspender?",
            botao="suspender",
        )
    dados.close()
    adb("shell", "input", "keyevent", "HOME")
    esperar_que(app_fechado, "o aplicativo não fechou")
    vigiar_agora()
    esperar_que(lambda: aviso_na_tela("ficou ligado"), "sem o aviso do notebook")
    adb("shell", "cmd", "statusbar", "expand-notifications")
    time.sleep(1)
    foto("5-suspender")
    if "suspender" not in [um.lower() for um in textos()]:
        tocar(esperar("O notebook ficou ligado"))
    tocar(next(no for no in elementos() if (no.get("text") or "") == "Suspender"))
    esperar_que(
        lambda: any("/notebook suspender" in f["texto"] for f in falas_do_notebook()),
        "o pedido não chegou ao notebook",
    )
    esperar_que(lambda: aviso_na_tela("vai suspender"), "não contou o resultado")
    print("ok: o botão do aviso pede para o notebook suspender")
    adb("shell", "cmd", "statusbar", "collapse")
    abrir_app()
    esperar("Em espera")


def ir_para(norte):
    """Leva o celular simulado para um lugar, em graus ao norte da casa."""
    lugar = f"--location {-23.55 + norte:.5f},-46.63 --accuracy 10"
    for forma in ("fused", "network", "gps"):
        adb(
            "shell",
            f"cmd location providers set-test-provider-location {forma} {lugar}",
        )


def olhar_onde_esta():
    """Adianta a olhada na localização, que o celular faz sozinho."""
    adb("shell", "su 0 am start-foreground-service -n app.ultron/.Ligacao -a olhar")


def testar_chegada_sem_notebook():
    """O notebook está desligado: só a localização pode perceber a chegada."""
    for permissao in ("FINE", "COARSE", "BACKGROUND"):
        nome = f"android.permission.ACCESS_{permissao}_LOCATION"
        adb("shell", f"pm grant app.ultron {nome}")
    adb("shell", "cmd location set-location-enabled true")
    adb("shell", "appops set 2000 android:mock_location allow")
    adb("shell", "appops set 0 android:mock_location allow")
    for forma in ("fused", "network", "gps"):
        for ordem in (
            f"add-test-provider {forma}",
            f"set-test-provider-enabled {forma} true",
        ):
            print(adb("shell", f"cmd location providers {ordem} 2>&1").decode().strip())
    dizer("/tarefa fechar a janela ao chegar em casa", "fechar a janela")
    ir_para(0)
    abrir_limites()
    tocar(esperar("Estou em casa", tipo="Button"))
    ir_para(0)
    esperar("aqui é a sua casa")
    print("ok: guardou o lugar da casa")
    olhar_onde_esta()
    ir_para(0.05)  # uns 5 quilômetros
    olhar_onde_esta()
    esperar_que(lambda: guardado("casa_fora") == "true", "não percebeu a saída")
    assert not aviso_na_tela("fechar a janela")
    ir_para(0.0005)
    olhar_onde_esta()
    esperar_que(lambda: aviso_na_tela("fechar a janela"), "não percebeu a chegada")
    print("ok: percebeu a chegada em casa com o notebook desligado")
    # Tocar no aviso abre o aplicativo, e o aviso some.
    adb("shell", "cmd", "statusbar", "expand-notifications")
    tocar(esperar("Você chegou em casa"))
    esperar_que(lambda: not aviso_na_tela("chegou em casa"), "o aviso não sumiu")
    esperar("Sem o notebook")
    print("ok: tocar no aviso abre o aplicativo")
    abrir_limites()
    tocar(esperar("Esquecer", tipo="Button"))
    esperar("Estou em casa")
    assert guardado("casa_lat") is None
    tocar(esperar("Fechar", tipo="Button"))
    print("ok: esqueceu o lugar da casa")


def conferir_travamentos():
    """Os avisos de erro ficam escondidos no teste; por isso, lê o registro."""
    registro = adb("logcat", "-d", "-b", "main,system,crash").decode(errors="replace")
    for linha in registro.splitlines():
        if "ANR in app.ultron" in linha or "Process: app.ultron" in linha:
            print(registro[-6000:])
            raise SystemExit(f"FALHOU: o aplicativo travou: {linha}")
    print("ok: o aplicativo não travou nenhuma vez")


def marcados():
    """Conta os lembretes que o Android tem marcados para o aplicativo."""
    alarmes = adb("shell", "dumpsys alarm").decode(errors="replace")
    pendentes = alarmes.split("Alarm Stats:")[0]
    return pendentes.count("tag=*walarm*:app.ultron.AVISAR")


def aviso_na_tela(texto):
    avisos = adb("shell", "dumpsys notification --noredact").decode(errors="replace")
    ativos = avisos.split("Notification List:", 1)[-1].split("mArchive")[0]
    return "pkg=app.ultron" in ativos and texto in ativos


def processo():
    return adb("shell", "pidof", "app.ultron").decode().strip()


def leu(texto):
    """Confere o que a voz falsa recebeu para ler."""
    registro = adb("logcat", "-d", "-s", "AltoFalante").decode(errors="replace")
    # Cada linha do texto lido vira uma linha do registro. Só a primeira leva "LEU:".
    return "LEU:" in registro and texto in registro.split("LEU:", 1)[1]


def usou_voz(nome):
    registro = adb("logcat", "-d", "-s", "AltoFalante").decode(errors="replace")
    return f"VOZ: pt-br-x-abc-{nome}" in registro


def botoes_de_voz():
    return [n for n in elementos() if n.get("class", "").endswith("RadioButton")]


def testar_voz_do_gemini(botao, nome):
    lidos, sem_limite = RAIZ / "lidos.txt", RAIZ / "sem_limite"
    lidos.unlink(missing_ok=True)
    adb("logcat", "-c")
    tocar(botao)
    esperar_que(lidos.exists, "não pediu a voz do Gemini ao notebook")
    assert lidos.read_text(encoding="utf-8").startswith(f"{nome}: Eu sou o Ultron")
    time.sleep(4)
    assert "LEU:" not in adb("logcat", "-d", "-s", "AltoFalante").decode(), (
        "falou com a voz do celular em vez da do Gemini"
    )
    sem_limite.touch()
    tocar(botao)
    esperar_que(lambda: leu("Eu sou o Ultron"), "sem o Gemini, ficou mudo")
    sem_limite.unlink()
    lidos.unlink()
    esperar_que(lambda: not falas_guardadas(), "a leitura não terminou")
    adb("logcat", "-c")
    print("ok: fala com a voz do Gemini e, no limite, com a do celular")


def testar_escolha_da_voz():
    girar_disco("Ajustes")
    tocar(esperar("Voz", tipo="Button"))
    # As do Gemini vêm primeiro e são emprestadas pelo notebook.
    esperar("Dirigidas para soar")
    foto("4-escolher-voz")
    testar_voz_do_gemini(botoes_de_voz()[0], next(iter(voz_gemini.VOZES)))
    # A lista pode ser maior que a tela: vai até o fim dela.
    x1, y1, _, y2 = map(int, re.findall(r"\d+", botoes_de_voz()[0].get("bounds")))
    meio = (y1 + y2) // 2
    adb(
        "shell",
        "input",
        "swipe",
        *map(str, (x1 + 200, meio, x1 + 200, meio - 900, 300)),
    )
    time.sleep(2)
    esperar("Pela internet")
    foto("4-escolher-voz-fim")
    assert "Vega" not in textos(), "ofereceu a voz de mulher"
    vozes = botoes_de_voz()[-2:]
    tocar(vozes[0])
    esperar_que(lambda: usou_voz("local"), "não falou com a voz do celular")
    assert not usou_voz("network"), "usou a internet sem você escolher"
    esperar_que(lambda: not falas_guardadas(), "a leitura não terminou")
    tocar(vozes[-1])
    esperar_que(lambda: usou_voz("network"), "não usou a voz escolhida")
    adb("logcat", "-c")
    tocar(vozes[-1])
    esperar_que(lambda: usou_voz("network"), "não guardou a voz escolhida")
    esperar_que(lambda: usou_voz("local"), "sem internet, não voltou à voz do celular")
    tocar(esperar("Fechar", tipo="Button"))
    esperar("Em espera")
    esperar_que(lambda: not falas_guardadas(), "deixou áudio guardado no celular")
    print(
        "ok: só oferece voz de homem, escolhe quem fala e volta à voz do celular quando falta internet"
    )


def falas_guardadas():
    return b"fala-" in adb("shell", "su", "0", "ls", "/data/data/app.ultron/cache")


def app_fechado():
    """Encerra o aplicativo como o Android faz quando precisa de memória.

    Não usa "force-stop", que também apagaria os lembretes marcados.
    """
    numero = processo()
    if numero:
        adb("shell", "am", "kill", "app.ultron")
        adb("shell", "su", "0", "kill", "-9", numero)
    return not numero


def esperar_que(condicao, falha, segundos=20):
    limite = time.time() + segundos
    while not condicao():
        if time.time() > limite:
            foto("falha")
            print(adb("shell", "dumpsys alarm | grep -A8 app.ultron").decode()[-4000:])
            mostrar_registro()
            raise SystemExit(f"FALHOU: {falha}")
        time.sleep(1)


def ler(relogio):
    return datetime.strptime(relogio, "%d %H:%M")


def versao_instalada():
    pacote = adb("shell", "dumpsys package app.ultron").decode()
    return int(re.search(r"versionCode=(\d+)", pacote).group(1))


def main():
    # O Android simulado não tem microfone: usa a voz falsa da pasta "teste".
    voz = "app.vozfalsa"
    adb("shell", f"settings put secure voice_recognition_service {voz}/.Microfone")
    adb("shell", f"settings put secure tts_default_synth {voz}")
    adb("shell", "settings put global frase_falsa 'oi ultron'")
    notebook = ligar_notebook()
    # Logo depois de instalar, o Android ainda fecha o aplicativo por conta própria.
    time.sleep(10)
    try:
        abrir_app()
        esperar("Procurar meu notebook")
        time.sleep(2)
        foto("1-conectar")
        testar_sem_nunca_ter_conectado()
        tocar(esperar("", tipo="EditText"))
        escrever("8.8.8.8")
        tocar(esperar("Conectar", tipo="Button"))
        esperar("Endereço inválido")
        print("ok: recusa endereço de fora da rede de casa")

        # Para o emulador, 10.0.2.2 é o computador onde ele está rodando.
        tocar(esperar("8.8.8.8", tipo="EditText"))  # continua ali, para corrigir
        adb("shell", "input", "keyevent", "MOVE_END", *["DEL"] * 7)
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
        esperar("O celular entregou 1 mudança")
        print("ok: ao conectar, entregou o que tinha feito sozinho")
        tocar(esperar("", tipo="EditText"))
        escrever("/tarefa comprar cafe")
        tocar(esperar("Enviar", tipo="Button"))
        esperar("Tarefa 1 adicionada")
        time.sleep(2)
        foto("3-ultron")
        print("ok: entra com a senha e cria uma tarefa no notebook")

        dizer_no_notebook("/tarefa pedida no notebook")
        esperar("Tarefa 2 adicionada")
        print("ok: a conversa do notebook aparece no celular")

        # Só depois do primeiro lembrete o aplicativo pede para mostrar avisos.
        dizer_no_notebook("/repetir 1 nunca")
        # No fim do dia: uma hora que já passou iria para amanhã, fora do resumo.
        dizer_no_notebook("/hora 1 23:59")
        dizer_no_notebook("/repetir 1 diaria")
        tocar(esperar("Allow", tipo="Button"))
        esperar_que(lambda: marcados() >= 29, "os lembretes não foram marcados")
        print(f"ok: pediu permissão e marcou {marcados()} lembretes no Android")

        assert versao_instalada() == 1
        adb("shell", "appops set app.ultron REQUEST_INSTALL_PACKAGES allow")
        tocar(esperar("Atualizar aplicativo", tipo="Button"))
        tocar(esperar("Update", tipo="Button"))
        nova = assinar.mais_novo()[0]
        for _ in range(20):
            if versao_instalada() == nova:
                break
            time.sleep(1)
        assert versao_instalada() == nova, versao_instalada()
        print(f"ok: atualizou da versão 1 para a {nova}, direto do notebook")

        # O próprio Android liga o aplicativo, para ele marcar tudo de novo.
        esperar_que(lambda: processo(), "não ligou depois de atualizar", 40)
        time.sleep(5)
        esperar_que(lambda: marcados() >= 29, "a atualização perdeu os lembretes")
        print("ok: os lembretes continuam marcados depois de atualizar")

        baixados = RAIZ / "baixados.txt"
        baixados.unlink(missing_ok=True)
        abrir_app()
        esperar("Em espera")
        assert set(baixados.read_text().split()) == {"/"}, baixados.read_text()
        print("ok: abre com os arquivos do aplicativo, sem baixar de novo")
        assert not [n for n in elementos() if n.get("text") == "Atualizar aplicativo"]
        print("ok: depois de atualizar, entra direto e continua conectado")

        tocar(esperar("Falar", tipo="Button"))
        tocar(esperar("While using the app", tipo="Button"))
        esperar("Aplicativos, Google, Permissões")
        print("ok: explica quando o serviço de voz está sem o microfone")
        adb("shell", "pm grant app.vozfalsa android.permission.RECORD_AUDIO")
        esperar("Falar", tipo="Button")
        girar_disco("Início")
        tocar_no_globo()
        esperar("oi ultron")
        esperar("recusou a chave")  # É o que o Gemini responde à chave falsa.
        esperar_que(lambda: leu("recusou a chave"), "não leu a resposta em voz alta")
        esperar("Falar", tipo="Button")
        foto("4-voz")
        print("ok: tocou no globo, falou, ouviu a resposta e parou depois do silêncio")

        testar_escolha_da_voz()

        # Agora com o reconhecimento do Google. Sem microfone, ele só ouve silêncio, mas
        # precisa aceitar o Ultron e terminar sem travar.
        adb("shell", f"settings put secure voice_recognition_service {VOZ_DO_GOOGLE}")
        conversar()
        antes = textos()
        tocar(esperar("Falar", tipo="Button"))
        esperar("Falar", tipo="Button")
        depois = textos()
        print("voz do Google:", [texto for texto in depois if texto not in antes])
        mostrar_voz()
        recusas = [sum("sem acesso" in t for t in tela) for tela in (antes, depois)]
        assert recusas[0] == recusas[1], depois
        print("ok: o reconhecimento de voz do Google aceita o Ultron")

        testar_fotos()
        testar_foto_pedida()
        testar_acoes()
        testar_mensagens()

        # O Ultron fechou e abriu de novo no notebook, com o aplicativo aberto.
        notebook.terminate()
        notebook.wait()
        inicio = time.time()
        esperar("Sem o notebook", segundos=90)
        print(f"ok: passou a funcionar sozinho em {time.time() - inicio:.0f} s")
        dizer("/tarefas", "pedida no notebook")
        foto("5-sozinho")
        testar_chegada_sem_notebook()
        dizer("/tarefa criada longe", "adicionada: criada longe")
        tocar(esperar("Buscar notebook", tipo="Button"))
        esperar("Não encontrei o notebook")
        # Aqui a tela de conexão muda duas vezes em instantes. Ela não pode ficar vazia.
        for _ in range(12):
            tocar(esperar("Conectar", tipo="Button"))
            esperar("Não encontrei o notebook", segundos=15)
        print("ok: a tela de conexão aguenta 12 tentativas seguidas")
        tocar(esperar("Usar sem o notebook", tipo="Button"))
        esperar("Sem o notebook")
        inicio = time.time()
        notebook = ligar_notebook()
        # Ninguém toca em nada: o celular precisa perceber que o notebook voltou.
        esperar("O celular entregou", segundos=90)
        esperar("Em espera")
        print(f"ok: voltou sozinho ao notebook em {time.time() - inicio:.0f} s")
        falas = [fala["texto"] for fala in falas_do_notebook()]
        assert any("2 mudanças" in fala for fala in falas), falas
        dizer("/tarefas", "criada longe")
        print("ok: o que foi criado longe está no notebook")

        # Só com o Wi-Fi, para ter certeza de que é por ele que o aplicativo está.
        sudo("ip", "link", "set", "particular", "down")
        receber("criada em casa")
        sudo("ip", "link", "set", "particular", "up")

        # Você sai de casa enquanto escreve: só resta a rede particular.
        tocar(esperar("", tipo="EditText"))
        escrever("frase pela metade")
        caminho_de_casa(aberto=False)
        print("ok: saiu de casa e trocou sozinho em", receber("fora", FORA_DE_CASA))
        esperar("frase pela metade", tipo="EditText")
        foto("5-fora")
        print("ok: o que estava sendo escrito continua no campo")

        # Você volta, e a rede particular é desligada.
        caminho_de_casa(aberto=True)
        sudo("ip", "link", "set", "particular", "down")
        print("ok: voltou sozinho ao Wi-Fi em", receber("de volta em casa"))

        testar_automacoes()
        testar_ligacao()
        testar_botao_suspender()

        horario = datetime.now() + timedelta(minutes=3)
        relogio = adb("shell", "date '+%d %H:%M'").decode().strip()
        assert abs(ler(relogio) - ler(f"{datetime.now():%d %H:%M}")) <= timedelta(
            minutes=1
        ), relogio
        dizer_no_notebook(f"/hora 2 {horario:%H:%M}")
        dizer_no_notebook(f"/resumo {horario:%H:%M}")
        esperar(f"chegar às {horario:%H:%M}")
        time.sleep(4)
    finally:
        notebook.terminate()
        notebook.wait()

    # O lembrete precisa tocar sozinho: aplicativo fechado e notebook desligado.
    adb("shell", "input", "keyevent", "HOME")
    time.sleep(2)
    esperar_que(app_fechado, "o aplicativo não fechou")
    assert not aviso_na_tela("pedida no notebook")
    esperar_que(
        lambda: aviso_na_tela("pedida no notebook"), "o lembrete não tocou", 220
    )
    # O relógio do Android pode estar um pouco diferente do relógio deste computador.
    agora = datetime.fromisoformat(
        adb("shell", "date '+%Y-%m-%dT%H:%M:%S'").decode().strip()
    )
    atraso = (agora - horario.replace(second=0, microsecond=0)).total_seconds()
    assert atraso >= 0, atraso
    print(f"ok: avisou sozinho, {atraso:.0f} s depois do horário marcado")
    esperar_que(lambda: aviso_na_tela("Seu dia"), "o resumo do dia não chegou")
    print("ok: o resumo do dia também chegou sozinho")
    adb("shell", "cmd", "statusbar", "expand-notifications")
    time.sleep(1)
    foto("6-avisos")
    if "Ouvir" not in textos():
        print("avisos:", na_tela())
        tocar(esperar("Seu dia"))
    tocar(esperar("Ouvir"))
    esperar_que(lambda: leu("23:59 comprar cafe"), "não leu o resumo em voz alta")
    print("ok: leu o resumo em voz alta, sem abrir o aplicativo")
    tocar(esperar("pedida no notebook"))
    esperar_que(
        lambda: b"app.ultron.Principal" in adb("shell", "dumpsys window | grep Focus"),
        "não abriu",
    )
    print("ok: tocar no aviso abre o aplicativo")

    # Outro computador, no mesmo endereço, com outro certificado.
    celular.ARQUIVO.unlink()
    impostor = ligar_notebook()
    try:
        abrir_app()
        # Sem você pedir, ele só conta na conversa e continua funcionando sozinho.
        esperar("no lugar do seu notebook")
        print("ok: avisa que outro aparelho responde no lugar do notebook")
        tocar(esperar("Buscar notebook", tipo="Button"))
        esperar("não é o seu notebook")
        time.sleep(1)
        foto("6-impostor")
        print("ok: bloqueia um notebook impostor")
        conferir_travamentos()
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
