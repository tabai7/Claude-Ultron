"""Testes da otimização: o que pode sair, o que é importante e o que nunca é tocado."""

import contextlib
import os
import struct
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import automacoes
import desempenho
import lixeira
import notebook
import otimizacao
import pastas
import resumo
import sem_barra
import vigia
from test_sozinho import Pasta

MB = 1_000_000
DIA = 24 * 3600


class Casa(Pasta):
    """Uma casa de mentira. Nenhum teste olha nem muda os arquivos de verdade."""

    def setUp(self):
        super().setUp()
        self.nomes = {}
        for nome, codigos in otimizacao.PASTAS_PESSOAIS.items():
            self.nomes[codigos] = self.pasta / nome
            (self.pasta / nome).mkdir()
        self.temp = self.pasta / "Temp"
        self.temp.mkdir()
        self.lixo, self.enviados = [], []
        self.trocar(pastas, "achar", self.nomes.get)
        self.trocar(otimizacao, "pasta_temporaria", lambda: self.temp)
        self.trocar(
            desempenho,
            "partida",
            lambda: [desempenho.Entrada("j", "Jogo", False, True)],
        )
        self.trocar(lixeira, "listar", lambda desde=0: self.lixo)
        self.trocar(lixeira, "funciona", lambda: True)
        self.trocar(lixeira, "chegou", lambda *_: True)
        self.trocar(lixeira, "guardar", self.guardar)
        # A data de chegada não pode ser mudada: quem anda é o relógio.
        agora = time.time() + 60 * DIA
        self.trocar(
            otimizacao,
            "time",
            mock.Mock(time=lambda: agora, monotonic=time.monotonic),
        )

    def guardar(self, caminho):
        self.enviados.append(caminho.name)
        caminho.unlink()
        return True

    def criar(self, nome, letra="a", tamanho=2 * MB):
        """Cria um arquivo que, no relógio de mentira, já tem 60 dias."""
        caminho = self.pasta / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(letra.encode() * tamanho)
        return caminho

    def recente(self, caminho):
        futuro = time.time() + 60 * DIA
        os.utime(caminho, (futuro, futuro))

    def otimizar(self, *respostas):
        respostas = iter(respostas)

        def perguntar(acao, detalhes):
            self.pedidos.append((acao, detalhes))
            return next(respostas, False)

        return otimizacao.otimizar(self.banco, perguntar)

    def arquivos(self):
        return {
            str(um.relative_to(self.pasta)).replace("\\", "/")
            for um in self.pasta.rglob("*")
            if um.is_file()
        }


