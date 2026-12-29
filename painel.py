"""As leituras que aparecem ao lado do holograma: memória, bateria, disco e tempo.

Tudo é medido no notebook. Nada aqui é enfeite.
"""

import json
import shutil
import threading
import time
from datetime import date
from pathlib import Path

import desempenho
import notebook
import processos
import resumo

INTERVALO = 15  # segundos entre uma medida e outra
FOLGA = 3  # a memória muda o tempo todo; só uma diferença assim troca o número


def medir():
    """Mede o notebook agora. O que não der para saber fica de fora."""
    medidas = {}
    total, livre = processos.memoria()
    if total:
        usada = round(100 - livre * 100 / total)
        medidas |= {"memoria": usada, "livre": desempenho.tamanho(livre)}
    if carga := notebook.bateria():
        medidas |= {"bateria": carga[0], "tomada": carga[1]}
    disco = shutil.disk_usage(Path(__file__).parent)
    usado = round(100 - disco.free * 100 / disco.total)
    return medidas | {"disco": usado, "espaco": f"{disco.free / 1024**3:.0f} GB"}


def tempo(banco):
    """Devolve o tempo de hoje, como "24 a 31 graus, chuva", se você informou a cidade."""
    guardado = json.loads(resumo.ler_ajuste(banco, "clima") or "{}")
    hoje = guardado.get("dias", {}).get(date.today().isoformat())
    return ", ".join(hoje.split(", ")[:2]) if hoje else None


class Painel:
    """Guarda as últimas medidas.

    Cada mudança é enviada ao celular, e fora de casa isso gasta os dados dele. Por isso
    as medidas são poucas, e uma diferença pequena na memória não conta.
    """

    def __init__(self):
        self.medidas = {}
        self.quando = None
        self.trava = threading.Lock()

    def ler(self, banco):
        with self.trava:
            agora = time.monotonic()
            if self.quando is None or agora - self.quando >= INTERVALO:
                self.quando = agora
                self.guardar(medir())
            medidas = self.medidas
        clima = tempo(banco)
        return {**medidas, "clima": clima} if clima else medidas

    def guardar(self, novas):
        antes = self.medidas.get("memoria")
        if antes is not None and abs(novas.get("memoria", 200) - antes) < FOLGA:
            novas |= {"memoria": antes, "livre": self.medidas["livre"]}
        self.medidas = novas
