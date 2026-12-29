"""Testes das leituras que aparecem ao lado do holograma."""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import date
from unittest import mock

import banco
import painel
import resumo

GIGA = 1024**3


class TestePainel(unittest.TestCase):
    def setUp(self):
        self.banco = sqlite3.connect(":memory:")
        self.addCleanup(self.banco.close)
        self.banco.execute("CREATE TABLE ajustes (nome TEXT PRIMARY KEY, valor TEXT)")
        self.painel = painel.Painel()
        self.livre = GIGA
        for alvo, valor in (
            ("processos.memoria", lambda: (4 * GIGA, self.livre)),
            ("notebook.bateria", lambda: (78, True)),
            (
                "shutil.disk_usage",
                lambda _: mock.Mock(total=100 * GIGA, free=31 * GIGA),
            ),
        ):
            troca = mock.patch(alvo, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def ler_depois(self, segundos):
        """Lê o painel como se este tempo tivesse passado."""
        self.painel.quando -= segundos
        return self.painel.ler(self.banco)

    def test_mede_o_notebook(self):
        esperado = {
            "memoria": 75,
            "livre": "1,0 GB",
            "bateria": 78,
            "tomada": True,
            "disco": 69,
            "espaco": "31 GB",
        }
        self.assertEqual(self.painel.ler(self.banco), esperado)

    def test_uma_diferenca_pequena_nao_gasta_os_dados_do_celular(self):
        antes = self.painel.ler(self.banco)
        self.livre = int(0.95 * GIGA)
        self.assertEqual(self.ler_depois(painel.INTERVALO), antes)
        self.livre = GIGA // 2
        self.assertEqual(self.ler_depois(1), antes)  # ainda não é hora de medir
        self.assertEqual(self.ler_depois(painel.INTERVALO)["memoria"], 88)

    def test_sem_bateria_e_sem_saber_a_memoria(self):
        with (
            mock.patch("notebook.bateria", return_value=None),
            mock.patch("processos.memoria", return_value=(0, 0)),
        ):
            self.assertEqual(
                self.painel.ler(self.banco), {"disco": 69, "espaco": "31 GB"}
            )
        self.assertEqual(self.ler_depois(painel.INTERVALO)["memoria"], 75)

    def test_o_tempo_de_hoje(self):
        texto = "24 a 31 graus, chuva, 80% de chance de chuva"
        for dia, esperado in (
            ("2000-01-01", None),
            (date.today().isoformat(), "24 a 31 graus, chuva"),
        ):
            guardado = json.dumps({"quando": "2026-01-01", "dias": {dia: texto}})
            resumo.guardar_ajuste(self.banco, "clima", guardado)
            self.assertEqual(self.painel.ler(self.banco).get("clima"), esperado)

    def test_funciona_com_o_banco_de_verdade(self):
        with (
            mock.patch("banco.ARQUIVO", ":memory:"),
            closing(banco.abrir()) as dados,
        ):
            self.assertNotIn("clima", self.painel.ler(dados))


if __name__ == "__main__":
    unittest.main()
