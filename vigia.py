"""O que o Ultron faz sozinho, sem ninguém pedir na hora.

Enquanto a janela está aberta, ele começa as rotinas marcadas, toca os timers, lê o
resumo, mantém o clima em dia e avisa se o notebook tiver um problema.
"""

import time
import traceback
from contextlib import closing
from datetime import datetime, timedelta

import alertas
import banco
import inicio
import locutor
import notebook
import resumo
import rotinas
import som

PASSO = 10  # segundos entre uma olhada e outra
NIVEIS = (20, 10)  # % de bateria que merecem um aviso
RECUPEROU = 30  # só avisa de novo depois de passar daqui
DISCO_MINIMO = 5  # GB


class Vigia:
    def __init__(self, registrar):
        """ "registrar" mostra uma fala no notebook e no celular."""
        self.registrar = registrar
        self.anterior = datetime.now()
        self.proxima_conferencia = self.anterior
        self.avisou_bateria = 101  # o menor nível que já virou aviso
        self.avisou_disco = None
        self.proximo_despertar = self.anterior

    def vigiar(self):
        while True:
            time.sleep(PASSO)
            try:
                self.olhar(datetime.now())
            except Exception:  # noqa: BLE001 - um erro não pode parar o vigia
                # O erro completo aparece na janela preta.
                traceback.print_exc()

    def olhar(self, agora):
        with closing(banco.abrir()) as dados:
            for nome in rotinas.na_hora(dados, agora):
                resultado = rotinas.abrir(dados, nome)
                self.registrar(
                    {"tipo": "aviso", "texto": f"Rotina {nome}, na hora:\n{resultado}"}
                )
            if alertas.entre(dados, self.anterior, agora):
                som.tocar_aviso()
            self.ler_resumo(dados, agora)
            if inicio.acorda(dados) and inicio.perto_de_uma_rotina(dados, agora):
                # Depois de acordar sozinho, o Windows voltaria a suspender em 2 minutos.
                notebook.ficar_acordado()
            self.anterior = agora
            if agora >= self.proxima_conferencia:
                self.proxima_conferencia = agora + timedelta(minutes=1)
                self.conferir_notebook(dados, agora)
                resumo.clima_se_preciso(dados)
                self.marcar_despertar(dados, agora)

    def marcar_despertar(self, dados, agora):
        """Mantém no Windows os horários de acordar. Se ele recusar, espera uma hora."""
        if agora >= self.proximo_despertar and not inicio.sincronizar(dados):
            self.proximo_despertar = agora + timedelta(hours=1)

    def ler_resumo(self, dados, agora):
        """Lê o resumo na hora dele, se você tiver ligado a leitura."""
        hora = resumo.horario(dados)
        if hora is None or resumo.ler_ajuste(dados, "resumo_falado") is None:
            return
        quando = datetime.fromisoformat(f"{agora:%Y-%m-%d}T{hora}")
        # Se o notebook estava suspenso, não começa a falar horas depois.
        if self.anterior < quando <= agora <= quando + rotinas.ATRASO:
            locutor.falar(dados, resumo.bom_dia(dados))

    def conferir_notebook(self, dados, agora):
        """Avisa uma vez quando a bateria está fraca ou o disco está quase cheio."""
        energia = notebook.bateria()
        if energia:
            resta, na_tomada = energia
            nivel = min((um for um in NIVEIS if resta <= um), default=101)
            if na_tomada or resta >= RECUPEROU:
                self.avisou_bateria = 101
            elif nivel < self.avisou_bateria:
                self.avisou_bateria = nivel
                texto = f"Restam {resta}%. Ligue o notebook na tomada."
                alertas.criar(dados, agora, "Bateria do notebook fraca", texto)
        livre = notebook.espaco_livre()
        if livre < DISCO_MINIMO and self.avisou_disco != agora.date():
            self.avisou_disco = agora.date()
            texto = f"Restam {livre:.1f} GB. Esvazie a Lixeira ou apague o que não usa."
            alertas.criar(dados, agora, "Disco do notebook quase cheio", texto)