class TesteAvaliar(Casa):
    def test_so_iguais_de_verdade_sao_repetidos(self):
        self.criar("Documentos/contrato.pdf")
        self.criar("Downloads/contrato (1).pdf")
        # Mesmo tamanho e mesmas pontas, mas com o meio diferente.
        quase = bytearray(b"a" * 2 * MB)
        quase[MB] = 0
        (self.pasta / "Downloads/quase.pdf").write_bytes(quase)
        self.criar("Downloads/pequeno.pdf", tamanho=1000)
        self.criar("Downloads/pequeno2.pdf", tamanho=1000)
        achados = otimizacao.avaliar().repetidos
        self.assertEqual(
            [(um[1].name, um[2].name) for um in achados],
            [("contrato (1).pdf", "contrato.pdf")],
        )

    def test_fora_de_downloads_ele_so_conta(self):
        self.criar("Imagens/festa.jpg")
        self.criar("Imagens/copia/festa.jpg")
        self.criar("Downloads/projeto/dados.dll", "b")
        self.criar("Downloads/projeto2/dados.dll", "b")
        avaliacao = otimizacao.avaliar()
        self.assertEqual(avaliacao.repetidos, [])
        self.assertEqual(len(avaliacao.repetidos_fora), 1)
        self.assertIn("só você decide", otimizacao.contar(avaliacao))
        self.otimizar(True, True, True, True, True)
        self.assertEqual(self.enviados, [])

    def test_o_que_esta_no_onedrive_nao_sai(self):
        self.criar("Documentos/a.pdf")
        self.criar("Downloads/a.pdf")
        self.criar("Downloads/velho.exe", "b")
        with mock.patch.dict(os.environ, {"OneDrive": str(self.pasta)}):
            avaliacao = otimizacao.avaliar()
        self.assertEqual((avaliacao.repetidos, avaliacao.instaladores), ([], []))
        self.assertEqual(len(avaliacao.repetidos_fora), 1)

    def test_nao_segue_atalhos_nem_pastas_escondidas(self):
        fora = self.pasta / "fora"
        self.criar("fora/segredo.pdf")
        self.criar("Documentos/.git/x.pdf")
        self.criar("Documentos/node_modules/x.pdf")
        with contextlib.suppress(OSError):
            (self.pasta / "Documentos/atalho").symlink_to(fora, True)
        self.assertEqual(otimizacao.avaliar().quantos, 0)

    def test_um_arquivo_com_dois_nomes_nao_e_repetido(self):
        os.link(self.criar("Downloads/a.pdf"), self.pasta / "Downloads/b.pdf")
        self.assertEqual(otimizacao.avaliar().repetidos, [])

    def test_instaladores(self):
        self.criar("Downloads/jogo.exe", "a")
        self.criar("Downloads/Instaladores/app.msi", "b")
        self.criar("Downloads/portatil/app.exe", "c")
        self.recente(self.criar("Downloads/novo.exe", "d"))
        achados = {um[1].name for um in otimizacao.avaliar().instaladores}
        self.assertEqual(achados, {"jogo.exe", "app.msi"})

    def test_sem_tempo_ele_avisa(self):
        self.criar("Downloads/a.pdf")
        self.criar("Downloads/b.pdf")
        avaliacao = otimizacao.avaliar(-1)
        self.assertFalse(avaliacao.terminou)
        self.assertEqual(avaliacao.repetidos, [])
        self.assertIn("não deu tempo", otimizacao.contar(avaliacao))

    def test_relatorio_nao_muda_nada(self):
        self.criar("Downloads/a.pdf")
        self.criar("Downloads/b.pdf")
        self.criar("Temp/x/sobra.dat")
        antes = self.arquivos()
        for frase in ("armazenamento", "/armazenamento", "/otimizar"):
            texto = (
                self.comando(frase)
                if frase.startswith("/")
                else self.dizer(frase, autoriza=False)
            )
            self.assertIn("ARQUIVOS IMPORTANTES", texto)
            self.assertIn("Jogo", texto)
        self.assertEqual(self.arquivos(), antes)
        self.assertEqual(self.pedidos, [])


class TesteTemporarios(Casa):
    def test_so_a_sobra_antiga_sai(self):
        self.criar("Temp/velho/a.dat")
        self.criar("Temp/velho/licenca.txt")
        self.criar("Temp/solto.tmp", tamanho=MB)
        self.criar("Temp/em_uso/antigo.dat")
        self.recente(self.criar("Temp/em_uso/log.txt"))
        self.criar("Temp/anexo/trabalho.docx")
        self.criar("Temp/foto.jpg")
        self.criar("Temp/registro.txt")
        fora = self.criar("fora/meu.dat")
        with contextlib.suppress(OSError):
            (self.temp / "atalho").symlink_to(fora.parent, True)
        texto, curto = otimizacao.semanal()
        restam = {um for um in self.arquivos() if um.startswith("Temp/")}
        restam = {um for um in restam if not um.startswith("Temp/atalho")}
        self.assertEqual(
            restam,
            {
                "Temp/em_uso/antigo.dat",
                "Temp/em_uso/log.txt",
                "Temp/anexo/trabalho.docx",
                "Temp/foto.jpg",
                "Temp/registro.txt",
            },
        )
        self.assertTrue(fora.exists())
        self.assertIn("trabalho.docx", texto)
        self.assertIn("foto.jpg", texto)
        self.assertNotIn("registro.txt", texto)
        self.assertIn("Liberei 5 MB", curto)
        self.assertIn("arquivos importantes", curto)

    def test_o_que_esta_aberto_fica(self):
        self.criar("Temp/velho/a.dat")
        with mock.patch.object(Path, "rename", side_effect=PermissionError):
            otimizacao.semanal()
        self.assertIn("Temp/velho/a.dat", self.arquivos())

    def test_a_semanal_nao_mexe_no_resto(self):
        self.criar("Documentos/a.pdf")
        self.criar("Downloads/a.pdf")
        self.criar("Downloads/velho.exe", "b")
        antes = self.arquivos()
        texto, curto = otimizacao.semanal()
        self.assertEqual(self.arquivos(), antes)
        self.assertEqual(self.enviados, [])
        self.assertIn("com a sua autorização", curto)
        self.assertIn("otimizar notebook", texto)


