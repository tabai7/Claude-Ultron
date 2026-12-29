"""Abre o assistente em uma janela, no notebook e (se você quiser) no celular.

Este arquivo é um pequeno servidor: ele entrega a página da pasta "web" e responde
aos pedidos dela. Todo pedido precisa de uma chave de acesso.
"""

import base64
import gzip
import hashlib
import hmac
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from collections import deque
from contextlib import closing
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlsplit

import httpx2

import agenda
import assinar
import atualizar
import automacoes
import banco
import celular
import comandos
import conversa
import copias
import fotos
import locutor
import memorias
import permissoes
import resumo
import seguranca
import sem_barra
import sincronia
import tarefas
import vigia
import voz_gemini
from personalidade import NOME

PORTA = 8765
TAMANHO_MAXIMO = 20_000
FOTO_MAXIMA = 3_000_000  # a página já envia a foto reduzida
ESPERA_PERMISSAO = 120  # segundos
ESPERA_LONGA = 300  # para ler um pedido grande, como um código
ESPERA_NOVIDADE = 240  # quanto o celular pode esperar, com a ligação aberta
FILA_MAXIMA = 2_000_000  # letras, na entrega do que o celular fez sozinho
ESPERA_FOTOS = 30  # segundos sem outra foto, para contar quantas chegaram
TENTATIVAS = 5  # senhas erradas por minuto

SOZINHO = "sozinho" in sys.argv  # aberto pelo Windows, sem ninguém pedir
CAIU = 70  # avisa o iniciar.bat que foi um problema, e não você que fechou

PASTA_WEB = Path(__file__).with_name("web")
ERRO_INESPERADO = (
    "Algo deu errado aqui no programa. Confira as tarefas antes de repetir o pedido. "
    "O motivo está na janela preta do notebook; copie-o para pedir ajuda."
)
COMPRIME = ("application/json", "text/html", "text/javascript", "text/css")
PAGINAS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/voz.js": ("voz.js", "text/javascript"),
    "/limites.js": ("limites.js", "text/javascript"),
    "/timbre.js": ("timbre.js", "text/javascript"),
    "/nucleo.js": ("nucleo.js", "text/javascript"),
    "/estilo.css": ("estilo.css", "text/css"),
    "/icone.svg": ("icone.svg", "image/svg+xml"),
}
for fonte in ("barlow-300", "barlow-400", "barlow-600"):
    PAGINAS[f"/fontes/{fonte}.woff2"] = (f"fontes/{fonte}.woff2", "font/woff2")


