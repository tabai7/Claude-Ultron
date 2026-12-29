"""Procura, lê, abre, cria e organiza arquivos, sempre dentro da sua pasta.

Sem uma pasta no .env, vale a sua pasta de usuário inteira, menos as partes escondidas,
onde os programas guardam senhas, e a do próprio Ultron. Nada aqui apaga de vez nem muda
o que está escrito em um arquivo.
"""

import contextlib
import logging
import os
import re
import sys
import time
from collections import deque
from pathlib import Path

import atalhos
import documentos
import lixeira
import pastas

LIMITE = 20
JUNCAO = 0xA0000003  # como o Windows marca uma pasta que só aponta para outra
PACIENCIA = 12  # segundos procurando
FALTOU = "Parei depois de um tempo e não olhei tudo. O arquivo pode estar em uma pasta mais funda."
TAMANHO_MAXIMO = 20_000
PDF_MAXIMO = 50 * 1024 * 1024
TIPOS_DE_TEXTO = (".txt", ".md", ".csv", ".pdf", *documentos.TIPOS)
IMAGENS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
IMAGEM_MAXIMA = 12 * 1024 * 1024
# O Windows usa estes nomes para aparelhos: o texto da nota se perderia.
RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)", re.IGNORECASE)


ULTRON = Path(__file__).resolve().parent
# O que abre em um leitor, e nunca o que roda como um programa.
ABREM = {
    ".pdf", ".txt", ".md", ".csv", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx",
    ".ods", ".ppt", ".pptx", ".odp", ".epub", ".jpg", ".jpeg", ".png", ".gif", ".bmp",
    ".webp", ".heic", ".mp3", ".m4a", ".wav", ".ogg", ".flac", ".mp4", ".mkv", ".avi",
    ".mov", ".webm",
}  # fmt: skip
NOMES_DAS_PASTAS = {
    "downloads": pastas.DOWNLOADS,
    "imagens": pastas.IMAGENS,
    "fotos": pastas.IMAGENS,
    "area de trabalho": pastas.MESA,
    "documentos": pastas.DOCUMENTOS,
    "videos": pastas.VIDEOS,
    "musicas": pastas.MUSICAS,
}


def pasta_escolhida():
    """Devolve a pasta do .env ou, se ele não disser, a sua pasta de usuário.

    Devolve None se a pasta escrita no .env não existir.
    """
    pasta = os.getenv("PASTA_ARQUIVOS") or Path.home()
    return Path(pasta).resolve() if Path(pasta).is_dir() else None


def pasta_das_notas():
    """Onde as notas novas são criadas."""
    if os.getenv("PASTA_ARQUIVOS"):
        return pasta_escolhida()
    return pastas.achar(pastas.DOCUMENTOS) or pasta_escolhida()


def reservado(pasta, caminho):
    """Diz se está em um lugar escondido, ou na pasta do Ultron, que guarda as chaves."""
    partes = caminho.relative_to(pasta).parts
    if any(parte.startswith(".") or parte.lower() == "appdata" for parte in partes):
        return True
    return ULTRON.is_relative_to(pasta) and caminho.is_relative_to(ULTRON)


def desvio(item):
    """Diz se a pasta é só um atalho antigo do Windows para outra."""
    ligacao = getattr(item.stat(follow_symlinks=False), "st_reparse_tag", 0)
    return ligacao == JUNCAO


def procurar(pasta, texto):
    """Devolve até LIMITE arquivos cujo nome contém o texto, e se deu para olhar tudo.

    Começa pelas pastas de cima, como Downloads e Documentos, e desce aos poucos: assim o
    que você guardou aparece logo. Uma pasta enorme pode passar de meio minuto.
    """
    encontrados, texto = [], texto.lower()
    ultron = os.path.normcase(ULTRON)
    fila = deque([os.path.realpath(pasta)])
    fim = time.monotonic() + PACIENCIA
    while fila:
        if time.monotonic() > fim:
            return encontrados, False
        atual = fila.popleft()
        if os.path.normcase(atual) == ultron:
            continue
        # Há pastas que o Windows não deixa abrir.
        with contextlib.suppress(OSError), os.scandir(atual) as itens:
            for item in sorted(itens, key=lambda um: um.name):
                nome = item.name.lower()
                if item.is_dir(follow_symlinks=False):
                    # Um atalho do Windows para outra pasta poderia dar voltas sem fim.
                    if not (nome.startswith(".") or nome == "appdata" or desvio(item)):
                        fila.append(item.path)
                elif texto in nome:
                    encontrados.append(Path(item.path))
                    if len(encontrados) == LIMITE:
                        return encontrados, True
    return encontrados, True


def achar(pasta, nome):
    """Devolve o caminho de um arquivo ou pasta que você pode usar, ou None."""
    pasta = pasta.resolve()
    # resolve() desfaz truques como "..", que tentariam sair da pasta.
    caminho = (pasta / nome).resolve()
    if not caminho.is_relative_to(pasta) or reservado(pasta, caminho):
        return None
    return caminho if caminho.exists() else None


def localizar(pasta, nome):
    """Devolve o caminho de um arquivo de texto da pasta, ou None."""
    caminho = achar(pasta, nome)
    permitido = caminho and caminho.is_file()
    return caminho if permitido and caminho.suffix.lower() in TIPOS_DE_TEXTO else None


def achar_para_abrir(pasta, nome):
    """Devolve um documento ou uma pasta para abrir na tela, ou None."""
    if conhecida := NOMES_DAS_PASTAS.get(atalhos.sem_acentos(nome).strip()):
        return pastas.achar(conhecida)
    caminho = achar(pasta, nome)
    if caminho and (caminho.is_dir() or caminho.suffix.lower() in ABREM):
        return caminho
    return None


