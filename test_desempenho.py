"""Testes da memória e da partida leve: o que fecha, o que fica e o que só é contado."""

import unittest
from datetime import datetime, timedelta
from unittest import mock

import automacoes
import desempenho
import inicio
import notebook
import otimizacao
import processos
import resumo
import sem_barra
import vigia
from desempenho import Entrada
from processos import Processo
from test_sozinho import Pasta

MB = 1024**2


class Notebook(Pasta):
    """Um notebook de mentira. Nenhum teste vê nem fecha programas de verdade."""

    def setUp(self):
        super().setUp()
        self.fechados, self.partida, self.mudou = [], [], []
        self.lista = [
            Processo(10, 1, "spotify.exe", 5, 200 * MB),
            Processo(11, 10, "spotify.exe", 6, 50 * MB),
            Processo(20, 1, "discord.exe", 5, 300 * MB, janela=True),
            Processo(21, 20, "discord.exe", 6, 100 * MB),
            Processo(30, 1, "ms-teams.exe", 5, 40 * MB),
            Processo(31, 30, "msedgewebview2.exe", 6, 400 * MB),
            Processo(32, 31, "msedgewebview2.exe", 7, 100 * MB),
            Processo(40, 1, "meubanco.exe", 5, 700 * MB),
            Processo(50, 1, "msedge.exe", 5, 500 * MB),
        ]
        self.trocar(desempenho, "NO_WINDOWS", True)
        self.trocar(desempenho, "ESPERA", 0)
        self.trocar(desempenho, "partida", lambda: self.partida)
        self.trocar(desempenho, "mudar_partida", self.mudar)
        self.trocar(processos, "listar", lambda: self.lista)
        self.trocar(processos, "encerrar", self.encerrar)
        self.trocar(processos, "memoria", self.memoria)
        self.trocar(inicio, "abre_com_o_windows", lambda: True)

    def memoria(self):
        return 4096 * MB, (1000 + 100 * len(self.fechados)) * MB

    def encerrar(self, processo):
        self.fechados.append(processo.numero)
        self.lista = [um for um in self.lista if um is not processo]
        return True

    def mudar(self, chaves, ligar):
        self.mudou.append((chaves, ligar))
        return chaves


class TesteFechar(Notebook):
    def test_so_o_conhecido_e_sem_janela(self):
        texto = self.dizer("acelerar notebook")
        self.assertEqual(sorted(self.fechados), [10, 11, 30, 31, 32])
        self.assertIn("Microsoft Teams (540 MB)\nSpotify (250 MB)", self.pedidos[0][1])
        self.assertIn("subiu 500 MB", texto)
        self.assertIn("ligar partida leve", texto)

    def test_recusar_nao_fecha_nada(self):
        self.partida = [Entrada("Spotify", "Spotify", True, True)]
        self.assertIn("Nada mudou", self.dizer("acelerar notebook", autoriza=False))
        self.assertEqual((self.fechados, self.mudou), ([], []))
        self.assertEqual(len(self.pedidos), 2)

    def test_abriu_a_janela_enquanto_decidia(self):
        def perguntar(*_):
            self.lista[0].janela = True
            return True

        desempenho.acelerar(self.banco, perguntar)
        self.assertEqual(sorted(self.fechados), [30, 31, 32])

    def test_manter(self):
        self.assertIn("Nunca fecho: Spotify", self.dizer("manter o spotify"))
        self.partida = [Entrada("Spotify", "Spotify", True, True)]
        self.dizer("acelerar notebook")
        self.assertNotIn(10, self.fechados)
        self.assertEqual(self.mudou, [])
        self.dizer("não manter spotify")
        self.assertEqual(desempenho.mantidos(self.banco), [])
        for frase in ("manter a calma", "manter a porta fechada"):
            self.assertIsNone(sem_barra.achar(self.banco, frase), frase)
        self.assertIn("nunca o fecho", self.comando("/manter foguete"))

    def test_relatorio_nao_muda_nada(self):
        self.partida = [
            Entrada("Spotify", "Spotify", True, True),
            Entrada("OneDrive", "OneDrive", False, True),
        ]
        for frase in ("/desempenho", "/acelerar"):
            texto = self.comando(frase)
            self.assertIn("meubanco: 700 MB, sem janela", texto)
            self.assertIn("posso impedir: Spotify", texto)
            self.assertIn("não mexo neles: OneDrive", texto)
        self.assertIn("Memória RAM", self.dizer("memória ram"))
        self.assertEqual((self.fechados, self.pedidos), ([], []))

    def test_pelo_gemini(self):
        resposta = self.usar("acelerar_notebook")
        self.assertNotIn("Spotify", resposta)
        self.assertIn("livres de", resposta)
        self.assertEqual(len(self.pedidos), 2)
        self.autoriza, self.fechados = False, []
        self.usar("acelerar_notebook")
        self.assertEqual(self.fechados, [])


