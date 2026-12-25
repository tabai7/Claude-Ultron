# Ultron

Assistente pessoal em Python que roda no terminal e usa a Gemini API.

O nome e a personalidade ficam em `personalidade.py`.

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
python terminal.py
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
| `/repetir 1 mensal` | Repete a tarefa: diaria, semanal, mensal ou nunca |
| `/apagar 1` | Apaga a tarefa 1 de vez |
| `/ajuda` | Mostra os comandos |

Você também pode pedir conversando: "me lembra de comprar pão amanhã" ou
"o que falta fazer?". As linhas entre colchetes, como
`[Tarefa 1 adicionada: comprar pão]`, confirmam o que foi salvo de verdade.
O Ultron só mostra os prazos; ele não envia alertas.

As tarefas ficam no arquivo `dados.db`, na pasta do projeto, e não vão para o
GitHub. Os comandos com `/` não usam o Gemini. Ao pedir pela conversa, o texto
das tarefas é enviado ao Gemini.

Ao concluir uma tarefa repetida, o Ultron cria a próxima sozinho.

## Cópias de segurança

Uma vez por dia, ao abrir, o Ultron copia o `dados.db` para a pasta `copias` e
guarda as 7 mais novas. Use `/copia` para copiar na hora. Para se proteger também
de perda ou defeito do notebook, coloque em `PASTA_COPIAS`, no `.env`, uma pasta do
OneDrive ou do Google Drive.

Para restaurar: feche o Ultron, copie o arquivo desejado para a pasta do projeto e
troque o nome dele para `dados.db`.

## Memória

Peça "lembre que eu sou vegetariano" ou use `/lembrar`. Veja a lista com
`/memorias` e apague com `/esquecer 1`. Os fatos ficam no `dados.db` e são
enviados ao Gemini em cada conversa, então não guarde senhas nem dados sensíveis.

## Abrir sites e programas

Use `/abrir youtube` ou peça na conversa: "abre a calculadora". O que está nas
listas de `atalhos.py`, que você pode editar, abre direto. Outros sites pedem a sua
permissão. Outros programas não abrem.

## Arquivos

Escolha uma pasta em `PASTA_ARQUIVOS`, no `.env`. O Ultron só trabalha dentro dela.

- `/procurar contrato` busca pelo nome, sem enviar nada ao Gemini.
- Na conversa, você pode pedir para procurar, ler um arquivo de texto (`.txt`,
  `.md` ou `.csv`) ou criar uma nota nova. Isso pede a sua permissão.

O Ultron nunca muda nem apaga um arquivo que já existe.

## Permissões

Antes de uma ação delicada, o Ultron para e mostra o que quer fazer:

```
>>> PERMISSÃO: o Ultron quer apagar a tarefa 2: ligar para a oficina
>>> Digite 'sim' para autorizar (Enter recusa):
```

Só a palavra `sim` autoriza, e ela vale para uma única ação. Veja o histórico com
`/permissoes`. Pedem permissão: apagar tarefas pela conversa, abrir sites fora da
lista, e procurar, ler ou criar arquivos pela conversa. Ao autorizar a leitura, o
texto do arquivo é enviado ao Gemini.

## Chaves

Nunca cole chaves ou senhas na conversa. O Ultron bloqueia os formatos mais comuns
antes do envio, mas não reconhece todos. Chaves ficam só no arquivo `.env`.

## Testes

`python -m unittest` confere se tudo continua funcionando depois de uma mudança.

## Etapas

- [x] 1. Chat no terminal
- [x] 2. Tarefas guardadas em SQLite
- [x] 3. Tarefas pela conversa, prazos e apagar
- [x] 4. Aviso de tarefas atrasadas e de hoje ao abrir
- [x] 5. Abrir atalhos e procurar arquivos
- [x] 6. Memória e testes automáticos no Windows
- [x] 7. Sistema de permissões
- [x] 8. Trava de chaves, cópia de segurança e tarefas repetidas
