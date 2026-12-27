"""Testes das automações: modos, horários, timer, clima no resumo e avisos do notebook."""

import io
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import alertas
import atalhos
import banco
import clima
import comandos
import ferramentas
import notebook
import resumo
import rotinas
import som
import tarefas
import tela
import vigia

SEMANA = {
    date.today() + timedelta(days=n): f"20 a 3{n} graus, chuva, 80% de chance de chuva"
    for n in range(7)
}


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        arquivo = mock.patch("banco.ARQUIVO", Path(pasta.name, "teste.db"))
        arquivo.start()
        self.addCleanup(arquivo.stop)
        self.banco = banco.abrir()
        self.addCleanup(self.banco.close)
        self.pedidos, self.autoriza = [], True

    def comando(self, texto):
        return comandos.executar(self.banco, texto)

    def usar(self, nome, *dados):
        def perguntar(acao, detalhes):
            self.pedidos.append((acao, detalhes))
            return self.autoriza

        lista = ferramentas.criar_ferramentas(self.banco, lambda _: None, perguntar)
        return {um.__name__: um for um in lista}[nome](*dados)

    def horario(self, nome="estudo"):
        consulta = "SELECT hora, dias FROM rotinas WHERE nome = ?"
        return self.banco.execute(consulta, (nome,)).fetchone()