class Assistente:
    """Guarda o que o notebook e o celular mostram: a conversa e os pedidos."""

    def __init__(self):
        self.gemini = conversa.Conversa()
        locutor.gemini = voz_gemini.Voz()
        locutor.vozes_do_gemini = {
            voz_gemini.PREFIXO + nome: f"{nome}, {jeito}"
            for nome, jeito in voz_gemini.VOZES.items()
        }
        self.chave_local = secrets.token_urlsafe(32)
        self.senha_celular = os.getenv("CELULAR_SENHA", "")
        self.ocupado = threading.Lock()
        self.registrando = threading.Lock()
        self.sincronizando = threading.Lock()
        self.pedido = None
        self.erros = []
        self.falas = deque(maxlen=200)
        self.total_de_falas = 0
        # As últimas mensagens já feitas. Se a conexão cair e o celular enviar de novo,
        # a resposta sai daqui, sem repetir a ação.
        self.feitas = deque(maxlen=50)
        self.enderecos = []
        self.fotos_novas = 0
        self.contagem = None
        # Muda cada vez que o programa abre: é o sinal para as páginas recarregarem.
        self.sessao = secrets.token_hex(8)

    def acesso_permitido(self, chave):
        """Confere a chave da janela ou a senha do celular."""
        chave = chave.encode()
        if hmac.compare_digest(chave, self.chave_local.encode()):
            return True
        agora = time.monotonic()
        self.erros = [erro for erro in self.erros if agora - erro < 60]
        if not self.senha_celular or len(self.erros) >= TENTATIVAS:
            return False
        if hmac.compare_digest(chave, self.senha_celular.encode()):
            return True
        self.erros.append(agora)
        return False

    def perguntar(self, acao, detalhes):
        """Mostra o pedido na página e espera o botão Autorizar ou Recusar."""
        espera = ESPERA_LONGA if len(detalhes) > 500 else ESPERA_PERMISSAO
        pedido = {
            "id": secrets.token_hex(8),
            "acao": acao,
            "detalhes": detalhes,
            "resposta": False,
            "respondido": threading.Event(),
            "limite": time.monotonic() + espera,
            "espera": espera,
        }
        self.pedido = pedido
        # Sem resposta a tempo, o pedido é recusado.
        pedido["respondido"].wait(espera)
        self.pedido = None
        return pedido["resposta"]

    def responder_pedido(self, identificacao, autorizada):
        """Registra a resposta, somente se ela for do pedido que está na tela."""
        pedido = self.pedido
        if pedido is None or pedido["id"] != identificacao:
            return False
        pedido["resposta"] = autorizada is True
        pedido["respondido"].set()
        return True

    def registrar(self, fala):
        """Guarda a fala para os outros aparelhos também mostrarem."""
        with self.registrando:
            self.total_de_falas += 1
            self.falas.append({**fala, "id": self.total_de_falas})

    def enviar(self, mensagem, origem="", voz=False, envio="", foto=None, app=False):
        """Responde à mensagem e registra a conversa. Devolve só as falas novas.

        "voz" indica que a mensagem foi falada e que a resposta será ouvida. "envio" é o
        número que o aparelho deu a ela, para não ser feita duas vezes. A foto não fica
        guardada em lugar nenhum do notebook. "app" indica que ela veio do aplicativo do
        celular, que sabe cumprir ordens.
        """
        if envio and envio in dict(self.feitas):
            return dict(self.feitas)[envio]
        # Uma mensagem com chave não é registrada nem mostrada nos outros aparelhos.
        if not seguranca.tem_chave(mensagem):
            texto = f"Foto enviada. {mensagem}" if foto else mensagem
            fala = {"tipo": "minha", "texto": texto, "origem": origem}
            self.registrar({**fala, "envio": envio})
        inicio = time.monotonic()
        try:
            falas = self.responder(mensagem, voz, foto, app)
        except Exception:  # noqa: BLE001 - aqui, qualquer erro deve virar uma explicação
            # O erro completo aparece na janela preta.
            traceback.print_exc()
            falas = [{"tipo": "aviso", "texto": ERRO_INESPERADO}]
        for fala in falas:
            # Uma ordem é só para o celular que pediu.
            if fala["tipo"] != "ordem":
                self.registrar(fala)
        contar_tempo("Resposta", inicio)
        self.feitas.append((envio, falas))
        return falas

    def responder(self, mensagem, voz=False, foto=None, app=False):
        """Executa um comando ou conversa com o Gemini. Devolve as falas."""
        if seguranca.tem_chave(mensagem):
            return [{"tipo": "aviso", "texto": seguranca.BLOQUEADO}]
        with closing(banco.abrir()) as dados:
            # O Ultron pode ficar aberto por vários dias, e a cópia é diária.
            if aviso := copias.copiar_se_preciso(dados):
                print(aviso)
            ola = "" if foto else sem_barra.saudacao(mensagem)
            if mensagem.startswith("/") and not foto and not ola:
                texto = comandos.executar(dados, mensagem)
                return [{"tipo": "aviso", "texto": texto}]
            # Fica só no notebook, mas é uma resposta: por voz, a página a lê.
            if ola == "bom dia":
                return [{"tipo": "resposta", "texto": resumo.bom_dia(dados)}]
            if ola == "boa noite":
                texto = automacoes.boa_noite(dados, self.perguntar)
                return [{"tipo": "resposta", "texto": texto}]
            if not foto:
                texto = sem_barra.executar(dados, mensagem, self.perguntar, app, voz)
                if texto is not None:
                    # A página só lê em voz alta o que é uma resposta.
                    return [{"tipo": "resposta" if voz else "aviso", "texto": texto}]
            ordens = []

            def avisar(texto):
                # Aparece na hora, sem esperar o Gemini terminar de responder.
                self.registrar({"tipo": "aviso", "texto": texto})

            partes = self.gemini.enviar(
                dados,
                mensagem,
                avisar,
                self.perguntar,
                voz,
                foto,
                ordens.append if app else None,
            )
            resposta = "".join(partes).strip()
        falas = [{"tipo": "ordem", "texto": "", "ordem": ordem} for ordem in ordens]
        return [*falas, {"tipo": "resposta", "texto": resposta or "(sem resposta)"}]

    def sincronizar(self, mudancas, marca, espera):
        """Recebe o que o celular fez sozinho e devolve a cópia nova, se algo mudou.

        "espera" são os segundos que o celular aceita aguardar por uma novidade. Assim
        os avisos chegam a ele na hora, sem ele precisar perguntar toda vez.
        """
        with self.sincronizando, closing(banco.abrir()) as dados:
            recebidas, feitas, problemas = sincronia.receber(dados, mudancas)
            if recado := sincronia.contar(feitas, problemas):
                self.registrar({"tipo": "aviso", "texto": recado})
        limite = time.monotonic() + min(espera, ESPERA_NOVIDADE)
        visto = None
        while True:
            # Olha o banco só depois que o arquivo mudou, para não pesar no notebook.
            quando = banco.ARQUIVO.stat().st_mtime_ns
            if quando != visto:
                visto = quando
                with closing(banco.abrir()) as dados:
                    novidade = sincronia.para_o_celular(dados, marca)
            if "marca" in novidade or time.monotonic() >= limite:
                return {**novidade, "recebidas": recebidas}
            time.sleep(1)

    def contar_foto(self):
        """Depois da última foto de uma leva, diz na conversa quantas chegaram."""
        with self.registrando:
            self.fotos_novas += 1
            if self.contagem:
                self.contagem.cancel()
            self.contagem = threading.Timer(ESPERA_FOTOS, self.contar_fotos)
            self.contagem.daemon = True
            self.contagem.start()

    def contar_fotos(self):
        with self.registrando:
            total, self.fotos_novas = self.fotos_novas, 0
        if total:
            quantas = "1 foto nova" if total == 1 else f"{total} fotos novas"
            texto = f"O celular copiou {quantas} para {fotos.pasta()}"
            self.registrar({"tipo": "aviso", "texto": texto})

    def entregar_chave(self):
        """Entrega a chave do Gemini ao celular, se você autorizar na tela."""
        with closing(banco.abrir()) as dados:
            autorizado = permissoes.pedir(
                dados,
                self.perguntar,
                "copiar a chave do Gemini para o seu celular",
                "Com ela, o celular conversa sem o notebook. O Android a guarda "
                "criptografada, e só o aplicativo do Ultron consegue usá-la.",
            )
        return os.getenv("GEMINI_API_KEY") if autorizado else None

    def estado(self, desde=0):
        """Devolve o que a página precisa mostrar agora.

        "desde" é a última fala que o aparelho já mostrou.
        """
        with closing(banco.abrir()) as dados:
            lista = [
                {
                    "numero": tarefa[0],
                    "descricao": tarefa[1],
                    "detalhes": tarefas.detalhes(tarefa),
                    "situacao": tarefas.situacao(tarefa),
                }
                for tarefa in tarefas.listar(dados, concluidas=0)
            ]
            quantidade = len(memorias.listar(dados))
            lembretes = resumo.com_lembretes(dados)
            em_casa = tarefas.em_casa(dados)
        pedido = self.pedido
        if pedido:
            pedido = {
                "id": pedido["id"],
                "acao": pedido["acao"],
                "detalhes": pedido["detalhes"],
                "resta": max(0, round(pedido["limite"] - time.monotonic())),
                "espera": pedido["espera"],
            }
        return {
            "nome": NOME,
            "tarefas": lista,
            "lembretes": lembretes,
            "em_casa": em_casa,
            "memorias": quantidade,
            "copia": copias.data_da_ultima(),
            "pedido": pedido,
            "ocupado": self.ocupado.locked(),
            "falas": [fala for fala in list(self.falas) if fala["id"] > desde],
            "sessao": self.sessao,
            "aplicativo": assinar.mais_novo()[0],
            "enderecos": self.enderecos,
        }


