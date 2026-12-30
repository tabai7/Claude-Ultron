"""Testes das datas faladas, dos filtros, do limite de gastos e das cópias."""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import banco
import comandos
import copias
import datas
import gastos
import sem_barra
import tarefas

AGORA = datetime(2026, 12, 29, 10, 20, 30)  # uma terça-feira
HOJE = date.today()
AMANHA = HOJE + timedelta(days=1)

SEPARADAS = {
    "pagar a luz amanha as 15h": ("pagar a luz", date(2026, 12, 30), "15:00"),
    "pagar a luz, amanha": ("pagar a luz", date(2026, 12, 30), None),
    "amanha as 9 da manha, ligar para ana": (
        "ligar para ana",
        date(2026, 12, 30),
        "09:00",
    ),
    "levar o carro na sexta": ("levar o carro", date(2027, 1, 1), None),
    "ir ao medico segunda-feira as 8h30": ("ir ao medico", date(2027, 1, 4), "08:30"),
    "enviar o relatorio dia 5": ("enviar o relatorio", date(2027, 1, 5), None),
    "enviar o relatorio dia 31": ("enviar o relatorio", date(2026, 12, 31), None),
    "viajar 15 de marco": ("viajar", date(2027, 3, 15), None),
    "viajar em 02/02/2028": ("viajar", date(2028, 2, 2), None),
    "viajar 30/12": ("viajar", date(2026, 12, 30), None),
    "renovar daqui a duas semanas": ("renovar", date(2027, 1, 12), None),
    "tirar o bolo daqui a 20 minutos": ("tirar o bolo", date(2026, 12, 29), "10:41"),
    "sair daqui a 15 horas": ("sair", date(2026, 12, 30), "01:21"),
    "jantar as 8 da noite": ("jantar", date(2026, 12, 29), "20:00"),
    "correr as 7h": ("correr", date(2026, 12, 30), "07:00"),
    "almocar amanha ao meio-dia": ("almocar", date(2026, 12, 30), "12:00"),
}
DUVIDOSAS = (
    "pagar a luz",
    "pagar a luz proxima sexta",
    "pagar a luz terca",  # hoje é terça: esta ou a outra?
    "viajar 31/02",
    "viajar dia 32",
    "sair as 25h",
    "sair as 8",
    "sair amanha as 0h",
    "sair amanha as 12 da noite",
)


class TesteDatas(unittest.TestCase):
    def test_separa_a_acao_da_data(self):
        for frase, (texto, dia, hora) in SEPARADAS.items():
            with self.subTest(frase):
                inicio, fim, *quando = datas.separar(frase, AGORA)
                self.assertEqual((frase[inicio:fim], *quando), (texto, dia, hora))

    def test_na_duvida_deixa_para_o_gemini(self):
        for frase in DUVIDOSAS:
            with self.subTest(frase):
                achado = datas.separar(frase, AGORA)
                # "Próxima" pode sobrar no texto: ali, sem_barra recusa a frase.
                if achado:
                    self.assertFalse(sem_barra.e_uma_acao(frase[: achado[1]]))


class ComBanco(unittest.TestCase):
    def setUp(self):
        self.banco = banco.abrir(":memory:")
        self.addCleanup(self.banco.close)

    def dizer(self, mensagem, voz=False):
        return sem_barra.executar(self.banco, mensagem, self.fail, voz=voz)


class TesteFrases(ComBanco):
    def test_guarda_a_tarefa_com_a_data(self):
        for frase in (
            "tarefa pagar a Água amanhã às 15h",
            "Me lembra de pagar a Água amanhã às 15h, por favor",
            "Ultron, me lembre de pagar a Água amanhã às 15h.",
        ):
            with self.subTest(frase):
                self.assertIn("adicionada: pagar a Água", self.dizer(frase, voz=True))
                *_, ultima = tarefas.listar(self.banco)
                self.assertEqual(ultima[1], "pagar a Água")
                self.assertEqual((ultima[3], ultima[5]), (AMANHA.isoformat(), "15:00"))

    def test_o_que_e_conversa_continua_com_o_gemini(self):
        for frase in (
            "tarefa pagar a luz todo dia 10",
            "tarefa estudar para a prova de amanhã",
            "me lembra de tomar o remédio de 8 em 8 horas",
            "me lembra de comprar pão",
            "lembra de mim amanhã",
            "me lembra de pagar a luz amanhã e comprar pão",
            "tarefa trabalhar de segunda a sexta",
            "tarefa pagar a luz próxima sexta",
            "adiar 1 para depois",
            "procurar tarefa",
        ):
            with self.subTest(frase):
                self.assertIsNone(self.dizer(frase))
        self.assertEqual(tarefas.listar(self.banco), [])

    def test_muda_o_prazo(self):
        numero = tarefas.adicionar(self.banco, "ler")
        self.assertIn(f"{AMANHA:%d/%m/%Y}", self.dizer(f"prazo {numero} amanhã"))
        self.dizer(f"adiar {numero} para daqui a 3 dias às 9h")
        tarefa = tarefas.buscar(self.banco, numero)
        self.assertEqual(tarefa[3], (HOJE + timedelta(days=3)).isoformat())
        self.assertEqual(tarefa[5], "09:00")
        self.assertIn("Não encontrei", self.dizer("prazo 99 amanhã às 9h"))
        resposta = comandos.executar(self.banco, f"/prazo {numero} amanhã")
        self.assertIn(f"{AMANHA:%d/%m/%Y}", resposta)


