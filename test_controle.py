"""Testes das conexões, do controle do notebook e do celular, e da ponte com o Claude."""

import base64
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar
from unittest import mock

import aparelho
import arquivos
import banco
import clima
import comandos
import conexoes
import ferramentas
import notebook
import ponte_claude
import seguranca
import tela

CHAVE = "segredo-da-conexao-123"


class Servico(BaseHTTPRequestHandler):
    """Um serviço de mentira: responde como API, MCP antigo e MCP novo."""

    pedidos: ClassVar[list] = []

    def log_message(self, *_):
        pass

    def responder(self, dados, codigo=200, sse=False, **cabecalhos):
        corpo = json.dumps(dados, ensure_ascii=False)
        if sse:
            aviso = {"jsonrpc": "2.0", "method": "notifications/message"}
            corpo = f"event: message\r\ndata: {json.dumps(aviso)}\r\n\r\n: oi\r\n\r\n"
            corpo += f"id: 1\r\ndata: {json.dumps(dados, ensure_ascii=False)}\r\n\r\n"
        corpo = corpo.encode()
        self.send_response(codigo)
        tipo = "text/event-stream" if sse else "application/json"
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        for nome, valor in cabecalhos.items():
            self.send_header(nome.replace("_", "-"), valor)
        self.end_headers()
        self.wfile.write(corpo)

    def atender(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho) or "{}")
        self.pedidos.append((self.command, self.path, dict(self.headers), corpo))
        if self.path.startswith("/desvio"):
            self.responder({}, 302, Location="/api/outro")
        elif self.path.startswith("/negado"):
            self.responder({"chave": self.headers.get("Authorization")}, 401)
        elif self.path.startswith("/eco"):
            self.responder({"recebi": self.headers.get("Authorization")})
        elif self.path.startswith("/api"):
            self.responder({"pedido": self.path, "corpo": corpo})
        else:
            self.mcp(corpo, novo=self.path == "/novo")

    do_GET = do_POST = do_DELETE = atender

    def mcp(self, corpo, novo):
        metodo, dados = corpo["method"], corpo.get("params", {})
        resposta = {"jsonrpc": "2.0", "id": corpo.get("id")}
        if novo and "_meta" not in dados:
            erro = {"code": -32022, "message": "Unsupported protocol version"}
            self.responder({**resposta, "error": erro}, 400)
        elif metodo == "initialize":
            certo = {"protocolVersion": "2025-06-18", "capabilities": {}}
            self.responder({**resposta, "result": certo}, Mcp_Session_Id="s1")
        elif "id" not in corpo:
            self.responder({}, 202)
        elif metodo == "tools/list":
            um = {"name": "somar", "description": "Soma.", "inputSchema": {}}
            um["inputSchema"] = {"properties": {"a": {}, "b": {}}, "required": ["a"]}
            if dados.get("cursor"):
                certo = {"tools": [{"name": "segunda"}, {"name": "falhar"}]}
            else:
                certo = {"tools": [um], "nextCursor": "p2"}
            self.responder({**resposta, "result": certo}, sse=True)
        else:
            texto = f"{dados['name']} São João {dados['arguments']}"
            certo = {"content": [{"type": "text", "text": texto}, {"type": "image"}]}
            certo["isError"] = dados["name"] == "falhar"
            self.responder({**resposta, "result": certo}, sse=True)


class ComBanco(unittest.TestCase):
    def setUp(self):
        self.banco = banco.abrir(":memory:")
        self.addCleanup(self.banco.close)
        self.avisos, self.pedidos, self.ordens = [], [], []
        self.autoriza = True

    def perguntar(self, acao, detalhes):
        self.pedidos.append((acao, detalhes))
        return self.autoriza

    def funcoes(self, **opcoes):
        lista = ferramentas.criar_ferramentas(
            self.banco, self.avisos.append, self.perguntar, **opcoes
        )
        return {funcao.__name__: funcao for funcao in lista}