def contar_tempo(parte, inicio):
    """Mostra na janela preta quanto demorou, para achar o que está lento."""
    segundos = f"{time.monotonic() - inicio:.1f}".replace(".", ",")
    print(f"[{datetime.now():%H:%M:%S}] {parte}: {segundos} s")


def ler_foto(texto):
    """Devolve a foto que veio escrita em base64. Só aceita JPEG."""
    foto = base64.b64decode(texto, validate=True)
    if not foto.startswith(b"\xff\xd8\xff"):
        raise ValueError
    return foto


class Atendente(BaseHTTPRequestHandler):
    """Recebe cada pedido da página."""

    assistente = None
    timeout = 30
    # A conexão continua aberta entre um pedido e outro. Fora de casa, abrir uma nova a
    # cada vez deixava tudo lento, por causa da troca de chaves da criptografia.
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    wbufsize = 65536  # junta os cabeçalhos e o conteúdo em um envio só
    leu_tudo = False

    def log_message(self, *_):
        """Não mostra cada pedido na janela preta."""

    def responder(self, codigo, conteudo, tipo="application/json"):
        if tipo == "application/json":
            conteudo = json.dumps(conteudo, ensure_ascii=False).encode()
        aceita = "gzip" in self.headers.get("Accept-Encoding", "")
        comprimir = aceita and len(conteudo) > 500 and tipo in COMPRIME
        if comprimir:
            conteudo = gzip.compress(conteudo, 5, mtime=0)
        self.send_response(codigo)
        if comprimir:
            self.send_header("Content-Encoding", "gzip")
        # O que não foi lido seria confundido com o próximo pedido: fecha a conexão.
        if self.tem_corpo() and not self.leu_tudo:
            self.send_header("Connection", "close")
        self.leu_tudo = False
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        # Só as fontes ficam guardadas no aparelho; o resto vem sempre novo.
        guardar = "max-age=2592000" if tipo == "font/woff2" else "no-store"
        self.send_header("Cache-Control", guardar)
        self.send_header("X-Content-Type-Options", "nosniff")
        # A página só carrega arquivos daqui e não pode ser embutida em outro site.
        self.send_header(
            "Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"
        )
        self.end_headers()
        self.wfile.write(conteudo)

    def tem_corpo(self):
        tamanho = self.headers.get("Content-Length", "0").strip()
        return tamanho != "0" or "Transfer-Encoding" in self.headers

    def autorizado(self):
        # Outros sites não conseguem enviar este cabeçalho para cá.
        if self.assistente.acesso_permitido(unquote(self.headers.get("X-Acesso", ""))):
            return True
        self.responder(401, {"erro": "Acesso negado."})
        return False

    def do_GET(self):
        if self.path == "/":
            self.responder(200, pagina_inicial(), "text/html")
        elif (caminho := self.path.partition("?")[0]) in PAGINAS:
            arquivo, tipo = PAGINAS[caminho]
            self.responder(200, (PASTA_WEB / arquivo).read_bytes(), tipo)
        elif urlsplit(self.path).path == "/api/estado":
            if self.autorizado():
                filtros = parse_qs(urlsplit(self.path).query)
                desde = filtros.get("desde", ["0"])[0]
                desde = int(desde[:9]) if desde.isdecimal() else 0
                self.mostrar_estado(desde, filtros.get("marca", [""])[0])
        elif self.path == "/api/vozes":
            if self.autorizado():
                with closing(banco.abrir()) as dados:
                    self.responder(200, locutor.listar(dados))
        elif self.path == "/api/vozes/celular":
            if self.autorizado():
                with closing(banco.abrir()) as dados:
                    self.responder(200, locutor.listar_do_celular(dados))
        elif self.path == "/ultron.apk":
            if self.autorizado():
                self.entregar_aplicativo()
        else:
            self.responder(404, {"erro": "Não encontrado."})

    def mostrar_estado(self, desde, marca):
        """Envia o estado só se ele mudou, para gastar poucos dados do celular."""
        estado = self.assistente.estado(desde)
        nova = hashlib.sha256(json.dumps(estado).encode()).hexdigest()[:16]
        igual = nova == marca
        self.responder(200, {"igual": True} if igual else {**estado, "marca": nova})

    def entregar_aplicativo(self):
        """Assina o aplicativo com a chave deste notebook e envia ao celular."""
        _, arquivo = assinar.mais_novo()
        if arquivo is None:
            self.responder(404, {"erro": "Falta o aplicativo na pasta android."})
            return
        if not assinar.CHAVE.exists():
            self.responder(409, {"erro": "Falta o assinatura.pem no notebook."})
            return
        aplicativo = assinar.assinar(arquivo.read_bytes(), assinar.CHAVE.read_bytes())
        self.responder(200, aplicativo, "application/vnd.android.package-archive")

    def mostrar_janela(self):
        """Mostra a janela quando você abre o Ultron de novo, com ele já aberto.

        Um site não consegue enviar este cabeçalho para cá, e o celular não usa isto.
        """
        if self.headers.get("X-Ultron") != "janela" or isinstance(
            self.server, ServidorCelular
        ):
            self.responder(404, {"erro": "Não encontrado."})
            return
        abrir_janela(self.assistente)
        self.responder(200, {"ok": True})

    def do_POST(self):
        if self.path == "/api/janela":
            self.mostrar_janela()
            return
        if not self.autorizado():
            return
        if self.path == "/api/guardar-foto":
            self.guardar_foto()
            return
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            com_foto = self.path == "/api/foto"
            maximos = {"/api/foto": FOTO_MAXIMA, "/api/sincronizar": FILA_MAXIMA}
            if not 0 < tamanho <= maximos.get(self.path, TAMANHO_MAXIMO):
                raise ValueError
            corpo = self.rfile.read(tamanho)
            self.leu_tudo = True
            dados = json.loads(corpo)
            if self.path in ("/api/mensagem", "/api/foto"):
                if len(dados["texto"]) > TAMANHO_MAXIMO:
                    raise ValueError
                self.receber_mensagem(
                    dados["texto"].strip(),
                    str(dados.get("origem", ""))[:40],
                    dados.get("voz") is True,
                    str(dados.get("envio", ""))[:40],
                    ler_foto(dados["foto"]) if com_foto else None,
                    dados.get("app") is True,
                )
            elif self.path == "/api/sincronizar":
                resposta = self.assistente.sincronizar(
                    dados["mudancas"], str(dados["marca"]), int(dados["espera"])
                )
                self.responder(200, resposta)
            elif self.path == "/api/chave":
                self.enviar_chave()
            elif self.path == "/api/falar":
                self.falar(str(dados["texto"]), dados.get("celular") is True)
            elif self.path == "/api/voz":
                with closing(banco.abrir()) as guardados:
                    locutor.escolher(
                        guardados, str(dados["voz"])[:300], dados.get("celular") is True
                    )
                self.responder(200, {"ok": True})
            elif self.path == "/api/permissao":
                valeu = self.assistente.responder_pedido(dados["id"], dados["autorizo"])
                self.responder(200 if valeu else 409, {"valeu": valeu})
            else:
                self.responder(404, {"erro": "Não encontrado."})
        except (ValueError, KeyError, TypeError, AttributeError):
            self.responder(400, {"erro": "Pedido inválido."})

    def guardar_foto(self):
        """Recebe uma foto que o celular quer copiar para o notebook."""
        falta = 0

        def ler(quanto):
            nonlocal falta
            parte = self.rfile.read(quanto)
            falta -= len(parte)
            return parte

        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= fotos.MAXIMA:
                raise ValueError
            falta = tamanho
            nova = fotos.guardar(
                unquote(self.headers.get("X-Nome", "")),
                self.headers.get("X-Mes", ""),
                tamanho,
                ler,
            )
        except ValueError:
            # Sem receber o resto, o celular veria um erro de conexão e tentaria de novo.
            while falta and ler(min(fotos.PARTE, falta)):
                pass
            self.leu_tudo = not falta
            self.responder(400, {"erro": "Isto não é uma foto que eu saiba guardar."})
            return
        except (OSError, fotos.SemLugar) as erro:
            print(f"Não consegui guardar uma foto do celular: {erro}")
            self.responder(507, {"erro": "Não consegui guardar a foto."})
            return
        self.leu_tudo = True
        if nova:
            self.assistente.contar_foto()
        self.responder(200, {"nova": nova})

    def enviar_chave(self):
        # Um pedido de permissão por vez, sem se misturar com os de uma conversa.
        if not self.assistente.ocupado.acquire(blocking=False):
            self.responder(409, {"erro": "Ainda estou respondendo. Espere um pouco."})
            return
        try:
            chave = self.assistente.entregar_chave()
        finally:
            self.assistente.ocupado.release()
        self.responder(200, {"chave": chave})

    def falar(self, texto, celular):
        """Devolve o som de um pedaço da resposta, para a página tocar."""
        if not 0 < len(texto) <= locutor.PEDACO_DO_GEMINI:
            raise ValueError
        inicio = time.monotonic()
        try:
            with closing(banco.abrir()) as dados:
                if celular:
                    som, reserva = locutor.ler_para_o_celular(dados, texto), False
                else:
                    som, reserva = locutor.ler(dados, texto)
            contar_tempo("Voz", inicio)
        except locutor.SemVoz as erro:
            self.responder(503, {"erro": str(erro)})
            return
        # O tipo do arquivo conta à página que a voz escolhida falhou.
        self.responder(200, som, "audio/x-wav" if reserva else "audio/wav")

    def receber_mensagem(self, texto, *dados):
        if not texto:
            raise ValueError
        # Uma conversa por vez, para as respostas não se misturarem.
        if not self.assistente.ocupado.acquire(blocking=False):
            self.responder(409, {"erro": "Ainda estou respondendo. Espere um pouco."})
            return
        try:
            falas = self.assistente.enviar(texto, *dados)
        finally:
            self.assistente.ocupado.release()
        self.responder(200, {"falas": falas})


