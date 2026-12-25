"""Liga o notebook ao aplicativo do celular, pelo Wi-Fi e com criptografia.

O notebook cria o próprio certificado, que funciona como um documento de identidade.
O aplicativo guarda esse documento no primeiro uso e recusa qualquer outro.
"""

import hashlib
import os
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

PORTA = 8766
PORTA_BUSCA = 8767
PERGUNTA = b"ULTRON?"
RESPOSTA = b"ULTRON!"

# Este arquivo contém uma chave secreta. Ele está no .gitignore.
ARQUIVO = Path(__file__).with_name("celular.pem")


def criar_certificado(arquivo, anos=10):
    """Cria uma chave secreta com o seu certificado e guarda no arquivo."""
    chave = ec.generate_private_key(ec.SECP256R1())
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Ultron")])
    agora = datetime.now(UTC)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - timedelta(days=1))
        .not_valid_after(agora + timedelta(days=365 * anos))
        .sign(chave, hashes.SHA256())
    )
    conteudo = chave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ) + certificado.public_bytes(serialization.Encoding.PEM)
    # O modo 0o600 deixa só o dono do computador ler o arquivo (Linux e macOS).
    with open(os.open(arquivo, os.O_WRONLY | os.O_CREAT, 0o600), "wb") as destino:
        destino.write(conteudo)


def codigo():
    """Devolve o código que deve aparecer igual no celular e no notebook."""
    certificado = x509.load_pem_x509_certificate(ARQUIVO.read_bytes())
    documento = certificado.public_bytes(serialization.Encoding.DER)
    resumo = hashlib.sha256(documento).hexdigest().upper()[:16]
    return " ".join(resumo[i : i + 4] for i in range(0, 16, 4))


def criptografia():
    """Prepara a conexão segura, criando o certificado no primeiro uso."""
    if not ARQUIVO.exists():
        criar_certificado(ARQUIVO)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    contexto.load_cert_chain(ARQUIVO)
    return contexto


def responder_buscas(porta=PORTA_BUSCA):
    """Responde quando o aplicativo pergunta no Wi-Fi onde está o notebook."""
    conexao = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    conexao.bind(("", porta))

    def escutar():
        while True:
            try:
                mensagem, origem = conexao.recvfrom(64)
                if mensagem == PERGUNTA:
                    conexao.sendto(RESPOSTA, origem)
            except ConnectionError:
                continue  # O Windows avisa assim quando o celular já desligou.
            except OSError:
                return

    threading.Thread(target=escutar, daemon=True).start()
    return conexao


def endereco_na_rede():
    """Descobre o endereço do notebook no Wi-Fi. Nenhum dado é enviado."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexao:
        try:
            conexao.connect(("192.0.2.1", 9))
            return conexao.getsockname()[0]
        except OSError:
            return "não encontrado; confira o Wi-Fi"
