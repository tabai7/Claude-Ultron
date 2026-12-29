"""Testes das vozes do Gemini, com um Google de mentira na mesma forma do verdadeiro."""

import base64
import io
import json
import threading
import unittest
import wave
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar
from unittest import mock

import banco
import locutor
import resumo
import voz_gemini
from test_locutor import APITO, montar_wav

TEXTO = "Bom dia. Você tem três tarefas hoje."
PONTOS = b"".join(um.to_bytes(2, "little", signed=True) for um in APITO * 3)


class Google(BaseHTTPRequestHandler):
    """Devolve, para cada modelo, o que o teste combinou, e anota os pedidos."""

    respostas: ClassVar = {}
    pedidos: ClassVar = []

    def log_message(self, *_):
        pass

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        modelo = self.path.split("/models/")[1].split(":")[0]
        self.pedidos.append((modelo, corpo, self.headers.get("x-goog-api-key")))
        resposta = self.respostas.get(modelo, (404, "não existe"))
        # Como no Google de verdade: só esta versão conhece os campos da voz.
        if not self.path.startswith("/v1beta/"):
            resposta = (400, 'Unknown name "speechConfig" at generation_config')
        if resposta[0] == 200:
            som = {
                "mimeType": resposta[1],
                "data": base64.b64encode(resposta[2]).decode(),
            }
            conteudo = {"candidates": [{"content": {"parts": [{"inlineData": som}]}}]}
        else:
            conteudo = {
                "error": {"code": resposta[0], "message": resposta[1], "status": "X"}
            }
        dados = json.dumps(conteudo).encode()
        self.send_response(resposta[0])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)


