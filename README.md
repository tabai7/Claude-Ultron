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

## Etapas

- [x] 1. Chat no terminal
- [ ] 2. Tarefas guardadas em SQLite
