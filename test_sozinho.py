"""Testes do que o Ultron faz sozinho: avisos, pausas, Downloads, fotos, e dos gastos."""

import ctypes
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import agenda
import alertas
import automacoes
import downloads
import fotos
import gastos
import locutor
import notebook
import pastas
import resumo
import sem_barra
import som
import tarefas
import tela
import vigia
from test_automacoes import Base

FOTO = b"\xff\xd8\xff" + os.urandom(300_000)
HOJE = date.today()


class Pasta(Base):
    def setUp(self):
        super().setUp()
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        # Nenhum teste pode suspender, tocar som ou falar no notebook de verdade.
        self.trocar(automacoes, "SUSPENDE", False)
        self.suspender = mock.Mock()
        self.trocar(notebook, "suspender", self.suspender)
        self.addCleanup(self.suspender.assert_not_called)
        self.trocar(som, "tocar_aviso", mock.Mock())
        self.trocar(locutor, "falar", mock.Mock())

    def trocar(self, alvo, nome, valor):
        troca = mock.patch.object(alvo, nome, valor)
        troca.start()
        self.addCleanup(troca.stop)

    def dizer(self, frase, autoriza=True):
        """Escreve sem a barra, e responde ao pedido de permissão, se houver um."""

        def perguntar(acao, detalhes):
            self.pedidos.append((acao, detalhes))
            return autoriza

        return sem_barra.executar(self.banco, frase, perguntar)


class TesteGastos(Pasta):
    def test_le_o_valor(self):
        for texto, centavos in {
            "30": 3000,
            "R$ 12,5": 1250,
            "12.50": 1250,
            "1.200": 120000,
            "1.200,50": 120050,
            "0": None,
            "1,234": None,
            "-3": None,
            "9999999": None,
            "٣٠": None,
        }.items():
            self.assertEqual(gastos.ler_valor(texto), centavos, texto)

    def test_entende_a_frase(self):
        ontem = HOJE - timedelta(days=1)
        for frase, esperado in {
            "gastei 30 no mercado": (3000, "mercado", HOJE),
            "Gastei R$ 1.200,50 com o Aluguel ontem": (120050, "Aluguel", ontem),
            "gastei ontem 20 reais no Açougue": (2000, "Açougue", ontem),
            "gastei 12 reais e 50 centavos com lanche": (1250, "lanche", HOJE),
            "paguei 100 reais pro João": (10000, "João", HOJE),
            "gastei 45": (4500, gastos.SEM_NOME, HOJE),
        }.items():
            self.assertEqual(gastos.ler(frase), esperado, frase)
        for frase in (
            "gastei 2 horas no trânsito",
            "gastei 30 no mercado e 20 na farmácia",
            "gastei 30 no mercado?",
            "gastei muito",
            "gastei 0 no pão",
            "gastei 12,50 e 30 com lanche",
        ):
            self.assertIsNone(gastos.ler(frase), frase)

    def test_anota_soma_e_apaga(self):
        self.assertIn("R$ 30,00, mercado", self.dizer("gastei 30 no mercado"))
        self.assertIn("R$ 42,50.", self.dizer("gastei 12,50 no Mercado"))
        self.dizer("gastei 100 de luz")
        gastos.anotar(self.banco, 999, "velho", HOJE - timedelta(days=90))
        self.assertEqual(
            self.dizer("quanto gastei hoje?"),
            "Hoje, você gastou R$ 142,50. O maior foi luz, com R$ 100,00.",
        )
        texto = self.dizer("gastos")
        self.assertIn("mercado: R$ 42,50", texto)
        self.assertNotIn("velho: R$ 9,99\n\n", texto)
        self.assertEqual(self.pedidos, [])
        self.assertIn("Nada foi feito", self.dizer("apagar gasto 1", autoriza=False))
        self.assertIn("mercado", self.pedidos[-1][0])
        self.assertEqual(self.dizer("apagar gasto 1"), "Gasto 1 apagado.")
        self.assertIn("Não encontrei", self.comando("/apagar-gasto 1"))
        self.assertIn("nenhum gasto", self.dizer("quanto gastei ontem?"))
        self.assertIn("Use um destes", self.comando("/gastos século"))

    def test_periodos(self):
        quarta = date(2027, 3, 3)
        self.assertEqual(gastos.periodo("semana", quarta), (date(2027, 3, 1), quarta))
        self.assertEqual(gastos.periodo("mes", quarta), (date(2027, 3, 1), quarta))
        self.assertEqual(
            gastos.periodo("mes passado", quarta),
            (date(2027, 2, 1), date(2027, 2, 28)),
        )

    def test_pelo_gemini(self):
        self.assertIn("R$ 0,10", self.usar("anotar_gasto", 0.1, "bala"))
        self.usar("anotar_gasto", 19.99, "pão", f"{HOJE:%d/%m/%Y}")
        self.assertIn("Nada foi salvo", self.usar("anotar_gasto", -5.0, "x"))
        dia = f"{HOJE:%d/%m/%Y}"
        self.assertIn("TOTAL: R$ 20,09", self.usar("ver_gastos", dia, dia))
        self.autoriza = False
        self.usar("apagar_gasto", 1)
        self.usar("ligar_automacao", "pausas", True)
        self.usar("organizar_downloads")
        self.assertNotIn("20,09", self.usar("ver_gastos", dia, dia))
        self.assertIsNotNone(gastos.buscar(self.banco, 1))
        self.assertFalse(resumo.automacao(self.banco, "pausas"))