class TesteModos(Base):
    def test_faz_cada_item(self):
        self.comando("/modo estudo: som 0, google, https://a.com/x, timer 25, bloquear")
        with (
            mock.patch("webbrowser.open", return_value=True) as site,
            mock.patch.object(som, "executar", return_value="Volume.") as volume,
            mock.patch.object(notebook, "energia", return_value="Bloq.") as energia,
        ):
            texto = self.comando("/modo Estudo")
        volume.assert_called_once_with("volume", 0)
        energia.assert_called_once_with("bloquear")
        self.assertEqual(
            [um.args[0] for um in site.call_args_list],
            [atalhos.SITES["google"], "https://a.com/x"],
        )
        self.assertIn("Timer de 25 min", texto)
        self.assertEqual(len(alertas.proximos(self.banco)), 1)

    def test_so_aceita_acoes_conhecidas(self):
        for ruim in (
            "desligar",
            "timer 0",
            "timer x",
            "som alto",
            "cmd.exe",
            "apagar 1",
        ):
            self.assertIn("Nada foi salvo", self.comando(f"/modo a: {ruim}"))
        self.assertEqual(rotinas.listar(self.banco), [])

    def test_horario(self):
        self.assertIn("Não tenho", self.comando("/modo estudo às 8h"))
        self.comando("/modo estudo: google")
        self.assertIn(
            "08:00, dias úteis", self.comando("/modo estudo às 8h dias úteis")
        )
        self.assertEqual(self.horario(), ("08:00", "01234"))
        # Trocar os itens não perde o horário.
        self.comando("/modo estudo: youtube")
        self.assertEqual(self.horario(), ("08:00", "01234"))
        self.assertIn("sozinha às 08:00, dias úteis", self.comando("/modos"))
        self.assertIn("não começa mais", self.comando("/modo estudo sem horário"))
        self.assertEqual(self.horario(), (None, None))
        self.assertIn("Não entendi", self.comando("/modo estudo às 25h"))
        self.assertIn("Não entendi", self.comando("/modo estudo às 8h no natal"))
        texto = self.comando("/modo foco: som 0, timer 25 às 14:30 segundas e quartas")
        self.assertIn("14:30, segunda, quarta", texto)
        self.assertEqual(self.horario("foco"), ("14:30", "02"))

    def test_dias(self):
        for texto, esperado in {
            "": "0123456",
            "todo dia": "0123456",
            "todos os dias": "0123456",
            "nos dias úteis": "01234",
            "todo dia útil": "01234",
            "fim de semana": "56",
            "aos fins de semana": "56",
            "toda segunda-feira e quarta": "02",
            "sábados, terça": "15",
            "amanhã": (date.today() + timedelta(days=1)).isoformat(),
            "uma vez": rotinas.UMA_VEZ,
            "natal": None,
        }.items():
            self.assertEqual(rotinas.ler_dias(texto), esperado, texto)

    def test_comeca_uma_vez_no_dia_certo(self):
        self.comando("/modo estudo: google")
        segunda = datetime(2027, 1, 4, 8, 0, 5)
        rotinas.marcar(self.banco, "estudo", "08:00", "01234")
        with self.banco:
            self.banco.execute("UPDATE rotinas SET ultima = NULL")

        def prontas(quando):
            return rotinas.na_hora(self.banco, quando)

        self.assertEqual(prontas(segunda - timedelta(minutes=1)), [])
        self.assertEqual(prontas(segunda), ["estudo"])
        self.assertEqual(prontas(segunda + timedelta(seconds=10)), [])
        self.assertEqual(prontas(segunda + timedelta(days=1)), ["estudo"])
        # O notebook acordou tarde demais.
        self.assertEqual(prontas(segunda + timedelta(days=2, minutes=20)), [])
        self.assertEqual(prontas(segunda + timedelta(days=5)), [])  # sábado

    def test_uma_vez_so(self):
        self.comando("/modo estudo: google")
        self.assertIn("Nada mudou", self.comando("/modo estudo às 0h hoje"))
        amanha = date.today() + timedelta(days=1)
        for quando in ("uma vez", "amanhã"):  # às 0h de hoje já passou
            texto = self.comando(f"/modo estudo às 0h {quando}")
            self.assertIn(f"só em {amanha:%d/%m}", texto)
            hora = datetime.combine(amanha, datetime.min.time())
            hoje = hora - timedelta(days=1)
            self.assertEqual(rotinas.na_hora(self.banco, hoje), [])
            self.assertEqual(rotinas.na_hora(self.banco, hora), ["estudo"])
            self.assertEqual(self.horario(), (None, None))
        # O notebook ficou desligado naquele dia: a rotina não começa em outro.
        self.comando("/modo estudo às 0h amanhã")
        self.assertEqual(rotinas.na_hora(self.banco, hora + timedelta(days=7)), [])
        self.assertEqual(self.horario(), (None, None))

    def test_hora_que_ja_passou_fica_para_o_proximo_dia(self):
        self.comando("/modo estudo: google")
        agora = datetime.now()
        rotinas.marcar(self.banco, "estudo", f"{agora:%H:%M}")
        self.assertEqual(rotinas.na_hora(self.banco, agora), [])

    def test_pela_conversa_pede_permissao(self):
        self.autoriza = False
        self.usar("criar_rotina", "estudo", ["google"], "8:00", "dias úteis")
        self.assertEqual(rotinas.listar(self.banco), [])
        self.autoriza = True
        self.usar("criar_rotina", "estudo", ["google"], "8:00", "dias úteis")
        self.assertEqual(self.horario(), ("08:00", "01234"))
        self.assertIn("começar sozinha às 08:00, dias úteis", self.pedidos[-1][0])
        self.usar("marcar_rotina", "estudo", "")
        self.assertEqual(self.horario(), (None, None))
        self.assertEqual(len(self.pedidos), 3)
        self.assertIn("diga os dias", self.usar("marcar_rotina", "estudo", "9:00"))
        self.assertIn("já passou", self.usar("marcar_rotina", "estudo", "0:00", "hoje"))
        self.assertIn("inválida", self.usar("marcar_rotina", "estudo", "manhã"))
        self.assertEqual(len(self.pedidos), 3)

    def test_banco_antigo_ganha_as_colunas(self):
        antigo = sqlite3.connect(":memory:")
        self.addCleanup(antigo.close)
        antigo.execute("CREATE TABLE rotinas (nome TEXT PRIMARY KEY, itens TEXT)")
        antigo.execute("INSERT INTO rotinas VALUES ('estudo', '[\"google\"]')")
        rotinas.criar_tabela(antigo)
        self.assertIn("sozinha às 23:59", rotinas.marcar(antigo, "estudo", "23:59"))
        self.assertEqual(rotinas.listar(antigo), [("estudo", ["google"])])