def pagina_inicial():
    """A página, com a marca do conteúdo de cada arquivo que ela pede.

    O aplicativo do celular já tem os mesmos arquivos. Pela marca, ele sabe se são iguais
    aos daqui e não precisa baixar de novo.
    """

    def marcar(achado):
        conteudo = (PASTA_WEB / achado[2]).read_bytes()
        return (
            f'{achado[1]}="{achado[2]}?v={hashlib.sha256(conteudo).hexdigest()[:16]}"'
        )

    pagina = (PASTA_WEB / "index.html").read_text(encoding="utf-8")
    return re.sub(r'(src|href)="([\w.]+)"', marcar, pagina).encode()


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, esta opção deixaria dois programas usarem a mesma porta.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        # O caminho comum também procura o nome do computador. No Windows, um nome com
        # acento, como "JOÃO-PC", impediria o programa de abrir.
        TCPServer.server_bind(self)

    def handle_error(self, *dados):
        """Ignora conexões que caem, como ao fechar a janela, e mostra o resto."""
        quedas = (ConnectionError, TimeoutError, ssl.SSLError)
        if not isinstance(sys.exception(), quedas):
            super().handle_error(*dados)


class ServidorCelular(Servidor):
    """Igual ao servidor da janela, mas com criptografia."""

    def __init__(self, *dados):
        self.criptografia = celular.criptografia()
        super().__init__(*dados)

    def get_request(self):
        conexao, origem = super().get_request()
        # A troca de chaves fica para depois, para um aparelho lento não travar os
        # outros.
        segura = self.criptografia.wrap_socket(
            conexao, server_side=True, do_handshake_on_connect=False
        )
        return segura, origem


