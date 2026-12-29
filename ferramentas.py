"""Funções que o Gemini pode pedir para o Ultron executar durante a conversa."""

import time
from datetime import date, datetime, timedelta

import agenda
import ajustes
import alertas
import aparelho
import arquivos
import atalhos
import automacoes
import clima
import codigos
import conexoes
import desempenho
import downloads
import gastos
import inicio
import janelas
import maos
import memorias
import notebook
import otimizacao
import permissoes
import repositorios
import resumo
import rotinas
import seguranca
import som
import tarefas

RECUSADO = "O usuário não autorizou. Nada foi feito. Não insista."
SEM_PASTA = "A pasta escrita em PASTA_ARQUIVOS, no .env, não existe."


def criar_ferramentas(
    banco, avisar, perguntar, foto=False, olhar=None, celular=None, leitor="Gemini"
):
    """Cria as funções que o Gemini pode pedir para o programa executar.

    O Gemini lê o nome, os parâmetros e a descrição de cada função para
    decidir quando usá-la. Quem executa é sempre este programa. As ações mais
    delicadas passam antes por autorizado().

    "avisar" e "perguntar" mostram textos e pedidos no terminal ou na tela. Com uma
    foto, só existem as ferramentas que servem para ela.

    "olhar" envia uma imagem ao Gemini e devolve a resposta. "celular" entrega uma ordem
    ao aplicativo; só existe quando a mensagem veio dele. "leitor" é o nome de quem vai
    receber os textos lidos, para o pedido de permissão dizer a verdade.
    """
    # Uma foto, um arquivo ou um convite podem ter ordens escritas por outra pessoa.
    # Depois que o Gemini lê algo assim, toda ação da mesma resposta pede permissão.
    leu_de_fora = foto

    def recebido(texto):
        nonlocal leu_de_fora
        leu_de_fora = True
        return texto

    def de_fora(texto):
        """Recebe um texto da internet, se ele não tiver uma chave sua."""
        return seguranca.BLOQUEADO if seguranca.tem_chave(texto) else recebido(texto)

    def permitido(acao, detalhes=""):
        return not leu_de_fora or autorizado(acao, detalhes)

    def nome_da(numero):
        """Mostra o nome da tarefa no pedido de permissão, e não só o número."""
        tarefa = tarefas.buscar(banco, numero)
        return f"a tarefa {numero}" + (f": {tarefa[1]}" if tarefa else "")

    def feito(texto):
        # Mostra o que foi feito de verdade, pois o Gemini pode se enganar.
        avisar(texto)
        return texto

    def autorizado(acao, detalhes=""):
        return permissoes.pedir(banco, perguntar, acao, detalhes)

    def conferir(prazo, hora, repete):
        """Devolve a data, a hora e, se algo estiver errado, o problema."""
        data = tarefas.ler_data(prazo) if prazo else None
        horario = tarefas.ler_hora(hora) if hora else None
        problema = ""
        if prazo and data is None:
            problema = "prazo inválido. Use DD/MM/AAAA."
        elif hora and horario is None:
            problema = "hora inválida. Use HH:MM."
        elif repete and repete not in tarefas.FREQUENCIAS:
            problema = "em repete, use diaria, semanal ou mensal."
        # Só a hora não diz em que dia da semana ou do mês a tarefa se repete.
        elif repete and not data and not (repete == "diaria" and horario):
            problema = "diga no prazo a primeira data em que ela acontece."
        passou = data and horario and tarefas.momento(data, horario) < datetime.now()
        if passou and not repete and not problema:
            problema = "esse horário já passou. Pergunte o dia e a hora."
        return data, horario, problema

    def descrever(descricao, data, horario, repete=""):
        partes = [f"{data:%d/%m/%Y}" if data else "", horario or "", repete]
        detalhes = " ".join(parte for parte in partes if parte)
        return f"{descricao} ({detalhes})" if detalhes else descricao

    def adicionar_tarefa(
        descricao: str, prazo: str = "", hora: str = "", repete: str = ""
    ) -> str:
        """Adiciona uma tarefa ou um lembrete. Só a descrição é obrigatória.

        O prazo usa o formato DD/MM/AAAA. Com a hora, no formato HH:MM, o usuário
        recebe um aviso nesse horário. Se ele disse a hora, mas não o dia, deixe o
        prazo vazio: o programa escolhe entre hoje e amanhã.
        Em repete, use diaria para todo dia, semanal para toda semana ou toda segunda, e
        mensal só para todo mês. As duas últimas exigem no prazo a primeira data. Para
        dois dias da semana, adicione duas tarefas.
        Para lembrar quando ele chegar em casa, termine a descrição com "ao chegar em
        casa" e deixe o prazo e a hora vazios: o celular avisa ao voltar ao Wi-Fi de lá.
        """
        data, horario, problema = conferir(prazo, hora, repete)
        if problema:
            return f"Nada foi salvo: {problema}"
        pedido = descrever(descricao, data, horario, repete)
        if not permitido(f"guardar a tarefa: {pedido}"):
            return RECUSADO
        numero = tarefas.adicionar(banco, descricao, data, horario)
        if repete:
            tarefas.repetir(banco, numero, repete)
        detalhes = tarefas.detalhes(tarefas.buscar(banco, numero))
        return feito(
            f"Tarefa {numero} adicionada: {descricao}"
            + (f" (prazo: {detalhes})" if detalhes else "")
        )

    def guardar_tarefas_da_foto(tarefas_lidas: list[str]) -> str:
        """Guarda as tarefas e os compromissos que estão na foto, todos de uma vez.

        O programa mostra a lista ao usuário, que confere e autoriza. Escreva um texto
        por tarefa, com três partes separadas por |: a descrição, a data em DD/MM/AAAA e
        a hora em HH:MM. Deixe vazia a parte que não estiver na foto. Exemplos:
        "Consulta com o dentista | 14/01/2027 | 15:30" e "Comprar pão | |".
        """
        prontas = []
        for linha in tarefas_lidas:
            partes = [parte.strip() for parte in linha.split("|")] + ["", ""]
            descricao, prazo, hora = partes[:3]
            data, horario, problema = conferir(prazo, hora, "")
            if not descricao or problema:
                return f"Nada foi salvo. Em {linha}: {problema or 'falta a descrição.'}"
            prontas.append((descricao, data, horario))
        if not prontas:
            return "Nada foi salvo: a lista está vazia."
        lista = "\n".join(descrever(*pronta) for pronta in prontas)
        if not autorizado(
            "guardar o que leu na foto. Confira as datas e horas:", lista
        ):
            return RECUSADO
        for pronta in prontas:
            numero = tarefas.adicionar(banco, *pronta)
            feito(f"Tarefa {numero} adicionada: {descrever(*pronta)}")
        return f"{len(prontas)} tarefa(s) guardada(s):\n{lista}"

    def listar_tarefas() -> str:
        """Lista as tarefas pendentes e as últimas concluídas, com seus números."""

        def montar(tarefa):
            partes = [f"tarefa {tarefa[0]}: {tarefa[1]}"]
            partes += [tarefas.detalhes(tarefa), tarefas.contagem(tarefa)]
            return ", ".join(parte for parte in partes if parte)

        # Separadas e contadas, para o Gemini não esquecer nenhuma pendente.
        lista = tarefas.listar(banco)
        pendentes = [montar(tarefa) for tarefa in lista if not tarefa[2]]
        feitas = [montar(tarefa) for tarefa in lista if tarefa[2]]
        total = len(feitas) + tarefas.concluidas_fora_da_lista(banco)
        linhas = [f"PENDENTES: {len(pendentes)}", *pendentes]
        linhas += [f"CONCLUÍDAS: {total}. As últimas são:", *feitas] if feitas else []
        return "\n".join(linhas)

    def concluir_tarefa(numero: int) -> str:
        """Marca como concluída a tarefa com este número."""
        if not permitido(f"concluir {nome_da(numero)}"):
            return RECUSADO
        return feito(tarefas.concluir(banco, numero))

    def reabrir_tarefa(numero: int) -> str:
        """Desfaz a conclusão de uma tarefa, para ela voltar às pendentes."""
        if not permitido(f"reabrir {nome_da(numero)}"):
            return RECUSADO
        return feito(tarefas.reabrir(banco, numero))

    def definir_prazo(numero: int, prazo: str) -> str:
        """Define o prazo de uma tarefa, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo)
        if data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        if not permitido(f"mudar o prazo para {prazo}: {nome_da(numero)}"):
            return RECUSADO
        return feito(tarefas.definir_prazo(banco, numero, data))

    def definir_hora(numero: int, hora: str) -> str:
        """Define o horário do aviso de uma tarefa, em HH:MM. Vazio tira o horário."""
        horario = tarefas.ler_hora(hora) if hora else None
        if hora and horario is None:
            return "Nada foi salvo: hora inválida. Use HH:MM."
        if not permitido(f"mudar a hora para {hora or 'nenhuma'}: {nome_da(numero)}"):
            return RECUSADO
        return feito(tarefas.definir_hora(banco, numero, horario))

    def repetir_tarefa(numero: int, frequencia: str) -> str:
        """Faz uma tarefa com prazo se repetir: diaria, semanal, mensal ou nunca."""
        if not permitido(f"mudar a repetição para {frequencia}: {nome_da(numero)}"):
            return RECUSADO
        return feito(tarefas.repetir(banco, numero, frequencia))

    def definir_resumo(hora: str) -> str:
        """Muda a hora, em HH:MM, do aviso diário com o resumo do dia. Vazio desliga."""
        horario = tarefas.ler_hora(hora) if hora else None
        if hora and horario is None:
            return "Nada mudou: hora inválida. Use HH:MM."
        if not permitido(f"mudar o resumo do dia para {hora or 'desligado'}"):
            return RECUSADO
        return feito(resumo.definir(banco, horario))

    def abrir_atalho(nome: str) -> str:
        """Abre um site ou programa da lista, somente quando o usuário pedir."""
        if not permitido(f"abrir {nome}"):
            return RECUSADO
        return feito(atalhos.abrir(nome))

    def abrir_rotina(nome: str) -> str:
        """Liga um modo ou uma rotina do usuário, que faz várias coisas de uma vez."""
        if not permitido(f"abrir a rotina {nome}"):
            return RECUSADO
        return feito(rotinas.abrir(banco, nome))

    def criar_rotina(
        nome: str, itens: list[str], hora: str = "", dias: str = ""
    ) -> str:
        """Cria ou troca um modo ou uma rotina, que faz várias coisas de uma vez.

        Cada item é: o nome de um atalho da lista; um endereço completo, com https://;
        "som 0" para silenciar, ou outro volume; "timer 25", em minutos; "bom dia" para
        contar o dia em voz alta; ou "bloquear", "suspender", "desligar" e "reiniciar",
        que são para o notebook. Com a hora, em HH:MM, ela começa
        sozinha. Em dias, use "todo dia", "dias úteis", "fim de semana", os nomes, como
        "segunda, quarta", ou "hoje", "amanhã" e "uma vez" se for para fazer só uma vez.
        O nome é uma palavra, como estudo. O programa pede permissão.
        """
        if motivo := rotinas.problema(nome, itens):
            return f"Nada foi salvo. {motivo}"
        horario, quais, problema = conferir_horario(hora, dias)
        if problema:
            return f"Nada foi salvo: {problema}"
        quando = ""
        if horario:
            quando = (
                f" para começar sozinha às {horario}, {rotinas.nome_dos_dias(quais)}"
            )
        detalhes = "\n".join(itens)
        if horario and any(um.strip().lower() in rotinas.ENERGIA for um in itens):
            detalhes += (
                "\n\nNa hora, você tem 60 segundos para desistir. O que não estiver salvo "
                "pode se perder."
            )
        if not autorizado(f"guardar a rotina {nome}{quando}:", detalhes):
            return RECUSADO
        texto = feito(rotinas.guardar(banco, nome, itens))
        if horario:
            texto += "\n" + feito(rotinas.marcar(banco, nome, horario, quais))
        return texto

    def conferir_horario(hora, dias):
        """Devolve a hora, os dias e, se algo estiver errado, o problema."""
        horario, quais = (
            tarefas.ler_hora(hora) if hora else None,
            rotinas.ler_dias(dias),
        )
        if hora and horario is None:
            return None, None, "hora inválida. Use HH:MM."
        if horario and not dias:
            # Sem isto, um pedido para amanhã poderia virar um de todos os dias.
            return None, None, "diga os dias: todo dia, amanhã, uma vez ou outro."
        if rotinas.ja_passou(horario, quais):
            return (
                None,
                None,
                f"hoje já passou das {horario}. Pergunte o que ele prefere.",
            )
        if quais is None:
            return None, None, "em dias, use todo dia, dias úteis, uma vez ou os nomes."
        return horario, quais, ""

    def marcar_rotina(nome: str, hora: str = "", dias: str = "") -> str:
        """Faz uma rotina que já existe começar sozinha. Sem a hora, tira o horário.

        A hora e os dias são como em criar_rotina. O programa pede permissão.
        """
        horario, quais, problema = conferir_horario(hora, dias)
        if problema:
            return f"Nada mudou: {problema}"
        quando = "tirar o horário da rotina"
        if horario:
            texto = f"{horario}, {rotinas.nome_dos_dias(quais)}"
            quando = f"começar sozinha às {texto}, a rotina"
        if not autorizado(f"{quando} {nome}"):
            return RECUSADO
        return feito(rotinas.marcar(banco, nome, horario, quais))

    def criar_timer(minutos: int, nome: str = "") -> str:
        """Avisa daqui a alguns minutos, sem criar uma tarefa. O nome diz para quê é."""
        if not permitido(f"ligar um timer de {minutos} min"):
            return RECUSADO
        return feito(alertas.timer(banco, minutos, nome))

    def anotar_gasto(valor: float, descricao: str, dia: str = "") -> str:
        """Anota um dinheiro que o usuário gastou. O valor é em reais.

        A descrição é curta, como mercado ou luz. O dia usa DD/MM/AAAA; vazio é hoje.
        Para mais de um gasto, use uma vez para cada um.
        """
        data = tarefas.ler_data(dia) if dia else date.today()
        centavos = round(valor * 100)
        if data is None or not 0 < centavos < gastos.MAIOR:
            return "Nada foi salvo: valor ou dia inválido. Use DD/MM/AAAA."
        if not permitido(f"anotar um gasto: {gastos.dinheiro(centavos)}, {descricao}"):
            return RECUSADO
        numero = gastos.anotar(banco, centavos, descricao or gastos.SEM_NOME, data)
        return feito(gastos.confirmar(banco, numero))

    def ver_gastos(inicio: str, fim: str) -> str:
        """Mostra os gastos anotados entre duas datas, DD/MM/AAAA. Pede permissão."""
        primeira, ultima = tarefas.ler_data(inicio), tarefas.ler_data(fim)
        if primeira is None or ultima is None:
            return "Datas inválidas. Use DD/MM/AAAA."
        if not autorizado(f"enviar ao {leitor} seus gastos de {inicio} a {fim}"):
            return RECUSADO
        lista = gastos.entre(banco, primeira, ultima)
        linhas = [
            f"{numero}. {gastos.por_extenso(quando)} {nome}: {gastos.dinheiro(valor)}"
            for numero, quando, valor, nome in lista
        ]
        # O programa faz a soma: o Gemini pode errar a conta.
        total = f"TOTAL: {gastos.dinheiro(gastos.somar(lista))}"
        somas = [
            f"SOMA {nome}: {gastos.dinheiro(valor)}"
            for nome, valor in gastos.por_descricao(lista)
        ]
        return "\n".join([total, *somas, *linhas]) if lista else "Nenhum gasto."

    def apagar_gasto(numero: int) -> str:
        """Apaga de vez o gasto com este número. O programa pede permissão."""
        gasto = gastos.buscar(banco, numero)
        if gasto is None:
            return f"O gasto {numero} não existe."
        nome = f"{gastos.dinheiro(gasto[2])}, {gasto[3]}"
        if not autorizado(f"apagar o gasto {numero}: {nome}"):
            return RECUSADO
        gastos.apagar(banco, numero)
        return feito(f"Gasto {numero} apagado: {nome}")

    def ligar_automacao(nome: str, ligar: bool) -> str:
        """Liga ou desliga algo que o programa faz sozinho. Pede permissão.

        Nomes: chuva (avisa de manhã), compromissos (avisa 30 minutos antes), pausas
        (lembra de descansar), downloads (separa a pasta), notebook esquecido (pergunta à
        noite se suspende), bateria cheia (avisa) ou tudo.
        """
        nomes = automacoes.achar(nome)
        if not nomes:
            return f"Nome inválido. Use um destes: {', '.join(automacoes.LISTA)}."
        detalhes = automacoes.detalhar(nomes)
        verbo = "fazer" if ligar else "não fazer mais"
        if not autorizado(f"{verbo} sozinho: {', '.join(nomes)}", detalhes):
            return RECUSADO
        return feito(automacoes.ligar(banco, nome, ligar))

    def organizar_downloads() -> str:
        """Separa a pasta Downloads em pastas por tipo, sem apagar. Pede permissão."""
        if not autorizado("separar a pasta Downloads em pastas", downloads.descrever()):
            return RECUSADO
        return feito(downloads.arrumar(banco))

    def acelerar_notebook() -> str:
        """Para o notebook lento: fecha o que está em segundo plano. Pede permissão.

        O usuário vê a lista. Você só recebe quanta memória ficou livre.
        """
        if not autorizado(
            "ver os programas abertos e deixar o notebook mais leve",
            "Ele pergunta de novo antes de fechar qualquer coisa.",
        ):
            return RECUSADO
        feito(desempenho.acelerar(banco, perguntar))
        return f"Memória RAM: {desempenho.livre()}. Os detalhes já estão na tela."

    def otimizar_notebook() -> str:
        """Avalia os arquivos e o disco e libera espaço. O programa pede permissão.

        Ele mostra as listas ao usuário. Você só recebe o total, sem nomes de arquivos.
        """
        if not autorizado(
            "avaliar os seus arquivos e otimizar o notebook",
            "Ele olha as suas pastas e pergunta de novo antes de tirar qualquer coisa.",
        ):
            return RECUSADO
        texto = feito(otimizacao.otimizar(banco, perguntar))
        return texto.partition("\n")[0] + " Os detalhes já estão na tela."

    def definir_cidade(cidade: str) -> str:
        """Escolhe a cidade do clima que entra no resumo do dia. Vazio tira o clima."""
        if not permitido(f"mudar a cidade do resumo para {cidade or 'nenhuma'}"):
            return RECUSADO
        return feito(resumo.definir_cidade(banco, cidade or None))

    def ler_resumo_em_voz_alta(ligar: bool) -> str:
        """Liga ou desliga a leitura do resumo do dia em voz alta, no notebook."""
        if not permitido(f"{'ligar' if ligar else 'desligar'} a leitura do resumo"):
            return RECUSADO
        return feito(resumo.falar_sozinho(banco, ligar))

    def controlar_som(acao: str, valor: int = 0) -> str:
        """Controla o som do notebook, somente quando o usuário pedir.

        Em acao, use volume (com o valor de 0 a 100), aumentar, diminuir (valor é quanto
        mudar, 10 se ele não disser), mudo, pausar (também volta a tocar), proxima ou
        anterior.
        """
        if not permitido(f"mudar o som do notebook: {acao}"):
            return RECUSADO
        return feito(som.executar(acao, valor))

    def guardar_memoria(fato: str) -> str:
        """Guarda um fato sobre o usuário para as próximas conversas."""
        if not permitido(f"guardar na memória: {fato}"):
            return RECUSADO
        return feito(f"Memória {memorias.guardar(banco, fato)} guardada: {fato}")

    def esquecer_memoria(numero: int) -> str:
        """Apaga de vez o fato com este número. O programa pede permissão."""
        fato = dict(memorias.listar(banco)).get(numero)
        if fato is None:
            return f"A memória {numero} não existe."
        if not autorizado(f"apagar a memória {numero}: {fato}"):
            return RECUSADO
        memorias.esquecer(banco, numero)
        return feito(f"Memória {numero} apagada")

    def apagar_tarefa(numero: int) -> str:
        """Apaga de vez a tarefa com este número. O programa pede permissão."""
        tarefa = tarefas.buscar(banco, numero)
        if tarefa is None:
            return f"A tarefa {numero} não existe."
        if not autorizado(f"apagar a tarefa {numero}: {tarefa[1]}"):
            return RECUSADO
        tarefas.apagar(banco, numero)
        return feito(f"Tarefa {numero} apagada")

    def abrir_site(endereco: str) -> str:
        """Abre qualquer site no navegador. O programa pede permissão."""
        if not atalhos.site_valido(endereco):
            return "Endereço inválido. Use o endereço completo, com https://"
        if not autorizado(f"abrir o site {endereco}"):
            return RECUSADO
        return feito(atalhos.abrir_site(endereco))

    def ver_agenda(inicio: str, fim: str) -> str:
        """Mostra os compromissos da agenda do usuário entre duas datas, DD/MM/AAAA.

        O programa pede permissão. A agenda é só para leitura.
        """
        if not agenda.ligada():
            return "A agenda está desligada. Oriente a preencher AGENDA_GOOGLE no .env."
        primeira, ultima = tarefas.ler_data(inicio), tarefas.ler_data(fim)
        if primeira is None or ultima is None:
            return "Datas inválidas. Use DD/MM/AAAA."
        if not autorizado(f"enviar ao {leitor} seus compromissos de {inicio} a {fim}"):
            return RECUSADO
        try:
            lista = agenda.compromissos(primeira, ultima)
        except agenda.ErroAgenda as erro:
            return feito(str(erro))
        hoje, texto = date.today(), agenda.formatar(lista)
        limite = hoje + timedelta(days=agenda.DIAS - 1)
        if primeira < hoje or ultima > limite:
            texto += f"\nSó consigo ver de {hoje:%d/%m/%Y} a {limite:%d/%m/%Y}."
        return recebido(texto) or "Nenhum compromisso nesse período."

    def procurar_arquivos(parte_do_nome: str) -> str:
        """Procura arquivos pelo nome nas pastas do usuário. O programa pede permissão.

        Procura também em Downloads, Documentos, Imagens e Área de Trabalho.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        if not autorizado(
            f'enviar ao {leitor} os nomes de arquivos com "{parte_do_nome}"'
        ):
            return RECUSADO
        encontrados, viu_tudo = arquivos.procurar(pasta, parte_do_nome)
        nomes = [str(caminho.relative_to(pasta)) for caminho in encontrados]
        if not viu_tudo:
            nomes.append(arquivos.FALTOU)
        return "\n".join(nomes) or "Nenhum arquivo encontrado."

    def ler_arquivo(nome: str, pagina: int = 1) -> str:
        """Lê um arquivo de texto, PDF, Word, Excel ou PowerPoint, com permissão.

        Use o nome exato devolvido por procurar_arquivos. Um PDF longo vem em partes: em
        pagina, diga por qual página começar.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        caminho = arquivos.localizar(pasta, nome)
        if caminho is None:
            return "Não encontrei esse arquivo de texto na pasta."
        if not autorizado(f"ler e enviar ao {leitor} o arquivo {caminho}"):
            return RECUSADO
        texto = arquivos.ler(caminho, pagina)
        if seguranca.tem_chave(texto):
            return feito(seguranca.BLOQUEADO)
        return recebido(texto)

    def ver_imagem(nome: str, pergunta: str) -> str:
        """Olha uma foto ou imagem que está no notebook e responde a uma pergunta.

        Use o nome devolvido por procurar_arquivos. O programa pede permissão.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        caminho = arquivos.achar(pasta, nome)
        tipo = caminho and arquivos.IMAGENS.get(caminho.suffix.lower())
        if not tipo or not caminho.is_file():
            return "Não encontrei essa imagem. Só vejo JPG, PNG e WEBP."
        if caminho.stat().st_size > arquivos.IMAGEM_MAXIMA:
            return "Essa imagem é grande demais para enviar."
        if not autorizado(f"enviar ao {leitor} a imagem {caminho}"):
            return RECUSADO
        return recebido(olhar(caminho.read_bytes(), pergunta, tipo))

    def criar_nota(nome: str, texto: str) -> str:
        """Cria um arquivo .txt novo na pasta do usuário. O programa pede permissão."""
        pasta = arquivos.pasta_das_notas()
        if pasta is None:
            return SEM_PASTA
        nome = arquivos.nome_de_nota(nome)
        if nome is None:
            return "Nome inválido. Use só letras, números, espaços e hífens."
        if not autorizado(f"criar o arquivo {pasta / nome}", texto):
            return RECUSADO
        try:
            return feito(f"Arquivo criado: {arquivos.criar(pasta, nome, texto)}")
        except FileExistsError:
            return feito(f"Nada foi salvo: já existe um arquivo {nome}")

    def consultar_github(acao, funcao, *dados):
        if dados and not repositorios.nome_valido(dados[0]):
            return "Use o nome completo do repositório, no formato dono/nome."
        if not autorizado(f"ler no GitHub e enviar ao {leitor}: {acao}"):
            return RECUSADO
        try:
            texto = funcao(*dados)
        except repositorios.ErroGitHub as erro:
            return feito(str(erro))
        if seguranca.tem_chave(texto):
            return feito(seguranca.BLOQUEADO)
        return recebido(texto) or "Nada encontrado."

    def listar_repositorios() -> str:
        """Lista os repositórios do usuário no GitHub. O programa pede permissão."""
        return consultar_github("a lista de repositórios", repositorios.listar)

    def ver_repositorio(repositorio: str, caminho: str = "") -> str:
        """Mostra uma pasta ou um arquivo do GitHub. O programa pede permissão.

        O repositório usa o formato dono/nome. Caminho vazio mostra a pasta principal.
        """
        alvo = f"{repositorio}, {caminho or 'pasta principal'}"
        return consultar_github(alvo, repositorios.ver, repositorio, caminho)

    def ver_problemas(repositorio: str) -> str:
        """Lista problemas e pull requests abertos de um repositório dono/nome."""
        alvo = f"os problemas abertos de {repositorio}"
        return consultar_github(alvo, repositorios.problemas, repositorio)

    def mudar_github(acao, detalhes, funcao, *dados):
        if not repositorios.nome_valido(dados[0]):
            return "Use o nome completo do repositório, no formato dono/nome."
        if seguranca.tem_chave(detalhes):
            return feito(seguranca.BLOQUEADO)
        if not autorizado(f"mudar o GitHub: {acao}", detalhes):
            return RECUSADO
        try:
            return feito(f"Feito no GitHub: {funcao(*dados)}")
        except repositorios.ErroGitHub as erro:
            return feito(str(erro))

    def criar_problema(repositorio: str, titulo: str, texto: str) -> str:
        """Abre um problema (issue) em um repositório dono/nome. Pede permissão."""
        acao = f"abrir um problema em {repositorio}"
        detalhes = f"{titulo}\n\n{texto}"
        funcao = repositorios.criar_problema
        return mudar_github(acao, detalhes, funcao, repositorio, titulo, texto)

    def comentar_problema(repositorio: str, numero: int, texto: str) -> str:
        """Comenta em um problema ou pull request do GitHub. Pede permissão."""
        acao = f"comentar no número {numero} de {repositorio}"
        return mudar_github(
            acao, texto, repositorios.comentar, repositorio, numero, texto
        )

    def propor_mudanca(
        repositorio: str, caminho: str, conteudo: str, explicacao: str
    ) -> str:
        """Cria ou troca um arquivo do GitHub por meio de um pull request.

        Envie em conteudo o arquivo inteiro, já com a mudança. Para mudar um arquivo que
        existe, leia-o antes. O usuário autoriza aqui e junta a mudança no GitHub.
        """
        acao = f"propor o arquivo {caminho} em {repositorio}: {explicacao}"
        funcao = repositorios.propor_arquivo
        dados = (repositorio, caminho, conteudo, explicacao)
        return mudar_github(acao, conteudo, funcao, *dados)

    def previsao_do_tempo(cidade: str) -> str:
        """Consulta o tempo agora e nos próximos 7 dias em uma cidade."""
        if not permitido(f"consultar o tempo em {cidade}"):
            return RECUSADO
        return clima.previsao(cidade)

    def ver_conexoes(nome: str = "") -> str:
        """Lista as conexões do usuário com outros serviços (MCP e APIs).

        Com o nome de uma, mostra o que dá para pedir a ela. Use antes de usar_conexao.
        """
        if not nome:
            lista = conexoes.listar(banco)
            linhas = [f"{um[0]} ({um[1]}): {um[2]}" for um in lista]
            return (
                "\n".join(linhas)
                or "Nenhuma. O usuário cria uma escrevendo: conectar nome mcp https://endereço"
            )
        try:
            conexao = conexoes.buscar(banco, nome)
            if not permitido(f"perguntar a {nome} o que ela sabe fazer"):
                return RECUSADO
            return de_fora(conexoes.descrever(conexao))
        except conexoes.ErroConexao as erro:
            return de_fora(str(erro))

    def usar_conexao(nome: str, ferramenta: str, dados: str = "") -> str:
        """Faz um pedido a uma conexão do usuário. O programa pede permissão.

        Em ferramenta, use um nome devolvido por ver_conexoes ou, em uma API, o método e
        o caminho, como "GET /v1/clima". Os dados são um texto em JSON.
        """
        try:
            conexao = conexoes.buscar(banco, nome)
            valores = conexoes.ler_dados(dados)
            detalhes = "\n".join(
                f"{campo}: {valor}" for campo, valor in valores.items()
            )
            if seguranca.tem_chave(f"{ferramenta} {detalhes}"):
                return feito(seguranca.BLOQUEADO)
            fazer = conexoes.preparar(conexao, ferramenta)
            if not autorizado(f"usar {ferramenta} em {conexao[0]}", detalhes):
                return RECUSADO
            texto = fazer(valores)
        except conexoes.ErroConexao as erro:
            return de_fora(str(erro))
        return de_fora(texto)

    def abrir_programa(nome: str) -> str:
        """Abre qualquer programa instalado no notebook. O programa pede permissão."""
        achado = notebook.procurar_programa(nome)
        if isinstance(achado, str):
            return feito(achado)
        if not autorizado(f"abrir no notebook o programa {achado[0]}"):
            return RECUSADO
        return feito(notebook.abrir_programa(achado))

    def mover_arquivo(nome: str, destino: str) -> str:
        """Muda um arquivo de lugar ou de nome na pasta do usuário. Pede permissão.

        Use em nome o que procurar_arquivos devolveu. O destino inclui o nome do arquivo,
        como "contas/luz janeiro.pdf". Pastas novas são criadas.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        if not autorizado("mover um arquivo:", f"de: {nome}\npara: {destino}"):
            return RECUSADO
        try:
            novo = arquivos.mover(pasta, nome, destino)
        except (ValueError, OSError) as erro:
            motivo = erro if isinstance(erro, ValueError) else "O Windows não deixou."
            return feito(f"Nada mudou. {motivo}")
        return feito(f"Arquivo movido para {novo.relative_to(pasta)}")

    def abrir_arquivo(nome: str) -> str:
        """Abre um documento, uma foto, um vídeo, uma música ou uma pasta no notebook.

        Em nome, use o que procurar_arquivos devolveu ou uma destas pastas: Downloads,
        Documentos, Imagens, Vídeos, Músicas ou Área de Trabalho. Pede permissão.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        caminho = arquivos.achar_para_abrir(pasta, nome)
        if caminho is None:
            return "Não encontrei, ou é um tipo de arquivo que eu não abro."
        if not autorizado(f"abrir no notebook: {caminho}"):
            return RECUSADO
        if arquivos.abrir(caminho):
            return feito(f"Abrindo: {caminho.name}")
        return feito(f"O Windows não abriu: {caminho.name}")

    def apagar_arquivo(nome: str) -> str:
        """Manda um arquivo do usuário para a Lixeira, de onde dá para voltar.

        Só use se o usuário pedir. Em nome, use o que procurar_arquivos devolveu. O
        programa pede permissão.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        caminho = arquivos.achar(pasta, nome)
        if caminho is None or not caminho.is_file():
            return "Não encontrei esse arquivo."
        if not autorizado(
            "mandar um arquivo para a Lixeira:",
            f"{caminho}\n\nDá para trazer de volta pela Lixeira do Windows.",
        ):
            return RECUSADO
        if arquivos.jogar_fora(caminho):
            return feito(f"Foi para a Lixeira: {caminho.name}")
        return feito(f"Não consegui mandar para a Lixeira: {caminho.name}")

    def ver_programas_abertos() -> str:
        """Diz com certeza quais programas estão abertos no notebook agora.

        Use sempre que ele perguntar o que está aberto ou rodando. Não use ver_tela para
        isso: ela só mostra o que está na frente.
        """
        if not permitido("ver quais programas estão abertos no notebook"):
            return RECUSADO
        avisar(janelas.relatorio())
        return janelas.resumir()

    def fechar_programa(nome: str) -> str:
        """Fecha um programa ou uma janela do notebook e confere se fechou.

        Em nome, use o do programa, como Word ou Chrome, parte do título da janela, ou
        tudo. O programa pede permissão. Não use usar_mouse_e_teclado para fechar. Se
        disser que continua aberto, conte isso ao usuário e não diga que fechou.
        """
        texto = janelas.fechar(nome, autorizado)
        return feito(texto) if texto else RECUSADO

    def arrumar_janela(nome: str, acao: str) -> str:
        """Minimiza, maximiza ou traz para a frente uma janela aberta no notebook.

        Em nome, use o do programa ou tudo. Em acao, use minimizar, maximizar ou mostrar.
        """
        if not permitido(f"{acao} no notebook: {nome}"):
            return RECUSADO
        return feito(janelas.mexer(nome, acao))

    def ajustar_notebook(ajuste: str, valor: str) -> str:
        """Muda um ajuste do Windows no notebook. O programa pede permissão.

        Ajustes: brilho (0 a 100); tema (claro ou escuro); bluetooth (ligar ou desligar);
        configuracoes, que abre a tela certa para o usuário mexer (wi-fi, bluetooth, tela,
        som, energia, bateria, armazenamento, aplicativos, inicializacao, notificacoes,
        atualizacoes, privacidade, microfone, camera, data e hora, idioma, impressoras,
        mouse, papel de parede, contas ou sobre). Para desinstalar um programa, abra
        configuracoes com aplicativos. Para o volume, use controlar_som.
        """
        if not autorizado(f"mudar no notebook: {ajuste}, {valor}"):
            return RECUSADO
        return feito(ajustes.mudar(ajuste, valor))

    def controlar_notebook(acao: str) -> str:
        """Controla a energia do notebook. O programa pede permissão.

        Em acao, use bloquear, suspender, desligar, reiniciar ou cancelar (desiste de
        desligar).

        A ação acontece agora. Para fazer em um horário, use criar_rotina.
        """
        if acao not in notebook.ENERGIA:
            return notebook.energia(acao)
        pedido = (
            "cancelar o desligamento" if acao == "cancelar" else f"{acao} o notebook"
        )
        if not autorizado(pedido, notebook.CUIDADO.get(acao, "")):
            return RECUSADO
        return feito(notebook.energia(acao))

    def abrir_com_o_windows(ligar: bool) -> str:
        """Faz o Ultron abrir sozinho com o Windows, ou deixa de fazer. Pede permissão."""
        acao = "abrir sozinho quando você entrar no Windows"
        if not autorizado(acao if ligar else f"não {acao}"):
            return RECUSADO
        return feito(inicio.abrir_com_o_windows(ligar))

    def acordar_nas_rotinas(ligar: bool) -> str:
        """Faz o notebook suspenso acordar na hora das rotinas. Pede permissão."""
        acao = "acordar o notebook na hora das rotinas"
        if not autorizado(acao if ligar else f"não {acao}"):
            return RECUSADO
        return feito(inicio.acordar_nas_rotinas(banco, ligar))

    def ver_tela(pergunta: str) -> str:
        """Olha a tela do notebook e responde a uma pergunta sobre ela, com permissão.

        Use quando o usuário pedir ajuda com algo que está vendo no notebook.
        """
        # Pelo celular, ninguém precisa trocar a janela que está na frente.
        espera = 1 if celular else notebook.ESPERA_FOTO
        acao = f"fotografar a tela do notebook e enviar ao {leitor}"
        dica = (
            "A foto mostra o que está na tela do notebook agora."
            if celular
            else f"A foto sai {espera} segundos depois: deixe na frente o que quer mostrar."
        )
        if not autorizado(acao, dica):
            return RECUSADO
        time.sleep(espera)
        imagem = notebook.fotografar_tela()
        if imagem is None:
            return feito("Não consegui ver a tela. O notebook pode estar bloqueado.")
        return recebido(olhar(imagem, pergunta))

    def usar_mouse_e_teclado(passos: list[str]) -> str:
        """Usa o mouse e o teclado do notebook, em passos. O programa pede permissão.

        Só use quando nenhuma outra ferramenta servir. Envie a lista inteira de uma vez;
        cada passo é um texto com a ação, dois-pontos e o alvo:
        "abrir: Bloco de Notas" abre um programa e o deixa na frente;
        "janela: Word" traz para a frente uma janela já aberta, por parte do título;
        "clicar: botão Salvar, embaixo à direita" acha na tela e clica. Também existem
        "clique duplo" e "clique direito". Descreva o que está escrito no alvo e onde;
        "digitar: texto" escreve na janela da frente;
        "tecla: ctrl+s" aperta teclas, como enter, tab, esc, delete, f5 ou alt+f4;
        "rolar: baixo" ou "rolar: cima"; "esperar: 2", em segundos.
        Comece sempre com abrir ou janela. Prefira teclas a cliques. Nunca digite senhas,
        nem confirme compras, pagamentos ou envios que o usuário não pediu.
        """
        try:
            lista = maos.ler_passos(passos)
        except ValueError as erro:
            return feito(str(erro))
        dica = (
            f"{maos.descrever(lista)}\n\nDepois de autorizar, solte o mouse. Para parar "
            "na hora, mexa nele ou aperte Esc."
        )
        if any(nome in maos.CLIQUES for nome, _ in lista):
            dica += f" Para achar onde clicar, a foto da tela vai para o {leitor}."
        if not autorizado("usar o mouse e o teclado do notebook", dica):
            return RECUSADO
        return feito(maos.executar(lista, olhar))

    def executar_codigo(explicacao: str, codigo: str) -> str:
        """Roda no notebook um programa em Python escrito por você. Pede permissão.

        Use para cálculos longos, para organizar arquivos ou quando nenhuma outra
        ferramenta servir. Não use para o que você já sabe responder. Só a biblioteca padrão do Python está garantida. O código começa na pasta
        de arquivos do usuário, tem 60 segundos, não pode usar input() e precisa mostrar
        o resultado com print(). Escreva-o curto e com comentários em português, pois o
        usuário vai conferir. Não apague nada sem ele pedir. Em explicacao, diga em uma
        frase simples o que o código faz.
        """
        codigo = codigo.replace("\r\n", "\n").expandtabs(4)
        if problema := codigos.conferir(codigo):
            return feito(f"O código não foi executado. {problema}")
        acao = f"rodar um código no notebook: {explicacao}"
        if not autorizado(acao, codigos.detalhar(codigo)):
            return RECUSADO
        try:
            fim, texto = codigos.rodar(codigo)
        except OSError:
            return feito("Não consegui rodar o código.")
        feito(f"Código executado. {fim}")
        # O código pode ter lido um arquivo ou um site com ordens de outra pessoa.
        return de_fora(f"{fim}\n{texto or 'Ele não escreveu nada.'}")

    def usar_celular(acao: str, valor: str = "", texto: str = "") -> str:
        """Faz algo no celular do usuário, que é de onde ele está falando.

        Para o volume, o toque, o brilho, as mensagens, as fotos e as configurações do
        celular, use sempre esta ferramenta: não diga que não tem acesso.

        Ações: alarme (valor: HH:MM), timer (valor: minutos), lanterna (valor: ligar ou
        desligar), ligar (valor: telefone; abre o discador), whatsapp (valor: telefone ou
        vazio; texto: a mensagem, que o usuário confere e envia), mapa (valor: lugar) e
        aplicativo (valor: nome do aplicativo do celular). Em alarme e timer, texto é o
        nome. O alarme toca na próxima vez que o relógio marcar a hora: para outro dia,
        guarde uma tarefa.

        Também: volume (valor: 0 a 100, aumentar ou diminuir; texto: midia, toque,
        notificacao, alarme ou ligacao), som (valor: normal, vibrar ou silencioso),
        nao_perturbe, girar_tela (valor: ligar ou desligar), brilho (valor: 0 a 100 ou
        automatico), tela_acesa (valor: minutos), musica (valor: tocar, pausar, proxima
        ou anterior), bateria, mensagens e notificacoes (valor: nome da pessoa ou do
        aplicativo, ou vazio; mostram o que chegou, só na tela do celular), foto (valor:
        camera, captura, whatsapp ou qualquer, e o número, como "camera 1" para a mais
        nova; texto: a pergunta do usuário sobre ela) e configuracao, que abre a tela do
        Android para o que nenhum aplicativo pode mudar sozinho (valor: wi-fi, internet,
        bluetooth, localizacao, aviao, som, tela, bateria, aplicativos, armazenamento,
        data e hora, acessibilidade, seguranca, idioma, roteador ou geral).
        """
        ordem, frase = aparelho.montar(acao, valor, texto)
        if ordem is None:
            return frase
        if not permitido(f"usar o celular: {frase}", texto):
            return RECUSADO
        celular({**ordem, "frase": frase})
        return f"Pedido enviado ao celular, que vai mostrar o resultado. {frase}"

    if foto:
        return [guardar_tarefas_da_foto, listar_tarefas, criar_nota]
    so_com_o_gemini = [ver_tela, ver_imagem, usar_mouse_e_teclado, executar_codigo]
    return [
        adicionar_tarefa,
        listar_tarefas,
        concluir_tarefa,
        reabrir_tarefa,
        definir_prazo,
        definir_hora,
        repetir_tarefa,
        definir_resumo,
        abrir_atalho,
        abrir_rotina,
        criar_rotina,
        marcar_rotina,
        anotar_gasto,
        ver_gastos,
        apagar_gasto,
        ligar_automacao,
        organizar_downloads,
        otimizar_notebook,
        acelerar_notebook,
        definir_cidade,
        ler_resumo_em_voz_alta,
        controlar_som,
        guardar_memoria,
        esquecer_memoria,
        apagar_tarefa,
        abrir_site,
        ver_agenda,
        procurar_arquivos,
        ler_arquivo,
        criar_nota,
        listar_repositorios,
        ver_repositorio,
        ver_problemas,
        criar_problema,
        comentar_problema,
        propor_mudanca,
        previsao_do_tempo,
        ver_conexoes,
        usar_conexao,
        abrir_programa,
        mover_arquivo,
        abrir_arquivo,
        apagar_arquivo,
        ver_programas_abertos,
        fechar_programa,
        arrumar_janela,
        ajustar_notebook,
        controlar_notebook,
        abrir_com_o_windows,
        acordar_nas_rotinas,
        *(so_com_o_gemini if olhar else []),
        usar_celular if celular else criar_timer,
    ]