class TesteLigar(Pasta):
    def test_tudo_comeca_desligado_e_ligar_pede_permissao(self):
        self.assertNotIn("[ligada]", self.dizer("automações"))
        self.dizer("ligar pausas", autoriza=False)
        self.assertFalse(resumo.automacao(self.banco, "pausas"))
        self.dizer("Ultron, liga o aviso de chuva")
        self.assertTrue(resumo.automacao(self.banco, "chuva"))
        self.assertIn("Falta a sua cidade", self.dizer("automações"))
        self.pedidos.clear()
        self.dizer("ligar todas as automações")
        self.assertEqual(len(self.pedidos), 1)
        self.assertEqual(self.dizer("automações").count("[ligada]"), 6)
        self.dizer("desligar todas as automações")
        self.assertEqual(self.dizer("automações").count("[desligada]"), 6)
        self.assertEqual(len(self.pedidos), 1)  # desligar não precisa

    def test_nao_confunde_com_outros_pedidos(self):
        for frase in ("desligar tudo", "ligar o som", "ligar para a Ana", "ligar tudo"):
            self.assertIsNone(sem_barra.achar(self.banco, frase), frase)
        self.assertIn("Não conheço", self.comando("/ligar foguete"))


class TesteAvisos(Pasta):
    def test_chuva(self):
        dias = [HOJE + timedelta(days=n) for n in range(4)]
        textos = (90, 60, 59, 100)
        tempo = {
            "dias": {
                f"{dia}": f"20 a 30 graus, chuva, {chance}% de chance de chuva"
                for dia, chance in zip(dias, textos, strict=True)
            }
        }
        resumo.guardar_ajuste(self.banco, "clima", json.dumps(tempo))
        self.assertEqual(resumo.avisos_de_chuva(self.banco), [])
        automacoes.ligar(self.banco, "chuva")
        agora = datetime.combine(HOJE, datetime.min.time()) + timedelta(
            hours=8, minutes=1
        )
        with mock.patch.object(resumo, "datetime", wraps=datetime) as relogio:
            relogio.now.return_value = agora
            lista = resumo.avisos_de_chuva(self.banco)
        # O de hoje já passou há mais de uma hora.
        self.assertEqual(
            [um["quando"] for um in lista], [f"{dias[1]}T07:00", f"{dias[3]}T07:00"]
        )
        self.assertTrue(all(um["numero"] < 0 for um in lista))
        self.assertEqual(len({um["numero"] for um in lista}), 2)

    def test_compromissos(self):
        amanha = HOJE + timedelta(days=1)
        eventos = [
            (amanha, "", "Feriado"),
            (amanha, "00:10", "Viagem"),
            (amanha, "15:00", "Dentista"),
            (amanha, "15:00", "Reunião"),
        ]
        with mock.patch.object(agenda.Guardada, "lista", eventos):
            self.assertEqual(resumo.avisos_da_agenda(self.banco), [])
            automacoes.ligar(self.banco, "compromissos")
            with mock.patch.object(resumo, "datetime", wraps=datetime) as relogio:
                relogio.now.return_value = datetime.combine(HOJE, datetime.min.time())
                viagem, juntos = resumo.avisos_da_agenda(self.banco)
        self.assertEqual(viagem["quando"], f"{HOJE}T23:40")
        self.assertEqual(juntos["quando"], f"{amanha}T14:30")
        self.assertEqual(juntos["titulo"], "Compromisso às 15:00")
        self.assertEqual(juntos["texto"], "Dentista\nReunião")

    def test_banco_antigo_ganha_o_botao(self):
        with self.banco:
            self.banco.execute("DROP TABLE alertas")
            self.banco.execute(
                "CREATE TABLE alertas (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "quando TEXT NOT NULL, titulo TEXT NOT NULL, texto TEXT NOT NULL)"
            )
        alertas.criar_tabela(self.banco)
        alertas.criar_tabela(self.banco)
        alertas.criar(self.banco, datetime.now(), "a", "b")
        alertas.criar(self.banco, datetime.now(), "a", "b", botao="suspender")
        sem, com = alertas.proximos(self.banco)
        self.assertNotIn("botao", sem)
        self.assertEqual(com["botao"], "suspender")


