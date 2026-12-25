"""Funções que o Gemini pode pedir para o Jarvis executar durante a conversa."""

import arquivos
import atalhos
import memorias
import permissoes
import tarefas

RECUSADO = "O usuário não autorizou. Nada foi feito. Não insista."
SEM_PASTA = "Nenhuma pasta foi escolhida. Oriente a preencher PASTA_ARQUIVOS no .env."


def criar_ferramentas(banco):
    """Cria as funções que o Gemini pode pedir para o programa executar.

    O Gemini lê o nome, os parâmetros e a descrição de cada função para
    decidir quando usá-la. Quem executa é sempre este programa. As ações mais
    delicadas passam antes por permissoes.pedir().
    """

    def avisar(texto):
        # Mostra o que foi salvo de verdade, pois o Gemini pode se enganar.
        print(f"\n[{texto}]")
        return texto

    def adicionar_tarefa(descricao: str, prazo: str = "") -> str:
        """Adiciona uma tarefa. O prazo é opcional, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo) if prazo else None
        if prazo and data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        numero = tarefas.adicionar(banco, descricao)
        if data:
            tarefas.definir_prazo(banco, numero, data)
            return avisar(f"Tarefa {numero} adicionada: {descricao} (prazo: {prazo})")
        return avisar(f"Tarefa {numero} adicionada: {descricao}")

    def listar_tarefas() -> str:
        """Lista todas as tarefas. [x] é concluída e [ ] é pendente."""
        linhas = [tarefas.formatar(tarefa) for tarefa in tarefas.listar(banco)]
        return "\n".join(linhas) or "Nenhuma tarefa."

    def concluir_tarefa(numero: int) -> str:
        """Marca como concluída a tarefa com este número."""
        if tarefas.concluir(banco, numero):
            return avisar(f"Tarefa {numero} concluída")
        return f"A tarefa {numero} não existe."

    def definir_prazo(numero: int, prazo: str) -> str:
        """Define o prazo de uma tarefa, no formato DD/MM/AAAA."""
        data = tarefas.ler_data(prazo)
        if data is None:
            return "Nada foi salvo: prazo inválido. Use DD/MM/AAAA."
        if tarefas.definir_prazo(banco, numero, data):
            return avisar(f"Prazo da tarefa {numero}: {prazo}")
        return f"A tarefa {numero} não existe."

    def abrir_atalho(nome: str) -> str:
        """Abre um site ou programa da lista, somente quando o usuário pedir."""
        return avisar(atalhos.abrir(nome))

    def guardar_memoria(fato: str) -> str:
        """Guarda um fato sobre o usuário para as próximas conversas."""
        numero = memorias.guardar(banco, fato)
        return avisar(f"Memória {numero} guardada: {fato}")

    def apagar_tarefa(numero: int) -> str:
        """Apaga de vez a tarefa com este número. O programa pede permissão."""
        nomes = {tarefa[0]: tarefa[1] for tarefa in tarefas.listar(banco)}
        if numero not in nomes:
            return f"A tarefa {numero} não existe."
        if not permissoes.pedir(banco, f"apagar a tarefa {numero}: {nomes[numero]}"):
            return RECUSADO
        tarefas.apagar(banco, numero)
        return avisar(f"Tarefa {numero} apagada")

    def abrir_site(endereco: str) -> str:
        """Abre qualquer site no navegador. O programa pede permissão."""
        if not atalhos.site_valido(endereco):
            return "Endereço inválido. Use o endereço completo, com https://"
        if not permissoes.pedir(banco, f"abrir o site {endereco}"):
            return RECUSADO
        return avisar(atalhos.abrir_site(endereco))

    def procurar_arquivos(parte_do_nome: str) -> str:
        """Procura arquivos pelo nome na pasta do usuário. O programa pede permissão."""
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        if not permissoes.pedir(
            banco, f'enviar ao Gemini os nomes de arquivos com "{parte_do_nome}"'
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
        if not permissoes.pedir(banco, f"ler e enviar ao Gemini o arquivo {caminho}"):
            return RECUSADO
        return arquivos.ler(caminho)

    def criar_nota(nome: str, texto: str) -> str:
        """Cria um arquivo .txt novo na pasta do usuário. O programa pede permissão."""
        pasta = arquivos.pasta_escolhida()
        if pasta is None:
            return SEM_PASTA
        nome = arquivos.nome_de_nota(nome)
        if nome is None:
            return "Nome inválido. Use só letras, números, espaços e hífens."
        if not permissoes.pedir(banco, f"criar o arquivo {pasta / nome}", texto):
            return RECUSADO
        try:
            return avisar(f"Arquivo criado: {arquivos.criar(pasta, nome, texto)}")
        except FileExistsError:
            return avisar(f"Nada foi salvo: já existe um arquivo {nome}")

    return [
        adicionar_tarefa,
        listar_tarefas,
        concluir_tarefa,
        definir_prazo,
        abrir_atalho,
        guardar_memoria,
        apagar_tarefa,
        abrir_site,
        procurar_arquivos,
        ler_arquivo,
        criar_nota,
    ]
