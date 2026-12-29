"""Avalia os seus arquivos e o disco, e ajuda a liberar espaço no notebook.

Sozinho, uma vez por semana, ele só tira a sobra temporária dos programas. O resto precisa
do seu "sim", vai primeiro para a Lixeira e aparece antes em uma lista. O que parece
importante é sempre contado pelo nome.
"""

import contextlib
import hashlib
import heapq
import os
import shutil
import stat
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import downloads
import lixeira
import pastas
import permissoes

UM_DIA = 24 * 3600
TEMPORARIO_VELHO = 7 * UM_DIA
INSTALADOR_VELHO = 30 * UM_DIA
LIXO_VELHO = 30 * UM_DIA
REPETIDO_MINIMO = 1_000_000  # bytes: abaixo disso, não vale o trabalho
POR_VEZ = 40  # arquivos em cada pergunta: só sai o que você viu na lista
MAIORES = 5
PONTA = 1 << 16
PARTE = 1 << 20
RAPIDO, COMPLETO = 45, 300  # segundos de avaliação: com você esperando, ou na semanal
PULAR = {"node_modules", "__pycache__", "$recycle.bin"}
ULTRON = Path(__file__).resolve().parent
# Arquivos que só existem na nuvem: abrir um deles faria o Windows baixá-lo.
NA_NUVEM = 0x1000 | 0x40000 | 0x400000
LIGACOES = {0xA0000003, 0xA000000C}  # atalhos de pasta, que levariam a outro lugar
INSTALADORES = {um for um, nome in downloads.PASTAS.items() if nome == "Instaladores"}
PESSOAIS = {"Documentos", "Imagens", "Vídeos"}
OUTROS_IMPORTANTES = (
    *(".pst", ".kdbx", ".db", ".sqlite", ".key", ".pem", ".pfx", ".p12"),
    *(".psd", ".ai", ".dwg", ".bak", ".vcf", ".sql"),
)
# Dentro das pastas dos programas, só estes contam: .txt e imagens são quase sempre deles.
ESCRITOS = (
    *(".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods"),
    *(".ppt", ".pptx", ".odp", ".pdf"),
)
PASTAS_PESSOAIS = {
    "Downloads": pastas.DOWNLOADS,
    "Área de trabalho": pastas.MESA,
    "Documentos": pastas.DOCUMENTOS,
    "Imagens": pastas.IMAGENS,
    "Vídeos": pastas.VIDEOS,
    "Músicas": pastas.MUSICAS,
}


@dataclass
class Avaliacao:
    """O que ele encontrou. Cada arquivo é (tamanho, caminho)."""

    livre: int = 0
    total: int = 0
    quantos: int = 0
    tipos: Counter = field(default_factory=Counter)
    maiores: list = field(default_factory=list)
    temporarios: list = field(default_factory=list)
    escritos_temporarios: list = field(default_factory=list)
    # (tamanho, a cópia que sobra, a que fica)
    repetidos: list = field(default_factory=list)
    repetidos_fora: list = field(default_factory=list)
    instaladores: list = field(default_factory=list)
    # (tamanho, a ficha da Lixeira, de onde veio)
    lixo: list = field(default_factory=list)
    lixo_importante: list = field(default_factory=list)
    abrem_sozinhos: list = field(default_factory=list)
    terminou: bool = True


def importante(caminho):
    final = caminho.suffix.lower()
    return downloads.PASTAS.get(final) in PESSOAIS or final in OUTROS_IMPORTANTES


def tamanho(quanto):
    """Escreve "1,2 GB". Com menos de 1 MB, não vale mostrar o número."""
    if quanto >= 1024**3:
        return f"{quanto / 1024**3:.1f} GB".replace(".", ",")
    if not quanto:
        return "0 MB"
    return f"{quanto / 1024**2:.0f} MB" if quanto >= 1024**2 else "menos de 1 MB"


def somar(lista):
    return sum(um[0] for um in lista)


