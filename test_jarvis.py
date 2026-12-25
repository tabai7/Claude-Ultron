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
import jarvis
import memorias
import tarefas


class TesteJarvis(unittest.TestCase):
    def setUp(self):
        # ":memory:" cria um banco temporário, sem tocar nas tarefas reais.
        self.banco = tarefas.abrir_banco(":memory:")
        memorias.criar_tabela(self.banco)
        self.addCleanup(self.banco.close)

    def comando(self, texto):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            jarvis.executar_comando(self.banco, texto)
        return saida.getvalue()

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


if __name__ == "__main__":
    unittest.main()
