# Jarvis

Assistente pessoal em Python que roda no terminal e usa a Gemini API.

## Como usar

Precisa do Python 3.11 ou mais novo. Rode os comandos dentro da pasta do projeto.

1. Crie e ative um ambiente virtual:
   - Windows (PowerShell): `py -m venv .venv` e depois `.venv\Scripts\Activate.ps1`
   - Linux ou macOS: `python3 -m venv .venv` e depois `source .venv/bin/activate`
2. Instale as bibliotecas: `python -m pip install -r requirements.txt`
3. Crie sua chave em https://aistudio.google.com/apikey
4. Copie `.env.example` para `.env` (`cp .env.example .env`) e coloque a chave nele.
5. Inicie: `python jarvis.py`

Digite `sair` para encerrar.

## Tarefas

| Comando | O que faz |
|---|---|
| `/tarefa comprar pão` | Adiciona uma tarefa |
| `/tarefas` | Mostra a lista |
| `/concluir 1` | Marca a tarefa 1 como feita |
| `/prazo 1 27/12/2026` | Define o prazo da tarefa 1 |
| `/apagar 1` | Apaga a tarefa 1 de vez |
| `/ajuda` | Mostra os comandos |

Você também pode pedir conversando: "me lembra de comprar pão amanhã" ou
"o que falta fazer?". As linhas entre colchetes, como
`[Tarefa 1 adicionada: comprar pão]`, confirmam o que foi salvo de verdade.
O Jarvis só mostra os prazos; ele não envia alertas.
Para evitar enganos, apagar só funciona pelo comando.

As tarefas ficam no arquivo `jarvis.db`, na pasta do projeto, e não vão para o
GitHub. Os comandos com `/` não usam o Gemini. Ao pedir pela conversa, o texto
das tarefas é enviado ao Gemini.

## Etapas

- [x] 1. Chat no terminal
- [x] 2. Tarefas guardadas em SQLite
- [x] 3. Tarefas pela conversa, prazos e apagar
