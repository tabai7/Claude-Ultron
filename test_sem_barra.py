"""Testes dos comandos escritos sem a barra."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import banco
import comandos
import conexoes
import notebook
import rotinas
import sem_barra
import tarefas
import tela

COMANDOS = {
    "tarefas": ("/tarefas", ""),
    "Ultron, minhas tarefas.": ("/tarefas", ""),
    "Memórias": ("/memorias", ""),
    "Tarefa comprar pão": ("/tarefa", "comprar pão"),
    "tarefa: reunião dia 5": ("/tarefa", "reunião dia 5"),
    "concluir a tarefa 1": ("/concluir", "1"),
    "prazo 1 27/12/2026": ("/prazo", "1 27/12/2026"),
    "hora da tarefa 1 15h": ("/hora", "1 15h"),
    "hora 1 nunca": ("/hora", "1 nunca"),
    "repetir 1 mensal": ("/repetir", "1 mensal"),
    "resumo 07:30": ("/resumo", "07:30"),
    "abrir YouTube": ("/abrir", "YouTube"),
    "rotina estudo": ("/rotina", "estudo"),
    "rotina estudo: nunca": ("/rotina", "estudo: nunca"),
    "rotina trabalho: google, youtube": ("/rotina", "trabalho: google, youtube"),
    "modo estudo às 8h dias úteis": ("/rotina", "estudo às 8h dias úteis"),
    "modo estudo sem horário": ("/rotina", "estudo sem horário"),
    "modo foco: som 0, timer 25 às 14:30": (
        "/rotina",
        "foco: som 0, timer 25 às 14:30",
    ),
    "timer 25 min": ("/timer", "25 min"),
    "Minha cidade é São Paulo": ("/cidade", "São Paulo"),
    "resumo falado": ("/resumo", "falado"),
    "som menos 20": ("/som", "menos 20"),
    "notebook bloquear": ("/notebook", "bloquear"),
    "tempo em São Paulo": ("/tempo", "em São Paulo"),
    "procurar arquivo contrato": ("/procurar", "arquivo contrato"),
    "lembrar: gosto de café": ("/lembrar", "gosto de café"),
    "conectar clima api https://a.com": ("/conectar", "clima api https://a.com"),
    "desconectar notas": ("/desconectar", "notas"),
}
CONVERSAS = (
    "a tarefa do pão já foi",
    "tarefa do pão já foi",
    "tarefa comprar pão amanhã",
    "tarefa pagar a luz dia 10",
    "tarefa apagar a do banco",
    "tarefa fazer o que você pediu",
    "prazo 1 amanhã",
    "abrir o jogo novo",
    "abrir youtube e google",
    "apagar tudo",
    "apagar 1?",
    "concluir 1 e 2",
    "tempo é dinheiro",
    "tempo em São Paulo amanhã",
    "som alto me incomoda",
    "resumo da segunda guerra",
    "lembrar de comprar pão",
    "agenda dentista amanhã",
    "rotina de estudo: me ajuda a montar uma",
    "notebook lento",
    "desconectar o wifi",
    "modo avião",
    "modo estudo às vezes cansa",
    "timer do micro-ondas quebrou",
    "cidade grande é cansativa",
    "tarefas\napagar 1",
    "Ultron",
    "oi",
    "",
)


# Jeitos de falar e o comando de cada um.
JEITOS = {
    "abre o YouTube": "abrir youtube",
    "Ultron, abra o YouTube pra mim, por favor.": "abrir youtube",
    "aumenta o volume": "som mais",
    "abaixa o som em 20%": "som menos 20",
    "Coloca o volume em 30": "som 30",
    "volume no 50 por cento": "som 50",
    "pausa a música": "som pausar",
    "próxima música": "som proxima",
    "cria um timer de 10 minutos": "timer 10",
    "liga o modo estudo": "modo estudo",
}
CONVERSAS_PARECIDAS = (
    "abre o youtube e o google",
    "abre o word",
    "abre o youtube no celular",
    "aumenta o volume da tv",
    "abaixa o volume depois",
    "liga o modo avião",
    "timer de 5 minutos para o bolo",
    "pausa",
)


class TesteSemBarra(unittest.TestCase):
    def setUp(self):
        self.banco = banco.abrir(":memory:")
        self.addCleanup(self.banco.close)
        rotinas.guardar(self.banco, "estudo", ["google"])
        with self.banco:
            self.banco.execute(
                "INSERT INTO conexoes VALUES ('notas', 'api', 'https://a.com')"
            )
        self.pedidos, self.resposta = [], True

    def perguntar(self, acao, detalhes):
        self.pedidos.append(acao)
        return self.resposta

    def dizer(self, mensagem, celular=False):
        return sem_barra.executar(self.banco, mensagem, self.perguntar, celular)

    def test_reconhece_so_comandos_claros(self):
        for frase, esperado in COMANDOS.items():
            with self.subTest(frase):
                self.assertEqual(sem_barra.achar(self.banco, frase), esperado)
        for frase in CONVERSAS:
            with self.subTest(frase):
                self.assertIsNone(sem_barra.achar(self.banco, frase))

    def test_entende_jeitos_comuns_de_falar(self):
        for frase, comando in JEITOS.items():
            with self.subTest(frase):
                self.assertEqual(sem_barra.traduzir(frase), (comando, False))
                self.assertIsNotNone(sem_barra.achar(self.banco, comando))
        for frase in CONVERSAS_PARECIDAS:
            with self.subTest(frase):
                self.assertIsNone(self.dizer(frase))
                self.assertIsNone(self.dizer(frase, celular=True))

    def test_no_celular_so_faz_no_notebook_se_a_frase_disser(self):
        with mock.patch("atalhos.abrir", return_value="Abrindo: youtube") as abrir:
            self.assertIsNone(self.dizer("abre o youtube", celular=True))
            self.assertIsNone(self.dizer("aumenta o volume", celular=True))
            abrir.assert_not_called()
            feito = self.dizer("abre o youtube no notebook", celular=True)
            self.assertEqual(feito, "Abrindo: youtube")

    def test_todo_comando_existe(self):
        for nome in sem_barra.FRASES:
            self.assertIn(nome, comandos.COMANDOS)

    def test_apagar_pede_permissao(self):
        tarefas.adicionar(self.banco, "comprar pão")
        self.resposta = False
        self.assertEqual(self.dizer("apagar 1"), "Certo. Nada foi feito.")
        self.assertIsNotNone(tarefas.buscar(self.banco, 1))
        self.resposta = True
        self.assertEqual(self.dizer("apagar 1"), "Tarefa 1 apagada.")
        self.assertEqual(self.pedidos, ["apagar a tarefa 1: comprar pão"] * 2)
        # O que não existe só recebe a explicação.
        self.assertIn("Não encontrei", self.dizer("apagar 1"))
        self.assertIn("Não encontrei", self.dizer("esquecer 9"))
        self.assertEqual(len(self.pedidos), 2)

    def test_o_resto_delicado_tambem_pede(self):
        self.resposta = False
        with mock.patch.object(notebook, "energia") as energia:
            for frase in (
                "notebook desligar",
                "rotina estudo: nunca",
                "desconectar notas",
                "claude",
            ):
                self.assertEqual(self.dizer(frase), "Certo. Nada foi feito.")
            energia.assert_not_called()
            self.assertEqual(len(self.pedidos), 4)
            self.dizer("notebook cancelar")
            energia.assert_called_once_with("cancelar")
        self.assertEqual(len(self.pedidos), 4)
        self.assertEqual(len(rotinas.listar(self.banco)), 1)
        self.assertEqual(len(conexoes.listar(self.banco)), 1)

    def test_no_celular_o_gemini_escolhe_onde_abrir(self):
        self.assertIsNone(self.dizer("abrir youtube", celular=True))
        self.assertIsNone(self.dizer("timer 5", celular=True))
        self.assertIn("Timer de 5 min", self.dizer("timer 5"))
        self.assertIn("Nenhuma", self.dizer("tarefas", celular=True))

    def test_na_tela_nao_usa_o_gemini(self):
        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch.dict(os.environ, {"PASTA_COPIAS": str(Path(pasta, "c"))}),
            mock.patch("banco.ARQUIVO", Path(pasta, "teste.db")),
            mock.patch("conversa.Conversa"),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            assistente = tela.Assistente()
            enviar = assistente.gemini.enviar
            enviar.return_value = ["Oi."]
            falas = assistente.responder("tarefa comprar pão")
            self.assertEqual(falas[0]["texto"], "Tarefa 1 adicionada: comprar pão")
            enviar.assert_not_called()
            # Falando, a resposta precisa ser para ouvir. Só o Gemini monta.
            assistente.responder("tarefas", voz=True)
            assistente.responder("tudo bem?")
            self.assertEqual(enviar.call_count, 2)


if __name__ == "__main__":
    unittest.main()