class TesteTimer(Base):
    def test_timer_vai_para_os_lembretes(self):
        self.comando("/tarefa comprar pão")
        antes = datetime.now()
        self.assertIn("Timer de 25 min", self.comando("/timer 25 min"))
        self.usar("criar_timer", 5, "Macarrão")
        lista = resumo.com_lembretes(self.banco)
        self.assertEqual([um["numero"] for um in lista], [-1, -2])
        quando = datetime.fromisoformat(lista[0]["quando"])
        self.assertLess(abs(quando - antes - timedelta(minutes=25)).seconds, 3)
        self.assertEqual(lista[1]["texto"], "Macarrão: 5 min")
        for ruim in ("/timer", "/timer 0", "/timer 9999", "/timer já"):
            self.assertIn("Diga quantos", self.comando(ruim))
        # O timer não vira tarefa.
        self.assertEqual(len(tarefas.listar(self.banco)), 1)

    def test_os_antigos_somem(self):
        velho = datetime.now() - timedelta(days=2)
        alertas.criar(self.banco, velho, "a", "b")
        self.assertEqual(alertas.proximos(self.banco), [])
        alertas.timer(self.banco, 1)
        (total,) = self.banco.execute("SELECT COUNT(*) FROM alertas").fetchone()
        self.assertEqual(total, 1)


