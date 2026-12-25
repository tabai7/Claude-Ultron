# Ultron

Assistente pessoal em Python, para notebook e celular, que usa a Gemini API.

O nome e a personalidade ficam em `personalidade.py`.

## Como usar no Windows

1. Instale o Python 3.11 ou mais novo, de 64 bits: https://www.python.org/downloads/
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

## Tela e terminal

O `iniciar.bat` abre a **tela**, com conversa, lista de tarefas e os botões
"Autorizar" e "Recusar". Deixe aberta a janela preta, que é o programa.

Para usar só o terminal, rode `iniciar.bat terminal` (ou `python terminal.py`) e
digite `sair` para encerrar. No Linux ou macOS, a tela abre com `python tela.py`.

O holograma mostra o estado: âmbar em espera, claro ao ouvir, azul enquanto pensa e
vermelho quando aguarda a sua autorização, com a contagem em volta. Um fio liga cada
tarefa a ele.
Se o computador não tiver placa de vídeo, entra sozinho um modo mais leve.

Se você clicar em "Ativar avisos", a tela também mostra lembretes e as tarefas do dia
em avisos do Windows. Ela precisa estar aberta para isso.

## Conversar por voz

Toque em **Falar** e diga o que quer, no notebook ou no celular. O Ultron responde em voz
alta e volta a ouvir, então a conversa segue sem novos toques. Ela termina quando você
fica em silêncio ou toca em **Parar**. Na primeira vez, permita o uso do microfone.

- Ele só ouve depois do seu toque, e nunca com a tela escondida.
- Pela voz, ele pede autorização, mas você sempre responde nos botões. Assim, uma TV ou
  outra pessoa não consegue autorizar nada.
- Se você parar no meio da frase, o texto fica no campo para corrigir e enviar.
- "Voz ligada" faz o Ultron ler também as respostas do que você escreve.

**Privacidade:** quem transforma a sua fala em texto é o serviço de voz do aparelho. O
áudio costuma ser enviado ao Google, no celular, ou à Microsoft, no Edge. O Ultron só
recebe o texto e não guarda o áudio. A leitura das respostas é feita no próprio aparelho.

Precisa de internet, de um microfone e de uma voz em português do Brasil, que já vem no
Windows e no Android nesse idioma.

## No celular

O Ultron tem um aplicativo Android próprio, para Android 8 ou mais novo. Ele mostra
o que está no notebook, que precisa estar ligado e com o Ultron aberto. Na primeira vez,
os dois precisam estar no mesmo Wi-Fi. Depois, veja "Fora de casa".

1. No `.env` do notebook, crie uma senha em `CELULAR_SENHA` e abra o `iniciar.bat`.
2. Se o Windows perguntar sobre o firewall, permita só **redes privadas**. Confira
   também se o Wi-Fi da sua casa está como "Rede privada" em Configurações, Rede e
   Internet, Wi-Fi, Propriedades. O Windows costuma escolher "pública", que bloqueia o
   celular.
3. No celular, abra o arquivo do aplicativo. O Android vai pedir para permitir a
   instalação, porque ele não vem da Play Store.
4. Abra o Ultron e toque em "Procurar meu notebook".
5. Compare o código do celular com o da janela preta do notebook. Só continue se
   forem iguais. Depois, digite a senha.

A conexão é criptografada. O código é a identidade do notebook: se outro aparelho
tentar se passar por ele, o aplicativo bloqueia e não envia nada. O arquivo
`celular.pem` guarda essa identidade; não o envie a ninguém. Se ele for apagado,
toque em "Esquecer o notebook salvo" e conecte de novo.

Para desligar o acesso, apague a senha do `.env`.

## Fora de casa

Para usar o aplicativo com os dados móveis ou em outro Wi-Fi, ligue os dois aparelhos por
uma rede particular. O Tailscale faz isso e é gratuito para uso pessoal. Só os aparelhos
da sua conta entram nela; o notebook não fica aberto para a internet.

