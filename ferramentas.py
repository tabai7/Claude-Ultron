"""Funções que o Gemini pode pedir para o Ultron executar durante a conversa."""

from datetime import datetime

import arquivos
import atalhos
import memorias
import permissoes
import repositorios
import resumo
import rotinas
import seguranca
import som
import tarefas

RECUSADO = "O usuário não autorizou. Nada foi feito. Não insista."
SEM_PASTA = "Nenhuma pasta foi escolhida. Oriente a preencher PASTA_ARQUIVOS no .env."


def criar_ferramentas(banco, avisar, perguntar):
    """Cria as funções que o Gemini pode pedir para o programa executar.

    O Gemini lê o nome, os parâmetros e a descrição de cada função para
    decidir quando usá-la. Quem executa é sempre este programa. As ações mais
    delicadas passam antes por autorizado().

    "avisar" e "perguntar" mostram textos e pedidos no terminal ou na tela.
    """

    def feito(texto):
        # Mostra o que foi feito de verdade, pois o Gemini pode se enganar.
        avisar(texto)
        return texto

    def autorizado(acao, detalhes=""):
        return permissoes.pedir(banco, perguntar, acao, detalhes)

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
        """
        data = tarefas.ler_data(prazo) if prazo else None
        horario = tarefas.ler_hora(hora) if hora else None
        if prazo and data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        if hora and horario is None:
            return "Nada foi salvo: hora inválida. Use HH:MM."
        passou = data and horario and tarefas.momento(data, horario) < datetime.now()
        if passou and not repete:
            return "Nada foi salvo: esse horário já passou. Pergunte o dia e a hora."
        if repete and repete not in tarefas.FREQUENCIAS:
            return "Nada foi salvo: em repete, use diaria, semanal ou mensal."
        # Só a hora não diz em que dia da semana ou do mês a tarefa se repete.
        if repete and not data and not (repete == "diaria" and horario):
            return "Nada foi salvo: diga no prazo a primeira data em que ela acontece."
        numero = tarefas.adicionar(banco, descricao, data, horario)
        if repete:
            tarefas.repetir(banco, numero, repete)
        detalhes = tarefas.detalhes(tarefas.buscar(banco, numero))
        return feito(
            f"Tarefa {numero} adicionada: {descricao}"
            + (f" (prazo: {detalhes})" if detalhes else "")
        )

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
        return feito(tarefas.concluir(banco, numero))

    def reabrir_tarefa(numero: int) -> str:
        """Desfaz a conclusão de uma tarefa, para ela voltar às pendentes."""
        return feito(tarefas.reabrir(banco, numero))

    def definir_prazo(numero: int, prazo: str) -> str:
        """Define o prazo de uma tarefa, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo)
        if data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        return feito(tarefas.definir_prazo(banco, numero, data))

    def definir_hora(numero: int, hora: str) -> str:
        """Define o horário do aviso de uma tarefa, em HH:MM. Vazio tira o horário."""
        horario = tarefas.ler_hora(hora) if hora else None
        if hora and horario is None:
            return "Nada foi salvo: hora inválida. Use HH:MM."
        return feito(tarefas.definir_hora(banco, numero, horario))

    def repetir_tarefa(numero: int, frequencia: str) -> str:
        """Faz uma tarefa com prazo se repetir: diaria, semanal, mensal ou nunca."""
        return feito(tarefas.repetir(banco, numero, frequencia))

    def definir_resumo(hora: str) -> str:
        """Muda a hora, em HH:MM, do aviso diário com o resumo do dia. Vazio desliga."""
        horario = tarefas.ler_hora(hora) if hora else None
        if hora and horario is None:
            return "Nada mudou: hora inválida. Use HH:MM."
        return feito(resumo.definir(banco, horario))

    def abrir_atalho(nome: str) -> str:
        """Abre um site ou programa da lista, somente quando o usuário pedir."""
        return feito(atalhos.abrir(nome))

    def abrir_rotina(nome: str) -> str:
        """Abre de uma vez os sites e programas de uma rotina do usuário."""
        return feito(rotinas.abrir(banco, nome))

    def criar_rotina(nome: str, itens: list[str]) -> str:
        """Cria ou troca uma rotina, que abre vários sites e programas de uma vez.

        Cada item é o nome de um atalho da lista ou um endereço completo, com https://.
        O programa pede permissão.
        """
        if motivo := rotinas.problema(nome, itens):
            return f"Nada foi salvo. {motivo}"
        if not autorizado(f"guardar a rotina {nome}, que abre:", "\n".join(itens)):
            return RECUSADO
        return feito(rotinas.guardar(banco, nome, itens))

    def controlar_som(acao: str, valor: int = 0) -> str:
        """Controla o som do notebook, somente quando o usuário pedir.

        Em acao, use volume (com o valor de 0 a 100), aumentar, diminuir (valor é quanto
        mudar, 10 se ele não disser), mudo, pausar (também volta a tocar), proxima ou
        anterior.
        """
        return feito(som.executar(acao, valor))

    def guardar_memoria(fato: str) -> str:
        """Guarda um fato sobre o usuário para as próximas conversas."""
        return feito(f"Memória {memorias.guardar(banco, fato)} guardada: {fato}")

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

    def procurar_arquivos(parte_do_nome: str) -> str:
        """Procura arquivos pelo nome na pasta do usuário. O programa pede permissão."""
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        if not autorizado(
            f'enviar ao Gemini os nomes de arquivos com "{parte_do_nome}"'
        ):
            return RECUSADO
        encontrados = arquivos.procurar(pasta, parte_do_nome)
        nomes = [str(caminho.relative_to(pasta)) for caminho in encontrados]
        return "\n".join(nomes) or "Nenhum arquivo encontrado."

    def ler_arquivo(nome: str) -> str:
        """Lê um arquivo .txt, .md ou .csv da pasta do usuário, com permissão.

        Use o nome exato devolvido por procurar_arquivos.
        """
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        caminho = arquivos.localizar(pasta, nome)
        if caminho is None:
            return "Não encontrei esse arquivo de texto na pasta."
        if not autorizado(f"ler e enviar ao Gemini o arquivo {caminho}"):
            return RECUSADO
        texto = arquivos.ler(caminho)
        if seguranca.tem_chave(texto):
            return feito(seguranca.BLOQUEADO)
        return texto

    def criar_nota(nome: str, texto: str) -> str:
        """Cria um arquivo .txt novo na pasta do usuário. O programa pede permissão."""
        pasta = arquivos.pasta_escolhida()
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
        if not autorizado(f"ler no GitHub e enviar ao Gemini: {acao}"):
            return RECUSADO
        try:
            texto = funcao(*dados)
        except repositorios.ErroGitHub as erro:
            return feito(str(erro))
        if seguranca.tem_chave(texto):
            return feito(seguranca.BLOQUEADO)
        return texto or "Nada encontrado."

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
        controlar_som,
        guardar_memoria,
        apagar_tarefa,
        abrir_site,
        procurar_arquivos,
        ler_arquivo,
        criar_nota,
        listar_repositorios,
        ver_repositorio,
        ver_problemas,
    ]