def ja_aberto():
    """Pede ao Ultron que já está rodando para mostrar a janela dele."""
    try:
        resposta = httpx2.post(
            f"http://127.0.0.1:{PORTA}/api/janela",
            headers={"X-Ultron": "janela"},
            timeout=10,
            trust_env=False,
        )
    except httpx2.HTTPError:
        return False
    return resposta.status_code == 200


def abrir_janela(assistente):
    """Abre no Edge, sem abas nem barra de endereço, ou no navegador padrão."""
    # A chave vai depois do "#", parte que o navegador não envia pela rede.
    endereco = f"http://127.0.0.1:{PORTA}/#{assistente.chave_local}"
    for variavel in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.getenv(variavel, ""), "Microsoft/Edge/Application/msedge.exe")
        if os.getenv(variavel) and edge.exists():
            subprocess.Popen([str(edge), f"--app={endereco}"])
            return
    webbrowser.open(endereco)


def acompanhar_enderecos(assistente):
    """Percebe quando o Wi-Fi muda ou a rede particular liga, e conta ao celular."""
    while True:
        time.sleep(20)
        novos = celular.enderecos()
        if novos and novos != assistente.enderecos:
            assistente.enderecos = novos
            mostrar_enderecos(novos)


def acompanhar_agenda():
    """Mantém a agenda em dia, para o resumo. Um problema aparece uma vez só."""
    ultimo = None
    while True:
        problema = None
        try:
            agenda.compromissos(date.today(), date.today())
        except agenda.ErroAgenda as erro:
            problema = str(erro)
        if problema and problema != ultimo:
            print(problema)
        ultimo = problema
        time.sleep(agenda.VALIDADE)


