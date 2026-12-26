"""Procura, lê, cria e organiza arquivos, sempre dentro de uma única pasta.

Nada aqui apaga um arquivo nem muda o que está escrito nele.
"""

import logging
import os
import re
from pathlib import Path

LIMITE = 20
TAMANHO_MAXIMO = 20_000
PDF_MAXIMO = 50 * 1024 * 1024
TIPOS_DE_TEXTO = (".txt", ".md", ".csv", ".pdf")
# O Windows usa estes nomes para aparelhos: o texto da nota se perderia.
RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)", re.IGNORECASE)


def pasta_escolhida():
    """Devolve a pasta definida no .env, ou None se ela não servir."""
    pasta = os.getenv("PASTA_ARQUIVOS")
    return Path(pasta).resolve() if pasta and Path(pasta).is_dir() else None


def procurar(pasta, texto):
    """Devolve até LIMITE arquivos cujo nome contém o texto."""
    encontrados = []
    # os.walk percorre as subpastas e pula as que não tiver permissão de abrir.
    for atual, _, nomes in os.walk(pasta):
        for nome in sorted(nomes):
            if texto.lower() in nome.lower():
                encontrados.append(Path(atual, nome))
                if len(encontrados) == LIMITE:
                    return encontrados
    return encontrados


def localizar(pasta, nome):
    """Devolve o caminho de um arquivo de texto da pasta, ou None."""
    pasta = pasta.resolve()
    # resolve() desfaz truques como "..", que tentariam sair da pasta.
    caminho = (pasta / nome).resolve()
    permitido = caminho.is_relative_to(pasta) and caminho.is_file()
    return caminho if permitido and caminho.suffix.lower() in TIPOS_DE_TEXTO else None


def ler(caminho, pagina=1):
    """Devolve o começo do texto, até TAMANHO_MAXIMO letras.

    "pagina" só vale para PDF: é a primeira página a ler.
    """
    if caminho.suffix.lower() == ".pdf":
        return ler_pdf(caminho, pagina)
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
    # Trocar "foto.jpg" por "foto.exe" poderia transformar um arquivo em programa.
    if novo.suffix.lower() != antigo.suffix.lower() or antigo.name.startswith("."):
        raise ValueError(f"O nome novo precisa terminar em {antigo.suffix or 'nada'}.")
    if novo.exists():
        raise ValueError("Já existe um arquivo com esse nome.")
    novo.parent.mkdir(parents=True, exist_ok=True)
    antigo.rename(novo)
    return novo