class TesteVigiaSozinho(Pasta):
    def setUp(self):
        super().setUp()
        self.falas, self.parado, self.ocupado = [], 0, False
        self.energia = None
        self.trocar(notebook, "bateria", lambda: self.energia)
        self.trocar(notebook, "espaco_livre", lambda: 100)
        self.trocar(notebook, "parado", lambda: self.parado)
        self.trocar(notebook, "ocupado", lambda: self.ocupado)
        self.vigia = vigia.Vigia(self.falas.append)
        self.meia_noite = datetime.combine(HOJE, datetime.min.time())

    def olhar(self, inicio, minutos):
        """Olha uma vez por minuto."""
        for minuto in range(minutos + 1):
            self.vigia.olhar(inicio + timedelta(minutes=minuto))

    def comecar(self, hora):
        inicio = self.meia_noite + timedelta(days=1, hours=hora)
        self.vigia.anterior = self.vigia.em_uso_desde = inicio - timedelta(minutes=1)
        return inicio

    def titulos(self):
        return [um[0] for um in self.banco.execute("SELECT titulo FROM alertas")]

    def test_pausas(self):
        inicio = self.comecar(10)
        with mock.patch.object(locutor, "falar") as fala:
            self.olhar(inicio, 65)
            fala.assert_not_called()  # desligada
            automacoes.ligar(self.banco, "pausas")
            inicio = self.comecar(12)
            self.olhar(inicio, 50)
            self.parado = 400  # um café
            self.vigia.olhar(inicio + timedelta(minutes=51))
            self.parado = 0
            self.olhar(inicio + timedelta(minutes=52), 55)
            fala.assert_not_called()
            self.olhar(inicio + timedelta(minutes=108), 10)
            self.assertEqual(fala.call_count, 1)
            self.assertEqual(self.falas[-1]["texto"], locutor.PAUSA)
            # O notebook dormiu três horas: a contagem recomeça.
            self.vigia.olhar(inicio + timedelta(hours=5))
            self.olhar(inicio + timedelta(hours=5, minutes=1), 50)
            self.assertEqual(fala.call_count, 1)

    def test_a_frase_da_pausa_fica_guardada(self):
        self.assertIn(locutor.PAUSA, locutor.REPETIDAS)

    def test_notebook_esquecido(self):
        self.parado = 3700
        noite = self.comecar(22)
        self.olhar(noite, 5)
        self.assertEqual(self.titulos(), [])  # desligada
        automacoes.ligar(self.banco, "notebook esquecido")
        self.olhar(self.comecar(21), 50)  # ainda não é noite
        self.assertEqual(self.titulos(), [])
        self.ocupado = True  # um filme
        self.olhar(self.comecar(22), 5)
        self.assertEqual(self.titulos(), [])
        self.ocupado = False
        with mock.patch.object(notebook, "energia") as energia:
            self.olhar(self.comecar(22), 60 * 8)
            energia.assert_not_called()
        self.assertEqual(self.titulos(), ["O notebook ficou ligado"])
        self.olhar(self.comecar(22) + timedelta(days=1), 5)
        self.assertEqual(len(self.titulos()), 2)

    def test_bateria_cheia(self):
        automacoes.ligar(self.banco, "bateria cheia")
        tarde = self.comecar(15)

        def ler(resta, na_tomada, agora=tarde):
            self.energia = (resta, na_tomada)
            self.vigia.conferir_notebook(self.banco, agora)
            return len(self.titulos())

        # Sempre na tomada: nunca avisa.
        self.assertEqual([ler(99, True), ler(100, True)], [0, 0])
        self.assertEqual([ler(80, False), ler(85, True), ler(97, True)], [0, 0, 0])
        self.assertEqual([ler(98, True), ler(100, True)], [1, 1])
        # De madrugada fica quieto, e não avisa atrasado.
        self.assertEqual(ler(50, True), 1)
        self.assertEqual(ler(100, True, self.comecar(3)), 1)
        self.assertEqual(ler(100, True), 1)

    def test_downloads_uma_vez_por_dia(self):
        automacoes.ligar(self.banco, "downloads")
        with mock.patch.object(downloads, "arrumar", return_value="Em ordem") as arruma:
            self.olhar(self.comecar(9), 30)
            self.assertEqual(arruma.call_count, 1)
        self.assertEqual([um["texto"] for um in self.falas], ["Em ordem"])


