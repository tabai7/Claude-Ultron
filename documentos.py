"""Lê o texto de arquivos do Word, do Excel e do PowerPoint, sem precisar desses programas.

Por dentro, eles são arquivos ZIP com páginas em XML. Nada é mudado neles.
"""

import re
import zipfile
from xml.etree import ElementTree

TIPOS = (".docx", ".xlsx", ".pptx")
PARTE_MAXIMA = 30 * 1024 * 1024  # um arquivo pequeno pode esconder um enorme
DEFEITO = "Não consegui ler este documento. Ele pode ter senha ou estar com defeito."


def ler(caminho, maximo):
    """Devolve até "maximo" letras do documento e diz se ficou algo de fora."""
    fazer = {".docx": palavras, ".xlsx": planilhas, ".pptx": slides}
    texto = ""
    try:
        with zipfile.ZipFile(caminho) as pacote:
            for linha in fazer[caminho.suffix.lower()](pacote):
                if len(texto) + len(linha) > maximo:
                    return f"{texto}\n[O resto não coube.]"
                texto += f"{linha}\n"
    except Exception:  # noqa: BLE001 - um arquivo com defeito pode causar qualquer erro
        return DEFEITO
    return texto.strip() or "Este documento não tem texto."


def abrir(pacote, nome):
    if pacote.getinfo(nome).file_size > PARTE_MAXIMA:
        raise ValueError("grande demais")
    return ElementTree.fromstring(pacote.read(nome))


def simples(elemento):
    """O nome de um elemento, sem o endereço que o XML põe na frente."""
    return elemento.tag.rpartition("}")[2]


def dentro(elemento, nome):
    """Acha os elementos com esse nome, em ordem, sem procurar outros dentro deles.

    Uma caixa de texto do Word é um parágrafo dentro de outro: o de fora já traz tudo.
    """
    fila = [elemento]
    while fila:
        um = fila.pop()
        if simples(um) == nome:
            yield um
        else:
            fila.extend(reversed(um))


def juntar(elemento):
    """O texto de um parágrafo, com as tabulações."""
    trocas = {"tab": "\t", "br": "\n"}
    return "".join(
        (um.text or "") if simples(um) == "t" else trocas.get(simples(um), "")
        for um in elemento.iter()
    )


def palavras(pacote):
    for paragrafo in dentro(abrir(pacote, "word/document.xml"), "p"):
        if texto := juntar(paragrafo).strip():
            yield texto


def em_ordem(pacote, comeco):
    """slide2 vem antes de slide10."""
    partes = [re.fullmatch(rf"{comeco}(\d+)\.xml", um) for um in pacote.namelist()]
    return [um[0] for um in sorted(filter(None, partes), key=lambda um: int(um[1]))]


def slides(pacote):
    for numero, nome in enumerate(em_ordem(pacote, "ppt/slides/slide"), 1):
        yield f"[Slide {numero}]"
        for paragrafo in dentro(abrir(pacote, nome), "p"):
            if texto := juntar(paragrafo).strip():
                yield texto


def planilhas(pacote):
    comuns = []
    if "xl/sharedStrings.xml" in pacote.namelist():
        comuns = [
            juntar(um) for um in dentro(abrir(pacote, "xl/sharedStrings.xml"), "si")
        ]
    for numero, nome in enumerate(em_ordem(pacote, "xl/worksheets/sheet"), 1):
        yield f"[Planilha {numero}]"
        for linha in dentro(abrir(pacote, nome), "row"):
            celulas = [celula(um, comuns) for um in dentro(linha, "c")]
            if any(celulas):
                yield " | ".join(celulas)


def celula(elemento, comuns):
    """Mostra o lugar junto: "B2: 30". As células vazias não estão no arquivo."""
    if elemento.get("t") == "inlineStr":
        valor = juntar(elemento)
    else:
        valor = next((um.text or "" for um in dentro(elemento, "v")), "")
        if elemento.get("t") == "s" and valor:
            valor = comuns[int(valor)]
    return f"{elemento.get('r', '')}: {valor}" if valor else ""
