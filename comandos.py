"""Comandos que começam com "/". Nenhum deles envia dados ao Gemini.

Cada função recebe o banco e o texto depois do comando, e devolve a resposta.
"""

import sqlite3
import unicodedata

import arquivos
import atalhos
import copias
import memorias
import permissoes
import tarefas

AJUDA = """/tarefa comprar pão     adiciona uma tarefa
/tarefas                mostra a lista
/concluir 1             marca a tarefa 1 como feita
/prazo 1 27/12/2026     define o prazo da tarefa 1
/hora 1 15:30           avisa nesse horário (/hora 1 nunca tira o horário)
/repetir 1 mensal       repete a tarefa (diaria, semanal, mensal ou nunca)
/apagar 1               apaga a tarefa 1 de vez
/abrir youtube          abre um site ou programa da lista
/abrir                  mostra a lista do que pode ser aberto
/procurar contrato      procura arquivos pelo nome
/lembrar gosto de café  guarda um fato sobre você
/memorias               mostra os fatos guardados
/esquecer 1             apaga o fato 1 de vez
/permissoes             mostra o que você autorizou ou recusou
/copia                  faz uma cópia de segurança agora
/ajuda                  mostra esta ajuda"""


def ler_numero(texto):
    """Lê o número de uma tarefa. Devolve None se o texto for inválido."""
    # O limite de tamanho evita números grandes demais para o banco.
    if texto.isdecimal() and len(texto) <= 9:
        return int(texto)
    return None


def ajuda(banco, texto):
    return AJUDA


def tarefa(banco, texto):
    if not texto:
        return "Escreva a tarefa. Exemplo: /tarefa comprar pão"
    return f"Tarefa {tarefas.adicionar(banco, texto)} adicionada: {texto}"


def listar_tarefas(banco, texto):
    linhas = [tarefas.formatar(item) for item in tarefas.listar(banco)]
    if antigas := tarefas.concluidas_fora_da_lista(banco):
        linhas.append(f"Concluídas mais antigas, fora da lista: {antigas}")
    return "\n".join(linhas) or "Nenhuma tarefa ainda."


def concluir(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da tarefa. Exemplo: /concluir 1"
    return tarefas.concluir(banco, numero)


def prazo(banco, texto):
    parte_numero, _, parte_data = texto.partition(" ")
    numero, data = ler_numero(parte_numero), tarefas.ler_data(parte_data.strip())
    if numero is None or data is None:
        return "Informe o número e a data. Exemplo: /prazo 1 27/12/2026"
    return tarefas.definir_prazo(banco, numero, data)


def hora(banco, texto):
    parte_numero, _, parte_hora = texto.partition(" ")
    numero, horario = ler_numero(parte_numero), tarefas.ler_hora(parte_hora)
    tirar = parte_hora.strip().lower() == "nunca"
    if numero is None or (horario is None and not tirar):
        return "Informe o número e o horário. Exemplo: /hora 1 15:30"
    return tarefas.definir_hora(banco, numero, horario)


def repetir(banco, texto):
    parte_numero, _, frequencia = texto.partition(" ")
    numero = ler_numero(parte_numero)
    if numero is None:
        return "Informe o número e a frequência. Exemplo: /repetir 1 mensal"
    return tarefas.repetir(banco, numero, frequencia)


def apagar(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da tarefa. Exemplo: /apagar 1"
    if tarefas.apagar(banco, numero):
        return f"Tarefa {numero} apagada."
    return f"Não encontrei a tarefa {numero}."


def abrir(banco, texto):
    if not texto:
        return "Posso abrir: " + ", ".join(atalhos.nomes())
    return atalhos.abrir(texto)


def procurar(banco, texto):
    pasta = arquivos.pasta_escolhida()
    if pasta is None:
        return "Escolha uma pasta que exista em PASTA_ARQUIVOS, no arquivo .env."
    if not texto:
        return "Informe parte do nome. Exemplo: /procurar contrato"
    encontrados = [str(caminho) for caminho in arquivos.procurar(pasta, texto)]
    if len(encontrados) == arquivos.LIMITE:
        encontrados.append(f"Mostrando só os primeiros {arquivos.LIMITE}.")
    return "\n".join(encontrados) or "Nenhum arquivo encontrado."


def lembrar(banco, texto):
    if not texto:
        return "Escreva o fato. Exemplo: /lembrar gosto de café"
    return f"Memória {memorias.guardar(banco, texto)} guardada: {texto}"


def listar_memorias(banco, texto):
    linhas = [f"{numero}. {fato}" for numero, fato in memorias.listar(banco)]
    return "\n".join(linhas) or "Nenhuma memória ainda."


def esquecer(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da memória. Exemplo: /esquecer 1"
    if memorias.esquecer(banco, numero):
        return f"Memória {numero} apagada."
    return f"Não encontrei a memória {numero}."


def listar_permissoes(banco, texto):
    linhas = [
        f"{quando} [{'autorizado' if autorizada else 'recusado'}] {acao}"
        for quando, acao, autorizada in permissoes.listar(banco)
    ]
    return "\n".join(linhas) or "Nenhum pedido ainda."


def copia(banco, texto):
    try:
        return f"Cópia salva em {copias.copiar(banco)}"
    except (OSError, sqlite3.Error) as erro:
        return f"Não consegui fazer a cópia: {erro}"


COMANDOS = {
    "/ajuda": ajuda,
    "/tarefa": tarefa,
    "/tarefas": listar_tarefas,
    "/concluir": concluir,
    "/prazo": prazo,
    "/hora": hora,
    "/repetir": repetir,
    "/apagar": apagar,
    "/abrir": abrir,
    "/procurar": procurar,
    "/lembrar": lembrar,
    "/memorias": listar_memorias,
    "/esquecer": esquecer,
    "/permissoes": listar_permissoes,
    "/copia": copia,
}


def sem_acentos(texto):
    """Transforma "/Memórias" em "/memorias". O teclado do celular corrige sozinho."""
    separado = unicodedata.normalize("NFD", texto.lower())
    return "".join(letra for letra in separado if not unicodedata.combining(letra))


def executar(banco, mensagem):
    """Executa um comando e devolve o texto da resposta."""
    nome, *resto = mensagem.split(maxsplit=1)
    texto = "".join(resto)
    funcao = COMANDOS.get(sem_acentos(nome))
    if funcao is None:
        return "Comando desconhecido. Digite /ajuda para ver os comandos."
    return funcao(banco, texto.strip())