def andar(raiz, vistas):
    """Passa por todos os arquivos comuns de uma pasta, sem seguir atalhos."""
    espera = [raiz]
    while espera:
        pasta = espera.pop()
        marca = os.path.normcase(pasta)
        if marca in vistas or Path(pasta) == ULTRON:
            continue
        vistas.add(marca)
        try:
            with os.scandir(pasta) as itens:
                for item in itens:
                    if item.name.startswith(".") or item.name.lower() in PULAR:
                        continue
                    try:
                        dados = item.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if item.is_symlink() or downloads.escondido(dados):
                        continue
                    if getattr(dados, "st_reparse_tag", 0) in LIGACOES:
                        continue
                    if item.is_dir(follow_symlinks=False):
                        espera.append(item.path)
                    elif stat.S_ISREG(dados.st_mode):
                        yield Path(item.path), dados
        except OSError:
            continue  # sem acesso, ou sumiu enquanto ele olhava


def na_nuvem(caminho):
    """O que está no OneDrive some também dos outros aparelhos: ele só conta."""
    lugares = [
        os.getenv(um) for um in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
    ]
    return any(lugar and caminho.is_relative_to(lugar) for lugar in lugares)


def resumir(caminho, inteiro):
    """A "impressão digital" do arquivo. Sem "inteiro", olha só as pontas, para ser rápido."""
    conta = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        if inteiro:
            while parte := arquivo.read(PARTE):
                conta.update(parte)
        else:
            conta.update(arquivo.read(PONTA))
            arquivo.seek(-PONTA, os.SEEK_END)
            conta.update(arquivo.read(PONTA))
    return conta.digest()


def separar(caminhos, inteiro, fim):
    """Junta os arquivos com a mesma impressão digital. Devolve None se o tempo acabar."""
    grupos = defaultdict(list)
    for caminho in caminhos:
        if time.monotonic() > fim:
            return None
        with contextlib.suppress(OSError):
            grupos[resumir(caminho, inteiro)].append(caminho)
    return [grupo for grupo in grupos.values() if len(grupo) > 1]


def procurar_repetidos(por_tamanho, avaliacao, pasta_downloads, fim):
    """Acha arquivos iguais de verdade, byte por byte. Os maiores vêm primeiro."""
    for quanto in sorted(por_tamanho, reverse=True):
        candidatos = list(por_tamanho[quanto].values())
        if len(candidatos) < 2:
            continue
        for parecidos in (pontas := separar(candidatos, False, fim)) or []:
            iguais = separar(parecidos, True, fim)
            if iguais is None:
                pontas = None
                break
            for grupo in iguais:
                escolher(quanto, grupo, avaliacao, pasta_downloads)
        if pontas is None:
            avaliacao.terminou = False
            return


def escolher(quanto, grupo, avaliacao, pasta_downloads):
    """Decide qual cópia fica: de preferência fora de Downloads, e a mais antiga."""
    with contextlib.suppress(OSError):
        fica, *sobram = sorted(
            grupo,
            key=lambda um: (
                solto(um, pasta_downloads),
                um.stat().st_mtime,
                len(um.name),
            ),
        )
        for sobra in sobram:
            if sobra.samefile(fica):
                continue  # um arquivo só, com dois nomes
            if solto(sobra, pasta_downloads) and not na_nuvem(sobra):
                avaliacao.repetidos.append((quanto, sobra, fica))
            elif importante(sobra):
                avaliacao.repetidos_fora.append((quanto, sobra, fica))


def solto(caminho, pasta_downloads):
    """Diz se o arquivo está em Downloads ou nas pastas que o Ultron cria ali.

    Em outra pasta, como a de um projeto, um programa pode precisar dele.
    """
    pasta = caminho.parent
    return pasta_downloads is not None and (
        pasta == pasta_downloads
        or (pasta.parent == pasta_downloads and pasta.name in downloads.TIPOS)
    )


