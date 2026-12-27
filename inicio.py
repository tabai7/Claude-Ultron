"""Faz o Ultron abrir com o Windows e acorda o notebook suspenso na hora das rotinas.

As duas coisas começam desligadas e valem só para o seu usuário do Windows. Nenhuma
precisa da senha de administrador.
"""

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import notebook
import resumo
import rotinas

PASTA = Path(__file__).parent
NOME = "Ultron"
TAREFA = "Ultron acorda o notebook"
REGISTRO = r"Software\Microsoft\Windows\CurrentVersion\Run"
ANTES = timedelta(minutes=1)  # o notebook acorda um pouco antes da hora
DIAS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

# Os horários vão por uma variável, e nunca dentro do comando.
MARCAR = """
$ErrorActionPreference = 'Stop'
$nome = $env:ULTRON_TAREFA
$lista = ConvertFrom-Json $env:ULTRON_HORARIOS
if (-not $lista) {
  Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue |
    Unregister-ScheduledTask -Confirm:$false
  exit 0
}
$gatilhos = foreach ($um in $lista) {
  $quando = [datetime]::ParseExact($um.quando, 'yyyy-MM-dd HH:mm', [cultureinfo]::InvariantCulture)
  if ($um.dias) { New-ScheduledTaskTrigger -Weekly -DaysOfWeek $um.dias -At $quando }
  else { New-ScheduledTaskTrigger -Once -At $quando }
}
# O programa chamado não faz nada: só interessa acordar o notebook.
$acao = New-ScheduledTaskAction -Execute 'rundll32.exe'
$ajustes = New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $nome -Trigger $gatilhos -Action $acao -Settings $ajustes -Force |
  Out-Null
"""


def comando_do_inicio(pasta=PASTA):
    """O que o Windows roda quando você entra na sua conta."""
    return f'cmd.exe /c start "{NOME}" /min /d "{pasta}" cmd /c iniciar.bat sozinho'


def abre_com_o_windows():
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRO) as chave:
            return winreg.QueryValueEx(chave, NOME)[0] == comando_do_inicio()
    except OSError:
        return False


def abrir_com_o_windows(ligar):
    """Liga ou desliga a abertura automática e devolve uma frase com o resultado."""
    if sys.platform != "win32":
        return notebook.SO_WINDOWS
    import winreg

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRO) as chave:
            if ligar:
                winreg.SetValueEx(chave, NOME, 0, winreg.REG_SZ, comando_do_inicio())
            elif abre_com_o_windows():
                winreg.DeleteValue(chave, NOME)
    except OSError:
        return "O Windows não deixou mudar isso."
    if ligar:
        return (
            f"O {NOME} vai abrir sozinho quando você entrar no Windows. "
            "Não mude a pasta dele de lugar."
        )
    return f"O {NOME} não abre mais sozinho."


def acorda(banco):
    """Diz se você pediu para acordar o notebook na hora das rotinas."""
    return resumo.ler_ajuste(banco, "acordar") is not None


def horarios(banco):
    """Devolve quando o notebook precisa estar acordado: a hora e os dias."""
    lista = [
        (hora, dias)
        for nome, hora, dias in rotinas.marcadas(banco)
        if not rotinas.so_energia(banco, nome)
    ]
    hora = resumo.horario(banco)
    if hora and resumo.ler_ajuste(banco, "resumo_falado"):
        lista.append((hora, rotinas.TODOS))
    return sorted(set(lista))


def gatilhos(lista, hoje):
    """Transforma os horários no formato que o Windows entende, um minuto antes."""
    prontos = []
    for hora, dias in lista:
        uma_vez = "-" in dias
        dia = date.fromisoformat(dias) if uma_vez else hoje
        quando = datetime.fromisoformat(f"{dia}T{hora}") - ANTES
        volta = (dia - quando.date()).days  # 1 se a hora for meia-noite
        nomes = [] if uma_vez else [DIAS[(int(um) - volta) % 7] for um in dias]
        prontos.append({"quando": f"{quando:%Y-%m-%d %H:%M}", "dias": nomes})
    return prontos


def marcar_no_windows(lista):
    """Entrega os horários ao Agendador de Tarefas. Uma lista vazia apaga a tarefa."""
    dados = {"ULTRON_TAREFA": TAREFA, "ULTRON_HORARIOS": json.dumps(lista)}
    try:
        resposta = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", MARCAR],
            env={**os.environ, **dados},
            capture_output=True,
            check=False,
            timeout=60,
            creationflags=notebook.SEM_JANELA,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return resposta.returncode == 0


def sincronizar(banco):
    """Atualiza o Windows se os horários mudaram. Devolve False se ele não deixou."""
    if sys.platform != "win32":
        return False
    lista = gatilhos(horarios(banco), date.today()) if acorda(banco) else []
    # O dia de hoje não conta: sem mudança nos horários, não há o que refazer.
    retrato = json.dumps(
        [
            (um["quando"] if not um["dias"] else um["quando"][11:], um["dias"])
            for um in lista
        ]
    )
    if retrato == resumo.ler_ajuste(banco, "acordar_marcado", "[]"):
        return True
    if not marcar_no_windows(lista):
        return False
    resumo.guardar_ajuste(banco, "acordar_marcado", retrato)
    return True


def acordar_nas_rotinas(banco, ligar):
    """Liga ou desliga e devolve uma frase com o resultado."""
    if sys.platform != "win32":
        return notebook.SO_WINDOWS
    resumo.guardar_ajuste(banco, "acordar", "sim" if ligar else None)
    if not sincronizar(banco):
        resumo.guardar_ajuste(banco, "acordar", None)
        return "O Windows não deixou marcar os horários."
    if not ligar:
        return "O notebook não acorda mais para as rotinas."
    return (
        "O notebook suspenso vai acordar na hora das rotinas marcadas e do resumo falado. "
        "Isso funciona melhor na tomada e não funciona com ele desligado."
    )


def perto_de_uma_rotina(banco, agora):
    """Diz se uma rotina está para começar ou acabou de começar."""
    for hora, dias in horarios(banco):
        for dia in (agora.date(), agora.date() + timedelta(days=1)):
            serve = (
                dias == dia.isoformat() if "-" in dias else str(dia.weekday()) in dias
            )
            falta = datetime.fromisoformat(f"{dia}T{hora}") - agora
            if serve and -timedelta(minutes=5) <= falta <= timedelta(minutes=3):
                return True
    return False


def sem_limites(banco):
    """Liga tudo o que depende só do notebook."""
    return f"{abrir_com_o_windows(True)}\n{acordar_nas_rotinas(banco, True)}"