def acompanhar_versoes(assistente):
    """Ao abrir sozinho, o Ultron não pergunta pela versão nova: avisa na conversa."""
    while True:
        time.sleep(300)  # depois de ligar, a internet demora um pouco
        if aviso := atualizar.novidade():
            assistente.registrar({"tipo": "aviso", "texto": aviso})
            return
        time.sleep(24 * 3600)


def mostrar_enderecos(enderecos):
    casa = [um for um in enderecos if not celular.particular(um)]
    fora = [um for um in enderecos if celular.particular(um)]
    print(f"  Endereço em casa:      {''.join(casa) or 'não encontrado; veja o Wi-Fi'}")
    print(f"  Endereço fora de casa: {''.join(fora) or 'desligado; veja o README.md'}")


def ligar_celular(assistente):
    """Aceita o aplicativo do celular, em casa ou pela sua rede particular."""
    try:
        servidor = ServidorCelular(("0.0.0.0", celular.PORTA), Atendente)
    except OSError as erro:
        print(f"Não consegui ligar o acesso pelo celular: {erro}")
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print("\nAcesso pelo aplicativo do celular LIGADO.")
    try:
        celular.responder_buscas()
    except OSError:
        print("O botão de procurar não vai funcionar: digite no celular o endereço.")
    print(f"  Código de segurança:   {celular.codigo()}")
    assistente.enderecos = celular.enderecos()
    mostrar_enderecos(assistente.enderecos)
    threading.Thread(
        target=acompanhar_enderecos, args=(assistente,), daemon=True
    ).start()
    print("Se o celular não conectar, veja no Windows se o seu Wi-Fi está como")
    print("'Rede privada': Configurações, Rede e Internet, Wi-Fi, Propriedades.\n")


