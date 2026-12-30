"""Os comandos do Ultron. Nenhum deles envia dados ao Gemini.

Eles podem ser escritos com "/", como aqui, ou sem ela: veja sem_barra.py.

Cada função recebe o banco e o texto depois do comando, e devolve a resposta.
"""

import contextlib
import re
import sqlite3
from datetime import date, timedelta

import agenda
import alertas
import arquivos
import atalhos
import automacoes
import clima
import conexoes
import copias
import datas
import desempenho
import downloads
import gastos
import inicio
import janelas
import memorias
import notebook
import otimizacao
import permissoes
import ponte_claude
import resumo
import rotinas
import som
import tarefas

AJUDA = """Escreva do seu jeito, como em uma conversa. Estes comandos são feitos na hora,
sem usar o Gemini, e não precisam de barra:

tarefa comprar pão      adiciona uma tarefa
tarefa pagar a luz amanhã às 15h
                        já guarda com a data (ou: me lembra de pagar a luz sexta)
tarefas                 mostra a lista
tarefas de hoje         ou de amanhã, da semana, atrasadas, sem prazo
o que eu fiz hoje       mostra as tarefas concluídas hoje
procurar tarefa luz     procura nas tarefas, até nas concluídas
concluir 1              marca a tarefa 1 como feita
reabrir 1               desfaz a conclusão da tarefa 1
prazo 1 27/12/2026      define o prazo da tarefa 1 (ou prazo 1 sexta)
tarefa regar as plantas ao chegar em casa
                        o celular avisa quando voltar ao Wi-Fi de casa
hora 1 15:30            avisa nesse horário (hora 1 nunca tira o horário)
repetir 1 mensal        repete a tarefa (diaria, semanal, mensal ou nunca)
apagar 1                apaga a tarefa 1 de vez
resumo                  mostra o resumo de hoje
resumo 07:30            muda a hora do aviso com o resumo (resumo nunca desliga)
resumo falado           o notebook lê o resumo na hora dele (resumo mudo desliga)
minha cidade é Recife   põe o clima no resumo (cidade: nunca tira)
bom dia                 conta o seu dia; pelo botão Falar, em voz alta
boa noite               passa o que ficou para amanhã e suspende o notebook,
                        se você autorizar
adiar 3                 passa a tarefa 3 para amanhã (adiar tudo passa todas)
gastei 30 no mercado    anota um gasto (vale ontem no fim da frase)
gastos                  mostra os totais (gastos da semana, do mês, de hoje)
limite de gastos 1500   avisa quando o mês chegar perto (limite de gastos nunca)
apagar gasto 1          apaga o gasto 1 de vez
automações              mostra o que ele pode fazer sozinho: aviso de chuva e de
                        compromissos, pausas, Downloads em ordem e outras
ligar pausas            liga uma automação (desligar pausas desfaz)
armazenamento           avalia o disco e os seus arquivos, sem mudar nada
otimizar notebook       faz a mesma avaliação e pergunta o que pode sair
abertos                 mostra os programas abertos no notebook
fechar word             fecha um programa e confere se fechou (ou fechar tudo)
desempenho              mostra a memória RAM e os programas que mais pesam
acelerar notebook       pergunta o que pode fechar e o que não precisa abrir com o
                        Windows (desfazer acelerar traz de volta)
manter spotify          nunca fecha este programa (não manter spotify desfaz)
organizar downloads     separa a pasta Downloads (desfazer downloads traz de volta)
agenda                  mostra os compromissos dos próximos 7 dias
abrir youtube           abre um site ou programa da lista
atalhos                 mostra a lista do que pode ser aberto
modo estudo: som 0, google, timer 25
                        cria um modo, que faz tudo isso de uma vez. Cabem
                        atalhos, sites, som, timer, bom dia, bloquear,
                        suspender, desligar e reiniciar
modo estudo             liga o modo (modo estudo: nunca apaga)
modo estudo às 8h dias úteis
                        ele começa sozinho (modo estudo sem horário desfaz)
modos                   mostra os seus modos, também chamados de rotinas
timer 25                avisa daqui a 25 minutos
som 30                  põe o volume do notebook em 30%
som mais                ou menos, mudo, pausar, tocar, próxima, anterior
notebook bloquear       ou suspender, desligar, reiniciar, cancelar
sem limites             abre o Ultron com o Windows e acorda o notebook
                        suspenso na hora das rotinas
abrir com o windows     só a primeira parte (não abrir com o windows desfaz)
acordar nas rotinas     só a segunda (não acordar nas rotinas desfaz)
tempo em São Paulo      mostra a previsão do tempo
procurar arquivo conta  procura arquivos pelo nome
lembrar: gosto de café  guarda um fato sobre você
memórias                mostra os fatos guardados
esquecer 1              apaga o fato 1 de vez
permissões              mostra o que você autorizou ou recusou
conexões                mostra os serviços ligados ao Ultron
conectar clima api https://api.exemplo.com
                        liga um serviço (api ou mcp)
desconectar clima       desliga esse serviço
claude                  deixa o aplicativo do Claude usar o Ultron
cópia                   faz uma cópia de segurança agora
ajuda                   mostra esta ajuda

Na conversa, também posso usar o mouse e o teclado do notebook e rodar códigos. Mostro
tudo antes e só faço com a sua autorização.

Com a barra, como em /apagar 1, eles também funcionam e não pedem permissão."""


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
        return "Escreva a tarefa. Exemplo: tarefa comprar pão"
    return f"Tarefa {tarefas.adicionar(banco, texto)} adicionada: {texto}"


