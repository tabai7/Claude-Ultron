"""Deixa o notebook mais leve: fecha o que ficou em segundo plano e tira da partida.

Ele só fecha programas de uma lista conhecida, e só se não tiverem nenhuma janela aberta.
Os outros aparecem no relatório, para você decidir. Nada é desinstalado.
"""

import contextlib
import json
import re
import sys
import time
from dataclasses import dataclass

import atalhos
import permissoes
import processos
import resumo

# Podem ser fechados sem perder nada: voltam quando você os abrir.
CONHECIDOS = {
    "Microsoft Teams": "teams.exe ms-teams.exe",
    "Spotify": "spotify.exe",
    "Discord": "discord.exe",
    "Skype": "skype.exe",
    "Zoom": "zoom.exe",
    "Steam": "steam.exe steamwebhelper.exe",
    "Epic Games": "epicgameslauncher.exe epicwebhelper.exe",
    "Riot Games": "riotclientservices.exe riotclientux.exe riotclientuxrender.exe",
    "EA": "eadesktop.exe eabackgroundservice.exe origin.exe",
    "Ubisoft Connect": "upc.exe uplaywebcore.exe",
    "Battle.net": "battle.net.exe",
    "Adobe": "adobearm.exe adobecollabsync.exe acrotray.exe ccxprocess.exe "
    "adobeipcbroker.exe adobenotificationclient.exe",
    "Creative Cloud": '"creative cloud.exe" "creative cloud helper.exe"',
    "Atualizador do Java": "jusched.exe jucheck.exe",
    "iTunes": "ituneshelper.exe",
    "CCleaner": "ccleaner.exe ccleaner64.exe",
    "Vincular ao Celular": "phoneexperiencehost.exe yourphone.exe",
    "Widgets do Windows": "widgets.exe",
    "Barra de jogos do Xbox": "gamebar.exe gamebarftserver.exe xboxpcappft.exe",
    "Copilot": "copilot.exe",
    "Cortana": "cortana.exe",
    "Google Chrome": "chrome.exe",
    "Opera": "opera.exe",
    "Brave": "brave.exe",
}
PROGRAMAS = {
    exe.strip('"'): nome
    for nome, lista in CONHECIDOS.items()
    for exe in re.findall(r'"[^"]+"|\S+', lista)
}
APELIDOS = {
    "msedge.exe": "Microsoft Edge, que também mostra a tela do Ultron",
    "python.exe": "Ultron",
    "explorer.exe": "Área de trabalho do Windows",
}
EDGE_ADIANTADO = "Inicialização rápida do Edge"
# Fechar estes faria falta: a sincronia, a segurança, o acesso de fora e o próprio Ultron.
FAZEM_FALTA = re.compile(
    r"onedrive|securityhealth|tailscale|claude|ultron|defender|antiv|audio|touchpad",
    re.IGNORECASE,
)
BASE = r"Software\Microsoft\Windows\CurrentVersion"
APROVADOS = rf"{BASE}\Explorer\StartupApproved\Run"
DESLIGADO = b"\x03" + bytes(11)
LIGADO = b"\x02" + bytes(11)
NO_WINDOWS = sys.platform == "win32"
MOSTRAR = 6
ESPERA = 2  # segundos para o Windows devolver a memória


@dataclass
class Entrada:
    """Um programa que o Windows abre sozinho quando você liga o notebook."""

    chave: str  # o nome no registro do Windows
    nome: str
    conhecido: bool
    seu: bool  # False se foi instalado para todos: só o administrador muda


def tamanho(quanto):
    if quanto >= 1024**3:
        return f"{quanto / 1024**3:.1f} GB".replace(".", ",")
    return f"{quanto / 1024**2:.0f} MB"


def nome_do_programa(exe):
    return PROGRAMAS.get(exe) or APELIDOS.get(exe) or exe.removesuffix(".exe")


# --- Quem você quer que fique ---


def achar_conhecido(texto):
    """Devolve o nome certo de um programa da lista, ou None."""
    texto = atalhos.sem_acentos(texto).removeprefix("o ")
    nomes = {atalhos.sem_acentos(um): um for um in [*CONHECIDOS, EDGE_ADIANTADO]}
    parecidos = [um for puro, um in nomes.items() if len(texto) > 2 and texto in puro]
    return nomes.get(texto) or (parecidos[0] if len(parecidos) == 1 else None)


def mantidos(banco):
    return json.loads(resumo.ler_ajuste(banco, "manter abertos") or "[]")