class TesteVozGemini(unittest.TestCase):
    def setUp(self):
        Google.respostas, Google.pedidos = {}, []
        servidor = HTTPServer(("127.0.0.1", 0), Google)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        ambiente = {
            "GEMINI_API_KEY": "chave-falsa",
            "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{servidor.server_port}",
        }
        troca = mock.patch.dict("os.environ", ambiente)
        troca.start()
        self.addCleanup(troca.stop)
        self.voz = voz_gemini.Voz()

    def modelos(self):
        return [um[0] for um in Google.pedidos]

    def test_pede_com_o_estilo_e_a_voz(self):
        principal = voz_gemini.MODELOS[0]
        Google.respostas = {principal: (200, "audio/wav", montar_wav(APITO * 3, 24000))}
        som = self.voz.ler(TEXTO, "Charon")
        self.assertTrue(som.startswith(b"RIFF"))
        ((modelo, corpo, chave),) = Google.pedidos
        self.assertEqual((modelo, chave), (principal, "chave-falsa"))
        (parte,) = corpo["contents"][0]["parts"]
        self.assertEqual(parte["text"], TEXTO)
        self.assertEqual(parte["speechMetadata"]["style"], voz_gemini.ESTILO)
        ajuste = corpo["generationConfig"]
        self.assertEqual(ajuste["responseModalities"], ["AUDIO"])
        voz = ajuste["speechConfig"]["voice_config"]["prebuilt_voice_config"]
        self.assertEqual(voz, {"voice_name": "Charon"})

    def test_troca_de_modelo_e_deixa_o_esgotado_descansar(self):
        um, dois, tres, _ = voz_gemini.MODELOS
        Google.respostas = {
            um: (429, "Quota exceeded: requests per day"),
            dois: (200, "video/mp4", b"???"),
            tres: (200, "audio/L16;codec=pcm;rate=24000", PONTOS),
        }
        with wave.open(io.BytesIO(self.voz.ler(TEXTO, "Orus"))) as arquivo:
            self.assertEqual(arquivo.getframerate(), 24000)
            self.assertEqual(arquivo.getnframes(), len(APITO) * 3)
        self.assertEqual(self.modelos(), [um, dois, tres])
        # Nos modelos antigos, o estilo vai antes do texto.
        texto = Google.pedidos[-1][1]["contents"][0]["parts"][0]["text"]
        self.assertTrue(texto.startswith(voz_gemini.ESTILO) and texto.endswith(TEXTO))
        self.voz.ler(TEXTO, "Orus")
        self.assertEqual(self.modelos(), [um, dois, tres, tres])

    def test_recusa_o_som_que_leu_as_instrucoes(self):
        longo = montar_wav([1] * 24000 * 40, 24000)
        Google.respostas = {um: (200, "audio/wav", longo) for um in voz_gemini.MODELOS}
        with self.assertRaisesRegex(voz_gemini.SemGemini, "outra coisa"):
            self.voz.ler(TEXTO, "Charon")
        # Todos descansam: a próxima fala não perde tempo.
        with self.assertRaisesRegex(voz_gemini.SemGemini, "outra coisa"):
            self.voz.ler(TEXTO, "Charon")
        self.assertEqual(len(Google.pedidos), len(voz_gemini.MODELOS))

    def test_sem_internet_desiste_na_hora_e_tenta_de_novo_depois(self):
        with (
            mock.patch.dict(
                "os.environ", {"GOOGLE_GEMINI_BASE_URL": "http://127.0.0.1:9"}
            ),
            self.assertRaises(voz_gemini.SemGemini),
        ):
            self.voz.ler(TEXTO, "Charon")
        self.assertEqual(self.voz.descansando, {})

    def test_o_windows_assume_quando_o_gemini_falha(self):
        windows = mock.Mock()
        windows.listar.return_value = [{"id": "id-daniel", "nome": "Microsoft Daniel"}]
        windows.ler.return_value = b"som do Windows"
        codigo = voz_gemini.PREFIXO + "Charon"
        with (
            closing(banco.abrir(":memory:")) as dados,
            mock.patch("locutor.sys.platform", "win32"),
            mock.patch("locutor.leitor", windows),
            mock.patch("locutor.gemini", self.voz),
            mock.patch("locutor.vozes_do_gemini", {codigo: "Charon, calmo"}),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(locutor.listar(dados)["voz"], "id-daniel")
            locutor.ler(dados, TEXTO)
            self.assertEqual(Google.pedidos, [])  # só usa o Gemini se você escolher
            locutor.escolher(dados, codigo)
            self.assertEqual(locutor.listar(dados)["voz"], codigo)
            self.assertEqual(locutor.ler(dados, TEXTO), (b"som do Windows", True))
            self.voz.descansando.clear()
            principal = voz_gemini.MODELOS[0]
            Google.respostas = {
                principal: (200, "audio/wav", montar_wav(APITO * 3, 24000))
            }
            som, reserva = locutor.ler(dados, TEXTO)
            self.assertFalse(reserva)
            with wave.open(io.BytesIO(som)) as arquivo:
                self.assertEqual(arquivo.getframerate(), 23280)

    def test_o_celular_usa_a_mesma_voz_ate_escolher_outra(self):
        algenib, charon = (voz_gemini.PREFIXO + um for um in ("Algenib", "Charon"))
        vozes = {algenib: "Algenib, rouco", charon: "Charon, calmo"}
        google = mock.Mock()
        google.ler.return_value = montar_wav(APITO * 3, 24000)
        with (
            closing(banco.abrir(":memory:")) as dados,
            mock.patch("locutor.gemini", google),
            mock.patch("locutor.vozes_do_gemini", vozes),
            mock.patch("sys.stdout", io.StringIO()),
        ):

            def em_uso():
                return locutor.listar_do_celular(dados)["voz"]

            # Sem uma voz do Gemini, quem fala é o próprio celular.
            self.assertEqual(em_uso(), "")
            with self.assertRaises(locutor.SemVoz):
                locutor.ler_para_o_celular(dados, TEXTO)
            google.ler.assert_not_called()
            locutor.escolher(dados, algenib)
            self.assertEqual(em_uso(), algenib)
            locutor.ler_para_o_celular(dados, TEXTO)
            google.ler.assert_called_once_with(TEXTO, "Algenib")
            # Cada aparelho guarda a sua escolha.
            locutor.escolher(dados, charon, celular=True)
            self.assertEqual(em_uso(), charon)
            self.assertEqual(resumo.ler_ajuste(dados, "voz"), algenib)
            locutor.escolher(dados, "pt-br-x-afs-local", celular=True)
            self.assertEqual(em_uso(), "")
            # Se o Gemini falhar, o celular fica sabendo e usa a voz dele.
            locutor.escolher(dados, algenib, celular=True)
            google.ler.side_effect = locutor.SemVoz("limite")
            with self.assertRaises(locutor.SemVoz):
                locutor.ler_para_o_celular(dados, TEXTO)


if __name__ == "__main__":
    unittest.main()
