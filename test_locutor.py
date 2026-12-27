"""Testes da voz do Ultron, com um Windows de mentira."""

import array
import base64
import io
import math
import shutil
import subprocess
import tempfile
import unittest
import wave
from contextlib import closing
from pathlib import Path
from unittest import mock

import banco
import locutor

JAVA = Path(__file__).with_name("android") / "codigo/app/ultron/Metal.java"
VOZES = "id-maria|Microsoft Maria\nid-daniel|Microsoft Daniel"
PROVA = """
package app.ultron;
import java.nio.file.*;
class Prova {
    public static void main(String[] dados) throws Exception {
        Metal som = Metal.abrir(Files.readAllBytes(Path.of(dados[0]))).aplicar();
        StringBuilder texto = new StringBuilder().append(som.ritmo);
        for (short ponto : som.pontos) texto.append(' ').append(ponto);
        Files.writeString(Path.of(dados[1]), texto);
        for (String um : Metal.dividir(Files.readString(Path.of(dados[2])))) {
            System.out.write((um.replace("\\n", "|") + "\\n").getBytes("UTF-8"));
        }
    }
}
"""


def montar_wav(pontos, ritmo=16000, canais=1):
    saida = io.BytesIO()
    with wave.open(saida, "wb") as arquivo:
        arquivo.setnchannels(canais)
        arquivo.setsampwidth(2)
        arquivo.setframerate(ritmo)
        arquivo.writeframes(array.array("h", pontos).tobytes())
    return saida.getvalue()


def ler_wav(som):
    with wave.open(io.BytesIO(som)) as arquivo:
        pontos = array.array("h", arquivo.readframes(arquivo.getnframes()))
        return arquivo.getframerate(), list(pontos)


APITO = [round(20000 * math.sin(i / 9) * math.sin(i / 700)) for i in range(16000)]
SOM = montar_wav(APITO)
TEXTO = (
    "Bom dia! Hoje: 15:00 dentista; comprar café.\n\nE agora... "
    + "palavra " * 70
    + "fim?"
)


class WindowsFalso:
    """Faz o papel do programa do Windows: anota os pedidos e devolve um apito."""

    def __init__(self, respostas=(SOM,), vozes=VOZES):
        self.stdout = [self.linha(vozes.encode()), *map(self.linha, respostas)]
        self.stdout = iter(self.stdout)
        self.stdin = mock.Mock()
        self.encerrado = False

    def linha(self, dados):
        return b"ULTRON " + base64.b64encode(dados) + b"\r\n"

    def poll(self):
        return 1 if self.encerrado else None

    def kill(self):
        self.encerrado = True

    def communicate(self):
        pass

    def pedido(self):
        linha = self.stdin.write.call_args.args[0]
        return [base64.b64decode(um).decode() for um in linha.split()]


class TesteSom(unittest.TestCase):
    def test_fica_mais_grave_e_nao_estoura(self):
        ritmo, pontos = ler_wav(locutor.metalizar(montar_wav([32767, -32768] * 4000)))
        self.assertEqual(ritmo, 14720)
        self.assertLessEqual(max(map(abs, pontos)), locutor.TETO)
        # O som do "tubo" continua um pouco depois do fim.
        self.assertGreater(len(pontos), 8000)

    def test_sons_estranhos(self):
        self.assertEqual(set(ler_wav(locutor.metalizar(montar_wav([0] * 100)))[1]), {0})
        locutor.metalizar(montar_wav([]))
        with self.assertRaises(locutor.SemVoz):
            locutor.metalizar(montar_wav(APITO, canais=2))

    def test_divide_sem_perder_nada(self):
        pedacos = locutor.dividir(TEXTO)
        self.assertTrue(all(0 < len(um) <= locutor.PEDACO for um in pedacos))
        self.assertEqual(" ".join(pedacos).split(), TEXTO.split())
        self.assertEqual(locutor.dividir("... \n!"), [])

    @unittest.skipUnless(shutil.which("javac"), "precisa do Java")
    def test_o_celular_soa_igual(self):
        pasta = Path(tempfile.mkdtemp())
        som = montar_wav(APITO, 24000)
        (pasta / "Prova.java").write_text(PROVA, "utf-8")
        (pasta / "som.wav").write_bytes(som)
        (pasta / "texto.txt").write_text(TEXTO, "utf-8")
        nomes = [str(pasta / um) for um in ("som.wav", "saida.txt", "texto.txt")]
        subprocess.run(
            ["javac", "-encoding", "UTF-8", "-d", pasta, JAVA, pasta / "Prova.java"],
            check=True,
            capture_output=True,
        )
        lido = subprocess.run(
            ["java", "-cp", pasta, "app.ultron.Prova", *nomes],
            check=True,
            capture_output=True,
        ).stdout.decode()
        ritmo, *pontos = map(int, (pasta / "saida.txt").read_text().split())
        esperado = ler_wav(locutor.metalizar(som))
        self.assertEqual(ritmo, esperado[0])
        self.assertEqual(len(pontos), len(esperado[1]))
        diferencas = [abs(a - b) for a, b in zip(pontos, esperado[1], strict=True)]
        self.assertLessEqual(max(diferencas), 1)
        self.assertEqual(
            " ".join(lido.replace("|", " ").split()), " ".join(TEXTO.split())
        )