def manter(banco, texto, sim=True):
    """Marca um programa para nunca ser fechado nem tirado da partida, ou desmarca."""
    nome = achar_conhecido(texto)
    if nome is None:
        return "Não conheço esse programa, então eu nunca o fecho."
    lista = [um for um in mantidos(banco) if um != nome] + ([nome] if sim else [])
    resumo.guardar_ajuste(banco, "manter abertos", json.dumps(sorted(lista)))
    return f"Certo. Nunca fecho: {nome}." if sim else f"Certo. Posso fechar: {nome}."


# --- O que está aberto ---


def abertos():
    return processos.agrupar(processos.listar(), nome_do_programa)


def podem_fechar(grupos, ficam):
    """Os da lista, sem nenhuma janela, que você não pediu para manter."""
    return [
        um
        for um in grupos
        if um.nome in CONHECIDOS and not um.janela and um.nome not in ficam
    ]


def fechar(grupos):
    """Fecha os programas e devolve os nomes dos que fecharam."""
    nomes = []
    for grupo in grupos:
        # O primeiro processo costuma abrir os outros de novo: começa por ele.
        ordem = sorted(grupo.processos, key=lambda um: um.nasceu)
        # Uma lista: precisa tentar todos, mesmo depois que o primeiro fechou.
        fechados = [processos.encerrar(um) for um in ordem]
        if any(fechados):
            nomes.append(grupo.nome)
    return nomes


# --- O que abre com o Windows ---


def partida():
    """Os programas que abrem com o Windows, sem os que já estão desligados."""
    if not NO_WINDOWS:
        return []
    import winreg

    lista = []
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        desligados = {
            nome
            for nome, valor in valores(raiz, APROVADOS)
            # Um número ímpar no começo quer dizer desligado.
            if isinstance(valor, bytes) and valor and valor[0] & 1
        }
        for chave, comando in valores(raiz, rf"{BASE}\Run"):
            if chave and chave not in desligados and chave != "Ultron":
                seu = raiz == winreg.HKEY_CURRENT_USER
                lista.append(criar_entrada(chave, str(comando), seu))
    return sorted(lista, key=lambda um: um.nome.lower())


def valores(raiz, caminho):
    import winreg

    with contextlib.suppress(OSError), winreg.OpenKey(raiz, caminho) as chave:
        quantos = winreg.QueryInfoKey(chave)[1]
        return [winreg.EnumValue(chave, n)[:2] for n in range(quantos)]
    return []


def criar_entrada(chave, comando, seu):
    """Reconhece o programa pelo arquivo que ele abre, e não só pelo nome."""
    if chave.startswith("MicrosoftEdgeAutoLaunch"):
        return Entrada(chave, EDGE_ADIANTADO, True, seu)
    if not FAZEM_FALTA.search(chave):
        for exe in re.findall(r'[^\\/"=]+\.exe', comando.lower()):
            # O nome pode ter espaços ("creative cloud") ou vir depois de uma opção.
            exe = exe.strip()
            if nome := PROGRAMAS.get(exe) or PROGRAMAS.get(exe.split()[-1]):
                return Entrada(chave, nome, True, seu)
    return Entrada(chave, chave, False, seu)


def mudar_partida(chaves, ligar):
    """Liga ou desliga, como o Gerenciador de Tarefas faz. Devolve as que mudaram."""
    if not NO_WINDOWS:
        return []
    import winreg

    feitas = []
    for chave in chaves:
        with (
            contextlib.suppress(OSError),
            winreg.CreateKey(winreg.HKEY_CURRENT_USER, APROVADOS) as aprovados,
        ):
            valor = LIGADO if ligar else DESLIGADO
            winreg.SetValueEx(aprovados, chave, 0, winreg.REG_BINARY, valor)
            feitas.append(chave)
    return feitas


def desfazer(banco):
    """Volta a abrir com o Windows o que o Ultron tirou de lá."""
    tirados = json.loads(resumo.ler_ajuste(banco, "partida desligada") or "[]")
    if not tirados:
        return "Não tirei nenhum programa da partida do Windows."
    voltaram = mudar_partida(tirados, ligar=True)
    faltam = [um for um in tirados if um not in voltaram]
    resumo.guardar_ajuste(
        banco, "partida desligada", json.dumps(faltam) if faltam else None
    )
    return f"Voltam a abrir com o Windows: {len(voltaram)} programas."


# --- O que ele conta e faz ---


def livre():
    total, sobra = processos.memoria()
    return f"{tamanho(sobra)} livres de {tamanho(total)}"


