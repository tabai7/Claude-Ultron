"""Muda ajustes do Windows: brilho, tema, Bluetooth e a tela de configurações certa.

O que o Windows só deixa mudar com um toque seu, como o Wi-Fi, abre na tela certa.
"""

import contextlib
import ctypes
import os
import subprocess
import sys

import atalhos

SO_WINDOWS = "Só consigo fazer isso em um notebook com Windows."
SEM_JANELA = 0x08000000
CORES = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
TELAS = {
    "wi-fi": "network-wifi",
    "bluetooth": "bluetooth",
    "tela": "display",
    "som": "sound",
    "energia": "powersleep",
    "bateria": "batterysaver",
    "armazenamento": "storagesense",
    "aplicativos": "appsfeatures",
    "inicializacao": "startupapps",
    "notificacoes": "notifications",
    "atualizacoes": "windowsupdate",
    "privacidade": "privacy",
    "microfone": "privacy-microphone",
    "camera": "privacy-webcam",
    "data e hora": "dateandtime",
    "idioma": "regionlanguage",
    "impressoras": "printers",
    "mouse": "mousetouchpad",
    "papel de parede": "personalization-background",
    "contas": "yourinfo",
    "sobre": "about",
}
AJUSTES = ("brilho", "tema", "bluetooth", "configuracoes")
# O jeito que o Windows oferece aos programas para ligar e desligar o Bluetooth.
BLUETOOTH = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$tarefa = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($pedido, $tipo) {
  $um = $tarefa.MakeGenericMethod($tipo).Invoke($null, @($pedido))
  if (-not $um.Wait(10000)) { throw 'demorou' }
  $um.Result
}
[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioState,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
Esperar ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Esperar ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bluetooth = @($radios | Where-Object { $_.Kind -eq 'Bluetooth' })
if (-not $bluetooth) { 'SEM'; exit }
foreach ($um in $bluetooth) {
  Esperar ($um.SetStateAsync('ESTADO')) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
}
Start-Sleep -Milliseconds 500
if ($bluetooth[0].State -eq 'ESTADO') { 'FEITO' } else { 'NAO' }
"""
BRILHO = """
$ErrorActionPreference = 'Stop'
$onde = 'root/WMI'
$metodo = Get-CimInstance -Namespace $onde -ClassName WmiMonitorBrightnessMethods
Invoke-CimMethod -InputObject $metodo -MethodName WmiSetBrightness -Arguments @{Timeout=[uint32]1; Brightness=[byte]VALOR} | Out-Null
'FEITO'
"""


def rodar(comando):
    """Roda no PowerShell e devolve a última palavra que ele escreveu."""
    try:
        resposta = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
            capture_output=True,
            check=False,
            timeout=40,
            creationflags=SEM_JANELA,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    escrito = resposta.stdout.decode(errors="replace").split()
    return escrito[-1] if escrito else ""


def mudar(ajuste, valor):
    """Muda um ajuste e devolve uma frase com o resultado de verdade."""
    ajuste, valor = atalhos.sem_acentos(ajuste), atalhos.sem_acentos(str(valor))
    fazer = {
        "brilho": brilho,
        "tema": tema,
        "bluetooth": bluetooth,
        "configuracoes": abrir_tela,
    }.get(ajuste)
    if fazer is None:
        return f"Use um destes ajustes: {', '.join(AJUSTES)}."
    return fazer(valor.strip())


def brilho(valor):
    valor = valor.removesuffix("%").strip()
    if not valor.isdecimal() or not 0 <= int(valor) <= 100:
        return "Diga o brilho de 0 a 100."
    if sys.platform != "win32":
        return SO_WINDOWS
    if rodar(BRILHO.replace("VALOR", str(int(valor)))) == "FEITO":
        return f"Brilho do notebook em {int(valor)}%."
    return "O Windows não deixou mudar o brilho desta tela. Use as teclas do teclado."


def tema(valor):
    if valor not in ("claro", "escuro"):
        return "Diga claro ou escuro."
    if sys.platform != "win32":
        return SO_WINDOWS
    import winreg

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CORES) as chave:
            for nome in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                quanto = int(valor == "claro")
                winreg.SetValueEx(chave, nome, 0, winreg.REG_DWORD, quanto)
    except OSError:
        return "O Windows não deixou mudar o tema."
    # Avisa os programas abertos, sem esperar os que estiverem travados.
    ctypes.windll.user32.SendMessageTimeoutW(
        0xFFFF, 0x001A, 0, "ImmersiveColorSet", 2, 500, None
    )
    return f"Tema {valor} ligado no notebook."


def bluetooth(valor):
    if valor not in ("ligar", "desligar"):
        return "Diga ligar ou desligar."
    if sys.platform != "win32":
        return SO_WINDOWS
    resposta = rodar(BLUETOOTH.replace("ESTADO", "On" if valor == "ligar" else "Off"))
    if resposta == "FEITO":
        return f"Bluetooth do notebook {'ligado' if valor == 'ligar' else 'desligado'}."
    if resposta == "SEM":
        return "Não encontrei Bluetooth neste notebook."
    return f"O Windows não deixou. {abrir_tela('bluetooth')}"


def abrir_tela(nome):
    """Abre a tela certa das configurações do Windows."""
    nome = {"wifi": "wi-fi", "internet": "wi-fi", "": "sobre"}.get(nome, nome)
    if nome not in TELAS:
        return f"Use uma destas telas: {', '.join(TELAS)}."
    if sys.platform != "win32":
        return SO_WINDOWS
    with contextlib.suppress(OSError):
        os.startfile(f"ms-settings:{TELAS[nome]}")
        return f"Abri no notebook as configurações de {nome}."
    return "Não consegui abrir as configurações do Windows."