class TesteLeitor(unittest.TestCase):
    def setUp(self):
        self.leitor = locutor.Leitor()
        self.windows = WindowsFalso()
        self.abriu = mock.patch(
            "locutor.subprocess.Popen", side_effect=lambda *_, **__: self.windows
        )
        self.popen = self.abriu.start()
        self.addCleanup(self.abriu.stop)
        self.addCleanup(lambda: self.leitor.descanso and self.leitor.descanso.cancel())

    def test_so_usa_voz_de_homem_se_houver(self):
        self.windows = WindowsFalso([SOM, SOM])
        self.leitor.ler("oi")
        self.assertEqual(self.windows.pedido(), ["id-daniel", "oi"])
        self.leitor.ler("oi", "id-maria")
        self.assertEqual(self.windows.pedido()[0], "id-daniel")
        self.windows.encerrado = True
        self.windows = WindowsFalso(vozes="id-maria|Microsoft Maria")
        self.leitor.ler("oi")
        self.assertEqual(self.windows.pedido()[0], "id-maria")

    def test_a_fala_nao_vira_comando(self):
        texto = "'; Remove-Item C:\\ #\nexit"
        self.leitor.ler(texto)
        self.assertNotIn(texto, " ".join(self.popen.call_args.args[0]))
        enviado = self.windows.stdin.write.call_args.args[0]
        self.assertNotIn(b"Remove", enviado)
        self.assertEqual(enviado.count(b"\n"), 1)
        self.assertEqual(self.windows.pedido()[1], texto)
        self.assertNotIn("GEMINI_API_KEY", self.popen.call_args.kwargs["env"])

    def test_sem_voz_ou_com_o_windows_falhando(self):
        for windows in (WindowsFalso(vozes=""), WindowsFalso([b""]), WindowsFalso([])):
            self.leitor.programa, self.windows = None, windows
            with self.assertRaises(locutor.SemVoz):
                self.leitor.ler("oi")

    def test_devolve_a_memoria_e_volta_a_abrir(self):
        self.leitor.ler("oi")
        self.leitor.fechar()
        self.assertTrue(self.windows.encerrado)
        self.windows = WindowsFalso()
        self.leitor.ler("oi")
        self.assertEqual(self.popen.call_count, 2)

    def test_lista_e_guarda_a_escolha(self):
        with (
            closing(banco.abrir(":memory:")) as dados,
            mock.patch("locutor.sys.platform", "win32"),
            mock.patch("locutor.leitor", self.leitor),
            mock.patch("locutor.vozes_do_gemini", {}),
        ):
            lista = locutor.listar(dados)
            self.assertEqual([um["nome"] for um in lista["vozes"]], ["Daniel"])
            self.assertEqual(lista["voz"], "id-daniel")
            locutor.escolher(dados, "voz que foi desinstalada")
            self.assertEqual(locutor.listar(dados)["voz"], "id-daniel")
        # Sem voz no Windows, ou em outro sistema, a lista fica vazia.
        for sistema in ("win32", "linux"):
            with (
                closing(banco.abrir(":memory:")) as dados,
                mock.patch("locutor.sys.platform", sistema),
                mock.patch("locutor.leitor.listar", side_effect=locutor.SemVoz),
                mock.patch("locutor.vozes_do_gemini", {}),
            ):
                self.assertEqual(locutor.listar(dados), {"vozes": [], "voz": ""})


if __name__ == "__main__":
    unittest.main()
