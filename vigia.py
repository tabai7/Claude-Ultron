"""O que o Ultron faz sozinho, sem ninguém pedir na hora.

Enquanto a janela está aberta, ele começa as rotinas marcadas, toca os timers, lê o
resumo, mantém o clima em dia e avisa se o notebook tiver um problema.
"""

import threading
import time
import traceback
from contextlib import closing
from datetime import date, datetime, timedelta

import alertas
import banco
import desempenho
import downloads
import inicio
import locutor
import notebook
import otimizacao
import processos
import resumo
import rotinas
import som

PASSO = 10  # segundos entre uma olhada e outra
NIVEIS = (20, 10)  # % de bateria que merecem um aviso
RECUPEROU = 30  # só avisa de novo depois de passar daqui
DISCO_MINIMO = 5  # GB
CARREGANDO, CHEIA = 90, 98  # % de bateria: começou abaixo de um e chegou ao outro
DESCANSOU = 5 * 60  # segundos sem mexer no notebook que valem como pausa
SEM_PAUSA = timedelta(hours=1)
ESQUECIDO = 3600  # segundos parado
TRANQUILO = 10 * 60  # segundos parado, para a otimização não atrapalhar você
# Minutos depois de você entrar no Windows. Alguns programas demoram para abrir.
PARTIDA = (3, 8)
PARTIDA_PERDIDA = 20  # se o Ultron abriu depois disso, você já está usando os programas
NOITE = (22, 6)  # das 22h às 6h