1. No notebook, instale o Tailscale (https://tailscale.com/download) e entre com a sua
   conta.
2. No celular, instale o Tailscale pela Play Store, entre com a **mesma conta** e ligue.
3. Em cerca de 20 segundos, a janela preta do Ultron mostra o "Endereço fora de casa".
4. Ainda em casa, abra o Ultron no celular uma vez. Ele guarda esse endereço.

Daí em diante, o aplicativo escolhe o caminho sozinho e troca quando você sai ou volta. O
que você estava escrevendo não se perde. A senha e o código de segurança continuam
valendo nos dois caminhos.

- O notebook precisa ficar **ligado, com internet e sem suspender**. No Windows, veja
  Configurações, Sistema, Energia, e deixe-o na tomada.
- O Android só aceita uma VPN por vez, e o Tailscale conta como uma.
- O Tailscale pede para entrar de novo a cada 180 dias. Se estiver longe nesse dia, o
  aplicativo só volta a conectar depois que você entrar no notebook. Dá para desligar isso
  no site dele, em "Machines", "Disable key expiry".
- Fora de casa, o aplicativo consulta o notebook com menos frequência, para poupar dados.

## Notebook e celular sempre iguais

O celular mostra a mesma tela do notebook. Por isso, as funções, as tarefas e a
conversa são as mesmas nos dois, e o que você faz em um aparece no outro.

## Atualizações

**Notebook:** ao abrir, o Ultron procura uma versão nova no GitHub, mostra o que mudou
e pergunta. Com o seu `sim`, ele baixa, testa em uma pasta separada e só então troca os
arquivos. O `.env`, as tarefas, as cópias e as chaves não mudam. A versão antiga fica
em `versao_anterior`. Para isso funcionar, coloque o `GITHUB_TOKEN` no `.env`, como
explicado em "GitHub", com acesso de leitura a este repositório.

**Celular:** quando o notebook tem um aplicativo mais novo, aparece o botão "Atualizar
aplicativo". O celular baixa direto do notebook, e o Android pede a sua confirmação.

O notebook assina o aplicativo com o arquivo `assinatura.pem`, que precisa estar na
pasta do Ultron. O Android só aceita atualizações com a mesma assinatura da primeira
instalação. Guarde uma cópia desse arquivo, não o envie a ninguém e nunca o coloque no
GitHub. Se ele se perder, desinstale o aplicativo e instale de novo com outra chave;
suas tarefas continuam no notebook.

Para quem for mexer no aplicativo: o código está em `android`. Depois de mudar algo,
aumente o número em `android/versao.txt` e rode `android/montar.sh`.

## Tarefas

| Comando | O que faz |
|---|---|
| `/tarefa comprar pão` | Adiciona uma tarefa |
| `/tarefas` | Mostra a lista |
| `/concluir 1` | Marca a tarefa 1 como feita |
| `/prazo 1 27/12/2026` | Define o prazo da tarefa 1 |
| `/hora 1 15:30` | Avisa nesse horário (`/hora 1 nunca` tira o horário) |
| `/repetir 1 mensal` | Repete a tarefa: diaria, semanal, mensal ou nunca |
| `/apagar 1` | Apaga a tarefa 1 de vez |
| `/ajuda` | Mostra os comandos |

Você também pode pedir conversando: "me lembra de comprar pão amanhã" ou
"o que falta fazer?". As linhas entre colchetes, como
`[Tarefa 1 adicionada: comprar pão]`, confirmam o que foi salvo de verdade.

As tarefas ficam no arquivo `dados.db`, na pasta do projeto, e não vão para o
GitHub. Os comandos com `/` não usam o Gemini. Ao pedir pela conversa, o texto
das tarefas é enviado ao Gemini.

Ao concluir uma tarefa repetida, o Ultron cria a próxima sozinho. A lista mostra todas
as pendentes e só as 10 últimas concluídas; as outras continuam guardadas.

## Lembretes

Peça "me avisa às 15h para ligar para o banco" ou use `/hora`. Uma tarefa com prazo e
sem horário é lembrada às 9 da manhã, só no celular.

**No celular**, o próprio Android dá o aviso na hora certa, com o aplicativo fechado e o
notebook desligado. Na primeira vez, permita os avisos. O celular recebe a lista quando
o aplicativo está aberto e conectado ao notebook. Por isso, depois de criar ou concluir
algo só no notebook, abra o aplicativo em casa para ele se atualizar. Tarefas repetidas
já levam as próximas vezes, então continuam avisando em uma viagem.

Alguns celulares economizam bateria fechando aplicativos. Se um aviso não tocar, procure
nas configurações do Android a bateria do Ultron e escolha "Sem restrições".

**No notebook**, o lembrete aparece na conversa enquanto a tela estiver aberta.

## Quando o Gemini está lotado

A camada gratuita às vezes fica lotada ou atinge o limite. Nesse caso, o Ultron usa
sozinho um segundo modelo gratuito, sem perder o assunto. Os dois modelos podem ser
trocados no `.env`, em `GEMINI_MODEL` e `GEMINI_MODEL_RESERVA`. Os comandos com `/`
funcionam sempre, porque não usam o Gemini.

## Cópias de segurança

Uma vez por dia, o Ultron copia o `dados.db` para a pasta `copias` e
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

## GitHub

O Ultron consulta repositórios, arquivos e problemas abertos, sempre com a sua
permissão. Ele não consegue mudar nada.

1. Crie um token em https://github.com/settings/personal-access-tokens/new
2. Escolha uma validade curta e só os repositórios que ele pode ver.
3. Em "Repository permissions", dê apenas leitura (*Read-only*) a "Contents" e
   "Issues".
4. Cole o token em `GITHUB_TOKEN`, no `.env`.

O token não vai para o Gemini, mas o conteúdo que você autorizar, sim.

## Permissões

Antes de uma ação delicada, o Ultron para e mostra o que quer fazer:

```
>>> PERMISSÃO: o Ultron quer apagar a tarefa 2: ligar para a oficina
>>> Digite 'sim' para autorizar (Enter recusa):
```

Só a palavra `sim` autoriza, e ela vale para uma única ação. Veja o histórico com
`/permissoes`. Pedem permissão: apagar tarefas pela conversa, abrir sites fora da
lista, procurar, ler ou criar arquivos pela conversa, e consultar o GitHub. Ao autorizar a leitura, o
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
- [x] 9. Tela no notebook e no celular
- [x] 10. GitHub, somente para leitura
- [x] 11. Interface holográfica
- [x] 12. Aplicativo Android com conexão criptografada
- [x] 13. Conversa sincronizada e atualizações do notebook e do celular
- [x] 14. Lembretes com horário no celular e modelo reserva
- [x] 15. Conversa por voz no notebook e no celular
- [x] 16. Aplicativo fora de casa, por uma rede particular