class TesteDownloads(Pasta):
    def setUp(self):
        super().setUp()
        self.trocar(pastas, "achar", lambda _: self.pasta)

    def criar(self, nome, horas=48):
        caminho = self.pasta / nome
        caminho.write_text(nome, encoding="utf-8")
        quando = time.time() - horas * 3600
        os.utime(caminho, (quando, quando))
        return caminho

    def no_tempo(self, horas=48):
        """A data de chegada não pode ser mudada: quem anda é o relógio."""
        agora = time.time() + horas * 3600
        return mock.patch.object(downloads.time, "time", lambda: agora)

    def nomes(self):
        return sorted(
            str(um.relative_to(self.pasta)).replace("\\", "/")
            for um in self.pasta.rglob("*")
            if um.is_file()
        )

    def test_arruma_e_desfaz(self):
        soltos = ["Nota.PDF", "a.jpg", "b.xyz", "c.crdownload", ".oculto.pdf", "sem"]
        for nome in soltos:
            self.criar(nome)
        (self.pasta / "Imagens").mkdir()
        self.criar("Imagens/a.jpg")
        (self.pasta / "projeto").mkdir()
        self.criar("projeto/lista.pdf")
        with self.no_tempo():
            texto = self.dizer("organizar downloads")
        self.assertIn("Documentos: 1\nImagens: 1", self.pedidos[0][1])
        self.assertIn("2 arquivos", texto)
        depois = self.nomes()
        self.assertIn("Documentos/Nota.PDF", depois)
        self.assertIn("Imagens/a (2).jpg", depois)
        self.assertIn("projeto/lista.pdf", depois)
        for nome in soltos[2:]:
            self.assertIn(nome, depois)
        self.assertEqual((self.pasta / "Imagens/a.jpg").read_text(), "Imagens/a.jpg")
        self.assertIn(
            "Voltaram para a pasta Downloads: 2", self.dizer("desfazer downloads")
        )
        self.assertTrue(set(soltos) <= set(self.nomes()))
        self.assertIn("Não há", self.dizer("desfazer downloads"))
        # Sozinho, ele não leva de novo o que você quis de volta.
        with self.no_tempo():
            self.assertEqual(downloads.arrumar(self.banco, sozinho=True), "")

    def test_sozinho_so_mexe_no_que_e_antigo(self):
        self.criar("novo.pdf")
        with self.no_tempo(5):
            self.assertEqual(downloads.arrumar(self.banco, sozinho=True), "")
            self.assertEqual(len(downloads.planejar(self.pasta)), 1)
        self.assertEqual(downloads.planejar(self.pasta), [])  # acabou de chegar
        with self.no_tempo(25):
            self.assertIn("1 arquivo.", downloads.arrumar(self.banco, sozinho=True))

    def test_arquivo_em_uso_fica_para_depois(self):
        self.criar("a.pdf")
        with (
            self.no_tempo(),
            mock.patch.object(Path, "rename", side_effect=PermissionError),
        ):
            self.assertIn("Em uso", downloads.arrumar(self.banco))
        self.assertEqual(self.nomes(), ["a.pdf"])

    def test_sem_a_pasta(self):
        with mock.patch.object(pastas, "achar", return_value=None):
            self.assertEqual(downloads.arrumar(self.banco), downloads.SEM_PASTA)
            self.assertEqual(downloads.arrumar(self.banco, sozinho=True), "")


