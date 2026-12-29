"""Assina o aplicativo do celular com a sua chave, que fica só neste notebook.

O Android só aceita uma atualização assinada com a mesma chave da primeira instalação.
Por isso, ninguém consegue trocar o seu aplicativo por outro. O formato se chama
"APK Signature Scheme v2" e é explicado em https://source.android.com/docs/security.
"""

import hashlib
import struct
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

# Esta chave é secreta. Todo arquivo .pem está no .gitignore.
CHAVE = Path(__file__).with_name("assinatura.pem")
PASTA_APLICATIVO = Path(__file__).with_name("android")

ECDSA_SHA256 = 0x0201
BLOCO_V2 = 0x7109871A
PEDACO = 1024 * 1024


def mais_novo(qual="ultron"):
    """Devolve a versão e o arquivo do aplicativo, como (2, "ultron-2.apk").

    "mensagens" é o aplicativo opcional que lê as notificações do celular.

    Se um antivírus tiver apagado o arquivo, devolve (0, None).
    """
    return max(
        (
            (int(arquivo.stem.split("-")[1]), arquivo)
            for arquivo in PASTA_APLICATIVO.glob(f"{qual}-*.apk")
        ),
        default=(0, None),
    )


def com_tamanho(*partes):
    """Junta as partes e escreve o tamanho total na frente, como o Android espera."""
    conteudo = b"".join(partes)
    return struct.pack("<I", len(conteudo)) + conteudo


def resumir(*secoes):
    """Calcula o resumo do aplicativo, em pedaços de 1 MB."""
    resumos = []
    for secao in secoes:
        for inicio in range(0, len(secao), PEDACO):
            pedaco = secao[inicio : inicio + PEDACO]
            cabecalho = b"\xa5" + struct.pack("<I", len(pedaco))
            resumos.append(hashlib.sha256(cabecalho + pedaco).digest())
    cabecalho = b"\x5a" + struct.pack("<I", len(resumos))
    return hashlib.sha256(cabecalho + b"".join(resumos)).digest()


def assinar(aplicativo, pem):
    """Recebe o aplicativo sem assinatura e devolve uma cópia assinada."""
    chave = serialization.load_pem_private_key(pem, password=None)
    certificado = x509.load_pem_x509_certificate(pem)

    # Um APK é um ZIP: os arquivos, depois o índice e, no fim, onde o índice começa.
    fim = aplicativo.rindex(b"PK\x05\x06")
    (indice,) = struct.unpack_from("<I", aplicativo, fim + 16)
    secoes = aplicativo[:indice], aplicativo[indice:fim], aplicativo[fim:]

    algoritmo = struct.pack("<I", ECDSA_SHA256)
    assinado = b"".join(
        (
            com_tamanho(com_tamanho(algoritmo, com_tamanho(resumir(*secoes)))),
            com_tamanho(
                com_tamanho(certificado.public_bytes(serialization.Encoding.DER))
            ),
            com_tamanho(),
        )
    )
    assinatura = chave.sign(assinado, ec.ECDSA(hashes.SHA256()))
    publica = chave.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    assinante = com_tamanho(
        com_tamanho(assinado),
        com_tamanho(com_tamanho(algoritmo, com_tamanho(assinatura))),
        com_tamanho(publica),
    )

    # A assinatura entra entre os arquivos e o índice.
    valor = struct.pack("<I", BLOCO_V2) + com_tamanho(assinante)
    par = struct.pack("<Q", len(valor)) + valor
    tamanho = struct.pack("<Q", len(par) + 24)
    bloco = tamanho + par + tamanho + b"APK Sig Block 42"
    novo_fim = bytearray(secoes[2])
    struct.pack_into("<I", novo_fim, 16, indice + len(bloco))
    return secoes[0] + bloco + secoes[1] + bytes(novo_fim)