class TestePartida(Notebook):
    def test_reconhece_pelo_arquivo(self):
        for chave, comando, nome, conhecido in (
            (
                "Discord",
                r'"C:\Users\A\Discord\Update.exe" --processStart Discord.exe',
                "Discord",
                True,
            ),
            ("x", r"C:\Program Files (x86)\Steam\steam.exe -silent", "Steam", True),
            ("y", r'"C:\A\Creative Cloud.exe" -s', "Creative Cloud", True),
            (
                "MicrosoftEdgeAutoLaunch_1",
                "msedge.exe",
                desempenho.EDGE_ADIANTADO,
                True,
            ),
            ("OneDrive", r"C:\OneDrive.exe /background", "OneDrive", False),
            ("Tailscale", r"C:\spotify.exe", "Tailscale", False),
            ("Impressora", r"C:\hp.exe", "Impressora", False),
        ):
            entrada = desempenho.criar_entrada(chave, comando, True)
            self.assertEqual((entrada.nome, entrada.conhecido), (nome, conhecido))

    def test_tira_e_devolve(self):
        self.lista = []
        self.partida = [
            Entrada("sp", "Spotify", True, True),
            Entrada("st", "Steam", True, False),  # instalado para todos
            Entrada("hp", "Impressora", False, True),
        ]
        self.dizer("acelerar notebook")
        self.assertEqual(self.mudou, [(["sp"], False)])
        self.assertIn("1 programas", self.dizer("desfazer acelerar"))
        self.assertEqual(self.mudou[-1], (["sp"], True))
        self.assertIn("Não tirei", self.dizer("desfazer acelerar"))


class TesteAoLigar(Notebook):
    def setUp(self):
        super().setUp()
        self.falas, self.entrou = [], datetime.now().timestamp()
        self.trocar(processos, "entrou_em", lambda: self.entrou)
        self.sobra = self.pasta / "sobra.dat"
        self.sobra.write_text("x")
        self.trocar(otimizacao, "temporarios", lambda: ([(1, self.sobra)], []))
        linha = mock.patch.object(vigia.threading, "Thread", self.na_hora)
        linha.start()
        self.addCleanup(linha.stop)
        self.trocar(notebook, "bateria", lambda: None)
        self.vigia = vigia.Vigia(self.falas.append)

    def na_hora(self, target, daemon):
        return mock.Mock(start=target)

    def olhar(self, minutos):
        quando = datetime.fromtimestamp(self.entrou) + timedelta(minutes=minutos)
        self.vigia.aliviar_a_partida(self.banco, quando)
        return len(self.fechados)

    def test_duas_vezes_depois_de_ligar(self):
        self.assertEqual(self.olhar(4), 0)  # desligada
        automacoes.ligar(self.banco, "partida leve")
        self.assertEqual([self.olhar(1), self.olhar(3), self.olhar(4)], [0, 5, 5])
        self.assertIn("Partida leve. Fechei", self.falas[0]["texto"])
        self.lista.append(Processo(60, 1, "steam.exe", 9, 90 * MB))
        self.assertEqual(self.olhar(7), 5)
        self.assertTrue(self.sobra.exists())
        self.assertEqual(self.olhar(8), 6)
        self.assertFalse(self.sobra.exists())
        self.lista.append(Processo(61, 1, "steam.exe", 9, 90 * MB))
        self.assertEqual(self.olhar(12), 6)
        # Fechar e abrir o Ultron não conta como ligar o notebook. Ligar de novo, sim.
        self.vigia = vigia.Vigia(self.falas.append)
        self.assertEqual([self.olhar(10), self.olhar(19)], [6, 6])
        self.entrou += 9000
        self.vigia = vigia.Vigia(self.falas.append)
        self.assertEqual(self.olhar(3), 7)

    def test_tarde_demais_nao_fecha(self):
        automacoes.ligar(self.banco, "partida leve")
        self.assertEqual([self.olhar(25), self.olhar(26)], [0, 0])

    def test_conta_quando_um_programa_novo_entra_na_partida(self):
        self.lista = []
        self.partida = [Entrada("hp", "Impressora", False, True)]
        self.assertEqual(desempenho.ao_ligar(self.banco), "")
        self.partida.append(Entrada("jg", "Jogo", False, True))
        self.assertIn("Jogo", desempenho.ao_ligar(self.banco))
        self.assertEqual(desempenho.ao_ligar(self.banco), "")

    def test_a_permissao_mostra_quais_programas(self):
        self.dizer("ligar otimização ao ligar")
        self.assertIn("Spotify", self.pedidos[0][1])
        self.assertTrue(resumo.automacao(self.banco, "partida leve"))
        self.trocar(inicio, "abre_com_o_windows", lambda: False)
        self.assertIn("abrir com o windows", self.dizer("automações"))


class TesteAgrupar(unittest.TestCase):
    def test_numero_reaproveitado_e_circulo(self):
        lista = [
            Processo(1, 2, "msedgewebview2.exe", 5, 1),
            Processo(2, 1, "msedgewebview2.exe", 5, 1),
            Processo(3, 4, "msedgewebview2.exe", 5, 1),
            Processo(4, 0, "spotify.exe", 9, 1),  # nasceu depois: não é o pai
        ]
        grupos = processos.agrupar(lista, desempenho.nome_do_programa)
        tamanhos = {um.nome: len(um.processos) for um in grupos}
        self.assertEqual(tamanhos, {"msedgewebview2": 3, "Spotify": 1})


if __name__ == "__main__":
    unittest.main()