class TesteBoaNoite(Pasta):
    AGORA = datetime.combine(HOJE, datetime.min.time()) + timedelta(hours=22)

    def preencher(self):
        ontem = HOJE - timedelta(days=1)
        for nome, dia, hora in (
            ("luz", ontem, None),
            ("pão", HOJE, "10:00"),
            ("remédio", HOJE, "23:30"),
            ("sem dia", None, None),
            ("viagem", HOJE + timedelta(days=1), None),
        ):
            tarefas.adicionar(self.banco, nome, dia, hora)
        tarefas.adicionar(self.banco, "água", HOJE)
        tarefas.repetir(self.banco, 6, "diaria")

    def test_passa_para_amanha(self):
        self.preencher()
        texto = automacoes.boa_noite(self.banco, self.perguntar, self.AGORA)
        self.assertIn("1. luz\n2. pão", self.pedidos[0][1])
        self.assertNotIn("remédio", self.pedidos[0][1])
        self.assertNotIn("água", self.pedidos[0][1])
        self.assertIn("luz; pão.", texto)
        amanha = (HOJE + timedelta(days=1)).isoformat()
        for numero in (1, 2, 5):
            self.assertEqual(tarefas.buscar(self.banco, numero)[3], amanha)
        self.assertEqual(tarefas.buscar(self.banco, 2)[5], "10:00")
        self.assertIn("viagem", texto)

    def perguntar(self, acao, detalhes):
        self.pedidos.append((acao, detalhes))
        return self.autoriza

    def test_recusar_nao_muda_nada(self):
        self.preencher()
        self.autoriza = False
        with (
            mock.patch.object(automacoes, "SUSPENDE", True),
            mock.patch.object(notebook, "energia") as energia,
        ):
            texto = automacoes.boa_noite(self.banco, self.perguntar, self.AGORA)
            energia.assert_not_called()
        self.assertEqual(len(self.pedidos), 2)
        self.assertIn("Ficou pendente: luz; pão.", texto)
        self.assertEqual(tarefas.buscar(self.banco, 2)[3], HOJE.isoformat())

    def test_suspende_com_tempo_para_desistir(self):
        with (
            mock.patch.object(automacoes, "SUSPENDE", True),
            mock.patch.object(notebook, "energia", return_value="Suspende") as energia,
        ):
            automacoes.boa_noite(self.banco, self.perguntar, self.AGORA)
            energia.assert_called_once_with("suspender", 30)

    def test_depois_da_meia_noite_amanha_e_o_dia_que_comecou(self):
        self.preencher()
        madrugada = self.AGORA + timedelta(hours=3)
        self.assertEqual(automacoes.noite_de(madrugada), HOJE)
        automacoes.adiar(self.banco, [2], madrugada)
        amanha = (HOJE + timedelta(days=1)).isoformat()
        self.assertEqual(tarefas.buscar(self.banco, 2)[3], amanha)

    def test_adiar(self):
        self.preencher()
        texto = self.dizer("adiar 1, 6 e 99")
        self.assertIn("luz", texto)
        self.assertIn("se repete", texto)
        self.assertIn("99", texto)
        self.assertIn("Informe", self.comando("/adiar pão"))
        self.assertIsNone(sem_barra.achar(self.banco, "adiar a reunião"))

    def test_na_janela(self):
        with mock.patch.object(tela.conversa, "Conversa"):
            assistente = tela.Assistente()
            for frase in ("Boa noite, Ultron!", "/boa noite", "Ultron, boa noite"):
                (fala,) = assistente.responder(frase, voz=True)
                self.assertIn("Boa noite.", fala["texto"], frase)
            assistente.gemini.enviar.assert_not_called()


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class TesteWindows(unittest.TestCase):
    def test_o_windows_responde(self):
        self.assertGreaterEqual(notebook.parado(), 0)
        kernel = ctypes.windll.kernel32
        # Como um vídeo: pede para a tela não apagar, até segunda ordem.
        kernel.SetThreadExecutionState(ctypes.c_uint(0x80000003))
        try:
            self.assertTrue(notebook.ocupado())
        finally:
            kernel.SetThreadExecutionState(ctypes.c_uint(0x80000000))
        self.assertIsInstance(notebook.ocupado(), bool)

    def test_acha_as_pastas(self):
        for pasta in (pastas.DOWNLOADS, pastas.IMAGENS):
            achada = pastas.achar(pasta)
            self.assertTrue(achada is None or achada.is_absolute(), achada)