class TesteFiltros(ComBanco):
    def test_filtra(self):
        ontem = HOJE - timedelta(days=1)
        for texto, dia in (("a", ontem), ("b", HOJE), ("c", AMANHA), ("d", None)):
            tarefas.adicionar(self.banco, texto, dia)

        def nomes(qual):
            return "".join(um[1] for um in tarefas.filtrar(self.banco, qual))

        self.assertEqual(nomes("hoje"), "ab")
        self.assertEqual(nomes("amanha"), "c")
        self.assertEqual(nomes("atrasadas"), "a")
        self.assertEqual(nomes("sem prazo"), "d")
        self.assertEqual(nomes("semana"), "ab" if HOJE.weekday() == 6 else "abc")
        self.assertEqual(
            self.dizer("minhas tarefas de hoje"),
            comandos.listar_tarefas(self.banco, "hoje"),
        )
        # Por voz, o Gemini conta a lista em frases.
        self.assertIsNone(self.dizer("tarefas de hoje", voz=True))

    def test_procura_sem_ligar_para_acentos(self):
        feita = tarefas.adicionar(self.banco, "Reunião com a Ana")
        tarefas.concluir(self.banco, feita)
        tarefas.adicionar(self.banco, "outra")
        self.assertIn("Reunião", self.dizer("procurar tarefa ana reuniao"))
        self.assertIn("Nenhuma", self.dizer("procurar tarefa xyz"))

    def test_a_ultima_concluida_aparece_mesmo_sendo_antiga(self):
        antiga = tarefas.adicionar(self.banco, "antiga")
        for n in range(tarefas.CONCLUIDAS_VISIVEIS + 2):
            tarefas.concluir(self.banco, tarefas.adicionar(self.banco, f"t{n}"), HOJE)
        tarefas.concluir(self.banco, antiga)
        self.assertIn("antiga", comandos.listar_tarefas(self.banco, ""))
        self.assertIn("antiga", self.dizer("o que eu fiz hoje?"))
        tarefas.reabrir(self.banco, antiga)
        self.assertNotIn("antiga", self.dizer("o que eu fiz hoje?"))


class TesteLimite(ComBanco):
    def test_avisa_perto_do_limite(self):
        self.assertIn("não têm limite", self.dizer("limite de gastos"))
        self.dizer("limite de gastos 1.000,00")
        self.assertEqual(gastos.limite(self.banco), 100_000)
        self.assertNotIn("limite", self.dizer("gastei 500 no mercado"))
        self.assertIn("usou 80% do limite", self.dizer("gastei 300 no mercado"))
        self.assertIn("passou R$ 100,00", self.dizer("gastei 300 no mercado"))
        self.assertIn("passou R$ 100,00", self.dizer("gastos"))
        self.dizer("limite de gastos nunca")
        self.assertIsNone(gastos.limite(self.banco))

    def test_um_gasto_de_outro_mes_nao_avisa(self):
        gastos.definir_limite(self.banco, 100)
        gastos.anotar(self.banco, 500, "hoje")
        antes = HOJE.replace(day=1) - timedelta(days=1)
        numero = gastos.anotar(self.banco, 500, "antes", antes)
        self.assertNotIn("limite", gastos.confirmar(self.banco, numero))


class TesteCopias(unittest.TestCase):
    def test_uma_copia_com_defeito_nao_toma_o_lugar_da_boa(self):
        with tempfile.TemporaryDirectory() as pasta:
            boa = Path(pasta, f"copia-{HOJE}.db")
            boa.write_bytes(b"boa")
            estragado = Path(pasta, "dados.db")
            with closing(sqlite3.connect(estragado)) as dados:
                dados.execute("CREATE TABLE t (x)")
                dados.executemany(
                    "INSERT INTO t VALUES (?)", [("a" * 500,) for _ in range(200)]
                )
                dados.commit()
            conteudo = bytearray(estragado.read_bytes())
            conteudo[8192:12288] = b"\xff" * 4096
            estragado.write_bytes(conteudo)
            with (
                mock.patch.dict(os.environ, {"PASTA_COPIAS": pasta}),
                closing(sqlite3.connect(estragado)) as dados,
                self.assertRaises(sqlite3.DatabaseError),
            ):
                copias.copiar(dados)
            self.assertEqual(boa.read_bytes(), b"boa")
            self.assertEqual(list(Path(pasta).glob("*.parcial")), [])


if __name__ == "__main__":
    unittest.main()