class TesteOtimizar(Casa):
    def preencher(self):
        self.criar("Documentos/a.pdf")
        self.criar("Downloads/a (1).pdf")
        self.criar("Downloads/velho.exe", "b")
        self.criar("Temp/sobra.dat", "c")
        velho = time.time()
        comum, meu = self.pasta / "$I1", self.pasta / "$I2"
        for ficha in (comum, meu):
            ficha.write_bytes(b"x")
            lixeira.conteudo(ficha).write_bytes(b"x")
        self.lixo = [
            (comum, MB, velho, Path("C:/jogo.tmp")),
            (meu, MB, velho, Path("C:/fotos/bebe.jpg")),
            (meu, MB, velho + 50 * DIA, Path("C:/recente.jpg")),
        ]

    def test_recusar_tudo_nao_muda_nada(self):
        self.preencher()
        antes = self.arquivos()
        texto = self.otimizar()
        self.assertEqual(self.arquivos(), antes)
        self.assertEqual(self.enviados, [])
        self.assertEqual(len(self.pedidos), 5)
        self.assertIn("Nada foi apagado", texto)

    def test_cada_sim_vale_so_para_a_lista_dele(self):
        self.preencher()
        self.otimizar(False, False, False, True, False)
        self.assertEqual(self.enviados, ["a (1).pdf"])
        self.assertIn("Fica: ", self.pedidos[3][1])
        self.assertIn("IMPORTANTE", self.pedidos[3][1])
        self.assertIn("Temp/sobra.dat", self.arquivos())

    def test_o_importante_da_lixeira_tem_a_propria_pergunta(self):
        self.preencher()
        self.otimizar(False, True, False)
        self.assertNotIn("bebe", self.pedidos[1][1])
        self.assertIn("bebe.jpg", self.pedidos[2][1])
        self.assertIn("IMPORTANTES", self.pedidos[2][0])
        self.assertNotIn("recente.jpg", self.pedidos[2][1])
        self.assertNotIn("$R1", self.arquivos())
        self.assertIn("$R2", self.arquivos())

    def test_confere_de_novo_antes_de_tirar(self):
        original = self.criar("Documentos/a.pdf")
        self.criar("Downloads/a.pdf")

        def perguntar(*_):
            original.unlink()  # sumiu enquanto você decidia
            return True

        otimizacao.otimizar(self.banco, perguntar)
        self.assertEqual(self.enviados, [])

    def test_para_se_a_lixeira_nao_guardou(self):
        for n in range(3):
            self.criar(f"Downloads/velho{n}.exe", str(n))
        with mock.patch.object(lixeira, "chegou", lambda *_: False):
            self.otimizar(True)
        self.assertEqual(len(self.enviados), 1)

    def test_so_sai_o_que_apareceu_na_lista(self):
        self.trocar(otimizacao, "POR_VEZ", 2)
        for n in range(4):
            self.criar(f"Downloads/velho{n}.exe", str(n))
        self.otimizar(True)
        self.assertEqual(len(self.enviados), 2)
        for nome in self.enviados:
            self.assertIn(nome, self.pedidos[0][1])

    def test_pela_conversa(self):
        self.criar("Downloads/velho.exe")
        self.dizer("Ultron, otimizar o notebook")
        self.assertEqual(self.enviados, ["velho.exe"])
        self.criar("Downloads/secreto.exe")
        self.assertNotIn("secreto", self.usar("otimizar_notebook"))
        self.autoriza = False
        self.usar("otimizar_notebook")
        self.assertIn("avaliar", self.pedidos[-1][0])
        self.assertIsNone(sem_barra.achar(self.banco, "otimizar meu dia"))