def temporarios():
    """O que os programas largaram na pasta temporária há mais de uma semana.

    Cada pasta conta inteira: se uma parte é recente, um programa pode estar usando.
    Devolve o que pode sair e os documentos, que alguém pode ter salvado ali sem querer.
    """
    lugar = pasta_temporaria()
    saem, escritos = [], []
    if lugar is None:
        return saem, escritos
    limite = time.time() - TEMPORARIO_VELHO
    with os.scandir(lugar) as itens:
        for item in itens:
            try:
                quanto, recente, papeis = medir(item)
            except OSError:
                continue
            if recente > limite:
                continue
            caminho = Path(item.path)
            if not papeis and importante(caminho) and item.is_file():
                # Um .txt solto é quase sempre de um programa: fica, mas não vira aviso.
                if downloads.PASTAS.get(caminho.suffix.lower()) == "Documentos":
                    continue
                papeis = [(quanto, caminho)]
            if papeis:
                escritos += papeis
            else:
                saem.append((quanto, caminho))
    return saem, escritos


def medir(item):
    """Devolve o tamanho, a data mais recente e os documentos de um arquivo ou pasta."""
    dados = item.stat(follow_symlinks=False)
    recente = max(dados.st_mtime, dados.st_ctime)
    if item.is_symlink() or getattr(dados, "st_reparse_tag", 0) in LIGACOES:
        return 0, float("inf"), []  # leva a outro lugar: não mexe
    if not item.is_dir(follow_symlinks=False):
        caminho = Path(item.path)
        papeis = (
            [(dados.st_size, caminho)] if caminho.suffix.lower() in ESCRITOS else []
        )
        return dados.st_size, recente, papeis
    total, papeis = 0, []
    with os.scandir(item.path) as dentro:
        for um in dentro:
            quanto, quando, achados = medir(um)
            total, recente = total + quanto, max(recente, quando)
            papeis += achados
    return total, recente, papeis


def pasta_temporaria():
    """Só a pasta temporária comum do Windows, para nunca limpar outra por engano."""
    casa = os.getenv("LOCALAPPDATA")
    lugar = Path(casa, "Temp") if casa and sys.platform == "win32" else None
    return lugar if lugar and lugar.is_dir() else None


def limpar_temporarios(lista):
    """Apaga a sobra dos programas. O que está em uso fica. Devolve quanto liberou."""
    liberou = 0
    for quanto, caminho in lista:
        try:
            if caminho.is_dir():
                # Com algum arquivo aberto lá dentro, o Windows não deixa mudar o nome.
                saindo = caminho.with_name(f"{caminho.name}.saindo")
                caminho.rename(saindo)
                shutil.rmtree(saindo)
            else:
                caminho.unlink()
            liberou += quanto
        except OSError:
            continue
    return liberou


def ver_lixeira(avaliacao):
    limite = time.time() - LIXO_VELHO
    for ficha, quanto, quando, origem in lixeira.listar():
        if quando < limite:
            # De uma pasta inteira não dá para saber o que tinha: conta como importante.
            seu = importante(origem) or lixeira.conteudo(ficha).is_dir()
            lista = avaliacao.lixo_importante if seu else avaliacao.lixo
            lista.append((quanto, ficha, origem))


def abrem_com_o_windows():
    """Os programas que o Windows abre ao ligar, sem os que você já desligou."""
    if sys.platform != "win32":
        return []
    import winreg

    base = r"Software\Microsoft\Windows\CurrentVersion"
    nomes = set()
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        with (
            contextlib.suppress(OSError),
            winreg.OpenKey(raiz, rf"{base}\Run") as chave,
        ):
            todos = {
                winreg.EnumValue(chave, n)[0]
                for n in range(winreg.QueryInfoKey(chave)[1])
            }
            aprovados = rf"{base}\Explorer\StartupApproved\Run"
            with contextlib.suppress(OSError), winreg.OpenKey(raiz, aprovados) as lista:
                for n in range(winreg.QueryInfoKey(lista)[1]):
                    nome, valor, _ = winreg.EnumValue(lista, n)
                    # Um número ímpar no começo quer dizer desligado.
                    if isinstance(valor, bytes) and valor and valor[0] & 1:
                        todos.discard(nome)
            nomes |= todos
    return sorted(um for um in nomes if um and "ultron" not in um.lower())