def relatorio(banco):
    """Mostra a memória e o que pesa, sem mudar nada."""
    if not NO_WINDOWS:
        return "Só consigo ver isso em um notebook com Windows."
    grupos, ficam = abertos(), mantidos(banco)
    texto = [f"Memória RAM: {livre()}.", "", "Os que mais usam:"]
    texto += [
        f"- {um.nome}: {tamanho(um.memoria)}{'' if um.janela else ', sem janela'}"
        for um in grupos[:MOSTRAR]
    ]
    if lista := podem_fechar(grupos, ficam):
        texto += ["", "Em segundo plano, posso fechar:"]
        texto += [f"- {um.nome}: {tamanho(um.memoria)}" for um in lista]
    entradas = partida()
    if tira := podem_sair(entradas, ficam):
        nomes = ", ".join(dict.fromkeys(um.nome for um in tira))
        texto += ["", f"Abrem com o Windows, e posso impedir: {nomes}."]
    texto += contar_outros(entradas, tira)
    if ficam:
        texto += ["", f"Você pediu para manter: {', '.join(ficam)}."]
    return "\n".join([*texto, "", "Para deixar mais leve, escreva: acelerar notebook"])


def podem_sair(entradas, ficam):
    return [um for um in entradas if um.conhecido and um.seu and um.nome not in ficam]


def contar_outros(entradas, tira):
    """Os que abrem sozinhos e ele não mexe, porque podem ser importantes."""
    outros = [um.nome for um in entradas if um not in tira]
    if not outros:
        return []
    return [
        "",
        f"Também abrem com o Windows, e não mexo neles: {', '.join(outros)}.",
        "Se não usar algum: Gerenciador de Tarefas, Aplicativos de inicialização.",
    ]


def acelerar(banco, perguntar):
    """Pergunta o que pode fechar e o que pode deixar de abrir com o Windows."""
    if not NO_WINDOWS:
        return "Só consigo fazer isso em um notebook com Windows."
    ficam, texto = mantidos(banco), []
    _, antes = processos.memoria()
    if lista := podem_fechar(abertos(), ficam):
        nomes = "\n".join(f"{um.nome} ({tamanho(um.memoria)})" for um in lista)
        if permissoes.pedir(
            banco,
            perguntar,
            f"fechar {len(lista)} programas que estão em segundo plano",
            f"Nenhum tem janela aberta. Para usar de novo, é só abrir.\n\n{nomes}\n\n"
            f"Para nunca fechar um deles, recuse e escreva: manter {lista[0].nome}",
        ):
            texto.append(fechar_e_contar(banco, antes))
    entradas = partida()
    tira = podem_sair(entradas, ficam)
    if tira and permissoes.pedir(
        banco,
        perguntar,
        f"impedir que {len(tira)} programas abram junto com o Windows",
        "Continuam instalados, e abrem quando você quiser. Para voltar atrás: desfazer "
        "acelerar\n\n" + "\n".join(f"{um.nome} ({um.chave})" for um in tira),
    ):
        feitas = mudar_partida([um.chave for um in tira], ligar=False)
        ja = json.loads(resumo.ler_ajuste(banco, "partida desligada") or "[]")
        todas = list(dict.fromkeys([*ja, *feitas]))
        resumo.guardar_ajuste(banco, "partida desligada", json.dumps(todas))
        texto.append(f"Não abrem mais com o Windows: {len(feitas)} programas.")
    if not texto:
        texto.append("Nada mudou.")
    texto.append(f"Memória RAM: {livre()}.")
    texto += contar_outros(partida(), [])
    if not resumo.automacao(banco, "partida leve"):
        texto += ["", "Para eu cuidar disso toda vez que ligar: ligar partida leve"]
    return "\n".join(texto)


def fechar_e_contar(banco, antes):
    # Olha de novo: você pode ter aberto a janela de um deles enquanto decidia.
    nomes = fechar(podem_fechar(abertos(), mantidos(banco)))
    if not nomes:
        return ""
    time.sleep(ESPERA)
    _, depois = processos.memoria()
    ganho = depois - antes
    texto = f"Fechei em segundo plano: {', '.join(nomes)}."
    return texto + (f" A memória livre subiu {tamanho(ganho)}." if ganho > 0 else "")


def ao_ligar(banco):
    """O que acontece sozinho depois que o notebook liga. Um texto vazio é "nada a contar"."""
    _, antes = processos.memoria()
    texto = [fechar_e_contar(banco, antes)]
    entradas = partida()
    vistos = resumo.ler_ajuste(banco, "partida vista")
    if vistos is not None:
        novos = [um.nome for um in entradas if um.chave not in json.loads(vistos)]
        if novos:
            texto.append(
                f"Agora também abre com o Windows: {', '.join(novos)}. Para ver o que dá "
                "para tirar, escreva: acelerar notebook"
            )
    resumo.guardar_ajuste(
        banco, "partida vista", json.dumps([um.chave for um in entradas])
    )
    texto = [um for um in texto if um]
    return "\n".join([*texto, f"Memória RAM: {livre()}."]) if texto else ""