class Vigia:
    def __init__(self, registrar):
        """ "registrar" mostra uma fala no notebook e no celular."""
        self.registrar = registrar
        self.anterior = datetime.now()
        self.proxima_conferencia = self.anterior
        self.avisou_bateria = 101  # o menor nível que já virou aviso
        self.avisou_disco = None
        self.proximo_despertar = self.anterior
        self.carregando = False
        self.em_uso_desde = self.anterior
        self.avisou_esquecido = None  # a noite em que já perguntou
        self.partidas = 0  # quantas olhadas já deu nos programas desde que ligou
        self.arrumou = None  # o dia em que já olhou a pasta Downloads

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
            self.cuidar_das_pausas(dados, agora)
            self.anterior = agora
            if agora >= self.proxima_conferencia:
                self.proxima_conferencia = agora + timedelta(minutes=1)
                self.conferir_tudo(dados, agora)

    def conferir_tudo(self, dados, agora):
        """Uma vez por minuto. Se uma parte der erro, as outras continuam."""
        for parte in (
            self.conferir_notebook,
            self.ver_se_foi_esquecido,
            self.arrumar_downloads,
            self.ver_se_otimiza,
            self.aliviar_a_partida,
            lambda dados, _: resumo.clima_se_preciso(dados),
            self.marcar_despertar,
        ):
            try:
                parte(dados, agora)
            except Exception:  # noqa: BLE001
                dados.rollback()  # não deixa uma mudança pela metade
                traceback.print_exc()

    def ver_se_carregou(self, dados, agora, resta, na_tomada):
        """Avisa uma vez por carga. Quem deixa sempre na tomada não é incomodado."""
        if not na_tomada or resta < CARREGANDO:
            self.carregando = na_tomada
        elif self.carregando and resta >= CHEIA:
            self.carregando = False
            # De madrugada, a carga cheia não vale acordar ninguém.
            if resumo.automacao(dados, "bateria cheia") and 7 <= agora.hour < 23:
                texto = f"Chegou a {resta}%. Já dá para tirar o notebook da tomada."
                alertas.criar(dados, agora, "Bateria do notebook cheia", texto)

    def cuidar_das_pausas(self, dados, agora):
        """Depois de uma hora de uso sem intervalo, lembra você de descansar."""
        parado = notebook.parado()
        # Um salto no relógio quer dizer que o notebook estava suspenso.
        dormiu = agora - self.anterior > timedelta(seconds=DESCANSOU)
        if parado is None or parado >= DESCANSOU or dormiu:
            self.em_uso_desde = agora
        elif agora - self.em_uso_desde >= SEM_PAUSA:
            self.em_uso_desde = agora
            if resumo.automacao(dados, "pausas"):
                self.registrar({"tipo": "aviso", "texto": locutor.PAUSA})
                locutor.falar(dados, locutor.PAUSA)

    def ver_se_foi_esquecido(self, dados, agora):
        """À noite, pergunta uma vez se pode suspender. Nunca suspende por conta própria."""
        comeco, fim = NOITE
        noite = (agora - timedelta(hours=fim)).date()
        if fim <= agora.hour < comeco or self.avisou_esquecido == noite:
            return
        parado = notebook.parado()
        if parado is None or parado < ESQUECIDO or notebook.ocupado():
            return
        if resumo.automacao(dados, "notebook esquecido"):
            self.avisou_esquecido = noite
            texto = "Ninguém mexe nele há 1 hora. Posso suspender? Nada é fechado."
            alertas.criar(
                dados, agora, "O notebook ficou ligado", texto, botao="suspender"
            )

    def ver_se_otimiza(self, dados, agora):
        """Uma vez por semana, de preferência com ninguém usando o notebook."""
        if not resumo.automacao(dados, "otimização"):
            return
        ultima = resumo.ler_ajuste(dados, "otimizou")
        dias = (agora.date() - date.fromisoformat(ultima)).days if ultima else 7
        parado = notebook.parado()
        # Quem fecha a tampa ao sair nunca deixa o notebook parado: no dia seguinte, vai.
        if dias < 7 or (dias == 7 and (parado is None or parado < TRANQUILO)):
            return
        resumo.guardar_ajuste(dados, "otimizou", agora.date().isoformat())
        # Demora alguns minutos: à parte, para os timers e as rotinas não esperarem.
        threading.Thread(target=self.otimizar, daemon=True).start()

    def aliviar_a_partida(self, dados, agora):
        """Duas vezes, logo depois de o notebook ligar, fecha o que ficou para trás."""
        if self.partidas >= len(PARTIDA) or not resumo.automacao(dados, "partida leve"):
            return
        entrou = processos.entrou_em()
        if entrou is None:
            return
        minutos = (agora.timestamp() - entrou) / 60
        if minutos < PARTIDA[self.partidas]:
            return
        marca = str(int(entrou))
        # Se o Ultron fechou e abriu de novo, o notebook não acabou de ligar.
        if minutos > PARTIDA_PERDIDA or resumo.ler_ajuste(dados, "partida") == marca:
            self.partidas = len(PARTIDA)
            return
        self.partidas += 1
        if self.partidas == len(PARTIDA):
            resumo.guardar_ajuste(dados, "partida", marca)
            # À parte, porque uma pasta temporária muito cheia demora.
            threading.Thread(target=self.limpar_sobras, daemon=True).start()
        if texto := desempenho.ao_ligar(dados):
            self.registrar({"tipo": "aviso", "texto": f"Partida leve. {texto}"})

    def limpar_sobras(self):
        otimizacao.limpar_temporarios(otimizacao.temporarios()[0])

    def otimizar(self):
        texto, curto = otimizacao.semanal()
        self.registrar({"tipo": "aviso", "texto": texto})
        with closing(banco.abrir()) as dados:
            alertas.criar(dados, datetime.now(), "Otimização da semana", curto)

    def arrumar_downloads(self, dados, agora):
        """Uma vez por dia, separa o que está há mais de um dia na pasta Downloads."""
        if self.arrumou == agora.date() or not resumo.automacao(dados, "downloads"):
            return
        self.arrumou = agora.date()
        if texto := downloads.arrumar(dados, sozinho=True):
            self.registrar({"tipo": "aviso", "texto": texto})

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
            self.ver_se_carregou(dados, agora, resta, na_tomada)
        livre = notebook.espaco_livre()
        if livre < DISCO_MINIMO and self.avisou_disco != agora.date():
            self.avisou_disco = agora.date()
            texto = f"Restam {livre:.1f} GB. Esvazie a Lixeira ou apague o que não usa."
            alertas.criar(dados, agora, "Disco do notebook quase cheio", texto)