def avaliar(segundos=RAPIDO):
    """Olha as suas pastas, a temporária, a Lixeira e o disco. Não muda nada."""
    fim = time.monotonic() + segundos
    avaliacao = Avaliacao()
    disco = shutil.disk_usage(ULTRON)
    avaliacao.livre, avaliacao.total = disco.free, disco.total
    avaliacao.temporarios, avaliacao.escritos_temporarios = temporarios()
    ver_lixeira(avaliacao)
    avaliacao.abrem_sozinhos = abrem_com_o_windows()
    pasta_downloads = pastas.achar(pastas.DOWNLOADS)
    por_tamanho, vistas = defaultdict(dict), set()
    velho = time.time() - INSTALADOR_VELHO
    for raiz in PASTAS_PESSOAIS.values():
        lugar = pastas.achar(raiz)
        for caminho, dados in andar(str(lugar), vistas) if lugar else ():
            if time.monotonic() > fim:
                avaliacao.terminou = False
                break
            quanto, final = dados.st_size, caminho.suffix.lower()
            avaliacao.quantos += 1
            avaliacao.tipos[downloads.PASTAS.get(final, "Outros")] += quanto
            guardar = heapq.heappush
            if len(avaliacao.maiores) == MAIORES:
                guardar = heapq.heappushpop
            guardar(avaliacao.maiores, (quanto, caminho))
            if getattr(dados, "st_file_attributes", 0) & NA_NUVEM:
                continue
            if quanto >= REPETIDO_MINIMO:
                # O mesmo arquivo com dois nomes ocupa espaço uma vez só.
                unico = (dados.st_dev, dados.st_ino) if dados.st_ino else caminho
                por_tamanho[quanto].setdefault(unico, caminho)
            if (
                final in INSTALADORES
                and solto(caminho, pasta_downloads)
                and max(dados.st_mtime, dados.st_ctime) < velho
                and not na_nuvem(caminho)
            ):
                avaliacao.instaladores.append((quanto, caminho))
    if avaliacao.terminou:
        procurar_repetidos(por_tamanho, avaliacao, pasta_downloads, fim)
    # Um instalador repetido aparece em uma lista só.
    sobras = {um[1] for um in avaliacao.repetidos}
    avaliacao.instaladores = [
        um for um in avaliacao.instaladores if um[1] not in sobras
    ]
    for lista in (
        avaliacao.maiores,
        avaliacao.repetidos,
        avaliacao.repetidos_fora,
        avaliacao.instaladores,
        avaliacao.lixo,
        avaliacao.lixo_importante,
        avaliacao.escritos_temporarios,
    ):
        lista.sort(key=lambda um: um[0], reverse=True)
    return avaliacao


# --- O que ele conta ---


def curto(caminho):
    """Mostra o caminho a partir da sua pasta, que é o começo de todos."""
    with contextlib.suppress(ValueError):
        return str(caminho.relative_to(Path.home()))
    return str(caminho)


def linhas(lista, quantos=MAIORES):
    texto = [f"- {curto(um[-1])} ({tamanho(um[0])})" for um in lista[:quantos]]
    if len(lista) > quantos:
        texto.append(f"- e mais {len(lista) - quantos}")
    return texto


def importantes(avaliacao):
    """O que é seu e precisa da sua atenção, pelo nome."""
    partes = []
    if copias := [um for um in avaliacao.repetidos if importante(um[1])]:
        partes.append("Repetidos em Downloads, com outra cópia guardada:")
        partes += [f"- {curto(um[1])} ({tamanho(um[0])})" for um in copias[:MAIORES]]
        if len(copias) > MAIORES:
            partes.append(f"- e mais {len(copias) - MAIORES}")
    if avaliacao.repetidos_fora:
        partes.append("Repetidos em outras pastas. Não mexo neles, só você decide:")
        for quanto, sobra, fica in avaliacao.repetidos_fora[:MAIORES]:
            partes.append(
                f"- {curto(sobra)} é igual a {curto(fica)} ({tamanho(quanto)})"
            )
        if len(avaliacao.repetidos_fora) > MAIORES:
            partes.append(f"- e mais {len(avaliacao.repetidos_fora) - MAIORES}")
    if avaliacao.lixo_importante:
        partes.append("Na Lixeira há mais de 30 dias:")
        partes += linhas(avaliacao.lixo_importante)
    if avaliacao.escritos_temporarios:
        partes.append(
            "Documentos na pasta temporária, que pode ser limpa por outros programas. "
            "Se precisar deles, salve em Documentos:"
        )
        partes += linhas(avaliacao.escritos_temporarios)
    return partes