def listar_tarefas(banco, texto):
    if (qual := atalhos.sem_acentos(texto)) in tarefas.FILTROS:
        achadas = tarefas.filtrar(banco, qual)
        return "\n".join(map(tarefas.formatar, achadas)) or tarefas.FILTROS[qual]
    linhas = [tarefas.formatar(item) for item in tarefas.listar(banco)]
    if antigas := tarefas.concluidas_fora_da_lista(banco):
        linhas.append(f"Concluídas mais antigas, fora da lista: {antigas}")
    return "\n".join(linhas) or "Nenhuma tarefa ainda."


def procurar_tarefa(banco, texto):
    if not texto:
        return "Informe parte do texto. Exemplo: procurar tarefa dentista"
    achadas = tarefas.procurar(banco, texto)
    return "\n".join(map(tarefas.formatar, achadas)) or "Nenhuma tarefa encontrada."


def concluir(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da tarefa. Exemplo: concluir 1"
    return tarefas.concluir(banco, numero)


def reabrir(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da tarefa. Exemplo: reabrir 1"
    return tarefas.reabrir(banco, numero)


def prazo(banco, texto):
    parte_numero, _, parte_data = texto.partition(" ")
    numero, data = ler_numero(parte_numero), tarefas.ler_data(parte_data.strip())
    data = data or datas.ler_dia(atalhos.sem_acentos(parte_data))
    if numero is None or data is None:
        return "Informe o número e a data. Exemplo: prazo 1 27/12/2026, ou prazo 1 sexta"
    return tarefas.definir_prazo(banco, numero, data)


def hora(banco, texto):
    parte_numero, _, parte_hora = texto.partition(" ")
    numero, horario = ler_numero(parte_numero), tarefas.ler_hora(parte_hora)
    tirar = parte_hora.strip().lower() == "nunca"
    if numero is None or (horario is None and not tirar):
        return "Informe o número e o horário. Exemplo: hora 1 15:30"
    return tarefas.definir_hora(banco, numero, horario)


def repetir(banco, texto):
    parte_numero, _, frequencia = texto.partition(" ")
    numero = ler_numero(parte_numero)
    if numero is None:
        return "Informe o número e a frequência. Exemplo: repetir 1 mensal"
    return tarefas.repetir(banco, numero, frequencia)


def apagar(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da tarefa. Exemplo: apagar 1"
    if tarefas.apagar(banco, numero):
        return f"Tarefa {numero} apagada."
    return f"Não encontrei a tarefa {numero}."


def adiar(banco, texto):
    if atalhos.sem_acentos(texto) in ("", "tudo", "todas"):
        return automacoes.adiar(banco, [])
    numeros = [ler_numero(um) for um in re.split(r"[ ,e]+", texto) if um]
    if None in numeros:
        return "Informe os números. Exemplo: adiar 3 5"
    return automacoes.adiar(banco, numeros)


def gasto(banco, texto):
    lido = gastos.ler(f"gastei {texto}")
    if lido is None:
        return "Diga o valor e onde foi. Exemplo: gastei 30 no mercado"
    return gastos.confirmar(banco, gastos.anotar(banco, *lido))


def ver_gastos(banco, texto):
    nome = re.sub(
        r"^(d[aeo]|n[ao]|est[ea]|neste|nesta) ", "", atalhos.sem_acentos(texto)
    )
    if not nome:
        return gastos.relatorio(banco)
    if nome not in gastos.PERIODOS:
        return f"Use um destes: {', '.join(gastos.PERIODOS)}. Exemplo: gastos semana"
    return gastos.contar(banco, nome)


def limite_gastos(banco, texto):
    if not texto:
        return gastos.descrever_limite(banco)
    if atalhos.sem_acentos(texto) == "nunca":
        return gastos.definir_limite(banco, None)
    valor = gastos.ler_valor(re.sub(r" ?reais$", "", texto.lower()))
    if valor is None:
        return "Informe o valor. Exemplo: limite de gastos 1500"
    return gastos.definir_limite(banco, valor)


def apagar_gasto(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número do gasto. Exemplo: apagar gasto 1"
    if gastos.apagar(banco, numero):
        return f"Gasto {numero} apagado."
    return f"Não encontrei o gasto {numero}."


def ver_automacoes(banco, texto):
    return automacoes.descrever(banco)


def ligar(banco, texto):
    return automacoes.ligar(banco, texto)


def desligar(banco, texto):
    return automacoes.ligar(banco, texto, sim=False)


def arrumar_downloads(banco, texto):
    return (
        downloads.desfazer(banco) if texto == "desfazer" else downloads.arrumar(banco)
    )


def ver_abertos(banco, texto):
    return janelas.relatorio()


def ver_desempenho(banco, texto):
    return desempenho.relatorio(banco)


def acelerar(banco, texto):
    # Com a barra, não há como perguntar: ele só mostra.
    if texto == "desfazer":
        return desempenho.desfazer(banco)
    return desempenho.relatorio(banco)


def manter(banco, texto):
    return desempenho.manter(banco, texto)


def nao_manter(banco, texto):
    return desempenho.manter(banco, texto, sim=False)


def armazenamento(banco, texto):
    return otimizacao.relatorio()


def ver_resumo(banco, texto):
    if texto in ("falado", "mudo"):
        return resumo.falar_sozinho(banco, texto == "falado")
    if texto:
        hora = tarefas.ler_hora(texto)
        if hora is None and texto.lower() != "nunca":
            return "Informe o horário. Exemplo: resumo 07:30"
        return resumo.definir(banco, hora)
    if agenda.ligada():
        # Sem internet, mostra o que já tinha sido lido.
        with contextlib.suppress(agenda.ErroAgenda):
            agenda.compromissos(date.today(), date.today())
    hora = resumo.horario(banco)
    aviso = f"O aviso chega às {hora}." if hora else "O aviso está desligado."
    return f"{resumo.do_dia(banco, date.today()) or 'Nada para hoje.'}\n\n{aviso}"


def ver_agenda(banco, texto):
    if not agenda.ligada():
        return (
            "A agenda está desligada. Veja no README.md como preencher AGENDA_GOOGLE."
        )
    hoje = date.today()
    try:
        lista = agenda.compromissos(hoje, hoje + timedelta(days=6))
    except agenda.ErroAgenda as erro:
        return str(erro)
    return agenda.formatar(lista) or "Nenhum compromisso nos próximos 7 dias."


def abrir(banco, texto):
    if not texto:
        return "Posso abrir: " + ", ".join(atalhos.nomes())
    return atalhos.abrir(texto)


def cidade(banco, texto):
    if not texto:
        return "Diga a cidade. Exemplo: minha cidade é Recife"
    return resumo.definir_cidade(banco, None if texto.lower() == "nunca" else texto)


def timer(banco, texto):
    minutos = ler_numero(re.sub(r" ?min(utos?)?$", "", texto))
    if minutos is None:
        return "Diga quantos minutos. Exemplo: timer 25"
    return alertas.timer(banco, minutos)


def rotina(banco, texto):
    if not texto:
        linhas = rotinas.descrever(banco)
        return "\n".join(linhas) or "Nenhum modo ainda. Veja como criar em ajuda"
    if sem_hora := re.fullmatch(r"(.+) sem hor[aá]rio", texto, re.IGNORECASE):
        return rotinas.marcar(banco, sem_hora[1], None)
    if com_hora := re.fullmatch(
        r"(.+) [àa]s (\d{1,2}(?::\d\d|h\d{0,2}))(?:,? (.+))?", texto, re.IGNORECASE
    ):
        return marcar_rotina(banco, *com_hora.groups())
    nome, criar, lista = texto.partition(":")
    nome = nome.strip()
    if not criar:
        return rotinas.abrir(banco, nome)
    if lista.strip().lower() == "nunca":
        apagou = rotinas.apagar(banco, nome)
        return f"Rotina {nome} apagada." if apagou else f"Não tenho a rotina {nome}."
    itens = [item.strip() for item in lista.split(",") if item.strip()]
    return rotinas.guardar(banco, nome, itens)


def marcar_rotina(banco, texto, hora, dias):
    """Marca o horário de uma rotina, que também pode ser criada na mesma frase."""
    hora, dias = tarefas.ler_hora(hora), rotinas.ler_dias(dias or "")
    if hora is None or dias is None:
        return "Não entendi. Exemplo: modo estudo às 8h dias úteis"
    nome, criar, lista = texto.partition(":")
    if criar:
        itens = [item.strip() for item in lista.split(",") if item.strip()]
        if motivo := rotinas.problema(nome.strip(), itens):
            return f"Nada foi salvo. {motivo}"
        rotinas.guardar(banco, nome.strip(), itens)
    return rotinas.marcar(banco, nome.strip(), hora, dias)


def controlar_som(banco, texto):
    pedido = som.ler(texto)
    if pedido is None:
        return "Exemplos: som 30, som mais, som menos 20, som mudo, som pausar"
    return som.executar(*pedido)


def procurar(banco, texto):
    pasta = arquivos.pasta_escolhida()
    if pasta is None:
        return "A pasta escrita em PASTA_ARQUIVOS, no arquivo .env, não existe."
    texto = re.sub(r"^arquivos? ", "", texto, flags=re.IGNORECASE)
    if not texto:
        return "Informe parte do nome. Exemplo: procurar arquivo contrato"
    achados, viu_tudo = arquivos.procurar(pasta, texto)
    encontrados = [str(caminho) for caminho in achados]
    if len(encontrados) == arquivos.LIMITE:
        encontrados.append(f"Mostrando só os primeiros {arquivos.LIMITE}.")
    if not viu_tudo:
        encontrados.append(arquivos.FALTOU)
    return "\n".join(encontrados) or "Nenhum arquivo encontrado."


def lembrar(banco, texto):
    if not texto:
        return "Escreva o fato. Exemplo: lembrar: gosto de café"
    return f"Memória {memorias.guardar(banco, texto)} guardada: {texto}"


def listar_memorias(banco, texto):
    linhas = [f"{numero}. {fato}" for numero, fato in memorias.listar(banco)]
    return "\n".join(linhas) or "Nenhuma memória ainda."


def esquecer(banco, texto):
    numero = ler_numero(texto)
    if numero is None:
        return "Informe o número da memória. Exemplo: esquecer 1"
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


def controlar_notebook(banco, texto):
    return notebook.energia(atalhos.sem_acentos(texto))


def tempo(banco, texto):
    texto = re.sub(r"^em ", "", texto, flags=re.IGNORECASE)
    return clima.previsao(texto) if texto else "Diga a cidade. Exemplo: tempo em Recife"


def listar_conexoes(banco, texto):
    linhas = [f"{nome} ({tipo}): {onde}" for nome, tipo, onde in conexoes.listar(banco)]
    return "\n".join(linhas) or "Nenhuma conexão. Veja como criar uma em ajuda"


def conectar(banco, texto):
    partes = texto.split()
    if len(partes) != 3:
        return "Exemplo: conectar clima api https://api.exemplo.com"
    return conexoes.guardar(banco, partes[0], partes[1].lower(), partes[2])


def desconectar(banco, texto):
    if conexoes.apagar(banco, texto):
        return f"Conexão {texto} apagada."
    return "Não tenho essa conexão. Veja a lista em conexoes"


def abrir_sozinho(banco, texto):
    return inicio.abrir_com_o_windows(texto != "nunca")


def acordar(banco, texto):
    return inicio.acordar_nas_rotinas(banco, texto != "nunca")


def sem_limites(banco, texto):
    return inicio.sem_limites(banco)


def ligar_claude(banco, texto):
    return ponte_claude.configurar()


COMANDOS = {
    "/ajuda": ajuda,
    "/tarefa": tarefa,
    "/tarefas": listar_tarefas,
    "/procurar-tarefa": procurar_tarefa,
    "/concluir": concluir,
    "/reabrir": reabrir,
    "/prazo": prazo,
    "/hora": hora,
    "/repetir": repetir,
    "/apagar": apagar,
    "/resumo": ver_resumo,
    "/adiar": adiar,
    "/gasto": gasto,
    "/gastos": ver_gastos,
    "/limite-gastos": limite_gastos,
    "/apagar-gasto": apagar_gasto,
    "/automacoes": ver_automacoes,
    "/ligar": ligar,
    "/desligar": desligar,
    "/downloads": arrumar_downloads,
    "/armazenamento": armazenamento,
    "/abertos": ver_abertos,
    # Com a barra, não há como perguntar: ele só mostra.
    "/fechar": ver_abertos,
    "/desempenho": ver_desempenho,
    "/acelerar": acelerar,
    "/manter": manter,
    "/nao-manter": nao_manter,
    # Com a barra, não há como perguntar: ele só avalia.
    "/otimizar": armazenamento,
    "/agenda": ver_agenda,
    "/abrir": abrir,
    "/atalhos": abrir,
    "/rotina": rotina,
    "/rotinas": rotina,
    "/modo": rotina,
    "/modos": rotina,
    "/timer": timer,
    "/cidade": cidade,
    "/som": controlar_som,
    "/procurar": procurar,
    "/lembrar": lembrar,
    "/memorias": listar_memorias,
    "/esquecer": esquecer,
    "/permissoes": listar_permissoes,
    "/copia": copia,
    "/notebook": controlar_notebook,
    "/tempo": tempo,
    "/conexoes": listar_conexoes,
    "/conectar": conectar,
    "/desconectar": desconectar,
    "/claude": ligar_claude,
    "/abrir-com-o-windows": abrir_sozinho,
    "/acordar-nas-rotinas": acordar,
    "/sem-limites": sem_limites,
}


def executar(banco, mensagem):
    """Executa um comando e devolve o texto da resposta."""
    nome, *resto = mensagem.split(maxsplit=1)
    texto = "".join(resto)
    funcao = COMANDOS.get(atalhos.sem_acentos(nome))
    if funcao is None:
        return "Comando desconhecido. Escreva ajuda para ver os comandos."
    return funcao(banco, texto.strip())
