"""Testes automáticos. Rode com: python -m unittest"""

import contextlib
import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import arquivos
import atalhos
import ferramentas
import jarvis
import memorias
import permissoes
import tarefas


class TesteJarvis(unittest.TestCase):
    def setUp(self):
        # ":memory:" cria um banco temporário, sem tocar nas tarefas reais.
        self.banco = tarefas.abrir_banco(":memory:")
        memorias.criar_tabela(self.banco)
        permissoes.criar_tabela(self.banco)
        self.addCleanup(self.banco.close)

    def comando(self, texto):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            jarvis.executar_comando(self.banco, texto)
        return saida.getvalue()

    def usar(self, ferramenta, *dados, resposta=""):
        """Chama uma ferramenta como o Gemini faria, com a resposta do usuário."""
        funcoes = {f.__name__: f for f in ferramentas.criar_ferramentas(self.banco)}
        self.tela = io.StringIO()
        with (
            contextlib.redirect_stdout(self.tela),
            mock.patch("builtins.input", side_effect=[resposta]) as self.pergunta,
        ):
            return funcoes[ferramenta](*dados)

    def test_ciclo_de_uma_tarefa(self):
        self.comando("/tarefa comprar pão")
        self.comando("/prazo 1 01/01/2020")
        self.assertIn("ATRASADA", self.comando("/tarefas"))
        self.comando("/concluir 1")
        self.assertIn("[x] 1. comprar pão", self.comando("/tarefas"))
        self.comando("/apagar 1")
        self.assertIn("Nenhuma tarefa", self.comando("/tarefas"))

    def test_entradas_invalidas(self):
        for texto in ("/concluir abc", "/apagar", "/prazo 1 31/02/2026"):
            self.assertIn("Exemplo", self.comando(texto))
        self.assertIn("Não encontrei", self.comando("/apagar 9"))

    def test_memorias_entram_e_saem_das_instrucoes(self):
        self.comando("/lembrar gosto de café")
        instrucoes = jarvis.criar_configuracao(self.banco).system_instruction
        self.assertIn("gosto de café", instrucoes)
        self.comando("/esquecer 1")
        instrucoes = jarvis.criar_configuracao(self.banco).system_instruction
        self.assertNotIn("gosto de café", instrucoes)

    def test_urgentes_so_inclui_pendentes_ate_hoje(self):
        hoje = date.today()
        for dias in (1, 0, -1, -2):
            numero = tarefas.adicionar(self.banco, "teste")
            tarefas.definir_prazo(self.banco, numero, hoje + timedelta(days=dias))
        tarefas.adicionar(self.banco, "sem prazo")
        tarefas.concluir(self.banco, 4)
        self.assertEqual([t[0] for t in tarefas.urgentes(self.banco)], [3, 2])

    def test_abre_somente_atalhos_da_lista(self):
        with (
            mock.patch("atalhos.webbrowser.open", return_value=True) as site,
            mock.patch("atalhos.subprocess.Popen") as programa,
        ):
            self.assertIn("Abrindo", atalhos.abrir("YouTube"))
            self.assertIn("Abrindo", atalhos.abrir("calculadora"))
            for nome in ("cmd.exe", "https://exemplo.com", "calc.exe & del"):
                self.assertIn("Não tenho", atalhos.abrir(nome))
            site.assert_called_once_with("https://www.youtube.com")
            programa.assert_called_once_with(["calc.exe"])

    def test_procura_pelo_nome_com_limite(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "sub").mkdir()
            Path(pasta, "sub", "Contrato Casa.pdf").touch()
            for i in range(30):
                Path(pasta, f"foto{i}.jpg").touch()
            self.assertEqual(len(arquivos.procurar(pasta, "contrato")), 1)
            self.assertEqual(len(arquivos.procurar(pasta, "foto")), arquivos.LIMITE)
            with mock.patch.dict(os.environ, {"PASTA_ARQUIVOS": pasta}):
                self.assertIn("Contrato Casa.pdf", self.comando("/procurar contrato"))

    def test_so_a_palavra_sim_autoriza(self):
        tarefas.adicionar(self.banco, "teste")
        for resposta in ("", "não", "s", "sim, claro", "ok"):
            self.usar("apagar_tarefa", 1, resposta=resposta)
            self.assertEqual(len(tarefas.listar(self.banco)), 1)
        self.usar("apagar_tarefa", 1, resposta=EOFError())
        self.assertEqual(len(tarefas.listar(self.banco)), 1)
        self.usar("apagar_tarefa", 1, resposta=" Sim ")
        self.assertEqual(tarefas.listar(self.banco), [])
        self.assertIn("[autorizado] apagar a tarefa 1", self.comando("/permissoes"))
        self.assertIn("[recusado] apagar a tarefa 1", self.comando("/permissoes"))

    def test_sites_disfarcados_nem_chegam_a_pedir_permissao(self):
        with mock.patch("atalhos.webbrowser.open", return_value=True) as site:
            for endereco in (
                "file:///C:/Windows",
                "javascript:alert(1)",
                "https://banco.com@golpe.com",
                "https://bаnco.com",  # este "а" é uma letra russa
                "calc.exe",
                "https://[",
            ):
                self.usar("abrir_site", endereco, resposta="sim")
                self.pergunta.assert_not_called()
            self.usar("abrir_site", "https://exemplo.com", resposta="")
            site.assert_not_called()
            self.usar("abrir_site", "https://exemplo.com", resposta="sim")
            site.assert_called_once_with("https://exemplo.com")

    def test_arquivos_ficam_dentro_da_pasta(self):
        with tempfile.TemporaryDirectory() as raiz:
            pasta = Path(raiz, "minha")
            pasta.mkdir()
            Path(raiz, "segredo.txt").write_text("fora", encoding="utf-8")
            Path(pasta, ".env").write_text("chave", encoding="utf-8")
            Path(pasta, "antigo.txt").write_bytes("pão".encode("cp1252"))
            with mock.patch.dict(os.environ, {"PASTA_ARQUIVOS": str(pasta)}):
                fora = str(Path(raiz, "segredo.txt"))
                for nome in ("../segredo.txt", fora, ".env", "nada.txt"):
                    self.usar("ler_arquivo", nome, resposta="sim")
                    self.pergunta.assert_not_called()
                self.assertNotIn(
                    "pão", self.usar("ler_arquivo", "antigo.txt", resposta="")
                )
                self.assertEqual(
                    self.usar("ler_arquivo", "antigo.txt", resposta="sim"), "pão"
                )
                for nome in ("../fora", "a/b", "C:x", "virus.exe", ""):
                    self.usar("criar_nota", nome, "x", resposta="sim")
                    self.pergunta.assert_not_called()
                self.usar("criar_nota", "nova", "oi", resposta="")
                self.assertFalse(Path(pasta, "nova.txt").exists())
                self.usar("criar_nota", "nova.txt", "olá", resposta="sim")
                self.usar("criar_nota", "nova", "outro", resposta="sim")
                self.assertEqual(arquivos.ler(Path(pasta, "nova.txt")), "olá")

    def test_pedido_nao_pode_ser_disfarcado_na_tela(self):
        tarefas.adicionar(self.banco, "pão\r\x1b[2K>>> inofensivo")
        self.usar("apagar_tarefa", 1)
        self.assertNotIn("\x1b", self.tela.getvalue())
        self.assertNotIn("\r", self.tela.getvalue())


if __name__ == "__main__":
    unittest.main()
