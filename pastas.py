"""Acha as pastas do Windows que você pode ter mudado de lugar, como Downloads e Imagens."""

import os
import sys
from pathlib import Path

REGISTRO = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
# O nome no registro do Windows e a pasta comum.
DOWNLOADS = ("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads")
IMAGENS = ("My Pictures", "Pictures")
MESA = ("Desktop", "Desktop")
DOCUMENTOS = ("Personal", "Documents")
VIDEOS = ("My Video", "Videos")
MUSICAS = ("My Music", "Music")


def achar(pasta):
    """Devolve o caminho da pasta, ou None se ela não existir."""
    codigo, comum = pasta
    caminho = Path.home() / comum
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRO) as chave:
                valor = winreg.QueryValueEx(chave, codigo)[0]
            caminho = Path(os.path.expandvars(valor))
        except OSError:
            pass  # Sem o registro, vale o lugar comum.
    return caminho if caminho.is_dir() else None


def livre(caminho):
    """Devolve um nome que ainda não existe: "foto.jpg" vira "foto (2).jpg"."""
    novo, vez = caminho, 1
    while novo.exists():
        vez += 1
        novo = caminho.with_name(f"{caminho.stem} ({vez}){caminho.suffix}")
    return novo
