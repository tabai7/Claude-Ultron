"""Testes automáticos. Rode com: python -m unittest"""

import base64
import contextlib
import gzip
import hashlib
import http.client
import io
import json
import os
import socket
import sqlite3
import ssl
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import quote

import httpx2
from google.genai import errors, types

import arquivos
import assinar
import atalhos
import atualizar
import banco
import celular
import comandos
import conversa
import copias
import ferramentas
import memorias
import permissoes
import repositorios
import resumo
import rotinas
import seguranca
import som
import tarefas
import tela
import terminal


class TesteAssistente(unittest.TestCase):
    def setUp(self):
        # ":memory:" cria um banco temporário, sem tocar nas tarefas reais.
        self.banco = banco.abrir(":memory:")
        self.addCleanup(self.banco.close)

    def comando(self, texto):
        return comandos.executar(self.banco, texto)

    def usar(self, ferramenta, *dados, resposta=""):
        """Chama uma ferramenta como o Gemini faria, com a resposta do usuário."""
        lista = ferramentas.criar_ferramentas(
            self.banco, print, permissoes.perguntar_no_terminal
        )
        funcoes = {funcao.__name__: funcao for funcao in lista}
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

    def instrucoes(self):
        return conversa.criar_configuracao(self.banco, None, None).system_instruction

    def test_comandos_aceitam_acento_e_linha_nova(self):
        self.assertIn("Nenhuma memória", self.comando("/Memórias"))
        self.assertIn("adicionada: comprar pão", self.comando("/tarefa\ncomprar pão"))
        self.assertIn("desconhecido", self.comando("/"))

    def test_ano_absurdo_nao_trava_os_lembretes(self):
        self.comando("/tarefa revisão do carro")
        for ano in ("9999", "0026"):
            self.assertIn("Exemplo", self.comando(f"/prazo 1 31/12/{ano}"))
        self.comando("/prazo 1 31/12/2100")
        self.comando("/repetir 1 mensal")
        self.assertGreater(len(tarefas.lembretes(self.banco)), 1)

    def test_nao_promete_lembrete_que_nao_vai_tocar(self):
        ontem = f"{date.today() - timedelta(days=1):%d/%m/%Y}"
        recusa = self.usar("adicionar_tarefa", "a", ontem, "10:00")
        self.assertIn("Nada foi salvo", recusa)
        self.assertEqual(tarefas.listar(self.banco), [])
        self.usar("adicionar_tarefa", "a", ontem)
        self.assertIn("já passou", self.comando("/hora 1 11:00"))
        # Uma tarefa que se repete toca na próxima vez.
        self.comando("/repetir 1 diaria")
        self.assertNotIn("já passou", self.comando("/hora 1 12:00"))
        self.comando("/concluir 1")
        for texto in ("/hora 1 12:00", "/prazo 1 27/12/2030", "/repetir 1 nunca"):
            self.assertIn("já está concluída", self.comando(texto))

    def test_lista_mostra_so_as_ultimas_concluidas(self):
        self.comando("/tarefa pendente antiga")
        for numero in range(2, 15):
            self.comando(f"/tarefa feita {numero}")
            self.comando(f"/concluir {numero}")
        for lista in (self.comando("/tarefas"), self.usar("listar_tarefas")):
            self.assertIn("pendente antiga", lista)
            self.assertIn("feita 14", lista)
            self.assertNotIn("feita 4\n", lista)
        self.assertIn("fora da lista: 3", self.comando("/tarefas"))
        # O Gemini recebe as pendentes primeiro, contadas e com o número certo.
        self.assertIn("PENDENTES: 1\ntarefa 1: pendente antiga\nCONCLUÍDAS: 13", lista)

    def test_memorias_entram_e_saem_das_instrucoes(self):
        self.comando("/lembrar gosto de café")
        instrucoes = self.instrucoes()
        self.assertIn("gosto de café", instrucoes)
        self.comando("/esquecer 1")
        instrucoes = self.instrucoes()
        self.assertNotIn("gosto de café", instrucoes)

    def test_esquecer_pela_conversa_pede_permissao(self):
        self.comando("/lembrar gosto de café")
        self.assertIn("1. gosto de café", self.instrucoes())
        self.usar("esquecer_memoria", 1, resposta="não")
        self.assertEqual(len(memorias.listar(self.banco)), 1)
        self.assertIn("não existe", self.usar("esquecer_memoria", 2, resposta="sim"))
        self.usar("esquecer_memoria", 1, resposta="sim")
        self.assertEqual(memorias.listar(self.banco), [])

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
            self.assertEqual(len(arquivos.procurar(pasta, "contrato")[0]), 1)
            self.assertEqual(len(arquivos.procurar(pasta, "foto")[0]), arquivos.LIMITE)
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
                for nome in (
                    "../fora",
                    "a/b",
                    "C:x",
                    "virus.exe",
                    "CON",
                    "nul.txt",
                    "",
                ):
                    self.usar("criar_nota", nome, "x", resposta="sim")
                    self.pergunta.assert_not_called()
                self.usar("criar_nota", "nova", "oi", resposta="")
                self.assertFalse(Path(pasta, "nova.txt").exists())
                self.usar("criar_nota", "nova.txt", "olá", resposta="sim")
                self.usar("criar_nota", "nova", "outro", resposta="sim")
                self.assertEqual(arquivos.ler(Path(pasta, "nova.txt")), "olá")

    def test_tarefa_repetida_cria_a_proxima_uma_so_vez(self):
        self.comando("/tarefa aluguel")
        self.assertIn("Defina antes um prazo", self.comando("/repetir 1 mensal"))
        self.comando("/prazo 1 05/01/2090")
        self.comando("/repetir 1 mensal")
        self.assertIn("05/02/2090", self.comando("/concluir 1"))
        self.assertIn("já estava", self.comando("/concluir 1"))
        self.assertEqual(len(tarefas.listar(self.banco)), 2)
        self.comando("/repetir 2 nunca")
        self.assertEqual(self.comando("/concluir 2"), "Tarefa 2 concluída.")

    def test_reabrir_desfaz_a_conclusao(self):
        self.comando("/tarefa pagar luz")
        self.assertIn("já está na lista", self.comando("/reabrir 1"))
        self.comando("/concluir 1")
        self.assertIn("de volta à lista: pagar luz", self.comando("/reabrir 1"))
        self.assertIn("[ ] 1. pagar luz", self.comando("/tarefas"))
        self.assertIn("Não encontrei", self.comando("/reabrir 9"))

    def test_reabrir_nao_deixa_a_repetida_em_dobro(self):
        self.comando("/tarefa lixo")
        self.comando("/prazo 1 05/01/2090")
        self.comando("/repetir 1 semanal")
        self.comando("/concluir 1")
        antes = self.comando("/tarefas")
        self.comando("/reabrir 1")
        self.assertEqual([um[0] for um in tarefas.listar(self.banco)], [1])
        self.assertEqual(tarefas.buscar(self.banco, 1)[4], "semanal")
        # Se a próxima já foi mudada por você, ela fica como está.
        self.comando("/concluir 1")
        self.comando("/hora 3 15:00")
        self.assertIn("não se repete mais", self.comando("/reabrir 1"))
        self.assertEqual([um[0] for um in tarefas.listar(self.banco)], [1, 3])
        self.assertEqual(tarefas.buscar(self.banco, 3)[4:], ("semanal", "15:00"))
        self.assertIn("2.", antes)

    def test_resumo_do_dia(self):
        hoje, amanha = date.today(), date.today() + timedelta(days=1)
        tarefas.adicionar(self.banco, "sem prazo")
        tarefas.adicionar(self.banco, "pagar luz", hoje)
        tarefas.adicionar(self.banco, "consulta", hoje, "09:30")
        tarefas.adicionar(self.banco, "remédio", hoje, "08:00")
        tarefas.repetir(self.banco, 4, "diaria")
        tarefas.adicionar(self.banco, "multa", hoje - timedelta(days=2))
        self.assertEqual(
            resumo.do_dia(self.banco, hoje).splitlines(),
            ["08:00 remédio", "09:30 consulta", "pagar luz", "Atrasada: multa"],
        )
        tarefas.concluir(self.banco, 2)
        self.assertEqual(
            resumo.do_dia(self.banco, amanha).splitlines(),
            ["08:00 remédio", "Atrasada: consulta", "Atrasada: multa"],
        )
        for numero in range(20):
            tarefas.adicionar(self.banco, f"item {numero}", hoje)
        self.assertIn("e mais 13", resumo.do_dia(self.banco, hoje))

    def test_aviso_do_resumo(self):
        self.assertEqual(resumo.avisos(self.banco), [])
        tarefas.adicionar(self.banco, "pagar luz", date.today() + timedelta(days=2))
        lista = resumo.avisos(self.banco)
        self.assertEqual(len(lista), resumo.DIAS - 2)
        self.assertTrue(lista[0]["quando"].endswith("T08:00"))
        self.assertEqual(lista[0]["texto"], "pagar luz")
        self.assertIn("às 07:30", self.comando("/resumo 7h30"))
        self.assertTrue(resumo.avisos(self.banco)[0]["quando"].endswith("T07:30"))
        self.assertIn("Exemplo", self.comando("/resumo cedo"))
        self.assertIn("Nada para hoje", self.comando("/resumo"))
        # O que não tem hora não avisa duas vezes no mesmo dia.
        longe = date.today() + timedelta(days=resumo.DIAS + 5)
        tarefas.adicionar(
            self.banco, "com hora", date.today() + timedelta(days=2), "15:00"
        )
        tarefas.adicionar(self.banco, "longe", longe)
        juntos = [um["texto"] for um in resumo.com_lembretes(self.banco)]
        self.assertNotIn("pagar luz", juntos[resumo.DIAS - 2 :])
        self.assertEqual(juntos[-2:], ["com hora", "longe"])
        self.usar("definir_resumo", "")
        self.assertEqual(len(resumo.com_lembretes(self.banco)), 3)
        self.assertEqual(resumo.avisos(self.banco), [])
        self.assertIn("desligado", self.comando("/resumo"))

    def test_rotinas(self):
        with mock.patch("webbrowser.open", return_value=True) as abrir:
            salvou = self.comando("/rotina Estudo: google, https://exemplo.com.br/a")
            self.assertIn("guardada", salvou)
            self.assertIn("estudo: google", self.comando("/rotina"))
            abrir.assert_not_called()
            resultado = self.comando("/rotina estudo")
            self.assertEqual(abrir.call_count, 2)
            self.assertIn("https://exemplo.com.br/a", resultado)
        self.assertIn("Rotinas: estudo", self.comando("/rotina treino"))
        self.assertIn("Modos e rotinas do usuário: estudo.", self.instrucoes())
        self.assertIn("apagada", self.comando("/rotina estudo: nunca"))
        for ruim in (
            "/rotina a: file:///etc/passwd",
            "/rotina a: https://bom.com@mau.com",
            "/rotina a: cmd.exe",
            "/rotina a:",
            "/rotina a: " + ", ".join(["google"] * 7),
        ):
            self.assertIn("Nada foi salvo", self.comando(ruim))
        self.assertEqual(rotinas.listar(self.banco), [])

    def test_rotina_criada_pelo_gemini_pede_permissao(self):
        itens = ["google", "https://exemplo.com.br"]
        self.usar("criar_rotina", "estudo", itens, resposta="")
        self.assertEqual(rotinas.listar(self.banco), [])
        self.assertIn("| https://exemplo.com.br", self.tela.getvalue())
        self.usar("criar_rotina", "estudo", itens, resposta="sim")
        self.assertEqual(rotinas.listar(self.banco), [("estudo", itens)])

    def test_som(self):
        self.assertEqual(som.ler("30%"), ("volume", 30))
        self.assertEqual(som.ler("mais"), ("aumentar", 0))
        self.assertEqual(som.ler("menos 20"), ("diminuir", 20))
        self.assertEqual(som.ler("Próxima"), ("proxima", 0))
        for ruim in ("", "volume", "alto", "mais x"):
            self.assertIn("Exemplos", self.comando(f"/som {ruim}"))
        with (
            mock.patch("som.sys.platform", "win32"),
            mock.patch("som.apertar") as apertar,
        ):
            self.assertIn("30%", self.comando("/som 30"))
            self.assertEqual(
                apertar.call_args_list,
                [mock.call(som.DIMINUIR, 50), mock.call(som.AUMENTAR, 15)],
            )
            self.usar("controlar_som", "aumentar", 1)
            apertar.assert_called_with(som.AUMENTAR, 1)
            self.assertIn("Use uma destas", self.usar("controlar_som", "explodir"))
        with mock.patch("som.sys.platform", "linux"):
            self.assertIn("Windows", self.comando("/som mudo"))

    def test_calculo_da_proxima_data(self):
        def proxima(prazo, repete, hoje):
            datas = date.fromisoformat(prazo), date.fromisoformat(hoje)
            return str(tarefas.proxima_data(datas[0], repete, datas[1]))

        for prazo, repete, hoje, esperado in (
            ("2027-01-31", "mensal:31", "2027-01-31", "2027-02-28"),
            ("2027-02-28", "mensal:31", "2027-02-28", "2027-03-31"),
            ("2026-12-05", "mensal:5", "2026-12-05", "2027-01-05"),
            ("2026-10-05", "mensal:5", "2026-12-25", "2027-01-05"),  # atrasada
            ("2027-01-05", "mensal:5", "2026-12-25", "2027-02-05"),  # adiantada
            ("2026-12-01", "semanal", "2026-12-25", "2026-12-29"),
            ("2026-12-20", "diaria", "2026-12-25", "2026-12-25"),
        ):
            self.assertEqual(proxima(prazo, repete, hoje), esperado)

    def test_banco_antigo_ganha_as_colunas_novas(self):
        with tempfile.TemporaryDirectory() as pasta:
            antigo = sqlite3.connect(Path(pasta, "antigo.db"))
            antigo.execute(
                "CREATE TABLE tarefas (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "descricao TEXT NOT NULL, concluida INTEGER NOT NULL DEFAULT 0)"
            )
            antigo.execute("INSERT INTO tarefas (descricao) VALUES ('antiga')")
            antigo.commit()
            antigo.close()
            novo = banco.abrir(Path(pasta, "antigo.db"))
            self.assertEqual(comandos.executar(novo, "/tarefas"), "[ ] 1. antiga")
            novo.close()

    def test_copia_de_seguranca(self):
        with tempfile.TemporaryDirectory() as pasta:
            for dia in range(1, 10):
                Path(pasta, f"copia-2020-01-0{dia}.db").touch()
            Path(pasta, "minhas fotos.zip").touch()
            with mock.patch.dict(os.environ, {"PASTA_COPIAS": pasta}):
                self.comando("/tarefa importante")
                self.assertEqual(copias.copiar_se_preciso(self.banco), "")
                copia = banco.abrir(Path(pasta, f"copia-{date.today()}.db"))
                self.assertIn("importante", comandos.executar(copia, "/tarefas"))
                copia.close()
                self.assertEqual(copias.data_da_ultima(), f"{date.today():%d/%m}")
            nomes = [arquivo.name for arquivo in Path(pasta).iterdir()]
            self.assertEqual(len(nomes), copias.QUANTIDADE + 1)
            self.assertIn("minhas fotos.zip", nomes)

    def test_chaves_nao_sao_enviadas(self):
        gemini = self.criar_conversa()
        falsas = ("AIza" + "x" * 35, "ghp_" + "a" * 36, "minha-senha-do-env")
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "minha-senha-do-env"}):
            for falsa in falsas:
                resposta = "".join(gemini.enviar(None, f"use {falsa} aí", None, None))
                self.assertIn("Bloqueado", resposta)
            gemini.cliente.chats.create.assert_not_called()
            for normal in ("Oi, tudo bem?", "aizawa ligou", "tarefa sk-8 da AQ. X"):
                self.assertFalse(seguranca.tem_chave(normal))

    def criar_conversa(self, extra=False):
        """Uma conversa de teste, com um Gemini falso no lugar do verdadeiro."""
        ambiente = {
            "GEMINI_API_KEY": "chave-falsa",
            "GEMINI_MODEL": "principal",
            "GEMINI_MODEL_RESERVA": "reserva",
        }
        with (
            mock.patch.dict(os.environ, ambiente),
            mock.patch("conversa.genai.Client"),
            mock.patch("conversa.MODELOS_EXTRAS", ("extra",) if extra else ()),
        ):
            return conversa.Conversa()

    def conversar(self, *resultados):
        """Conversa com modelos falsos: cada resultado é uma resposta ou um erro."""
        gemini = self.criar_conversa()
        chats = []
        for resultado in resultados:
            chat = mock.Mock()
            chat.send_message_stream.side_effect = [resultado]
            chat.get_history.return_value = []
            chats.append(chat)
        gemini.cliente.chats.create.side_effect = chats
        resposta = "".join(gemini.enviar(self.banco, "oi", print, None))
        usados = [
            chamada.kwargs["model"]
            for chamada in gemini.cliente.chats.create.call_args_list
        ]
        return resposta, usados

    def test_reserva_entra_quando_o_gemini_esta_lotado(self):
        certa = [mock.Mock(text="Olá!")]
        lotado = errors.APIError(503, {"error": {"message": "lotado"}})
        limite = errors.APIError(429, {"error": {"message": "limite"}})
        demora = httpx2.ReadTimeout("demorou")
        self.assertEqual(self.conversar(certa), ("Olá!", ["principal"]))
        inventou = KeyError("ferramenta_que_nao_existe")
        for erro in (lotado, limite, demora, inventou):
            self.assertEqual(
                self.conversar(erro, certa), ("Olá!", ["principal", "reserva"])
            )
        self.assertIn("se confundiu", self.conversar(inventou, inventou)[0])
        resposta, usados = self.conversar(lotado, limite)
        self.assertIn("Limite gratuito atingido", resposta)
        self.assertEqual(len(usados), 2)

    def test_reserva_nao_resolve_chave_errada_nem_falta_de_internet(self):
        recusada = errors.APIError(400, {"error": {"message": "API key not valid"}})
        sem_internet = httpx2.ConnectError("sem rede")
        for erro, texto in ((recusada, "chave"), (sem_internet, "internet")):
            resposta, usados = self.conversar(erro)
            self.assertIn(texto, resposta)
            self.assertEqual(usados, ["principal"])

    def test_explica_se_o_limite_e_do_minuto_ou_do_dia(self):
        for periodo, conselho in (
            ("PerMinute", "1 minuto"),
            ("PerDay", "amanhã"),
            ("limit: requests per day", "amanhã"),
        ):
            detalhes = [{"violations": [{"quotaId": f"GenerateRequests{periodo}"}]}]
            erro = errors.ClientError(
                429, {"error": {"code": 429, "details": detalhes}}
            )
            self.assertIn(conselho, conversa.explicar(erro))

    def test_limite_do_dia_passa_para_outro_modelo_gratuito(self):
        gemini = self.criar_conversa(extra=True)
        acabou = errors.APIError(429, {"error": {"message": "limit: per day"}})
        usados = []

        def criar(model, history):
            usados.append(model)
            chat = mock.Mock()
            resposta = [mock.Mock(text="Olá!")] if model == "extra" else acabou
            chat.send_message_stream.side_effect = [resposta]
            chat.get_history.return_value = []
            return chat

        gemini.cliente.chats.create.side_effect = criar
        for _ in range(2):
            self.assertEqual(
                "".join(gemini.enviar(self.banco, "oi", print, None)), "Olá!"
            )
        # Na segunda mensagem, vai direto para o que ainda tem limite.
        self.assertEqual(usados, ["principal", "reserva", "extra", "extra"])
        gemini.esgotados = dict.fromkeys(gemini.modelos, float("inf"))
        self.assertEqual(gemini.disponiveis(), gemini.modelos)

    def test_nao_repete_o_pedido_se_algo_ja_foi_feito(self):
        gemini = self.criar_conversa()

        def cria_a_tarefa_e_cai(_, configuracao):
            funcoes = {funcao.__name__: funcao for funcao in configuracao.tools}
            funcoes["adicionar_tarefa"]("comprar pão")
            raise errors.APIError(503, {"error": {"message": "lotado"}})

        chat = gemini.cliente.chats.create.return_value
        chat.send_message_stream.side_effect = cria_a_tarefa_e_cai
        with contextlib.redirect_stdout(io.StringIO()):
            resposta = "".join(gemini.enviar(self.banco, "oi", print, None))
        self.assertIn("Parei no meio", resposta)
        self.assertEqual(len(tarefas.listar(self.banco)), 1)

    def test_falha_de_um_instante_nao_perde_a_resposta_nem_repete_a_acao(self):
        def partes(parte):
            conteudo = {"role": "model", "parts": [parte]}
            return {"candidates": [{"content": conteudo, "finishReason": "STOP"}]}

        chamada = {"name": "adicionar_tarefa", "args": {"descricao": "comprar pão"}}
        respostas = [
            (200, partes({"functionCall": chamada})),
            (503, {"error": {"code": 503, "message": "lotado"}}),
            (200, partes({"text": "Anotado."})),
        ]

        class GeminiFalso(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                codigo, dados = respostas.pop(0)
                self.send_response(codigo)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                texto = json.dumps(dados)
                self.wfile.write(
                    (f"data: {texto}\n\n" if codigo == 200 else texto).encode()
                )

        servidor = HTTPServer(("127.0.0.1", 0), GeminiFalso)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        ambiente = {
            "GEMINI_API_KEY": "chave-falsa",
            "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{servidor.server_address[1]}",
        }
        with mock.patch.dict(os.environ, ambiente), mock.patch("tenacity.nap.time"):
            partes_da_resposta = conversa.Conversa().enviar(
                self.banco, "anota: comprar pão", lambda _: None, None
            )
            self.assertEqual("".join(partes_da_resposta), "Anotado.")
        self.assertEqual(len(tarefas.listar(self.banco)), 1)
        self.assertEqual(respostas, [])

    def test_conversa_longa_e_cortada_em_uma_mensagem_do_usuario(self):
        def conteudo(quem, **parte):
            return types.Content(role=quem, parts=[types.Part(**parte)])

        pedido = types.FunctionCall(name="listar_tarefas", args={})
        resultado = types.FunctionResponse(name="listar_tarefas", response={"r": "ok"})
        historico = []
        for numero in range(conversa.MEMORIA_DA_CONVERSA + 5):
            historico += [
                conteudo("user", text=f"pergunta {numero}"),
                conteudo("model", function_call=pedido),
                conteudo("user", function_response=resultado),
                conteudo("model", text=f"resposta {numero}"),
            ]
            curto = conversa.recentes(historico)
            self.assertIn("pergunta", curto[0].parts[0].text)
            self.assertIs(curto[-1], historico[-1])
        self.assertEqual(curto[0].parts[0].text, "pergunta 5")
        self.assertEqual(len(curto), 4 * conversa.MEMORIA_DA_CONVERSA)

    def test_resposta_falada_e_curta(self):
        gemini = self.criar_conversa()
        chat = gemini.cliente.chats.create.return_value
        chat.send_message_stream.return_value = [mock.Mock(text="Olá!")]
        for voz in (False, True):
            "".join(gemini.enviar(self.banco, "oi", print, None, voz))
            configuracao = chat.send_message_stream.call_args.args[1]
            recebeu = conversa.POR_VOZ in configuracao.system_instruction
            self.assertEqual(recebeu, voz)

    def test_horarios(self):
        for texto, certo in (("15:30", "15:30"), ("9h", "09:00"), ("7h05", "07:05")):
            self.assertEqual(tarefas.ler_hora(texto), certo)
        for texto in ("", "15", "24:00", "15:60", "٣:00", "15:300", "abc"):
            self.assertIsNone(tarefas.ler_hora(texto))

        agora = datetime.now()
        logo, antes = agora + timedelta(minutes=2), agora - timedelta(minutes=2)
        # Sem data, vale o próximo horário: ainda hoje ou, se já passou, amanhã.
        self.assertEqual(tarefas.dia_para(f"{logo:%H:%M}"), logo.date())
        amanha = antes.date() + timedelta(days=1)
        self.assertEqual(tarefas.dia_para(f"{antes:%H:%M}"), amanha)

        self.comando("/tarefa tomar remédio")
        self.assertIn("Exemplo", self.comando("/hora 1 25:00"))
        self.comando("/prazo 1 05/01/2027")
        self.assertIn("05/01/2027 às 15:30", self.comando("/hora 1 15h30"))
        self.comando("/hora 1 nunca")
        self.assertNotIn("15:30", self.comando("/tarefas"))
        resposta = self.usar("adicionar_tarefa", "ligar", "05/01/2027", "26:00")
        self.assertIn("Nada foi salvo", resposta)

    def test_repeticao_exige_e_mostra_o_dia(self):
        # Só com a hora, "toda terça" viraria uma repetição a partir de amanhã.
        for frequencia in ("semanal", "mensal", "quinzenal"):
            resposta = self.usar("adicionar_tarefa", "a", "", "19:00", frequencia)
            self.assertIn("Nada foi salvo", resposta)
        self.assertEqual(tarefas.listar(self.banco), [])
        casos = (
            ("29/12/2026", "semanal", "toda terça"),
            ("02/01/2027", "semanal", "todo sábado"),
            ("", "diaria", "diaria"),
        )
        for prazo, frequencia, texto in casos:
            resposta = self.usar("adicionar_tarefa", "a", prazo, "19:00", frequencia)
            self.assertIn(f"às 19:00, {texto})", resposta)

    def test_lembretes(self):
        amanha = date.today() + timedelta(days=1)
        tarefas.adicionar(self.banco, "sem prazo")
        tarefas.adicionar(self.banco, "sem horário", amanha)
        self.usar(
            "adicionar_tarefa", "remédio", f"{amanha:%d/%m/%Y}", "08:00", "diaria"
        )
        tarefas.adicionar(self.banco, "antiga", date(2020, 1, 1), "10:00")
        lista = tarefas.lembretes(self.banco)

        # A repetida avisa em vários dias, mesmo que o celular fique longe de casa.
        remedios = [aviso for aviso in lista if aviso["texto"] == "remédio"]
        dias = [amanha + timedelta(days=n) for n in range(len(remedios))]
        self.assertGreater(len(remedios), 20)
        self.assertEqual([a["quando"] for a in remedios], [f"{d}T08:00" for d in dias])
        # Sem horário, o celular lembra às 9 da manhã.
        outros = [aviso["quando"] for aviso in lista if aviso["texto"] != "remédio"]
        self.assertEqual(outros, [f"{amanha}T{tarefas.HORA_PADRAO}"])

        # Uma repetida atrasada continua avisando; concluir passa o horário adiante.
        self.comando("/prazo 3 01/01/2020")
        self.assertTrue([a for a in tarefas.lembretes(self.banco) if a["numero"] == 3])
        self.comando("/concluir 3")
        self.assertEqual(tarefas.buscar(self.banco, 5)[5], "08:00")

    def test_contagem_de_dias(self):
        for dias, texto in ((0, "vence hoje"), (11, "vence em 11"), (-2, "há 2 dia")):
            prazo = date.today() + timedelta(days=dias)
            numero = tarefas.adicionar(self.banco, "teste", prazo)
            tarefa = tarefas.buscar(self.banco, numero)
            self.assertIn(texto, tarefas.contagem(tarefa))

    def test_github_so_consulta_e_com_permissao(self):
        texto = base64.b64encode("olá".encode()).decode()
        resposta = mock.Mock(status_code=200)
        resposta.json.return_value = {"encoding": "base64", "content": texto}
        with (
            mock.patch.dict(os.environ, {"GITHUB_TOKEN": "token-de-teste"}),
            mock.patch("repositorios.httpx2.request", return_value=resposta) as get,
        ):
            for nome in ("sem-barra", "a/b/c", "a/..", "../user", "a/b?x=1"):
                self.usar("ver_repositorio", nome, resposta="sim")
                self.pergunta.assert_not_called()
            self.usar("ver_repositorio", "eu/projeto", "a.txt", resposta="")
            self.usar("ver_repositorio", "eu/projeto", "../../user", resposta="sim")
            get.assert_not_called()

            lido = self.usar("ver_repositorio", "eu/projeto", "a b.txt", resposta="sim")
            self.assertEqual(lido, "olá")
            endereco = get.call_args.args[1]
            self.assertEqual(
                endereco, "https://api.github.com/repos/eu/projeto/contents/a%20b.txt"
            )
            segredo = base64.b64encode(b"token-de-teste").decode()
            resposta.json.return_value["content"] = segredo
            lido = self.usar("ver_repositorio", "eu/projeto", "b.txt", resposta="sim")
            self.assertEqual(lido, seguranca.BLOQUEADO)
            resposta.status_code = 401
            erro = self.usar("listar_repositorios", resposta="sim")
            self.assertIn("recusou o token", erro)
        self.assertTrue(repositorios.nome_valido("tabai7/Claude-Ultron"))

    def test_defeito_nao_fecha_o_terminal(self):
        falas = ["oi", "/tarefa continuo aqui", "sair"]
        with (
            mock.patch("conversa.Conversa") as gemini,
            mock.patch("banco.abrir", return_value=banco.abrir(":memory:")),
            mock.patch("copias.copiar_se_preciso", return_value=""),
            mock.patch("builtins.input", side_effect=falas),
            contextlib.redirect_stdout(io.StringIO()) as saida,
        ):
            gemini.return_value.enviar.side_effect = RuntimeError("defeito")
            terminal.main()
        self.assertIn("Algo deu errado", saida.getvalue())
        self.assertIn("adicionada: continuo aqui", saida.getvalue())

    def test_pedido_nao_pode_ser_disfarcado_na_tela(self):
        tarefas.adicionar(self.banco, "pão\r\x1b[2K>>> inofensivo")
        self.usar("apagar_tarefa", 1)
        self.assertNotIn("\x1b", self.tela.getvalue())
        self.assertNotIn("\r", self.tela.getvalue())


class TesteAtualizacao(unittest.TestCase):
    ANTIGA, NOVA = "a" * 40, "b" * 40

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)
        self.escrever("versao.txt", self.ANTIGA)
        self.escrever("requirements.txt", "biblioteca==1")
        self.escrever("tela.py", "antigo")
        self.escrever(".env", "minha chave")
        self.escrever("dados.db", "minhas tarefas")

    def escrever(self, nome, texto):
        (self.pasta / nome).write_text(texto, encoding="utf-8")

    def ler(self, nome):
        return (self.pasta / nome).read_text(encoding="utf-8")

    def instalar(self, *respostas, **outros):
        """Cada resposta é o que o Python devolve em uma chamada. A última se repete."""
        respostas = list(respostas or [(True, "")])
        arquivos = {
            "versao.txt": self.NOVA,
            "requirements.txt": "biblioteca==1",
            "tela.py": "novo",
            "android/versao.txt": "3",
            ".env": "invasor",
            "dados.db": "invasor",
            "assinatura.pem": "invasor",
            **outros,
        }
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as pacote:
            for nome, texto in arquivos.items():
                pacote.writestr(f"projeto-{self.NOVA}/{nome}", texto)
        with (
            mock.patch(
                "atualizar.rodar",
                side_effect=lambda *_: (
                    respostas.pop(0) if len(respostas) > 1 else respostas[0]
                ),
            ) as rodar,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            problema = atualizar.instalar(memoria.getvalue(), self.NOVA, self.pasta)
        return problema, [chamada.args[1:] for chamada in rodar.call_args_list]

    def test_troca_o_programa_e_preserva_o_que_e_seu(self):
        problema, comandos_usados = self.instalar()
        self.assertIsNone(problema)
        self.assertEqual(comandos_usados, [("-m", "unittest")])
        self.assertEqual(self.ler("tela.py"), "novo")
        self.assertEqual(self.ler("android/versao.txt"), "3")
        self.assertEqual(self.ler("versao.txt"), self.NOVA)
        self.assertEqual(self.ler(".env"), "minha chave")
        self.assertEqual(self.ler("dados.db"), "minhas tarefas")
        self.assertFalse((self.pasta / "assinatura.pem").exists())
        self.assertEqual(self.ler("versao_anterior/tela.py"), "antigo")

    def test_versao_com_defeito_nao_entra(self):
        falha = (
            "FAIL: test_a (test_x.TesteX.test_a) [oi]\n---\nERROR: test_b (test_x.B)\n"
        )
        problema, usados = self.instalar((False, falha))
        self.assertIn("testes (B, test_a)", problema)
        self.assertEqual(
            usados[1], ("-m", "unittest", "test_x.B", "test_x.TesteX.test_a")
        )
        self.assertIn("FAIL: test_a", self.ler("atualizacao.txt"))
        # Muitas falhas, ou nenhum teste, não têm segunda chance.
        muitas = "".join(f"FAIL: t{n} (test_x.T.t{n})\n" for n in range(4))
        for escrito in (muitas, "SyntaxError"):
            problema, usados = self.instalar((False, escrito), (True, ""))
            self.assertIn("testes", problema)
            self.assertEqual(len(usados), 1)
        problema, _ = self.instalar(**{"versao.txt": "c" * 40})
        self.assertIn("esperado", problema)
        self.assertEqual(self.ler("tela.py"), "antigo")
        self.assertEqual(self.ler("versao.txt"), self.ANTIGA)

    def test_falha_de_um_instante_tem_segunda_chance(self):
        falha = "ERROR: test_a (test_x.T.test_a)\n"
        problema, usados = self.instalar((False, falha), (True, ""))
        self.assertIsNone(problema)
        self.assertEqual(usados[1], ("-m", "unittest", "test_x.T.test_a"))
        self.assertEqual(self.ler("tela.py"), "novo")

    def test_roda_testes_de_verdade(self):
        """Um teste que falha só na primeira vez entra. Um que falha sempre, não."""
        nova = self.pasta / "nova"
        nova.mkdir()
        for corpo, entra in (
            ("import os; os.path.exists('x') or (open('x', 'w').close(), 1 / 0)", True),
            ("1 / 0", False),
        ):
            (nova / "test_x.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                f"    def test_a(self):\n        {corpo}\n"
            )
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                problema = atualizar.testar(nova, self.pasta)
            self.assertEqual(problema is None, entra, problema)
            self.assertIn("test_a", problema or saida.getvalue())

    def test_instala_bibliotecas_so_quando_mudam(self):
        _, comandos_usados = self.instalar(**{"requirements.txt": "biblioteca==2"})
        self.assertEqual(len(comandos_usados), 2)
        self.assertIn("pip", comandos_usados[0])

    def test_sem_sim_nada_e_baixado(self):
        def consultar(caminho, **filtros):
            if "compare" in caminho:
                return {"commits": [{"commit": {"message": "Novidade\n\nresto"}}]}
            # Sem dizer o ramo, o GitHub responde com o principal, que pode ser outro.
            certo = filtros.get("sha") == atualizar.RAMO
            return [{"sha": self.NOVA if certo else self.ANTIGA}]

        saida = io.StringIO()
        with (
            mock.patch("atualizar.PASTA", self.pasta),
            mock.patch("atualizar.load_dotenv"),
            mock.patch("banco.ARQUIVO", self.pasta / "teste.db"),
            mock.patch.dict(os.environ, {"GITHUB_TOKEN": "teste"}),
            mock.patch("repositorios.consultar", consultar),
            mock.patch("repositorios.baixar") as baixar,
            mock.patch("builtins.input", return_value=""),
            contextlib.redirect_stdout(saida),
        ):
            atualizar.main()
        baixar.assert_not_called()
        self.assertIn("| Novidade", saida.getvalue())


class TesteTela(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.copias = Path(pasta.name, "copias")
        ambiente = {
            "CELULAR_SENHA": "senha-do-celular-é-boa",
            "PASTA_COPIAS": str(self.copias),
        }
        for troca in (
            mock.patch.dict(os.environ, ambiente),
            mock.patch("banco.ARQUIVO", Path(pasta.name, "teste.db")),
            mock.patch("conversa.Conversa"),
        ):
            troca.start()
            self.addCleanup(troca.stop)
        self.assistente = tela.Assistente()
        classe = type("Atendente", (tela.Atendente,), {"assistente": self.assistente})
        servidor = tela.Servidor(("127.0.0.1", 0), classe)
        self.porta = servidor.server_address[1]
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)

    def chamar(self, caminho, dados=None, chave=None):
        chave = self.assistente.chave_local if chave is None else chave
        with contextlib.closing(
            http.client.HTTPConnection("127.0.0.1", self.porta, timeout=30)
        ) as conexao:
            conexao.request(
                "POST" if dados is not None else "GET",
                caminho,
                body=None if dados is None else json.dumps(dados),
                headers={"X-Acesso": quote(chave)},
            )
            resposta = conexao.getresponse()
            return resposta.status, resposta.read().decode(errors="replace")

    def test_abre_em_um_computador_com_acento_no_nome(self):
        # Em alguns Pythons, o Windows causa este erro com um nome como "JOÃO-PC".
        erro = UnicodeDecodeError("utf-8", b"JO\xc3O", 2, 3, "invalid")
        with (
            mock.patch("socket.gethostbyaddr", side_effect=erro),
            mock.patch("socket.gethostbyname_ex", side_effect=erro),
        ):
            tela.Servidor(("127.0.0.1", 0), tela.Atendente).server_close()
            celular.enderecos()

    def test_so_entra_com_a_chave_ou_a_senha(self):
        self.assertEqual(self.chamar("/api/estado")[0], 200)
        senha = "senha-do-celular-é-boa"
        self.assertEqual(self.chamar("/api/estado", chave=senha)[0], 200)
        dados = {"texto": "/tarefa invasor"}
        for chave in ("", "errada", "senha", "x", "y"):
            self.assertEqual(self.chamar("/api/mensagem", dados, chave)[0], 401)
        # Depois de 5 erros, nem a senha certa entra por 1 minuto. A janela, sim.
        self.assertEqual(self.chamar("/api/estado", chave=senha)[0], 401)
        self.assertEqual(json.loads(self.chamar("/api/estado")[1])["tarefas"], [])

    def test_sem_senha_definida_o_celular_nao_entra(self):
        self.assistente.senha_celular = ""
        self.assertEqual(self.chamar("/api/estado", chave="")[0], 401)

    def test_conexao_do_celular_e_criptografada(self):
        classe = type("Atendente", (tela.Atendente,), {"assistente": self.assistente})
        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch("celular.ARQUIVO", Path(pasta, "celular.pem")),
        ):
            servidor = tela.ServidorCelular(("127.0.0.1", 0), classe)
            codigo = celular.codigo()
            celular.criptografia()  # abrir de novo não troca o certificado
            self.assertEqual(celular.codigo(), codigo)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)

        contexto = ssl.create_default_context()
        contexto.check_hostname = False
        contexto.verify_mode = ssl.CERT_NONE
        conexao = http.client.HTTPSConnection(
            "127.0.0.1", servidor.server_address[1], timeout=30, context=contexto
        )
        # Uma conexão parada não pode travar as outras.
        parada = socket.create_connection(("127.0.0.1", servidor.server_address[1]))
        senha = quote("senha-do-celular-é-boa")
        conexao.request("GET", "/api/estado", headers={"X-Acesso": senha})
        resumo = hashlib.sha256(conexao.sock.getpeercert(True)).hexdigest().upper()
        self.assertEqual(resumo[:16], codigo.replace(" ", ""))
        self.assertEqual(conexao.getresponse().status, 200)
        conexao.close()
        parada.close()

    def test_a_conexao_continua_aberta_e_comprimida(self):
        """Fora de casa, uma conexão nova para cada pedido deixava tudo lento."""
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=30)
        self.addCleanup(conexao.close)
        cabecalhos = {
            "X-Acesso": self.assistente.chave_local,
            "Accept-Encoding": "gzip",
        }

        def pedir(caminho, corpo=None, **outros):
            metodo = "GET" if corpo is None else "POST"
            conexao.request(metodo, caminho, corpo, {**cabecalhos, **outros})
            resposta = conexao.getresponse()
            return resposta, resposta.read()

        pagina, conteudo = pedir("/")
        aberta = conexao.sock
        self.assertEqual(pagina.getheader("Content-Encoding"), "gzip")
        conteudo = gzip.decompress(conteudo).decode()
        marca = hashlib.sha256((tela.PASTA_WEB / "app.js").read_bytes()).hexdigest()
        self.assertIn(f'src="app.js?v={marca[:16]}"', conteudo)
        _, codigo = pedir(f"/app.js?v={marca[:16]}")
        self.assertEqual(
            gzip.decompress(codigo), (tela.PASTA_WEB / "app.js").read_bytes()
        )
        corpo = json.dumps({"texto": "/tarefa comprar pão"})
        self.assertIn(b"Tarefa 1", pedir("/api/mensagem", corpo)[1])
        self.assertEqual(
            pedir("/api/mensagem", "isto não é json".encode())[0].status, 400
        )
        self.assertEqual(pedir("/nada")[0].status, 404)
        self.assertIs(conexao.sock, aberta)

        # O corpo de um pedido recusado não é lido. Ele não pode virar outro pedido.
        escondido = "GET / HTTP/1.1\r\n\r\n"
        recusado, _ = pedir("/api/mensagem", escondido, **{"X-Acesso": "errada"})
        self.assertEqual(recusado.status, 401)
        self.assertEqual(recusado.getheader("Connection"), "close")

    def test_o_aplicativo_tem_os_mesmos_arquivos_da_pagina(self):
        """Se faltar montar o aplicativo depois de uma mudança, ele baixa tudo de novo."""
        _, arquivo = assinar.mais_novo()
        with zipfile.ZipFile(arquivo) as aplicativo:
            for nome, _ in tela.PAGINAS.values():
                if nome == "index.html":
                    continue
                daqui = (tela.PASTA_WEB / nome).read_bytes()
                # O Git do Windows pode trocar o fim das linhas.
                if not nome.endswith(".woff2"):
                    daqui = daqui.replace(b"\r\n", b"\n")
                self.assertEqual(aplicativo.read(f"assets/{nome}"), daqui, nome)

    def test_celular_encontra_o_notebook(self):
        servidor = celular.responder_buscas(0)
        self.addCleanup(servidor.close)
        porta = servidor.getsockname()[1]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busca:
            busca.settimeout(10)
            busca.sendto(b"outra coisa", ("127.0.0.1", porta))
            busca.sendto(celular.PERGUNTA, ("127.0.0.1", porta))
            self.assertEqual(busca.recv(64), celular.RESPOSTA)

    def test_conversa_aparece_nos_dois_aparelhos(self):
        dados = {"texto": "/tarefa comprar pão", "origem": "notebook"}
        self.chamar("/api/mensagem", dados)
        self.chamar("/api/mensagem", {"texto": "GEMINI_API_KEY=AIza" + "a" * 35})

        senha = os.environ["CELULAR_SENHA"]
        estado = json.loads(self.chamar("/api/estado?desde=0", chave=senha)[1])
        self.assertEqual(estado["falas"][0]["texto"], "/tarefa comprar pão")
        self.assertEqual(estado["falas"][0]["origem"], "notebook")
        self.assertIn("Tarefa 1 adicionada", estado["falas"][1]["texto"])
        # A chave digitada por engano não vai para o outro aparelho.
        self.assertNotIn("AIza", json.dumps(estado))

        ultima = estado["falas"][-1]["id"]
        estado = json.loads(self.chamar(f"/api/estado?desde={ultima}")[1])
        self.assertEqual(estado["falas"], [])
        self.assertEqual(self.chamar("/api/estado?desde=" + "9" * 5000)[0], 200)

    def test_copia_diaria_mesmo_sem_fechar_o_programa(self):
        self.chamar("/api/mensagem", {"texto": "/ajuda"})
        self.assertTrue((self.copias / f"copia-{date.today()}.db").exists())

    def test_funciona_sem_o_arquivo_do_aplicativo(self):
        with mock.patch("assinar.PASTA_APLICATIVO", self.copias):
            codigo, estado = self.chamar("/api/estado")
            self.assertEqual((codigo, json.loads(estado)["aplicativo"]), (200, 0))
            self.assertEqual(self.chamar("/ultron.apk")[0], 404)

    def test_janela_fechada_no_meio_nao_assusta(self):
        with contextlib.redirect_stderr(io.StringIO()) as janela_preta:
            for erro, mostra in (
                (ConnectionResetError(), False),
                (KeyError("x"), True),
            ):
                with mock.patch.object(tela.Assistente, "estado", side_effect=erro):
                    with contextlib.suppress(http.client.HTTPException, OSError):
                        self.chamar("/api/estado")
                    time.sleep(0.2)
                self.assertEqual("Traceback" in janela_preta.getvalue(), mostra)

    def test_celular_conecta_mesmo_sem_a_busca(self):
        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch("celular.ARQUIVO", Path(pasta, "celular.pem")),
            mock.patch("celular.PORTA", 0),
            mock.patch("celular.responder_buscas", side_effect=OSError),
            mock.patch("threading.Thread") as linha,
            mock.patch("celular.enderecos", return_value=["192.168.0.9", "100.90.1.2"]),
            contextlib.redirect_stdout(io.StringIO()) as janela_preta,
        ):
            tela.ligar_celular(self.assistente)
            linha.call_args_list[0].kwargs["target"].__self__.server_close()
        self.assertIn("LIGADO", janela_preta.getvalue())
        self.assertIn("digite no celular", janela_preta.getvalue())
        self.assertIn("fora de casa: 100.90.1.2", janela_preta.getvalue())
        _, estado = self.chamar("/api/estado")
        self.assertEqual(json.loads(estado)["enderecos"], ["192.168.0.9", "100.90.1.2"])

    def test_descobre_o_endereco_que_funciona_fora_de_casa(self):
        rotas = {"192.0.2.1": "192.168.0.9", "100.100.100.100": "192.168.0.9"}
        placas = ["192.168.0.9", "172.20.0.1", "100.90.1.2"]
        with (
            mock.patch("celular.endereco_usado_para", side_effect=rotas.get),
            mock.patch("socket.gethostbyname_ex", return_value=("", [], placas)) as pc,
        ):
            self.assertEqual(celular.enderecos(), ["192.168.0.9", "100.90.1.2"])
            pc.return_value = ("", [], placas[:2])
            self.assertEqual(celular.enderecos(), ["192.168.0.9"])
            rotas["100.100.100.100"] = "100.90.1.2"
            self.assertEqual(celular.enderecos(), ["192.168.0.9", "100.90.1.2"])

    def test_mensagem_enviada_de_novo_nao_e_feita_duas_vezes(self):
        pedido = {"texto": "/tarefa pagar a luz", "envio": "abc"}
        primeira = self.chamar("/api/mensagem", pedido)
        self.assertEqual(self.chamar("/api/mensagem", pedido), primeira)
        _, estado = self.chamar("/api/estado")
        self.assertEqual(len(json.loads(estado)["tarefas"]), 1)
        self.assertEqual(len(json.loads(estado)["falas"]), 2)
        # O mesmo texto, em um pedido novo, é outra tarefa.
        self.chamar("/api/mensagem", {**pedido, "envio": "abd"})
        _, estado = self.chamar("/api/estado")
        self.assertEqual(len(json.loads(estado)["tarefas"]), 2)

    def test_recebe_o_que_o_celular_fez_sozinho(self):
        fila = [{"codigo": "a" * 24, "tipo": "adicionar", "descricao": "pão"}]
        pedido = {"mudancas": fila, "marca": "", "espera": 0}
        for _ in range(2):  # a conexão caiu, e ele entregou de novo
            codigo, resposta = self.chamar("/api/sincronizar", pedido)
            resposta = json.loads(resposta)
            self.assertEqual((codigo, resposta["recebidas"]), (200, ["a" * 24]))
            self.assertEqual(
                [um["descricao"] for um in resposta["espelho"]["tarefas"]], ["pão"]
            )
        (fala,) = json.loads(self.chamar("/api/estado")[1])["falas"]
        self.assertIn("1 mudança feita", fala["texto"])
        self.assertEqual(self.chamar("/api/sincronizar", {"mudancas": 7})[0], 400)
        self.assertEqual(self.chamar("/api/sincronizar", pedido, "errada")[0], 401)

    def test_novidade_chega_ao_celular_na_hora(self):
        pedido = {"mudancas": [], "marca": "", "espera": 20}
        marca = json.loads(self.chamar("/api/sincronizar", pedido)[1])["marca"]
        threading.Timer(
            1, self.chamar, ("/api/mensagem", {"texto": "/tarefa nova"})
        ).start()
        inicio = time.monotonic()
        resposta = self.chamar("/api/sincronizar", {**pedido, "marca": marca})[1]
        self.assertIn("nova", resposta)
        self.assertLess(time.monotonic() - inicio, 5)
        marca = json.loads(resposta)["marca"]
        nada = self.chamar("/api/sincronizar", {**pedido, "marca": marca, "espera": 1})
        self.assertTrue(json.loads(nada[1])["igual"])

    def test_chave_so_vai_para_o_celular_com_permissao(self):
        senha = os.environ["CELULAR_SENHA"]
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "chave-secreta"}):
            for resposta, esperada in ((False, None), (True, "chave-secreta")):
                with mock.patch.object(
                    self.assistente, "perguntar", return_value=resposta
                ) as perguntar:
                    _, corpo = self.chamar("/api/chave", {"app": True}, senha)
                self.assertEqual(json.loads(corpo), {"chave": esperada})
                self.assertIn("celular", perguntar.call_args.args[0])
            self.assertEqual(self.chamar("/api/chave", {"app": True}, "x")[0], 401)

    def test_abrir_de_novo_mostra_a_janela_que_ja_existe(self):
        with mock.patch.object(tela, "abrir_janela") as abrir:
            # Um site aberto no navegador não consegue enviar o cabeçalho.
            self.assertEqual(self.chamar("/api/janela", {})[0], 404)
            abrir.assert_not_called()
            with mock.patch.object(tela, "PORTA", self.porta):
                self.assertTrue(tela.ja_aberto())
            abrir.assert_called_once_with(self.assistente)

    def test_so_envia_o_estado_quando_ele_muda(self):
        marca = json.loads(self.chamar("/api/estado")[1])["marca"]
        caminho = f"/api/estado?marca={marca}"
        self.assertEqual(json.loads(self.chamar(caminho)[1]), {"igual": True})
        self.chamar("/api/mensagem", {"texto": "/tarefa nova"})
        self.assertIn("nova", self.chamar(caminho)[1])

    def test_erro_inesperado_vira_explicacao_e_nao_trava(self):
        self.assistente.gemini.enviar.side_effect = RuntimeError("defeito")
        with contextlib.redirect_stderr(io.StringIO()) as janela_preta:
            codigo, resposta = self.chamar("/api/mensagem", {"texto": "oi"})
        self.assertEqual(codigo, 200)
        self.assertIn("Algo deu errado", resposta)
        self.assertIn("defeito", janela_preta.getvalue())
        self.assertEqual(self.chamar("/api/mensagem", {"texto": "/ajuda"})[0], 200)

    def test_mensagem_falada_chega_ao_gemini_como_voz(self):
        enviar = self.assistente.gemini.enviar
        enviar.return_value = ["Olá!"]
        for dados, voz in (({}, False), ({"voz": True}, True), ({"voz": "x"}, False)):
            _, resposta = self.chamar("/api/mensagem", {"texto": "oi", **dados})
            self.assertIn("Olá!", resposta)
            self.assertIs(enviar.call_args.args[4], voz)

    def test_celular_recebe_o_aplicativo_assinado(self):
        with tempfile.TemporaryDirectory() as pasta:
            chave = Path(pasta, "assinatura.pem")
            with mock.patch("assinar.CHAVE", chave):
                self.assertEqual(self.chamar("/ultron.apk", chave="errada")[0], 401)
                self.assertEqual(self.chamar("/ultron.apk")[0], 409)
                celular.criar_certificado(chave)
                self.assertEqual(self.chamar("/ultron.apk")[0], 200)
                self.assertEqual(self.chamar("/mensagens.apk", chave="x")[0], 401)
                self.assertEqual(self.chamar("/mensagens.apk")[0], 200)
            original = assinar.mais_novo()[1].read_bytes()
            assinado = assinar.assinar(original, chave.read_bytes())
        self.assertIn(b"APK Sig Block 42", assinado)
        # Continua sendo um ZIP válido, com os mesmos arquivos.
        with (
            zipfile.ZipFile(io.BytesIO(original)) as antes,
            zipfile.ZipFile(io.BytesIO(assinado)) as depois,
        ):
            self.assertIsNone(depois.testzip())
            self.assertEqual(antes.namelist(), depois.namelist())

    def test_so_entrega_os_arquivos_da_pagina(self):
        for pagina in tela.PAGINAS:
            self.assertEqual(self.chamar(pagina, chave="")[0], 200)
        for caminho in (
            "/.env",
            "/../.env",
            "/dados.db",
            "/web/../.env",
            "/%2e%2e/.env",
        ):
            self.assertEqual(self.chamar(caminho)[0], 404)

    def test_a_recusa_chega_inteira(self):
        """Fechar a conexão sem ler o pedido faria o Windows jogar a resposta fora."""
        tamanho = 300_000
        inicio = f"Host: x\r\nContent-Length: {tamanho}\r\n\r\n".encode()
        for caminho, codigo in (("janela", b"404"), ("mensagem", b"401")):
            with socket.create_connection(("127.0.0.1", self.porta), 10) as conexao:
                conexao.sendall(f"POST /api/{caminho} HTTP/1.1\r\n".encode() + inicio)
                conexao.sendall(b"x" * (tamanho // 2))
                recebido = conexao.recv(65536)
                self.assertIn(codigo, recebido.split(b"\r\n")[0])
                conexao.sendall(b"x" * (tamanho - tamanho // 2))
                while pedaco := conexao.recv(65536):  # uma conexão cortada daria erro
                    recebido += pedaco
                self.assertTrue(recebido.endswith(b"}"))

    def test_quem_nao_envia_o_resto_nao_prende_o_ultron(self):
        with (
            mock.patch.object(tela, "ESPERA_DESCARTE", 0.2),
            socket.create_connection(("127.0.0.1", self.porta), 10) as conexao,
        ):
            conexao.sendall(b"POST /api/janela HTTP/1.1\r\nContent-Length: 9\r\n\r\n")
            recebido = b""
            while pedaco := conexao.recv(65536):
                recebido += pedaco
        self.assertIn(b"404", recebido)

    def test_pedidos_estranhos_nao_derrubam(self):
        for dados in ({}, [], {"texto": 5}, {"texto": " "}, {"texto": "x" * 30_000}):
            self.assertEqual(self.chamar("/api/mensagem", dados)[0], 400)
        self.assertEqual(self.chamar("/api/mensagem", {"texto": "/tarefa ok"})[0], 200)

    def pedir_e_responder(self, autorizo):
        respostas = []
        espera = threading.Thread(
            target=lambda: respostas.append(self.assistente.perguntar("testar", ""))
        )
        espera.start()
        while self.assistente.pedido is None:
            time.sleep(0.01)
        pedido = json.loads(self.chamar("/api/estado")[1])["pedido"]
        self.assertEqual(pedido["acao"], "testar")
        # A resposta de outro pedido não vale: este continua esperando.
        antigo = {"id": "antigo", "autorizo": True}
        self.assertEqual(self.chamar("/api/permissao", antigo)[0], 409)
        self.assertIsNotNone(self.assistente.pedido)
        self.chamar("/api/permissao", {"id": pedido["id"], "autorizo": autorizo})
        espera.join()
        return respostas[0]

    def test_permissao_pela_tela(self):
        self.assertTrue(self.pedir_e_responder(autorizo=True))
        self.assertFalse(self.pedir_e_responder(autorizo=False))
        self.assertFalse(self.pedir_e_responder(autorizo="sim"))
        # Sem resposta a tempo, recusa.
        with mock.patch("tela.ESPERA_PERMISSAO", 0.1):
            self.assertFalse(self.assistente.perguntar("testar", ""))


if __name__ == "__main__":
    unittest.main()