class TesteFotos(Pasta):
    def setUp(self):
        super().setUp()
        self.trocar(notebook, "espaco_livre", lambda: 100)
        troca = mock.patch.dict(os.environ, {"PASTA_FOTOS": str(self.pasta)})
        troca.start()
        self.addCleanup(troca.stop)

    def guardar(self, nome="IMG_1.jpg", foto=FOTO, mes="2026-12"):
        resto = memoryview(foto)

        def ler(quanto):
            nonlocal resto
            parte, resto = bytes(resto[:quanto]), resto[quanto:]
            return parte

        return fotos.guardar(nome, mes, len(foto), ler)

    def arquivos(self):
        return sorted(um.name for um in self.pasta.rglob("*") if um.is_file())

    def test_guarda_sem_repetir_nem_trocar(self):
        self.assertTrue(self.guardar())
        self.assertFalse(self.guardar())
        self.assertTrue(self.guardar(foto=FOTO + b"outra"))
        self.assertEqual(self.arquivos(), ["IMG_1 (2).jpg", "IMG_1.jpg"])
        self.assertEqual((self.pasta / "2026-12/IMG_1.jpg").read_bytes(), FOTO)

    def test_recusa_o_que_nao_e_foto(self):
        for nome, foto, mes in (
            ("virus.exe", FOTO, "2026-12"),
            ("a.jpg", b"MZ" + FOTO, "2026-12"),
            ("con.jpg", FOTO, "2026-12"),
            ("a.jpg", FOTO, "../../x"),
            ("a.jpg", FOTO, "2026-99x"),
        ):
            with self.assertRaises(ValueError, msg=nome):
                self.guardar(nome, foto, mes)
        self.guardar("..\\..\\..\\fora/../x.jpg")
        self.assertEqual(self.arquivos(), [".._.._.._fora_.._x.jpg".strip(" .")])

    def test_foto_pela_metade_nao_fica(self):
        partes = [FOTO[:500], b""]
        with self.assertRaises(ConnectionError):
            fotos.guardar("a.jpg", "2026-12", 1000, lambda _: partes.pop(0))
        self.assertEqual(self.arquivos(), [])

    def test_disco_quase_cheio(self):
        self.trocar(notebook, "espaco_livre", lambda: 2)
        with self.assertRaises(fotos.SemLugar):
            self.guardar()

    def test_pela_conexao(self):
        conta = mock.Mock()
        atendente = type(
            "Teste",
            (tela.Atendente,),
            {
                "assistente": SimpleNamespace(contar_foto=conta),
                "autorizado": lambda _: True,
            },
        )
        servidor = tela.Servidor(("127.0.0.1", 0), atendente)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        conexao = http.client.HTTPConnection(*servidor.server_address, timeout=20)
        self.addCleanup(conexao.close)

        def enviar(nome, foto):
            conexao.request(
                "POST", "/api/guardar-foto", foto, {"X-Nome": nome, "X-Mes": "2026-12"}
            )
            resposta = conexao.getresponse()
            return resposta.status, json.loads(resposta.read())

        self.assertEqual(enviar("F%C3%A9rias.jpg", FOTO), (200, {"nova": True}))
        ligacao = conexao.sock
        # Uma recusada não pode derrubar a conexão nem travar as próximas.
        self.assertEqual(enviar("a.gif", b"GIF89a" + FOTO * 9)[0], 400)
        self.assertEqual(enviar("F%C3%A9rias.jpg", FOTO), (200, {"nova": False}))
        self.assertIs(conexao.sock, ligacao)
        self.assertEqual(conta.call_count, 1)
        self.assertEqual(self.arquivos(), ["Férias.jpg"])
        self.trocar(notebook, "espaco_livre", lambda: 1)
        self.assertEqual(enviar("b.jpg", FOTO)[0], 507)


if __name__ == "__main__":
    unittest.main()
