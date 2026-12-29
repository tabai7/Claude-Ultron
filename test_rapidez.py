"""Testes do que deixa o Ultron rápido: menos viagens ao Gemini e menos esperas."""

import contextlib
import io
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import httpx2
from google.genai import chats, types

import atalhos
import banco
import conversa
import locutor
import som
import tarefas
import tela
import test_locutor


def pedaco(*partes, fim=True):
    conteudo = types.Content(role="model", parts=list(partes))
    motivo = "STOP" if fim else None
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=conteudo, finish_reason=motivo)]
    )


def pedido(ferramenta, **dados):
    return types.Part(
        function_call=types.FunctionCall(id=ferramenta, name=ferramenta, args=dados)
    )


class ModelosFalsos:
    """Fica no lugar do Gemini. A biblioteca de verdade chama as ferramentas."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.recebidos = []

    def generate_content_stream(self, *, model, contents, config):
        self.recebidos.append((model, list(contents)))
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        yield from resposta


class TesteRapidez(unittest.TestCase):
    def setUp(self):
        self.banco = banco.abrir(":memory:")
        self.addCleanup(self.banco.close)
        ambiente = {
            "GEMINI_API_KEY": "chave-falsa",
            "GEMINI_MODEL": "principal",
            "GEMINI_MODEL_RESERVA": "reserva",
        }
        with (
            mock.patch.dict(os.environ, ambiente),
            mock.patch("conversa.MODELOS_EXTRAS", ()),
        ):
            self.gemini = conversa.Conversa()
        for alvo, certo in (
            ("abrir", "Abrindo: youtube"),
            ("abrir_site", "Abrindo: https://a.com"),
        ):
            troca = mock.patch.object(atalhos, alvo, return_value=certo)
            setattr(self, alvo, troca.start())
            self.addCleanup(troca.stop)
        self.avisos = []
        # Um relógio de mentira: o teste não depende da velocidade do computador.
        self.agora = 1000.0
        relogio = mock.patch("conversa.time", mock.Mock(monotonic=lambda: self.agora))
        relogio.start()
        self.addCleanup(relogio.stop)

    def passar(self, segundos):
        self.agora += segundos

    def pedir(self, mensagem, *respostas, celular=None):
        modelos = ModelosFalsos(*respostas)

        def criar(*, model, history):
            return Conversinha(modelos, model, history)

        self.gemini.cliente = mock.Mock()
        self.gemini.cliente.chats.create = criar
        partes = self.gemini.enviar(
            self.banco,
            mensagem,
            self.avisos.append,
            lambda *_: True,
            celular=celular,
        )
        return "".join(partes), modelos

    def test_uma_ordem_simples_termina_sem_a_segunda_viagem(self):
        abrir = [pedaco(pedido("abrir_atalho", nome="youtube"))]
        texto, modelos = self.pedir("quero ver o youtube", abrir)
        self.assertEqual(texto, "Pronto.")
        self.assertEqual(len(modelos.recebidos), 1)
        self.assertEqual(self.avisos, ["Abrindo: youtube"])
        self.abrir.assert_called_once()
        # A próxima mensagem conta ao Gemini o que ele pediu e o que aconteceu.
        _, modelos = self.pedir("obrigado", [pedaco(types.Part(text="De nada."))])
        partes = [conteudo.parts[0] for conteudo in modelos.recebidos[0][1]]
        self.assertEqual(partes[0].text, "quero ver o youtube")
        self.assertEqual(partes[1].function_call.name, "abrir_atalho")
        resultado = partes[2].function_response
        self.assertEqual((resultado.id, resultado.name), ("abrir_atalho",) * 2)
        self.assertEqual(resultado.response, {"result": "Abrindo: youtube"})
        self.assertEqual((partes[3].text, partes[4].text), ("Pronto.", "obrigado"))

    def test_espera_o_ultimo_pedido_da_mesma_resposta(self):
        abrir = [
            pedaco(pedido("abrir_atalho", nome="youtube"), fim=False),
            pedaco(pedido("abrir_atalho", nome="google"), fim=False),
            pedaco(types.Part(text="")),
        ]
        self.assertEqual(self.pedir("bota os dois sites", abrir)[0], "Pronto.")
        self.assertEqual(self.abrir.call_count, 2)

    def test_continua_quando_falta_algo(self):
        fim = [pedaco(types.Part(text="Fiz tudo."))]
        abrir = [pedaco(pedido("abrir_atalho", nome="youtube"))]
        for mensagem in (
            "quero o youtube e as minhas tarefas",
            "quero o youtube, depois o google",
            "bota o youtube e me diga as horas",
            "dá para ver o youtube?",
        ):
            with self.subTest(mensagem):
                texto, modelos = self.pedir(mensagem, abrir, fim)
                self.assertEqual((texto, len(modelos.recebidos)), ("Fiz tudo.", 2))
        # Não deu certo: o Gemini pode explicar ou tentar de outro jeito.
        self.abrir.return_value = "Não tenho esse atalho."
        texto, modelos = self.pedir("quero ver o youtube", abrir, fim)
        self.assertEqual((texto, len(modelos.recebidos)), ("Fiz tudo.", 2))
        # Uma tarefa pode ser só o primeiro passo de um pedido.
        anotar = [pedaco(pedido("adicionar_tarefa", descricao="pão"))]
        texto, modelos = self.pedir("anota pão", anotar, fim)
        self.assertEqual((texto, len(modelos.recebidos)), ("Fiz tudo.", 2))
        self.assertEqual(len(tarefas.listar(self.banco)), 1)

    def test_ordem_para_o_celular(self):
        ordens = []
        acender = [pedaco(pedido("usar_celular", acao="lanterna", valor="ligar"))]
        texto, modelos = self.pedir("acende a luz", acender, celular=ordens.append)
        # Quem diz se deu certo é o celular.
        self.assertEqual((texto, len(modelos.recebidos)), ("Certo.", 1))
        self.assertEqual(ordens[0]["acao"], "lanterna")

    def test_modelo_lento_vai_para_o_fim_da_fila(self):
        def devagar():
            self.passar(conversa.DEMORADO + 1)
            yield pedaco(types.Part(text="Oi!"))

        self.pedir("oi", devagar())
        self.assertEqual(self.gemini.disponiveis(), ["reserva", "principal"])
        self.passar(conversa.PAUSA_DO_LENTO)
        self.assertEqual(self.gemini.disponiveis(), ["principal", "reserva"])

        def sem_resposta():
            self.passar(2 * conversa.ESPERA / 1000)
            raise httpx2.ReadTimeout("demorou")
            yield

        oi = [pedaco(types.Part(text="Oi!"))]
        texto, modelos = self.pedir("oi", sem_resposta(), oi)
        self.assertEqual(texto, "Oi!")
        self.assertEqual([um for um, _ in modelos.recebidos], ["principal", "reserva"])
        self.assertEqual(self.gemini.disponiveis(), ["reserva", "principal"])

    def test_a_sua_demora_para_autorizar_nao_conta(self):
        def devagar(_):
            self.passar(60)
            return "Abrindo: https://a.com"

        self.abrir_site.side_effect = devagar
        abrir = [pedaco(pedido("abrir_site", endereco="https://a.com"))]
        self.assertEqual(self.pedir("quero ver a.com", abrir)[0], "Pronto.")
        self.assertEqual(self.gemini.disponiveis(), ["principal", "reserva"])

    def test_pronto_so_e_gerado_uma_vez_na_voz_do_gemini(self):
        voz = mock.Mock()
        som = test_locutor.montar_wav([0] * 100, 24000)
        voz.ler.return_value = som
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        falas = Path(pasta.name, "falas")
        with (
            mock.patch.object(locutor, "PASTA_REPETIDAS", falas),
            mock.patch.object(locutor, "gemini", voz),
            mock.patch.object(locutor, "vozes_do_gemini", {"gemini:Orus": "Orus"}),
            mock.patch.object(locutor, "guardados", {}),
            mock.patch.object(locutor, "metalizar", lambda som, _: som),
        ):
            for texto in ("Pronto.", "Pronto.", "Olá!", "Olá!"):
                self.assertEqual(locutor.gerar(texto, "gemini:Orus"), (som, False))
            self.assertEqual(voz.ler.call_count, 3)
            # Depois de fechar e abrir o Ultron, a frase vem do disco.
            locutor.guardados.clear()
            locutor.gerar("Pronto.", "gemini:Orus")
            self.assertEqual(voz.ler.call_count, 3)
            # Um arquivo estragado é feito de novo, e outra voz tem o próprio arquivo.
            (guardada,) = falas.iterdir()
            guardada.write_bytes(b"x")
            locutor.guardados.clear()
            self.assertEqual(locutor.gerar("Pronto.", "gemini:Orus")[0], som)
            self.assertEqual(voz.ler.call_count, 4)
            self.assertEqual(guardada.read_bytes(), som)


class Conversinha:
    """Cria um Chat de verdade sobre os modelos falsos."""

    def __init__(self, modelos, modelo, historico):
        self.chat = chats.Chat(modules=modelos, model=modelo, history=historico)

    def send_message_stream(self, *dados):
        # A classe Chat confere o tipo dos modelos para saber se espera por eles.
        with mock.patch("google.genai.chats.Models", ModelosFalsos):
            yield from self.chat.send_message_stream(*dados)

    def get_history(self, curated):
        return self.chat.get_history(curated=curated)


class TesteTelaRapida(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for troca in (
            mock.patch.object(banco, "ARQUIVO", Path(pasta.name, "dados.db")),
            mock.patch("tela.conversa.Conversa"),
            mock.patch("tela.copias.copiar_se_preciso", return_value=None),
        ):
            troca.start()
            self.addCleanup(troca.stop)
        self.assistente = tela.Assistente()

    def test_ordem_falada_nao_passa_pelo_gemini(self):
        janela = io.StringIO()
        with (
            mock.patch.object(som, "executar", return_value="Volume em 30%.") as mudar,
            contextlib.redirect_stdout(janela),
        ):
            falas = self.assistente.enviar("Coloca o volume em 30", voz=True)
        # A janela preta conta só o tempo, sem mostrar a conversa.
        self.assertRegex(janela.getvalue(), r"^\[[\d:]{8}\] Resposta: \d+,\d s\n$")
        mudar.assert_called_once_with("volume", 30)
        # É uma resposta, para ser ouvida.
        self.assertEqual(falas, [{"tipo": "resposta", "texto": "Volume em 30%."}])
        self.assistente.gemini.enviar.assert_not_called()
        # Uma lista falada continua com o Gemini, que a conta em frases.
        self.assistente.gemini.enviar.return_value = ["Você tem uma tarefa."]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assistente.enviar("minhas tarefas", voz=True)
        self.assistente.gemini.enviar.assert_called_once()

    def test_o_que_foi_feito_aparece_antes_da_resposta(self):
        liberar, avisou = threading.Event(), threading.Event()

        def devagar(_banco, _mensagem, avisar, *_):
            avisar("Tarefa 1 adicionada: pão")
            avisou.set()
            liberar.wait(30)
            yield "Anotado."

        self.assistente.gemini.enviar.side_effect = devagar
        falas = []
        conversa_ = threading.Thread(
            target=lambda: falas.extend(self.assistente.enviar("anota aí: pão"))
        )
        with contextlib.redirect_stdout(io.StringIO()):
            conversa_.start()
            self.assertTrue(avisou.wait(30))
            textos = [fala["texto"] for fala in self.assistente.falas]
            self.assertEqual(textos[-1], "Tarefa 1 adicionada: pão")
            liberar.set()
            conversa_.join(30)
        self.assertEqual(falas, [{"tipo": "resposta", "texto": "Anotado."}])
        textos = [fala["texto"] for fala in self.assistente.falas]
        self.assertEqual(textos.count("Tarefa 1 adicionada: pão"), 1)


if __name__ == "__main__":
    unittest.main()