def pode_sair(avaliacao):
    """Quanto dá para liberar com o seu "sim"."""
    return sum(
        somar(lista)
        for lista in (
            avaliacao.temporarios,
            avaliacao.repetidos,
            avaliacao.instaladores,
            avaliacao.lixo,
            avaliacao.lixo_importante,
        )
    )


def contar(avaliacao):
    """O relatório inteiro, em texto."""
    usado = 100 - 100 * avaliacao.livre // max(avaliacao.total, 1)
    texto = [
        f"Disco: {tamanho(avaliacao.livre)} livres de {tamanho(avaliacao.total)}.",
        f"Em uso: {usado}%.",
        f"Suas pastas: {avaliacao.quantos} arquivos, {tamanho(avaliacao.tipos.total())}.",
    ]
    texto += [
        f"- {nome}: {tamanho(quanto)}"
        for nome, quanto in avaliacao.tipos.most_common(4)
    ]
    texto += ["", f"Dá para liberar {tamanho(pode_sair(avaliacao))}:"]
    for nome, lista in (
        ("sobra temporária dos programas", avaliacao.temporarios),
        ("arquivos repetidos em Downloads", avaliacao.repetidos),
        ("instaladores antigos em Downloads", avaliacao.instaladores),
        ("na Lixeira há mais de 30 dias", avaliacao.lixo + avaliacao.lixo_importante),
    ):
        texto.append(f"- {nome}: {len(lista)}, {tamanho(somar(lista))}")
    if seus := importantes(avaliacao):
        texto += ["", "ARQUIVOS IMPORTANTES, veja antes de decidir:", *seus]
    if avaliacao.maiores:
        texto += ["", "Os maiores das suas pastas:", *linhas(avaliacao.maiores)]
    if avaliacao.abrem_sozinhos:
        texto += [
            "",
            f"Abrem com o Windows e ocupam memória: {', '.join(avaliacao.abrem_sozinhos)}.",
            "Para desligar algum: Gerenciador de Tarefas, Aplicativos de inicialização.",
        ]
    if not avaliacao.terminou:
        texto += ["", "São muitos arquivos: não deu tempo de comparar todos."]
    return "\n".join(texto)


def relatorio():
    return f"{contar(avaliar())}\n\nPara liberar espaço, escreva: otimizar notebook"


# --- O que ele faz, com o seu "sim" ---


def mandar(lista):
    """Manda para a Lixeira e confere se chegou. Devolve quantos foram, e o tamanho."""
    foram = quanto = 0
    for tamanho_dele, caminho in lista:
        inicio = time.time()
        if not lixeira.guardar(caminho):
            continue
        foram, quanto = foram + 1, quanto + tamanho_dele
        # Se um não ficou na Lixeira, não arrisca os outros.
        if not lixeira.chegou(caminho, inicio):
            break
    return foram, quanto


def ainda_iguais(repetido):
    """Confere de novo, na hora: a cópia que fica precisa existir e ser igual."""
    _, sobra, fica = repetido
    try:
        return not sobra.samefile(fica) and resumir(sobra, True) == resumir(fica, True)
    except OSError:
        return False