class TesteBomDia(Base):
    def consultar(self, _cidade):
        return "Recife, Pernambuco", "28 graus, céu limpo", SEMANA

    def test_clima_entra_no_resumo_dos_proximos_dias(self):
        with mock.patch.object(
            clima, "consultar", side_effect=self.consultar
        ) as pedido:
            self.assertIn("Recife, Pernambuco", self.comando("/cidade Recife"))
            resumo.clima_se_preciso(self.banco)
            self.assertEqual(pedido.call_count, 1)  # o guardado ainda vale
            velho = json.loads(resumo.ler_ajuste(self.banco, "clima"))
            velho["quando"] = "2026-01-01T00:00:00"
            resumo.guardar_ajuste(self.banco, "clima", json.dumps(velho))
            resumo.clima_se_preciso(self.banco)
            self.assertEqual(pedido.call_count, 2)
        self.comando("/resumo 23:59")
        textos = [um["texto"] for um in resumo.avisos(self.banco)]
        self.assertEqual(len(textos), 7)
        self.assertEqual(
            textos[6], f"Tempo: {SEMANA[date.today() + timedelta(days=6)]}"
        )
        self.assertIn("Tempo: 20 a 30 graus", resumo.bom_dia(self.banco))
        self.comando("/cidade nunca")
        self.assertIn("Nada para hoje", resumo.bom_dia(self.banco))

    def test_cidade_errada_ou_sem_internet(self):
        erro = clima.ErroClima("Não encontrei a cidade Xyz.")
        with mock.patch.object(clima, "consultar", side_effect=erro):
            self.assertIn("Nada foi salvo", self.comando("/cidade Xyz"))
            self.assertIsNone(resumo.ler_ajuste(self.banco, "cidade"))
            resumo.guardar_ajuste(self.banco, "cidade", "Recife")
            resumo.clima_se_preciso(self.banco)  # não pode dar erro

    def test_bom_dia_e_uma_resposta_sem_o_gemini(self):
        with (
            mock.patch.dict(os.environ, {"PASTA_COPIAS": tempfile.mkdtemp()}),
            mock.patch("conversa.Conversa"),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            assistente = tela.Assistente()
            for voz in (False, True):
                (fala,) = assistente.responder("Bom dia, Ultron!", voz=voz)
                self.assertEqual(fala["tipo"], "resposta")
                self.assertIn("Nada para hoje", fala["texto"])
            assistente.gemini.enviar.assert_not_called()

    def test_a_fala_nao_vira_comando(self):
        texto = "'; Remove-Item C:\\ #"
        with (
            mock.patch("sys.platform", "win32"),
            mock.patch("som.subprocess.Popen") as abriu,
        ):
            som.falar(texto)
        self.assertNotIn(texto, " ".join(abriu.call_args.args[0]))
        self.assertEqual(abriu.call_args.kwargs["env"]["ULTRON_TEXTO"], texto)


class TesteVigia(Base):
    def setUp(self):
        super().setUp()
        self.falas = []
        self.vigia = vigia.Vigia(self.falas.append)
        self.energia, self.livre = (80, False), 100
        for alvo, valor in {
            "bateria": lambda: self.energia,
            "espaco_livre": lambda: self.livre,
        }.items():
            troca = mock.patch.object(notebook, alvo, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def avisos(self):
        return [um["texto"] for um in alertas.proximos(self.banco)]

    def conferir(self, resta, na_tomada=False):
        self.energia = (resta, na_tomada)
        self.vigia.conferir_notebook(self.banco, datetime.now())
        return len(self.avisos())

    def test_bateria_avisa_uma_vez_por_nivel(self):
        leituras = [(21, 0), (20, 1), (19, 1), (10, 2), (9, 2)]
        for resta, esperado in leituras:
            self.assertEqual(self.conferir(resta), esperado, resta)
        self.assertEqual(self.conferir(9, na_tomada=True), 2)
        self.assertEqual(self.conferir(18), 3)
        self.energia = None  # um computador sem bateria
        self.vigia.conferir_notebook(self.banco, datetime.now())

    def test_disco_avisa_uma_vez_por_dia(self):
        self.livre = 3.21
        agora = datetime.now()
        for depois in (0, 0, 1):
            self.vigia.conferir_notebook(self.banco, agora + timedelta(days=depois))
        self.assertEqual(len(self.avisos()), 2)
        self.assertIn("3.2 GB", self.avisos()[0])

    def test_rotina_na_hora_aparece_na_conversa(self):
        self.comando("/modo estudo: google")
        rotinas.marcar(self.banco, "estudo", "08:00")
        with self.banco:
            self.banco.execute("UPDATE rotinas SET ultima = NULL")
        amanha = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
        with mock.patch("webbrowser.open", return_value=True) as site:
            self.vigia.olhar(amanha + timedelta(hours=8, seconds=3))
            self.vigia.olhar(amanha + timedelta(hours=8, seconds=13))
        self.assertEqual(site.call_count, 1)
        self.assertEqual([um["texto"] for um in self.falas], [mock.ANY])
        self.assertIn("Rotina estudo, na hora", self.falas[0]["texto"])

    def test_toca_o_timer_e_le_o_resumo_uma_vez(self):
        agora = datetime.now()
        self.comando("/timer 1")
        with (
            mock.patch.object(som, "tocar_aviso") as toque,
            mock.patch.object(som, "falar") as fala,
        ):
            for segundos in (30, 62, 72):
                self.vigia.olhar(agora + timedelta(seconds=segundos))
            self.assertEqual(toque.call_count, 1)
            amanha = datetime.combine(
                agora.date() + timedelta(days=1), datetime.min.time()
            )
            oito = amanha + timedelta(hours=8)
            self.vigia.olhar(oito - timedelta(seconds=5))
            self.vigia.olhar(oito + timedelta(seconds=5))
            fala.assert_not_called()  # só lê se você ligar
            self.assertIn("08:00", self.comando("/resumo falado"))
            self.vigia.anterior = oito - timedelta(seconds=5)
            self.vigia.olhar(oito + timedelta(seconds=5))
            self.vigia.olhar(oito + timedelta(seconds=15))
            self.assertEqual(fala.call_count, 1)
            # Acordou da suspensão três horas depois: fica quieto.
            self.vigia.anterior = oito - timedelta(hours=1)
            self.vigia.olhar(oito + timedelta(hours=3))
            self.assertEqual(fala.call_count, 1)


class TesteEmCasa(Base):
    def test_reconhece_o_pedido(self):
        for texto in (
            "regar as plantas ao chegar em casa",
            "regar as plantas quando eu chegar em casa.",
            "quando chegar em casa, regar as plantas",
            "Assim que eu chegar em casa regar as plantas",
            "regar as plantas (ao chegar em casa)",
        ):
            numero = tarefas.adicionar(self.banco, texto)
            self.assertEqual(
                tarefas.buscar(self.banco, numero)[1],
                "regar as plantas (ao chegar em casa)",
            )
        tarefas.adicionar(self.banco, "comprar pão")
        tarefas.concluir(self.banco, 1)
        self.assertEqual(tarefas.em_casa(self.banco), ["regar as plantas"] * 4)


if __name__ == "__main__":
    unittest.main()