def main():
    assistente = Assistente()
    if assistente.senha_celular and len(assistente.senha_celular) < 10:
        sys.exit("A CELULAR_SENHA, no .env, precisa ter pelo menos 10 letras.")

    with closing(banco.abrir()) as dados:
        aviso = copias.copiar_se_preciso(dados)
    if aviso:
        print(aviso)

    Atendente.assistente = assistente
    try:
        # 127.0.0.1 só aceita este computador.
        servidor = Servidor(("127.0.0.1", PORTA), Atendente)
    except OSError:
        if SOZINHO or ja_aberto():
            print(f"O {NOME} já estava aberto.")
            return
        sys.exit(
            f"O {NOME} parece já estar aberto. Feche a outra janela preta e abra de novo."
        )

    print(f"{NOME} online. Deixe esta janela aberta; feche-a para encerrar.")
    if SOZINHO:
        print("Para ver a janela dele, abra o iniciar.bat.")
    if assistente.senha_celular:
        ligar_celular(assistente)
    if agenda.ligada():
        threading.Thread(target=acompanhar_agenda, daemon=True).start()
    vigilante = vigia.Vigia(assistente.registrar)
    threading.Thread(target=vigilante.vigiar, daemon=True).start()
    if SOZINHO:
        threading.Thread(
            target=acompanhar_versoes, args=(assistente,), daemon=True
        ).start()
    else:
        abrir_janela(assistente)
    servidor.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAté logo!")
    except Exception:  # noqa: BLE001 - o iniciar.bat abre de novo
        traceback.print_exc()
        sys.exit(CAIU)