def otimizar(banco, perguntar):
    """Avalia e pergunta, um grupo de cada vez. Cada "sim" vale só para a lista mostrada."""
    avaliacao = avaliar()
    liberou, foram, na_lixeira = 0, 0, 0

    def pode(acao, detalhes):
        return permissoes.pedir(banco, perguntar, acao, detalhes)

    if (lista := avaliacao.temporarios) and pode(
        f"apagar a sobra temporária dos programas ({tamanho(somar(lista))})",
        f"{len(lista)} itens sem uso há mais de 7 dias na pasta temporária do Windows. "
        "Documentos que estejam lá não são apagados.",
    ):
        liberou += limpar_temporarios(lista)
    if lista := avaliacao.lixo[:POR_VEZ]:
        nomes = "\n".join(f"{curto(um[2])} ({tamanho(um[0])})" for um in lista)
        aviso = (
            "Estão na Lixeira há mais de 30 dias. Depois disso, não dá para recuperar."
        )
        if pode(
            f"apagar de vez {len(lista)} itens antigos da Lixeira",
            f"{aviso}\n\n{nomes}",
        ):
            liberou += sum(um[0] for um in lista if lixeira.apagar(um[1]))
    if lista := avaliacao.lixo_importante[:POR_VEZ]:
        nomes = "\n".join(f"{curto(um[2])} ({tamanho(um[0])})" for um in lista)
        if pode(
            f"apagar de vez {len(lista)} itens da Lixeira que PODEM SER IMPORTANTES",
            "São documentos, fotos, vídeos ou pastas, na Lixeira há mais de 30 dias. "
            f"Depois disso, não dá para recuperar.\n\n{nomes}",
        ):
            liberou += sum(um[0] for um in lista if lixeira.apagar(um[1]))
    if lixeira.funciona():
        if lista := avaliacao.repetidos[:POR_VEZ]:
            nomes = "\n".join(
                f"{'IMPORTANTE: ' if importante(um[1]) else ''}{curto(um[1])} "
                f"({tamanho(um[0])}). Fica: {curto(um[2])}"
                for um in lista
            )
            if pode(
                f"mandar para a Lixeira {len(lista)} cópias repetidas",
                f"Cada uma é igual a outra, que continua no lugar:\n\n{nomes}",
            ):
                quais = [um[:2] for um in lista if ainda_iguais(um)]
                vez = mandar(quais)
                foram, na_lixeira = foram + vez[0], na_lixeira + vez[1]
        if lista := avaliacao.instaladores[:POR_VEZ]:
            nomes = "\n".join(f"{curto(um[1])} ({tamanho(um[0])})" for um in lista)
            if pode(
                f"mandar para a Lixeira {len(lista)} instaladores antigos",
                "Estão em Downloads há mais de 30 dias. O programa já instalado não muda. "
                "Recuse se algum deles for um programa que você abre direto dali.\n\n"
                f"{nomes}",
            ):
                vez = mandar(lista)
                foram, na_lixeira = foram + vez[0], na_lixeira + vez[1]
    texto = [f"Otimização feita. Liberei {tamanho(liberou)}."]
    if not liberou:
        texto = ["Otimização feita. Nada foi apagado de vez."]
    if foram:
        texto.append(
            f"Foram para a Lixeira {foram} arquivos, {tamanho(na_lixeira)}. O espaço só "
            "volta quando você a esvaziar, e até lá dá para recuperar tudo."
        )
    if seus := importantes(avaliacao):
        texto += ["", "Arquivos importantes que encontrei:", *seus]
    return "\n".join(texto)


def semanal():
    """A otimização que acontece sozinha. Devolve o relatório e um aviso curto."""
    avaliacao = avaliar(COMPLETO)
    liberou = limpar_temporarios(avaliacao.temporarios)
    avaliacao.temporarios = []
    avaliacao.livre = shutil.disk_usage(ULTRON).free
    resta = pode_sair(avaliacao)
    curto_ = f"Liberei {tamanho(liberou)} de sobra temporária." if liberou else ""
    if resta >= 1024**2:
        curto_ += f" Dá para liberar mais {tamanho(resta)}, com a sua autorização."
    if importantes(avaliacao):
        curto_ += " Há arquivos importantes para você olhar no notebook."
    curto_ = curto_.strip() or "Está tudo em ordem. Nada para liberar."
    texto = (
        f"Otimização da semana. {curto_}\n\n{contar(avaliacao)}\n\n"
        "Para liberar o resto, escreva: otimizar notebook"
    )
    return texto, curto_