class TesteConexoes(ComBanco):
    @classmethod
    def setUpClass(cls):
        cls.servidor = HTTPServer(("127.0.0.1", 0), Servico)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.endereco = f"http://127.0.0.1:{cls.servidor.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        super().setUp()
        Servico.pedidos.clear()
        sem_proxy = {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
        troca = mock.patch.dict(os.environ, {"CHAVE_TESTE": CHAVE, **sem_proxy})
        troca.start()
        self.addCleanup(troca.stop)

    def ligar(self, tipo, caminho):
        return conexoes.guardar(self.banco, "teste", tipo, self.endereco + caminho)

    def test_api_recebe_a_chave_e_os_dados(self):
        self.assertIn("CHAVE_TESTE", self.ligar("api", "/api/v1/"))
        usar = self.funcoes()["usar_conexao"]
        self.assertIn('"/api/v1/x?q=S', usar("teste", "GET /x", '{"q": "São"}'))
        self.assertIn('"a": 1', usar("Teste", "post /y", '{"a": 1}'))
        self.assertEqual(self.pedidos[0], ("usar GET /x em teste", "q: São"))
        for _, _, cabecalhos, _ in Servico.pedidos:
            self.assertEqual(cabecalhos["Authorization"], f"Bearer {CHAVE}")
        with mock.patch.dict(os.environ, {"CHAVE_TESTE": f"X-Api-Key: {CHAVE}"}):
            usar("teste", "GET /x")
            self.assertTrue(seguranca.tem_chave(f"é {CHAVE}"))
        self.assertEqual(Servico.pedidos[-1][2]["X-Api-Key"], CHAVE)

    def test_recusa_nao_envia_nada(self):
        self.ligar("api", "/api")
        self.autoriza = False
        resposta = self.funcoes()["usar_conexao"]("teste", "GET /x")
        self.assertEqual(resposta, ferramentas.RECUSADO)
        self.assertEqual(Servico.pedidos, [])

    def test_a_chave_nunca_volta_para_o_gemini(self):
        usar = self.funcoes()["usar_conexao"]
        for caminho in ("/eco", "/negado", "/desvio"):
            self.ligar("api", caminho)
            self.assertNotIn(CHAVE, usar("teste", "GET /x"))
        # Não segue o desvio: a chave iria junto.
        self.assertEqual(len(Servico.pedidos), 3)
        self.assertEqual(
            usar("teste", "GET /x", f'{{"a": "{CHAVE}"}}'), seguranca.BLOQUEADO
        )
        self.assertEqual(len(Servico.pedidos), 3)

    def test_pedidos_estranhos_sao_recusados(self):
        self.ligar("api", "/api/v1")
        usar = self.funcoes()["usar_conexao"]
        ruins = ("GET /../x", "GET //x.com", "GET /%2e%2e", "GET x", "GET /a?b=1", "/x")
        for pedido in (*ruins, "GET /a#b", "GET /a\\b", "TRACE /x", "GET @x.com/"):
            self.assertNotIn("pedido", usar("teste", pedido))
        self.assertIn("JSON", usar("teste", "GET /x", "q=1"))
        self.assertIn("JSON", usar("teste", "GET /x", "[1]"))
        self.assertIn("Não tenho", usar("outra", "GET /x"))
        self.assertEqual(Servico.pedidos, [])

    def test_mcp_antigo_e_novo(self):
        for caminho, versao in (("/mcp", "2025-06-18"), ("/novo", "2026-07-28")):
            Servico.pedidos.clear()
            self.ligar("mcp", caminho)
            funcoes = self.funcoes()
            lista = funcoes["ver_conexoes"]("teste")
            self.assertIn("somar: Soma. Dados: a, b (opcional)", lista)
            self.assertIn("segunda", lista)
            texto = funcoes["usar_conexao"]("teste", "somar", '{"a": 1}')
            self.assertIn("São João {'a': 1}", texto)
            # Um nome inventado não chega a pedir permissão.
            antes = len(self.pedidos)
            texto = funcoes["usar_conexao"]("teste", "inventada")
            self.assertIn("não existe em teste. Existem: somar", texto)
            self.assertEqual(len(self.pedidos), antes)
            self.assertIn("não conseguiu", funcoes["usar_conexao"]("teste", "falhar"))
            ultimo = {k.lower(): v for k, v in Servico.pedidos[-1][2].items()}
            self.assertEqual(ultimo["mcp-protocol-version"], versao)
            self.assertEqual(
                ultimo.get("mcp-name"), "falhar" if caminho == "/novo" else None
            )

    def test_endereco_errado_vira_explicacao(self):
        usar = self.funcoes()["usar_conexao"]
        self.ligar("mcp", "/api")
        self.assertIn("É um servidor MCP?", usar("teste", "somar"))
        self.ligar("mcp", "/negado")
        self.assertIn("CHAVE_TESTE", usar("teste", "somar"))
        conexoes.guardar(self.banco, "teste", "mcp", "https://127.0.0.1:9/mcp")
        self.assertIn("Não consegui falar", usar("teste", "somar"))

    def test_so_guarda_conexoes_seguras(self):
        def dizer(texto):
            return comandos.executar(self.banco, texto)

        for ruim in (
            "/conectar",
            "/conectar a api http://exemplo.com",
            "/conectar a api https://x@exemplo.com",
            "/conectar a api https://exemplo.com?chave=1",
            "/conectar a ftp https://exemplo.com",
            "/conectar a-b api https://exemplo.com",
        ):
            dizer(ruim)
        self.assertEqual(conexoes.listar(self.banco), [])
        self.assertIn(
            "CHAVE_CLIMA", dizer("/conectar Clima API https://exemplo.com/v1")
        )
        self.assertIn("clima (api)", dizer("/conexoes"))
        self.assertIn("clima (api)", self.funcoes()["ver_conexoes"]())
        self.assertIn("apagada", dizer("/desconectar clima"))
        self.assertIn("Não tenho", dizer("/desconectar clima"))

    def test_depois_de_uma_conexao_as_acoes_pedem_permissao(self):
        self.ligar("api", "/api")
        funcoes = self.funcoes()
        funcoes["usar_conexao"]("teste", "GET /x")
        funcoes["adicionar_tarefa"]("comprar pão")
        self.assertEqual(len(self.pedidos), 2)


class TesteClima(unittest.TestCase):
    def test_previsao(self):
        cidade = {"name": "São Paulo<b>1", "latitude": 1, "longitude": 2}
        dias = {
            "time": ["2026-12-27"],
            "weather_code": [61],
            "temperature_2m_max": [28.4],
            "temperature_2m_min": [19.6],
            "precipitation_probability_max": [None],
        }
        agora = {"temperature_2m": 25.2, "weather_code": 0}
        lugar, tempo = mock.Mock(), mock.Mock()
        lugar.json.return_value = {"results": [cidade]}
        tempo.json.return_value = {"current": agora, "daily": dias}
        with mock.patch("clima.httpx2.get", side_effect=[lugar, tempo]):
            texto = clima.previsao("São Paulo")
        self.assertIn("São Paulob, agora: 25 graus, céu limpo.", texto)
        self.assertIn("27/12: 20 a 28 graus, chuva, 0%", texto)
        lugar.json.return_value = {}
        with mock.patch("clima.httpx2.get", return_value=lugar):
            self.assertIn("Não encontrei", clima.previsao("Xyz"))


class GitHubFalso:
    """Guarda ramos e arquivos como o GitHub faria."""

    def __init__(self):
        self.arquivos = {"README.md": "v1"}
        self.ramos = {"main": "abc"}
        self.gravados, self.outros = [], []

    def pedir(self, metodo, endereco, params=None, json=None, **_):
        caminho = endereco.removeprefix("https://api.github.com/repos/eu/projeto")
        codigo, dados = 201, {"html_url": f"https://github.com/eu/projeto{caminho}"}
        if metodo == "GET" and not caminho:
            codigo, dados = 200, {"default_branch": "main"}
        elif caminho == "/git/ref/heads/main":
            codigo, dados = 200, {"object": {"sha": self.ramos["main"]}}
        elif caminho == "/git/refs":
            self.ramos[json["ref"].removeprefix("refs/heads/")] = json["sha"]
        elif caminho.startswith("/contents/"):
            nome = caminho.removeprefix("/contents/")
            if metodo == "GET":
                assert params == {"ref": "main"}
                codigo = 200 if nome in self.arquivos else 404
                dados = [] if nome == "pasta" else {"sha": f"sha-{nome}"}
                codigo = 200 if nome == "pasta" else codigo
            elif json.get("sha") != (f"sha-{nome}" if nome in self.arquivos else None):
                codigo = 422
            else:
                texto = base64.b64decode(json["content"]).decode()
                self.gravados.append((json["branch"], nome, texto))
        else:
            self.outros.append((metodo, caminho, json))
        return mock.Mock(status_code=codigo, json=lambda: dados)


class TesteGitHub(ComBanco):
    def setUp(self):
        super().setUp()
        self.github = GitHubFalso()
        for troca in (
            mock.patch.dict(os.environ, {"GITHUB_TOKEN": "token-de-teste"}),
            mock.patch("repositorios.httpx2.request", side_effect=self.github.pedir),
        ):
            troca.start()
            self.addCleanup(troca.stop)

    def test_mudanca_vira_pull_request_em_outro_ramo(self):
        propor = self.funcoes()["propor_mudanca"]
        for nome in ("README.md", "novo/olá.txt"):
            texto = propor("eu/projeto", nome, "conteúdo novo", "Melhora")
            self.assertIn("Feito no GitHub: https://", texto)
        for (ramo, _, texto), pull in zip(
            self.github.gravados, self.github.outros, strict=True
        ):
            self.assertRegex(ramo, r"^ultron/\d+$")
            self.assertEqual(self.github.ramos[ramo], "abc")
            self.assertEqual(texto, "conteúdo novo")
            self.assertEqual(pull[:2], ("POST", "/pulls"))
            self.assertEqual(pull[2]["base"], "main")
        self.assertIn("propor o arquivo README.md em eu/projeto", self.pedidos[0][0])
        self.assertEqual(self.pedidos[0][1], "conteúdo novo")

    def test_problemas_e_comentarios(self):
        funcoes = self.funcoes()
        funcoes["criar_problema"]("eu/projeto", "Defeito", "não abre")
        funcoes["comentar_problema"]("eu/projeto", 3, "resolvido")
        self.assertEqual(self.github.outros[0][2]["title"], "Defeito")
        self.assertEqual(self.github.outros[1][1], "/issues/3/comments")

    def test_o_que_nao_pode(self):
        propor = self.funcoes()["propor_mudanca"]
        for caminho in ("../x", "a//b", "", "a/./b", "pasta"):
            self.assertNotIn("Feito", propor("eu/projeto", caminho, "x", "y"))
        self.assertNotIn("Feito", propor("eu/../x", "a", "x", "y"))
        texto = propor("eu/projeto", "a.txt", "o token-de-teste", "y")
        self.assertEqual(texto, seguranca.BLOQUEADO)
        self.autoriza = False
        propor("eu/projeto", "a.txt", "x", "y")
        self.assertEqual(self.github.ramos, {"main": "abc"})
        self.assertEqual(self.github.outros, [])


class TesteNotebook(ComBanco):
    LISTA = (("Paint", "id1"), ("Word", "id2"), ("WordPad", "id3"), ("Câmera", "id4"))

    def test_abre_so_o_programa_encontrado(self):
        with (
            mock.patch("sys.platform", "win32"),
            mock.patch("notebook.programas", return_value=self.LISTA),
            mock.patch("notebook.subprocess.Popen") as abrir,
        ):
            usar = self.funcoes()["abrir_programa"]
            self.assertIn("Não encontrei", usar("Photoshop & calc"))
            self.assertIn("Qual deles? Word, WordPad", usar("wor"))
            self.assertEqual(self.pedidos, [])
            self.assertEqual(usar("camera"), "Abrindo: Câmera")
            self.assertEqual(
                abrir.call_args.args[0], ["explorer.exe", "shell:AppsFolder\\id4"]
            )
            usar("word")
            self.assertEqual(self.pedidos[-1][0], "abrir no notebook o programa Word")
            self.autoriza = False
            abrir.reset_mock()
            usar("paint")
            abrir.assert_not_called()

    def test_energia_pede_permissao_e_avisa(self):
        self.autoriza = False
        usar = self.funcoes()["controlar_notebook"]
        with mock.patch("notebook.energia") as energia:
            self.assertEqual(usar("desligar"), ferramentas.RECUSADO)
            energia.assert_not_called()
        self.assertIn("Salve antes", self.pedidos[0][1])
        self.assertIn("Use uma destas", usar("explodir"))
        self.assertIn("bloquear", comandos.executar(self.banco, "/notebook"))
        with (
            mock.patch("sys.platform", "win32"),
            mock.patch("notebook.subprocess.run") as rodar,
        ):
            rodar.return_value.returncode = 0
            self.assertIn(
                "60 segundos", comandos.executar(self.banco, "/notebook desligar")
            )
            self.assertEqual(
                rodar.call_args.args[0], ["shutdown.exe", "/s", "/t", "60"]
            )
            comandos.executar(self.banco, "/notebook cancelar")
            self.assertEqual(rodar.call_args.args[0], ["shutdown.exe", "/a"])

    def test_foto_da_tela_so_com_permissao(self):
        imagem = notebook.montar_png(2, 1, bytes([1, 2, 3, 0, 4, 5, 6, 0]))
        self.assertEqual(struct.unpack(">II", imagem[16:24]), (2, 1))
        inicio = imagem.index(b"IDAT")
        tamanho = struct.unpack(">I", imagem[inicio - 4 : inicio])[0]
        pontos = zlib.decompress(imagem[inicio + 4 : inicio + 4 + tamanho])
        self.assertEqual(pontos, bytes([0, 3, 2, 1, 6, 5, 4]))
        olhar = mock.Mock(return_value="Um erro.")
        with (
            mock.patch("notebook.ESPERA_FOTO", 0),
            mock.patch("notebook.fotografar_tela", side_effect=[imagem, None]) as foto,
        ):
            ver = self.funcoes(olhar=olhar)["ver_tela"]
            self.assertEqual(ver("o que é?"), "Um erro.")
            olhar.assert_called_once_with(imagem, "o que é?")
            self.assertIn("Não consegui", ver("e agora?"))
            self.autoriza = False
            ver("de novo")
            self.assertEqual(foto.call_count, 2)
        self.assertNotIn("ver_tela", self.funcoes())

    def test_mover_nunca_apaga_nem_sai_da_pasta(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta, "docs")
            raiz.mkdir()
            Path(pasta, "fora.txt").write_text("fora")
            (raiz / "conta.pdf").write_text("luz")
            (raiz / "outra.pdf").write_text("água")
            (raiz / ".env").write_text("x")
            for nome, destino in (
                ("conta.pdf", "outra.pdf"),
                ("conta.pdf", "../conta.pdf"),
                ("conta.pdf", "C:/conta.pdf"),
                ("conta.pdf", "/conta.pdf"),
                ("conta.pdf", "a/../../b.pdf"),
                ("conta.pdf", "conta.exe"),
                ("conta.pdf", "con.pdf"),
                ("conta.pdf", "a:b.pdf"),
                ("conta.pdf", "x /b.pdf"),
                ("conta.pdf", ""),
                ("../fora.txt", "dentro.txt"),
                ("nada.pdf", "b.pdf"),
                (".env", "env"),
            ):
                with self.assertRaises(ValueError, msg=(nome, destino)):
                    arquivos.mover(raiz, nome, destino)
            with mock.patch.dict(os.environ, {"PASTA_ARQUIVOS": str(raiz)}):
                mover = self.funcoes()["mover_arquivo"]
                self.assertIn("contas", mover("conta.pdf", "contas/luz (1).pdf"))
                self.assertIn("contas", mover("outra.pdf", "contas\\"))
                self.assertIn("Nada mudou", mover("nada.pdf", "b.pdf"))
                self.autoriza = False
                mover("contas/luz (1).pdf", "volta.pdf")
            self.assertEqual((raiz / "contas/luz (1).pdf").read_text(), "luz")
            self.assertEqual((raiz / "contas/outra.pdf").read_text(), "água")


class TesteCelular(ComBanco):
    def test_ordens(self):
        certas = (
            ("alarme", "7:05", "07:05"),
            ("timer", 10, "10"),
            ("lanterna", "ligar", "ligar"),
            ("ligar", "(11) 98765-4321", "11987654321"),
            ("ligar", "190", "190"),
            ("whatsapp", "11 98765-4321", "5511987654321"),
            ("whatsapp", "+351 912 345 678", "351912345678"),
            ("whatsapp", "", ""),
            ("mapa", "Avenida Paulista", "Avenida Paulista"),
        )
        for acao, valor, esperado in certas:
            ordem, frase = aparelho.montar(acao, valor, "oi")
            self.assertEqual(ordem["valor"], esperado)
            self.assertTrue(frase)
        for acao, valor in (
            ("alarme", "25:00"),
            ("timer", "0"),
            ("timer", "1441"),
            ("lanterna", "piscar"),
            ("ligar", "mãe"),
            ("ligar", "*#06#"),
            ("whatsapp", "mãe"),
            ("aplicativo", " "),
            ("apagar", "tudo"),
        ):
            self.assertIsNone(aparelho.montar(acao, valor)[0], (acao, valor))

    def test_a_ordem_chega_so_ao_celular_que_pediu(self):
        def enviar(*dados):
            celular = dados[-1]
            self.recebeu = celular
            if celular:
                funcoes = self.funcoes(celular=celular)
                funcoes["usar_celular"]("lanterna", "ligar")
            return ["Pronto."]

        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch.dict(os.environ, {"PASTA_COPIAS": str(Path(pasta, "c"))}),
            mock.patch("banco.ARQUIVO", Path(pasta, "teste.db")),
            mock.patch("conversa.Conversa"),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            assistente = tela.Assistente()
            assistente.gemini.enviar.side_effect = enviar
            falas = assistente.enviar("lanterna", "cel", envio="1", app=True)
            ordem = {"acao": "lanterna", "valor": "ligar", "frase": "Lanterna: ligar"}
            self.assertEqual(falas[0]["ordem"], ordem)
            # A mesma mensagem de novo recebe a mesma resposta, sem outra ordem.
            assistente.enviar("lanterna", "cel", envio="1", app=True)
            self.assertEqual(assistente.gemini.enviar.call_count, 1)
            self.assertNotIn("ordem", [fala["tipo"] for fala in assistente.falas])
            # Um pedido claro nem passa pelo Gemini, e só vale vindo do celular.
            falas = assistente.enviar("mensagens da Ana", "cel", envio="2", app=True)
            self.assertEqual(falas[0]["ordem"]["acao"], "mensagens")
            self.assertEqual(falas[0]["ordem"]["valor"], "ana")
            self.assertEqual(assistente.gemini.enviar.call_count, 1)
            assistente.enviar("lanterna", "notebook")
            self.assertIsNone(self.recebeu)
        self.assertNotIn("usar_celular", self.funcoes())


class TestePonte(ComBanco):
    def pedir(self, metodo, **dados):
        mensagem = {"jsonrpc": "2.0", "id": 7, "method": metodo, "params": dados}
        resposta = self.ponte.atender(json.dumps(mensagem))
        self.assertEqual(resposta["id"], 7)
        return resposta.get("result") or resposta["error"]

    def usar(self, nome, **dados):
        resposta = self.pedir("tools/call", name=nome, arguments=dados)
        return resposta["content"][0]["text"], resposta["isError"]

    def test_conversa_com_o_claude(self):
        self.ponte = ponte_claude.Ponte(self.banco, self.perguntar)
        inicio = self.pedir("initialize", protocolVersion="2025-06-18")
        self.assertEqual(inicio["protocolVersion"], "2025-06-18")
        inicio = self.pedir("initialize", protocolVersion="1999-01-01")
        self.assertEqual(inicio["protocolVersion"], ponte_claude.VERSOES[0])
        lista = {um["name"]: um for um in self.pedir("tools/list")["tools"]}
        self.assertEqual(
            lista["definir_hora"]["inputSchema"]["required"], ["numero", "hora"]
        )
        numero = lista["definir_hora"]["inputSchema"]["properties"]["numero"]
        self.assertEqual(numero, {"type": "integer"})
        self.assertTrue(all(um["description"] for um in lista.values()))
        self.assertEqual(self.usar("adicionar_tarefa", descricao="pão")[1], False)
        self.assertIn("pão", self.usar("listar_tarefas")[0])
        self.assertTrue(self.usar("nada")[1])
        self.assertTrue(self.usar("listar_tarefas", errado=1)[1])
        self.assertTrue(self.usar("concluir_tarefa", numero={"a": 1})[1])
        self.assertEqual(self.pedir("server/discover")["code"], -32601)
        self.assertIsNone(self.ponte.atender('{"method": "notifications/initialized"}'))
        for ruim in (b"{", b"[]", b"1", b"{}"):
            self.assertIn("error", self.ponte.atender(ruim))

    def test_as_permissoes_dizem_quem_vai_ler(self):
        self.ponte = ponte_claude.Ponte(self.banco, self.perguntar)
        self.autoriza = False
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "token-de-teste"}):
            texto, _ = self.usar("listar_repositorios")
        self.assertIn(ferramentas.RECUSADO, texto)
        self.assertIn("enviar ao Claude", self.pedidos[0][0])

    def test_janela_de_permissao(self):
        windll = mock.Mock()
        janela = windll.user32.MessageBoxTimeoutW
        with (
            mock.patch("ponte_claude.ctypes.windll", windll, create=True),
            mock.patch("sys.platform", "win32"),
        ):
            for resposta, esperado in (
                (6, True),
                (7, False),
                (32000, False),
                (0, False),
            ):
                janela.return_value = resposta
                self.assertIs(ponte_claude.perguntar("apagar", "x" * 2000), esperado)
        self.assertIn("há mais 500 letras", janela.call_args.args[1])
        self.assertTrue(janela.call_args.args[3] & 0x100, "o Não precisa vir escolhido")
        with mock.patch("sys.platform", "linux"):
            self.assertIs(ponte_claude.perguntar("apagar", ""), False)

    def test_configurar_nao_perde_nada(self):
        with tempfile.TemporaryDirectory() as pasta:
            lugares = {"APPDATA": pasta, "LOCALAPPDATA": str(Path(pasta, "local"))}
            with mock.patch.dict(os.environ, lugares):
                self.assertIn("Não encontrei", ponte_claude.configurar())
                loja = "local/Packages/Claude_abc/LocalCache/Roaming/Claude"
                # Instalado pela loja, mas ainda sem nenhuma configuração.
                for lugar in ("Claude", "local/Packages/Claude_abc"):
                    Path(pasta, lugar).mkdir(parents=True)
                arquivo = Path(pasta, "Claude", "claude_desktop_config.json")
                antes = {"tema": "é", "mcpServers": {"outro": {"command": "x"}}}
                arquivo.write_text(json.dumps(antes), "utf-8")
                self.assertIn("Pronto", comandos.executar(self.banco, "/claude"))
                self.assertIn("Pronto", ponte_claude.configurar())
                dados = json.loads(arquivo.read_text("utf-8"))
                self.assertEqual(dados["tema"], "é")
                self.assertEqual(set(dados["mcpServers"]), {"outro", "ultron"})
                self.assertEqual(
                    dados["mcpServers"]["ultron"]["command"], sys.executable
                )
                da_loja = Path(pasta, "local/Packages/AnthropicPBC.Claude_x1")
                alheio = Path(pasta, "local/Packages/Outra.LeitorClaude_x2")
                for lugar in (da_loja, alheio):
                    lugar.mkdir()
                self.assertIn("Pronto", ponte_claude.configurar())
                self.assertEqual(len(list(da_loja.rglob("*_config.json"))), 1)
                self.assertEqual(list(alheio.iterdir()), [])
                outro = Path(pasta, loja, "claude_desktop_config.json")
                self.assertIn("ultron", outro.read_text("utf-8"))
                arquivo.write_text("{quebrado", "utf-8")
                self.assertIn("Não consegui", ponte_claude.configurar())
                self.assertEqual(arquivo.read_text("utf-8"), "{quebrado")

    def test_programa_de_verdade(self):
        """Abre a ponte como o Claude abre, com acentos e sem texto fora do lugar."""
        pedidos = [
            {"id": 1, "method": "initialize", "params": {}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/call", "params": {"name": "listar_tarefas"}},
            {"id": 3, "method": "tools/list"},
        ]
        texto = "\n".join(json.dumps(um) for um in pedidos) + "\n"
        with tempfile.TemporaryDirectory() as pasta:
            codigo = (
                "import banco, pathlib, ponte_claude;"
                f"banco.ARQUIVO = pathlib.Path({str(Path(pasta, 'x.db'))!r});"
                "ponte_claude.main()"
            )
            resposta = subprocess.run(
                [sys.executable, "-c", codigo],
                cwd=Path(__file__).parent,
                input=texto.encode(),
                capture_output=True,
                check=True,
                timeout=60,
            )
        linhas = [json.loads(linha) for linha in resposta.stdout.splitlines()]
        self.assertEqual([linha["id"] for linha in linhas], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