class TesteSemana(Casa):
    def test_uma_vez_por_semana_com_ninguem_usando(self):
        falas, parado = [], [0]
        self.trocar(notebook, "parado", lambda: parado[0])
        olheiro = vigia.Vigia(falas.append)
        feitas = []
        self.trocar(vigia.threading, "Thread", self.na_hora)
        self.trocar(
            otimizacao, "semanal", lambda: feitas.append(1) or ("Relatório", "Curto")
        )
        agora = datetime.combine(date.today(), datetime.min.time())

        def olhar(dias):
            olheiro.ver_se_otimiza(self.banco, agora + timedelta(days=dias))
            return len(feitas)

        parado[0] = 900
        self.assertEqual(olhar(0), 0)  # desligada
        automacoes.ligar(self.banco, "otimização")
        parado[0] = 0
        self.assertEqual(olhar(0), 0)  # você está usando
        parado[0] = 900
        self.assertEqual([olhar(0), olhar(0), olhar(6)], [1, 1, 1])
        parado[0] = 0
        self.assertEqual([olhar(7), olhar(8), olhar(9)], [1, 2, 2])
        self.assertEqual(falas[0]["texto"], "Relatório")
        titulo = "SELECT titulo, texto FROM alertas"
        self.assertEqual(
            self.banco.execute(titulo).fetchone(), ("Otimização da semana", "Curto")
        )

    @staticmethod
    def na_hora(target, daemon):
        return mock.Mock(start=target)

    def test_liga_com_ou_sem_acento(self):
        for frase in ("ligar otimização", "ligar a otimizacao semanal"):
            automacoes.ligar(self.banco, "otimização", sim=False)
            self.dizer(frase)
            self.assertTrue(resumo.automacao(self.banco, "otimização"), frase)


class TesteLixeira(Pasta):
    def test_tenta_de_novo_se_a_ficha_estiver_presa(self):
        origem = Path("C:/a.exe")
        dados = struct.pack("<qqqi", 2, 5, 0, 9) + (str(origem) + "\0").encode(
            "utf-16-le"
        )
        (self.pasta / "$Ix.exe").write_bytes(dados)
        (self.pasta / "$Rx.exe").write_bytes(b"x" * 5)
        self.trocar(lixeira, "pasta", lambda: self.pasta)
        self.trocar(lixeira, "ESPERA", 0)
        presa = [PermissionError, PermissionError, dados]
        with mock.patch.object(Path, "read_bytes", side_effect=presa):
            self.assertEqual([um[3] for um in lixeira.listar()], [origem])
        self.assertTrue(lixeira.chegou(origem, 0))
        self.assertFalse(lixeira.chegou(Path("C:/b.exe"), 0))
        self.assertTrue(lixeira.apagar(self.pasta / "$Ix.exe"))
        self.assertEqual(list(self.pasta.iterdir()), [])

    def test_le_a_ficha(self):
        origem = "C:\\Users\\Ana\\férias.jpg"
        quando = int((1_800_000_000 + lixeira.ANO_1601) * 10_000_000)
        nova = struct.pack("<qqqi", 2, 77, quando, len(origem) + 1)
        nova += (origem + "\0").encode("utf-16-le")
        velha = struct.pack("<qqq", 1, 77, quando) + origem.encode("utf-16-le").ljust(
            520, b"\0"
        )
        for dados in (nova, velha):
            self.assertEqual(
                lixeira.ler_ficha(dados), (77, 1_800_000_000, Path(origem))
            )


if __name__ == "__main__":
    unittest.main()
