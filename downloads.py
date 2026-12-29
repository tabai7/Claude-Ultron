"""Põe em ordem a pasta Downloads: cada arquivo vai para a pasta do tipo dele.

Nada é apagado nem trocado, e a última arrumação pode ser desfeita. As pastas que já
estão lá não são mexidas.
"""

import json
import os
import stat
import time
from collections import Counter
from pathlib import Path

import pastas
import resumo

TIPOS = {
    "Imagens": "jpg jpeg png gif webp heic bmp svg tif tiff",
    "Documentos": "pdf doc docx odt rtf txt md xls xlsx ods csv ppt pptx odp epub ofx xml",
    "Instaladores": "exe msi msix msixbundle appx apk",
    "Vídeos": "mp4 mkv avi mov webm wmv",
    "Músicas e áudios": "mp3 wav flac ogg opus m4a aac wma",
    "Compactados": "zip rar 7z tar gz iso",
}
PASTAS = {
    f".{final}": nome for nome, finais in TIPOS.items() for final in finais.split()
}
BAIXANDO = 10 * 60  # segundos: um arquivo mais novo ainda pode estar sendo baixado
UM_DIA = 24 * 3600
MAXIMO = 500  # por vez
SEM_PASTA = "Não encontrei a pasta Downloads."


def escondido(dados):
    """Arquivos do sistema ou escondidos, como o desktop.ini, ficam onde estão."""
    marcas = getattr(dados, "st_file_attributes", 0)
    return marcas & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)


def planejar(pasta, parado=BAIXANDO, ficam=()):
    """Devolve cada arquivo que vai mudar e o nome da pasta para onde ele vai.

    "parado" são os segundos desde a última mudança no arquivo.
    """
    agora, plano = time.time(), []
    with os.scandir(pasta) as itens:
        for item in itens:
            destino = PASTAS.get(Path(item.name).suffix.lower())
            if not destino or item.name in ficam or item.name.startswith((".", "~$")):
                continue
            if not item.is_file(follow_symlinks=False):
                continue
            dados = item.stat(follow_symlinks=False)
            # Alguns navegadores copiam a data do site: vale também a de chegada.
            if agora - max(dados.st_mtime, dados.st_ctime) < parado or escondido(dados):
                continue
            plano.append((item.name, destino))
    return sorted(plano)[:MAXIMO]


def contar(plano):
    """Conta quantos arquivos vão para cada pasta."""
    quantos = Counter(destino for _, destino in plano)
    return "\n".join(f"{nome}: {total}" for nome, total in sorted(quantos.items()))


def descrever():
    """O que a arrumação faria agora, para o pedido de permissão."""
    pasta = pastas.achar(pastas.DOWNLOADS)
    if pasta is None:
        return SEM_PASTA
    return f"{pasta}\n{contar(planejar(pasta)) or 'Nada para mudar de lugar agora.'}"


def arrumar(banco, sozinho=False):
    """Muda os arquivos de lugar e devolve uma frase com o resultado.

    "sozinho" é a arrumação automática: só mexe no que está ali há mais de um dia e não
    insiste no que você já trouxe de volta.
    """
    pasta = pastas.achar(pastas.DOWNLOADS)
    if pasta is None:
        return "" if sozinho else SEM_PASTA
    ficam = json.loads(resumo.ler_ajuste(banco, "downloads que ficam") or "[]")
    plano = planejar(pasta, *((UM_DIA, ficam) if sozinho else ()))
    feitos, presos = [], 0
    for nome, destino in plano:
        try:
            (pasta / destino).mkdir(exist_ok=True)
            novo = pastas.livre(pasta / destino / nome)
            (pasta / nome).rename(novo)
        except OSError:
            presos += 1  # aberto em outro programa: fica para a próxima
            continue
        feitos.append((nome, destino, novo.name))
    if feitos:
        resumo.guardar_ajuste(banco, "downloads", json.dumps([str(pasta), feitos]))
    elif sozinho:
        return ""
    s = "s" if len(feitos) > 1 else ""
    texto = "Nada para arrumar na pasta Downloads."
    if feitos:
        texto = (
            f"Pasta Downloads em ordem: {len(feitos)} arquivo{s}.\n"
            f"{contar([um[:2] for um in feitos])}\nPara desfazer: desfazer downloads"
        )
    return texto + (f"\nEm uso, ficaram onde estavam: {presos}" if presos else "")


def desfazer(banco):
    """Traz de volta os arquivos da última arrumação."""
    guardado = resumo.ler_ajuste(banco, "downloads")
    if not guardado:
        return "Não há arrumação da pasta Downloads para desfazer."
    pasta, feitos = json.loads(guardado)
    pasta, voltaram, faltam = Path(pasta), [], []
    for nome, destino, novo in feitos:
        origem = pasta / destino / novo
        try:
            if origem.is_file() and not (pasta / nome).exists():
                origem.rename(pasta / nome)
                voltaram.append(nome)
        except OSError:
            faltam.append((nome, destino, novo))
    resumo.guardar_ajuste(
        banco, "downloads", json.dumps([str(pasta), faltam]) if faltam else None
    )
    # A arrumação automática não leva de novo o que você quis de volta.
    ficam = json.loads(resumo.ler_ajuste(banco, "downloads que ficam") or "[]")
    ficam = list(dict.fromkeys([*ficam, *voltaram]))[-2 * MAXIMO :]
    resumo.guardar_ajuste(banco, "downloads que ficam", json.dumps(ficam))
    texto = f"Voltaram para a pasta Downloads: {len(voltaram)}."
    if faltam:
        texto += f" Em uso, não voltaram: {len(faltam)}. Feche-os e peça de novo."
    return texto
