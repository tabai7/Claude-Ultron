# Jarvis

Assistente pessoal em Python que roda no terminal e usa a Gemini API.

## Como usar no Windows

1. Instale o Python 3.11 ou mais novo: https://www.python.org/downloads/
2. Crie sua chave em https://aistudio.google.com/apikey
3. Abra a pasta do projeto e dê dois cliques em `iniciar.bat`.
4. Na primeira vez, ele instala as bibliotecas e abre o arquivo `.env` no Bloco
   de Notas. Troque `cole_sua_chave_aqui` pela sua chave, salve e feche.

Nas próximas vezes, basta dar dois cliques em `iniciar.bat`.

## Como usar no Linux ou macOS

```
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python jarvis.py
```

Coloque a chave no `.env` antes do último comando.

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

## Memória

Peça "lembre que eu sou vegetariano" ou use `/lembrar`. Veja a lista com
`/memorias` e apague com `/esquecer 1`. Os fatos ficam no `jarvis.db` e são
enviados ao Gemini em cada conversa, então não guarde senhas nem dados sensíveis.

## Abrir sites e programas

Use `/abrir youtube` ou peça na conversa: "abre a calculadora". O Jarvis só abre
o que está nas listas de `atalhos.py`, que você pode editar.

## Procurar arquivos

Escolha uma pasta em `PASTA_ARQUIVOS`, no `.env`, e use `/procurar contrato`.
O Jarvis só olha os nomes dentro dessa pasta: não lê, muda nem apaga arquivos,
e não envia nada ao Gemini.

## Testes

`python -m unittest` confere se tudo continua funcionando depois de uma mudança.

## Etapas

- [x] 1. Chat no terminal
- [x] 2. Tarefas guardadas em SQLite
- [x] 3. Tarefas pela conversa, prazos e apagar
- [x] 4. Aviso de tarefas atrasadas e de hoje ao abrir
- [x] 5. Abrir atalhos e procurar arquivos
- [x] 6. Memória e testes automáticos no Windows