def abrir(caminho):
    """Abre no programa de sempre, como dois cliques. Devolve False se não der."""
    if sys.platform != "win32":
        return False
    try:
        os.startfile(caminho)
    except OSError:
        return False
    return True


def jogar_fora(caminho):
    """Manda um arquivo para a Lixeira. Devolve False se ele continua onde estava."""
    # Sem a Lixeira, o Windows apagaria de vez.
    return caminho.is_file() and lixeira.funciona() and lixeira.guardar(caminho)


def ler(caminho, pagina=1):
    """Devolve o começo do texto, até TAMANHO_MAXIMO letras.

    "pagina" só vale para PDF: é a primeira página a ler.
    """
    if caminho.suffix.lower() == ".pdf":
        return ler_pdf(caminho, pagina)
    if caminho.suffix.lower() in documentos.TIPOS:
        return documentos.ler(caminho, TAMANHO_MAXIMO)
    try:
        with open(caminho, encoding="utf-8-sig") as arquivo:
            return arquivo.read(TAMANHO_MAXIMO)
    except UnicodeDecodeError:
        # Alguns programas antigos do Windows salvam os acentos de outro jeito.
        with open(caminho, encoding="cp1252", errors="replace") as arquivo:
            return arquivo.read(TAMANHO_MAXIMO)


def ler_pdf(caminho, pagina=1):
    """Devolve o texto de um PDF a partir de uma página, e diz onde parou."""
    if caminho.stat().st_size > PDF_MAXIMO:
        return "Este PDF é grande demais para ler."
    # Só é carregada quando você lê um PDF, para não ocupar a memória o tempo todo.
    import pypdf

    # Muitos PDFs têm pequenos defeitos, e a biblioteca reclamaria de cada um na tela.
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        documento = pypdf.PdfReader(caminho)
        if documento.is_encrypted and not documento.decrypt(""):
            return "Este PDF tem senha. Não consigo ler."
        total = len(documento.pages)
        primeira = min(max(1, pagina), total)
        texto, ultima = "", primeira
        for numero in range(primeira, total + 1):
            nova = (documento.pages[numero - 1].extract_text() or "").strip() + "\n"
            # Para antes de cortar uma página ao meio, para poder continuar por ela.
            if texto.strip() and len(texto) + len(nova) > TAMANHO_MAXIMO:
                break
            texto, ultima = texto + nova, numero
    except Exception:  # noqa: BLE001 - um PDF com defeito pode causar qualquer erro
        return "Não consegui ler este PDF. O arquivo pode estar com defeito."
    if not texto.strip():
        return "Este PDF não tem texto: as páginas devem ser fotos ou digitalizações."
    aviso = f"[Páginas {primeira} a {ultima} de {total}.]\n"
    return aviso + texto[:TAMANHO_MAXIMO]


def nome_de_nota(nome):
    """Devolve um nome seguro terminado em .txt, ou None se for inválido."""
    nome = nome.strip().removesuffix(".txt").rstrip()
    valido = re.fullmatch(r"\w[\w \-]{0,79}", nome) and not RESERVADOS.fullmatch(nome)
    return f"{nome}.txt" if valido else None


def criar(pasta, nome, texto):
    """Cria um arquivo novo. Dá FileExistsError se o nome já estiver em uso."""
    caminho = pasta / nome
    # O modo "x" só cria: ele nunca substitui um arquivo existente.
    with open(caminho, "x", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    return caminho


def mover(pasta, origem, destino):
    """Muda um arquivo de lugar ou de nome, dentro da pasta. Devolve o novo caminho.

    Dá ValueError, com o motivo, se não puder. Nunca substitui outro arquivo.
    """
    pasta = pasta.resolve()
    antigo = (pasta / origem).resolve()
    if destino.endswith(("/", "\\")):
        destino += antigo.name  # só a pasta foi dita: o nome continua o mesmo
    partes = Path(destino.replace("\\", "/")).parts
    nomes = [Path(parte).stem for parte in partes]
    if not antigo.is_relative_to(pasta) or not antigo.is_file():
        raise ValueError("Não encontrei esse arquivo na pasta.")
    if reservado(pasta, antigo):
        raise ValueError("Esse arquivo fica em um lugar reservado.")
    if not partes or not all(
        re.fullmatch(r"\w[\w .,()+-]{0,99}", parte) and parte[-1] not in " ."
        for parte in partes
    ):
        raise ValueError("Nome inválido. Use letras, números, espaços e hífens.")
    if any(RESERVADOS.fullmatch(nome) for nome in nomes):
        raise ValueError("O Windows não aceita esse nome.")
    novo = pasta.joinpath(*partes).resolve()
    if not novo.is_relative_to(pasta):
        raise ValueError("O destino precisa ficar dentro da pasta.")
    if reservado(pasta, novo):
        raise ValueError("Esse destino é um lugar reservado.")
    # Trocar "foto.jpg" por "foto.exe" poderia transformar um arquivo em programa.
    if novo.suffix.lower() != antigo.suffix.lower() or antigo.name.startswith("."):
        raise ValueError(f"O nome novo precisa terminar em {antigo.suffix or 'nada'}.")
    if novo.exists():
        raise ValueError("Já existe um arquivo com esse nome.")
    novo.parent.mkdir(parents=True, exist_ok=True)
    antigo.rename(novo)
    return novo
