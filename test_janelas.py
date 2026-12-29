"""Testes do que está aberto no notebook, de como fechar e dos ajustes do Windows."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ajustes
import arquivos
import banco
import comandos
import ferramentas
import janelas
import processos
import sem_barra


def janela(codigo, titulo, exe, dono=None):
    return janelas.Janela(codigo, titulo, dono or codigo * 10, exe)


class Notebook:
    """Um Windows de mentira: cada janela fecha, ou não, quando pedem."""

    def __init__(self, *lista, teimosas=()):
        self.lista = list(lista)
        self.teimosas = teimosas
        self.encerrados = []

    def pedir(self, lista):
        self.lista = [
            um for um in self.lista if um not in lista or um.codigo in self.teimosas
        ]
        return [um for um in lista if um in self.lista]

    def esperar(self, lista, _):
        return [um for um in lista if um in self.lista]

    def encerrar(self, donos):
        self.encerrados += sorted(donos)
        self.lista = [um for um in self.lista if um.dono not in donos]


class ComNotebook(unittest.TestCase):
    def preparar(self, *lista, teimosas=(), fundo=()):
        notebook = Notebook(*lista, teimosas=teimosas)
        grupos = [
            processos.Grupo(nome, [processos.Processo(n, 1, "x.exe", 1, 1000)])
            for n, nome in enumerate(fundo, 500)
        ]
        for alvo, novo in {
            "sys.platform": "win32",
            "janelas.todas": lambda: list(notebook.lista),
            "janelas.pedir_para_fechar": notebook.pedir,
            "janelas.esperar_fechar": notebook.esperar,
            "janelas.encerrar": notebook.encerrar,
            "janelas.time.sleep": lambda _: None,
            "desempenho.abertos": lambda: grupos,
            "desempenho.fechar": lambda lista: [um.nome for um in lista],
        }.items():
            troca = mock.patch(alvo, novo)
            troca.start()
            self.addCleanup(troca.stop)
        self.pedidos = []
        return notebook

    def autorizar(self, *respostas):
        fila = list(respostas)

        def responder(acao, detalhes):
            self.pedidos.append((acao, detalhes))
            return fila.pop(0)

        return responder


class TesteJanelas(ComNotebook):
    def test_mostra_os_titulos_a_voce_e_so_os_nomes_ao_gemini(self):
        self.preparar(
            janela(1, "Exame da mãe.pdf - Google Chrome", "chrome.exe"),
            janela(2, "Banco - Google Chrome", "chrome.exe"),
            janela(3, "Carta - Word", "winword.exe"),
            janela(4, "Ultron", "msedge.exe"),
            fundo=("Spotify", "outra coisa"),
        )
        relatorio, resumo = janelas.relatorio(), janelas.resumir()
        self.assertIn("Exame da mãe", relatorio)
        self.assertIn("Spotify", relatorio)
        self.assertNotIn("outra coisa", relatorio)
        self.assertNotIn("Ultron", relatorio)
        self.assertIn("Google Chrome (2 janelas); Word (1 janela)", resumo)
        self.assertNotIn("Exame", resumo)

    def test_acha_pelo_programa_antes_do_titulo(self):
        lista = [
            janela(1, "Como usar o Word - Google Chrome", "chrome.exe"),
            janela(2, "Carta", "winword.exe"),
            janela(3, "Contas do mês", "excel.exe"),
        ]
        achar = lambda nome: [um.codigo for um in janelas.achar(nome, lista)]
        self.assertEqual(achar("o Word"), [2])
        self.assertEqual(achar("chrome"), [1])
        self.assertEqual(achar("contas do mes"), [3])
        self.assertEqual(achar("tudo"), [1, 2, 3])
        self.assertEqual(achar("a"), [])
        self.assertEqual(achar("photoshop"), [])

    def test_fecha_e_confere(self):
        notebook = self.preparar(
            janela(1, "Carta", "winword.exe"), janela(2, "Banco", "chrome.exe")
        )
        self.assertEqual(janelas.fechar("word", self.autorizar(True)), "Fechei: Word.")
        self.assertEqual([um.codigo for um in notebook.lista], [2])
        self.assertIn("Carta", self.pedidos[0][1])

    def test_recusar_nao_fecha_nada(self):
        notebook = self.preparar(janela(1, "Carta", "winword.exe"))
        self.assertEqual(janelas.fechar("word", self.autorizar(False)), "")
        self.assertEqual(len(notebook.lista), 1)

    def test_a_forca_so_com_outro_sim(self):
        for resposta, esperado in ((False, "Continua aberto"), (True, "Fechei: Word.")):
            notebook = self.preparar(janela(1, "Carta", "winword.exe"), teimosas=(1,))
            texto = janelas.fechar("word", self.autorizar(True, resposta))
            self.assertIn(esperado, texto)
            self.assertIn("se perde", self.pedidos[1][1])
            self.assertEqual(notebook.encerrados, [10] if resposta else [])

    def test_nunca_forca_o_que_e_do_windows_ou_do_administrador(self):
        for exe in ("explorer.exe", ""):
            notebook = self.preparar(janela(1, "Pasta", exe), teimosas=(1,))
            texto = janelas.fechar("tudo", self.autorizar(True))
            self.assertIn("Continua aberto", texto)
            self.assertEqual(notebook.encerrados, [])

    def test_fechar_tudo_poupa_o_ultron(self):
        notebook = self.preparar(
            janela(1, "Ultron", "msedge.exe"), janela(2, "Banco", "msedge.exe")
        )
        janelas.fechar("tudo", self.autorizar(True))
        self.assertEqual([um.titulo for um in notebook.lista], ["Ultron"])

    def test_fecha_o_que_esta_em_segundo_plano(self):
        self.preparar(fundo=("Spotify",))
        texto = janelas.fechar("spotify", self.autorizar(True))
        self.assertEqual(len(self.pedidos), 1)
        self.assertIn("Spotify", texto)
        self.assertIn("Não achei xyz", janelas.fechar("xyz", self.autorizar()))

    def test_encerrar_poupa_a_tela_do_ultron(self):
        lista = [
            processos.Processo(10, 1, "msedge.exe", 1),
            processos.Processo(20, 1, "word.exe", 1),
            processos.Processo(30, 1, "explorer.exe", 1),
        ]
        mortos = []
        with (
            mock.patch("janelas.todas", lambda: [janela(1, "Ultron", "msedge.exe")]),
            mock.patch("processos.listar", lambda: lista),
            mock.patch("processos.encerrar", lambda um: mortos.append(um.numero)),
        ):
            janelas.encerrar({10, 20, 30})
        self.assertEqual(mortos, [20])

    def test_frases(self):
        self.preparar(janela(1, "Oi - Google Chrome", "chrome.exe"))
        dados = banco.abrir(":memory:")
        self.addCleanup(dados.close)
        for frase in ("o que está aberto?", "Programas abertos"):
            self.assertEqual(sem_barra.achar(dados, frase), ("/abertos", ""))
        texto = sem_barra.executar(dados, "feche o chrome por favor", lambda *_: True)
        self.assertIn("Fechei: Google Chrome", texto)
        self.assertIsNone(
            sem_barra.executar(dados, "fechar a conta do bar", lambda *_: True)
        )
        self.assertIn("Nenhuma janela", comandos.executar(dados, "/abertos"))

    def test_mexer(self):
        self.assertIn("Use uma", janelas.mexer("word", "sumir"))
        self.preparar()
        self.assertIn("Não achei", janelas.mexer("word", "minimizar"))


class TesteAjustes(unittest.TestCase):
    def test_valores_errados(self):
        for ajuste, valor in (
            ("brilho", "muito"),
            ("brilho", "101"),
            ("tema", "azul"),
            ("bluetooth", "talvez"),
            ("configurações", "lua"),
            ("relógio", "1"),
        ):
            texto = ajustes.mudar(ajuste, valor)
            self.assertTrue(texto.startswith(("Diga", "Use")), (ajuste, texto))

    def test_so_diz_que_mudou_se_o_windows_confirmar(self):
        with mock.patch("sys.platform", "win32"):
            with mock.patch("ajustes.rodar", return_value="FEITO") as rodar:
                self.assertIn("em 40%", ajustes.mudar("brilho", "40%"))
                self.assertIn("Brightness=[byte]40", rodar.call_args.args[0])
                self.assertIn("ligado", ajustes.mudar("bluetooth", "ligar"))
                self.assertIn("'On'", rodar.call_args.args[0])
            with mock.patch("ajustes.rodar", return_value=""):
                self.assertIn("não deixou", ajustes.mudar("brilho", 40))
                with mock.patch("os.startfile", create=True):
                    self.assertIn("não deixou", ajustes.mudar("bluetooth", "ligar"))
            with mock.patch("ajustes.rodar", return_value="SEM"):
                self.assertIn("Não encontrei", ajustes.mudar("bluetooth", "ligar"))


class TesteArquivos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.casa = Path(pasta.name).resolve()
        for nome in (
            "Downloads/conta.pdf",
            "AppData/conta secreta.txt",
            ".ssh/conta.txt",
            "Ultron/conta.txt",
            "Downloads/jogo.exe",
        ):
            (self.casa / nome).parent.mkdir(exist_ok=True)
            (self.casa / nome).write_text("x")
        for troca in (
            mock.patch.dict(os.environ, {"PASTA_ARQUIVOS": ""}),
            mock.patch("pathlib.Path.home", return_value=self.casa),
            mock.patch("arquivos.ULTRON", self.casa / "Ultron"),
        ):
            troca.start()
            self.addCleanup(troca.stop)

    def test_sem_escolher_vale_a_sua_pasta_menos_o_escondido(self):
        pasta = arquivos.pasta_escolhida()
        self.assertEqual(pasta, self.casa)
        achados = arquivos.procurar(pasta, "conta")
        self.assertEqual(achados, [self.casa / "Downloads" / "conta.pdf"])
        self.assertIsNotNone(arquivos.localizar(pasta, "Downloads/conta.pdf"))
        for nome in (
            "AppData/conta secreta.txt",
            "appdata/conta secreta.txt",
            "Downloads/../.ssh/conta.txt",
            "Ultron/conta.txt",
            "../fora.txt",
        ):
            self.assertIsNone(arquivos.achar(pasta, nome), nome)
        with self.assertRaises(ValueError):
            arquivos.mover(pasta, "Ultron/conta.txt", "Downloads/x.txt")
        with self.assertRaises(ValueError):
            arquivos.mover(pasta, "Downloads/conta.pdf", "Ultron/x.pdf")

    def test_abre_documentos_e_pastas_mas_nao_programas(self):
        pasta = arquivos.pasta_escolhida()
        self.assertIsNotNone(arquivos.achar_para_abrir(pasta, "Downloads/conta.pdf"))
        self.assertIsNotNone(arquivos.achar_para_abrir(pasta, "Downloads"))
        self.assertIsNone(arquivos.achar_para_abrir(pasta, "Downloads/jogo.exe"))

    def test_apagar_pede_permissao_e_so_usa_a_lixeira(self):
        dados = banco.abrir(":memory:")
        self.addCleanup(dados.close)
        for autoriza in (False, True):
            funcoes = {
                um.__name__: um
                for um in ferramentas.criar_ferramentas(
                    dados, lambda _: None, lambda *_, sim=autoriza: sim
                )
            }
            with (
                mock.patch("lixeira.funciona", return_value=True),
                mock.patch("lixeira.guardar", return_value=True) as guardar,
            ):
                texto = funcoes["apagar_arquivo"]("Downloads/conta.pdf")
                self.assertEqual(guardar.called, autoriza)
            self.assertEqual("Lixeira" in texto, autoriza)
        with mock.patch("lixeira.funciona", return_value=False):
            texto = funcoes["apagar_arquivo"]("Downloads/conta.pdf")
            self.assertIn("Não consegui", texto)


if __name__ == "__main__":
    unittest.main()
