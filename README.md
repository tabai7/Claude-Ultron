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

**Atalho com o ícone do Ultron:** clique com o botão direito no `iniciar.bat`, "Mostrar mais
opções", "Enviar para" e "Área de trabalho". No atalho, abra "Propriedades", "Atalho",
"Alterar ícone", "Procurar" e escolha o `ultron.ico` desta pasta. Abra sempre por ele: a
pasta `versao_anterior` tem outro `iniciar.bat`, que é só a cópia antiga.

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
vermelho quando aguarda a sua autorização, com a contagem em volta.

- No meio dele há uma rede viva, que cresce enquanto ele pensa.
- O anel de barras é o som: a sua voz entra nele, e a do Ultron sai.
- Toque no globo para falar ou parar. Arraste para girar, com o dedo ou com o mouse.
- O anel de fora é o seu dia, com o meio-dia no alto e a meia-noite embaixo. O traço branco
  é o agora, e cada ponto é uma tarefa com hora para hoje.
- Um fio liga cada tarefa a ele. Do outro lado, os arcos são a memória, a bateria e o disco
  do notebook. São medidas de verdade: toque em **Memória** ou **Disco** para ver os
  detalhes. Elas ficam vermelhas com 90% ou mais em uso, ou com 20% de bateria fora da tomada.
- No celular, há um assunto por vez. Gire o disco de baixo, ou toque em um nome, para ir a
  **Notebook**, **Tarefas**, **Início**, **Conversa** ou **Ajustes**. "Sem limites" e "Voz"
  ficam em Ajustes, e o botão **Foto**, em Conversa.
- A régua em volta do globo acende até o tanto de memória em uso.

Sem placa de vídeo, ou se ela não der conta, entra sozinho um modo mais leve.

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
- A voz é sempre grave e calma, com um leve som de metal. É uma voz própria, e não uma cópia
  da dos filmes.
- No botão **Voz**, você escolhe qual voz do aparelho ele usa como base e ouve na hora. No
  Windows em português, ele já começa com a do Daniel, se ela estiver instalada.
- Só aparecem vozes de homem. No celular, o Ultron mede o tom de cada voz na primeira vez, sem
  tocar nada e sem internet. Os nomes, como "Órion", são dele: o Android só dá códigos.
- As vozes **Gemini** são dirigidas para soar como uma IA de cinema: calmas,
  elegantes e com um humor discreto. O texto de cada resposta vai para o Google, há um limite
  gratuito por dia, e elas podem levar alguns segundos para começar. Se falharem, a voz do
  próprio aparelho assume.
- **No celular**, as vozes Gemini vêm do notebook, então só funcionam com o aplicativo
  conectado a ele. O celular começa com a mesma do notebook, até você escolher outra. O
  limite gratuito é um só para os dois.
- As vozes "Pela internet", como a do Antônio, também são bem humanas. No notebook, elas não
  têm o som de metal.
- Ali também dá para ele ler as respostas do que você escreve.

**Privacidade:** quem transforma a sua fala em texto é o serviço de voz do aparelho. O
áudio costuma ser enviado ao Google, no celular, ou à Microsoft, no Edge. O Ultron só
recebe o texto e não guarda o áudio. A leitura das respostas é feita no próprio aparelho,
a não ser que você escolha uma das vozes "Pela internet": nesse caso, o texto de cada resposta
vai para a Microsoft, no notebook, ou para quem oferece a voz no celular, quase sempre o
Google. Com uma voz "Gemini", vai para o Google. Sem internet, ele volta sozinho para a voz do aparelho.

Precisa de internet, de um microfone e de uma voz em português do Brasil, que já vem no
Windows e no Android nesse idioma.

## No celular

O Ultron tem um aplicativo Android próprio, para Android 8 ou mais novo. Com o notebook
ligado, ele mostra o que está lá. Sem o notebook, trabalha sozinho: veja "Sem limites". Na
primeira vez, os dois precisam estar no mesmo Wi-Fi. Depois, veja "Fora de casa".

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
- Se estiver lento, use o Ultron no celular pelos dados móveis e escreva `tailscale status`
  no Prompt de Comando do notebook. Na linha do celular, "direct" é o caminho bom. "relay"
  passa por um servidor do Tailscale e costuma ser mais lento.

## Notebook e celular sempre iguais

O celular mostra a mesma tela do notebook. Por isso, as funções, as tarefas e a
conversa são as mesmas nos dois, e o que você faz em um aparece no outro. O que você faz no
celular sem o notebook é entregue a ele quando os dois se encontram.

## Sem limites

Tudo aqui começa desligado. Você escolhe o que ligar.

**No notebook**, escreva `sem limites`. Ele pede permissão para duas coisas:

- `abrir com o windows`: o Ultron abre sozinho, com a janela preta minimizada, e volta se
  cair. Para ver a tela, dê dois cliques no `iniciar.bat`.
- `acordar nas rotinas`: o Windows acorda o notebook um minuto antes de cada rotina com
  horário. Funciona com ele **suspenso**, não desligado, e alguns modelos não permitem.

Para desfazer, use `não abrir com o windows` e `não acordar nas rotinas`.

**No celular**, toque em "Sem limites":

- **Avisos em segundos:** o celular fica ligado ao notebook e recebe as novidades na hora. Usa
  mais bateria, e o Android exige um aviso fixo.
- **Chegada em casa:** toque em "Estou em casa" quando estiver lá e permita a localização "o
  tempo todo". O lugar da casa fica só no celular. O notebook pode estar desligado.
- **Conversar sem o notebook:** guarda a chave do Gemini no celular, criptografada pelo
  Android. Dá para copiar do notebook, com a sua autorização, ou colar.
- **Não ser fechado pelo Android:** pede ao sistema para não encerrar o Ultron.
- **Volume e Não perturbe**, **Brilho e tela** e **Suas fotos:** o Android mostra a tela dele, e
  você libera. Para desligar, é na mesma tela.
- **Mensagens dos aplicativos:** instala um segundo aplicativo, o Ultron Mensagens, pequeno e
  sem acesso à internet. Ele lê as notificações que chegarem depois de você liberar. Se o
  Android impedir, abra as informações do Ultron Mensagens, toque no menu ⋮ e em "Permitir
  configurações restritas".

Sem o notebook, o celular cuida das tarefas, dos lembretes, da memória, das fotos e da
previsão do tempo. Com a chave guardada, também conversa. Arquivos, sites, modos, agenda,
conexões e GitHub ficam no notebook e só funcionam com ele ligado. O aplicativo volta a ele
sozinho.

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
| `tarefa comprar pão` | Adiciona uma tarefa |
| `tarefas` | Mostra a lista |
| `concluir 1` | Marca a tarefa 1 como feita |
| `reabrir 1` | Desfaz a conclusão, se foi engano |
| `prazo 1 27/12/2026` | Define o prazo da tarefa 1 |
| `hora 1 15:30` | Avisa nesse horário (`hora 1 nunca` tira o horário) |
| `repetir 1 mensal` | Repete a tarefa: diaria, semanal, mensal ou nunca |
| `apagar 1` | Apaga a tarefa 1 de vez |
| `ajuda` | Mostra todos os comandos |

Não precisa de barra. O que for claramente um comando é feito na hora, e o resto vira
conversa com o Gemini. O que apaga ou desliga pede a sua permissão. A forma antiga, como
`/apagar 1`, continua valendo e age direto, sem perguntar.

Você também pode pedir conversando: "me lembra de comprar pão amanhã" ou
"o que falta fazer?". As linhas entre colchetes, como
`[Tarefa 1 adicionada: comprar pão]`, confirmam o que foi salvo de verdade.

As tarefas ficam no arquivo `dados.db`, na pasta do projeto, e não vão para o
GitHub. Estes comandos não usam o Gemini. Ao pedir pela conversa, o texto
das tarefas é enviado ao Gemini.

Ao concluir uma tarefa repetida, o Ultron cria a próxima sozinho. A lista mostra todas
as pendentes e só as 10 últimas concluídas; as outras continuam guardadas.

Concluiu por engano? Toque em "Desfazer", ao lado do aviso, ou use `reabrir`. Se a
tarefa era repetida, a próxima vez que tinha sido criada sai da lista.

**Com data, na hora e sem o Gemini:** "tarefa pagar a luz amanhã às 15h", "me lembra de ligar
para a Ana sexta", "me lembra de tirar o bolo daqui a 20 minutos", "prazo 1 sexta" e "adiar 3
para dia 10". Se a data tiver mais de um sentido, como "próxima sexta", quem responde é o Gemini.
Longe do notebook, o celular ainda usa o Gemini para estas frases.

**Só uma parte da lista:** "tarefas de hoje", "de amanhã", "da semana", "atrasadas" ou "sem
prazo", "o que eu fiz hoje" e "procurar tarefa dentista".

## Foto vira tarefa

Toque em **Foto**, escolha ou tire uma foto de um bilhete, convite ou receita e envie. O
Ultron lê, mostra as tarefas com data e hora e só guarda depois que você autorizar.
**Confira sempre as datas e horas**: ele pode ler errado.

A foto é reduzida antes de sair do aparelho, o que também tira o local onde foi feita. Ela
vai para o Gemini, do Google, e não fica guardada no notebook. Na camada gratuita, o
Google pode usar o que recebe e ter pessoas revisando: não envie documentos, cartões nem
exames.

## Resumo do dia

Todo dia às 8h, chega um aviso com as tarefas de hoje e as atrasadas. Em um dia sem nada,
não chega aviso. No celular, ele funciona como os lembretes, com o notebook desligado, e
já leva os próximos 7 dias.

- `resumo` mostra o de hoje na hora.
- `resumo 07:30` muda o horário e `resumo nunca` desliga.
- `minha cidade é Recife` põe o clima no resumo e `cidade: nunca` tira. Com o clima, o aviso
  chega todo dia.
- `resumo falado` faz o notebook ler o resumo na hora dele, com a janela do Ultron aberta.
  `resumo mudo` desliga. O Windows precisa de uma voz em português, que já vem no Windows em
  português.
- `bom dia` conta o seu dia. Pelo botão Falar, a resposta também é falada.
- No celular, o aviso "Seu dia" tem o botão **Ouvir**.

## Lembretes

Peça "me avisa às 15h para ligar para o banco" ou use `hora`. Uma tarefa com prazo e
sem horário aparece no resumo do dia. Nos dias sem resumo, o celular avisa às 9 da manhã.

**No celular**, o próprio Android dá o aviso na hora certa, com o aplicativo fechado e o
notebook desligado. Na primeira vez, permita os avisos. O celular recebe a lista do
notebook quando os dois se encontram. Depois de criar ou concluir
algo só no notebook, abra o aplicativo ou espere: fechado, ele olha as novidades sozinho a
cada 15 minutos, mais ou menos, ou em segundos se você ligar isso em "Sem limites". Tarefas repetidas
já levam as próximas vezes, então continuam avisando em uma viagem.

Alguns celulares economizam bateria fechando aplicativos. Se um aviso não tocar, procure
nas configurações do Android a bateria do Ultron e escolha "Sem restrições".

**No notebook**, o lembrete aparece na conversa enquanto a tela estiver aberta.

**Ao chegar em casa:** peça "quando eu chegar em casa, me lembra de regar as plantas". O
celular avisa ao voltar para o seu Wi-Fi depois de uns 35 minutos fora, se encontrar lá o
notebook ligado, com o Ultron aberto. Para não depender disso, ligue a localização em "Sem
limites". O aviso se repete a cada chegada, até
você concluir a tarefa.

## Quando o Gemini está lotado

A camada gratuita às vezes fica lotada ou atinge o limite. Nesse caso, o Ultron usa
sozinho outros modelos gratuitos, sem perder o assunto. Os dois primeiros podem ser
trocados no `.env`, em `GEMINI_MODEL` e `GEMINI_MODEL_RESERVA`. Os comandos
funcionam sempre, porque não usam o Gemini.

## Se estiver lento

A janela preta mostra quanto cada coisa demorou, em segundos: "Resposta" é o tempo até fazer
o pedido, contando o que você levou para autorizar, e "Voz" é o tempo para gerar a fala.

- **Na hora, sem o Gemini:** "abre o YouTube", "aumenta o volume", "coloca o volume em 30",
  "pausa a música", "timer de 5 minutos" e "liga o modo foco", escritos ou falados. No
  celular, diga também "no notebook" quando for abrir algo ou mudar o som dele.
- **Um pedido por vez** é mais rápido: depois de abrir algo, mudar o som ou mexer no celular,
  o Ultron diz só "Pronto." ou "Certo.", sem esperar o Gemini comentar.
- **A voz do Gemini** leva de 2 a 3 segundos a mais em cada fala. A do Windows, como a do
  Daniel, sai quase na hora.
- Um modelo que demora mais de 4 segundos descansa por 10 minutos, e a reserva assume.

## Cópias de segurança

Uma vez por dia, o Ultron copia o `dados.db` para a pasta `copias` e
guarda as 7 mais novas. Uma cópia com defeito é recusada, para não tomar o lugar das boas. Use `cópia` para copiar na hora. Para se proteger também
de perda ou defeito do notebook, coloque em `PASTA_COPIAS`, no `.env`, uma pasta do
OneDrive ou do Google Drive.

Para restaurar: feche o Ultron, copie o arquivo desejado para a pasta do projeto e
troque o nome dele para `dados.db`.

## Memória

Peça "lembre que eu sou vegetariano" ou use `lembrar: gosto de café`. Veja a lista com
`memórias` e apague com `esquecer 1`. Os fatos ficam no `dados.db` e são
enviados ao Gemini em cada conversa, então não guarde senhas nem dados sensíveis.

## Abrir sites e programas

Use `abrir youtube` ou peça na conversa: "abre a calculadora". O que está nas
listas de `atalhos.py`, que você pode editar, abre direto. Outros sites pedem a sua
permissão.

Qualquer outro programa do menu Iniciar também abre, com a sua permissão: "abre o Word".
Se o nome servir para vários, o Ultron pergunta qual.

## Controlar o notebook

Só no Windows. Na conversa, cada um destes pedidos mostra antes o que vai acontecer:

- **Energia:** "bloqueia o notebook", "suspende", "desliga" ou "reinicia". Você tem 60
  segundos para desistir de desligar. Os programas abertos são fechados: salve antes.
- **Tela:** "tem um erro na minha tela, o que é?". A foto sai 5 segundos depois de você
  autorizar, vai para o Gemini e não fica guardada. Feche antes o que for particular.
- **Janelas:** `programas abertos` lista o que está mesmo aberto, com os títulos. `fechar chrome`
  fecha como o botão X e confere se fechou. Se algo não foi salvo, a pergunta do programa
  aparece na tela. "Minimiza tudo" e "mostra o Word" também funcionam.
- **Ajustes:** "brilho do notebook em 40", "tema escuro", "desliga o Bluetooth do notebook" ou
  "abre as configurações de som".
- **Arquivos:** "coloca o contrato na pasta casa". Veja "Arquivos".

Pelo comando, `notebook bloquear` (ou `suspender`, `desligar`, `reiniciar`, `cancelar`)
faz na hora, sem perguntar. Suspenso ou desligado, o notebook não responde ao celular.

### Mouse, teclado e códigos

Quando nenhum outro pedido resolve, ele pode agir como uma pessoa no notebook:

- **Mouse e teclado:** "abre o Bloco de Notas e escreve: reunião às 9", "salva o documento do
  Word". Ele mostra a lista de passos e só começa depois do seu "Autorizar". Solte o mouse e
  espere. **Para parar na hora, mexa no mouse ou aperte Esc.** Para clicar, ele fotografa a
  tela e envia ao Gemini: feche antes o que for particular.
- **Códigos:** "conta quantos arquivos de cada tipo tem na minha pasta". O Gemini escreve um
  programa em Python, e você vê o código inteiro, com um aviso se ele apaga ou muda arquivos,
  usa a internet ou abre programas. Ele é encerrado depois de 60 segundos. Uma cópia fica na
  pasta `codigos`.

Cada "sim" vale só para o que está escrito naquele pedido. O Ultron nunca mexe nas próprias
janelas, para não conseguir autorizar a si mesmo.

**Cuidado:** um código autorizado pode mexer nos mesmos arquivos que você. O aviso ajuda, mas
pode não perceber tudo. Se não entender o pedido, recuse. O programa não entrega as suas
chaves ao código e recusa os que citam o `.env`, mas isso não é uma garantia.

## Controlar o celular

Pelo aplicativo, a partir da versão 8, peça por texto ou voz:

| Peça | O que acontece |
|---|---|
| "me acorda às 6:40" | Cria um alarme no relógio do celular |
| "timer de 10 minutos" | Começa a contar |
| "acende a lanterna" | Liga a luz da câmera |
| "liga para 11 3333-4444" | Abre o discador. **Você** toca em ligar |
| "manda no WhatsApp: chego às 8" | Deixa a mensagem pronta. **Você** escolhe e envia |
| "como chego no parque?" | Abre o mapa |
| "abre o Instagram" | Abre um aplicativo instalado |
| `volume do toque em 50` | Muda o volume da mídia, do toque, do alarme, das notificações ou das ligações |
| `celular no silencioso` | Silencioso, vibrar, normal e Não perturbe |
| `brilho do celular em 40` | Muda o brilho, o giro da tela e quando ela apaga |
| "pausa a música do celular" | Toca, pausa, próxima ou anterior |
| `bateria do celular` | Diz a carga |
| `mensagens da Ana` | Mostra o que chegou nas notificações |
| "o que tem na minha última foto?" | Pega a foto. **Você** toca em enviar |
| "abre o Wi-Fi do celular" | Abre a tela certa das configurações |

O Ultron nunca liga nem envia mensagens sozinho. As mensagens lidas aparecem só na tela do
celular: não vão para o notebook nem para o Gemini e, por isso, não são lidas em voz alta. Ele só conhece o que chegou como
notificação, guarda por até 24 horas e esquece ao reiniciar o celular: conversas antigas não
aparecem. Os pedidos valem para o celular de onde você está falando.

O Android não deixa nenhum aplicativo comum ligar ou desligar o Wi-Fi, o Bluetooth, os dados
móveis ou o modo avião. Nesses casos, o Ultron abre a tela certa, e falta só o seu toque.

## Previsão do tempo

"Vai chover amanhã em Recife?" ou `tempo em Recife`. Os dados são do Open-Meteo, gratuito e
sem chave, que recebe só o nome da cidade.

## Conexões: MCP e APIs

Uma conexão deixa o Ultron usar outro serviço da internet. Há dois tipos:

- **mcp:** um servidor MCP, que explica sozinho o que sabe fazer.
- **api:** uma API comum. Você precisa dizer ao Ultron o caminho, que está na
  documentação dela.

```
/conectar cambio api https://api.exemplo.com
/conectar notas mcp https://exemplo.com/mcp
```

Se o serviço der uma chave, coloque-a no `.env`, em uma linha nova com `CHAVE_` e o nome da
conexão, e abra o Ultron de novo:

```
CHAVE_NOTAS=a_chave_do_servico
```

Ela vai como `Authorization: Bearer`. Se o serviço pedir outro campo, escreva o nome dele
antes: `CHAVE_CAMBIO=X-Api-Key: a_chave`. Serviços que só entram com uma página de login
(OAuth) não funcionam.

Depois, peça "o que a conexão notas sabe fazer?". Cada uso mostra o que será enviado e
espera a sua permissão. `conexões` mostra a lista e `desconectar notas` tira uma.

Só ligue serviços em que você confia: eles recebem o que você autorizar.

## Ultron dentro do Claude

No notebook, o aplicativo do Claude também pode dar ordens ao Ultron:

1. Instale o Claude em https://claude.ai/download, entre na sua conta e feche-o.
2. No Ultron, digite `claude`.
3. Abra o Claude e peça: "veja minhas tarefas no Ultron".

As tarefas são as mesmas da tela e do celular. As permissões aparecem em uma janela do
Windows com "Sim" e "Não"; sem resposta em 2 minutos, vale "Não". O que você autorizar ler
vai para o Claude, e não para o Gemini. Funciona só no aplicativo do notebook, e não no
site nem no celular. Depois de ler um arquivo ou site, o Claude passa a pedir permissão
para tudo, até ser aberto de novo.

Se você mudar a pasta do Ultron de lugar, use `claude` outra vez. Se ele não encontrar o
Claude, você pode estar usando o site como aplicativo: instale pelo endereço do passo 1.

## Modos e rotinas

Um modo, ou rotina, faz várias coisas de uma vez. Peça "cria um modo estudo que silencia o
som, abre o google e liga um timer de 25 minutos", ou escreva:

```
modo estudo: som 0, google, https://www.exemplo.com.br, timer 25
```

Depois, `modo estudo` liga, `modos` mostra todos e `modo estudo: nunca` apaga. Tudo acontece
no notebook, mesmo com o pedido vindo do celular. Cada item pode ser:

- um nome das listas de `atalhos.py` ou um endereço com `https://` (até 6);
- `som 0` para silenciar, ou outro volume;
- `timer 25`, em minutos;
- `bom dia`, que conta o seu dia em voz alta;
- `bloquear`, que bloqueia o notebook;
- `suspender`, `desligar` ou `reiniciar`. Na hora, você tem 60 segundos para escrever
  `cancelar`, no notebook ou no celular.

**Com horário**, ele começa sozinho: `modo estudo às 8h dias úteis`. Também valem `todo dia`,
`fim de semana`, `segunda e quarta`, `hoje`, `amanhã` e `uma vez`. `modo estudo sem horário`
desfaz. A janela do Ultron precisa estar aberta no notebook. Se ele estiver suspenso ou
desligado, o modo ainda começa com até 15 minutos de atraso; depois disso, fica para a
próxima vez. Desligar, suspender e reiniciar só esperam 2 minutos. Para o notebook abrir o
Ultron e acordar sozinho, veja "Sem limites".

## Timer

`timer 25` avisa no notebook e no celular. O celular fechado só fica sabendo de um timer do
notebook quando olha as novidades, a cada 15 minutos mais ou menos: um timer curto pode
chegar atrasado lá, a não ser com os "Avisos em segundos" ligados. No aplicativo, "timer de 5 minutos" usa o relógio do próprio Android.

## O que ele faz sozinho

Tudo começa desligado. Escreva `automações` para ver a lista e o que está ligado. `ligar
pausas` liga uma, `ligar todas as automações` liga todas, e `desligar pausas` desfaz.

| Automação | O que acontece |
|---|---|
| `chuva` | Às 07:00, avisa no celular se a chance de chuva do dia for de 60% ou mais. Precisa da sua cidade |
| `compromissos` | Avisa no celular 30 minutos antes de cada compromisso com hora. Precisa da agenda |
| `pausas` | Depois de 1 hora seguida no notebook, ele fala para você descansar. 5 minutos sem mexer contam como pausa |
| `downloads` | Uma vez por dia, separa em pastas o que está há mais de um dia em Downloads |
| `notebook esquecido` | Das 22h às 6h, com o notebook parado há 1 hora e sem vídeo tocando, o celular pergunta se pode suspender. Ele nunca suspende sem o seu toque |
| `otimização` | Uma vez por semana, avalia os seus arquivos e o disco. Veja "Otimizar o notebook" |
| `partida leve` | Cada vez que o notebook liga, fecha o que ficou em segundo plano. Veja "Deixar o notebook mais leve" |
| `bateria cheia` | Avisa quando a bateria chega a 98%, se começou a carregar abaixo de 90%. Fica quieto das 23h às 7h |

A chuva e os compromissos funcionam com o notebook desligado, com a última previsão e a
última agenda que ele leu. As outras precisam da janela do Ultron aberta no notebook.

**Boa noite:** diga ou escreva `boa noite`. Ele pergunta se passa para amanhã o que ficou
pendente, conta o que você tem amanhã e pergunta se suspende o notebook. Você tem 30 segundos
para desistir, com `notebook cancelar`. Para passar só algumas tarefas, use `adiar 3 5`.

**Downloads em ordem:** `organizar downloads` faz na hora, com a sua autorização, e `desfazer
downloads` traz tudo de volta. Nada é apagado nem trocado. As pastas que já estão lá, os
arquivos que ele não conhece e os que ainda estão baixando ficam onde estão.

## Otimizar o notebook

`armazenamento` mostra como está o disco, sem mudar nada. `otimizar notebook` faz a mesma
avaliação e pergunta, um grupo de cada vez, o que pode sair. Com `ligar otimização`, ela
acontece sozinha uma vez por semana, de preferência com o notebook parado.

| O que ele encontra | O que acontece |
|---|---|
| Sobra temporária dos programas, sem uso há mais de 7 dias | Sai sozinha na otimização da semana |
| Cópias repetidas em Downloads | Com o seu "sim", vão para a Lixeira. A outra cópia fica |
| Instaladores com mais de 30 dias em Downloads | Com o seu "sim", vão para a Lixeira |
| O que está na Lixeira há mais de 30 dias | Com o seu "sim", é apagado de vez |

**Arquivos importantes** são documentos, fotos, vídeos, chaves e bancos de dados. Eles sempre
aparecem pelo nome. Os da Lixeira têm uma pergunta só deles. Repetidos em outras pastas ou no
OneDrive e documentos esquecidos na pasta temporária são só avisados: ele não mexe.

Antes de tirar uma cópia, ele compara as duas de novo, byte por byte. Cada "sim" vale só para a
lista que apareceu, de até 40 arquivos. Ele olha Downloads, Área de trabalho, Documentos,
Imagens, Vídeos, Músicas, a pasta temporária e a Lixeira. Não mexe no Windows nem nos programas
instalados. Ele também mostra quais programas abrem com o Windows e ocupam memória.

## Deixar o notebook mais leve

`desempenho` mostra a memória RAM livre e os programas que mais pesam, sem mudar nada.
`acelerar notebook` faz duas perguntas: o que pode fechar agora e o que não precisa mais abrir
com o Windows. `desfazer acelerar` devolve à partida o que ele tirou.

**Toda vez que ligar:** escreva `abrir com o windows` e depois `ligar partida leve`. Aos 3 e aos
8 minutos depois de você entrar no Windows, ele fecha sozinho os programas da lista que
estiverem sem janela. Aos 8, limpa a sobra temporária sem uso há mais de 7 dias. Ele também
avisa quando um programa novo passa a abrir com o Windows. Só acordar da suspensão não conta.

- Ele só fecha programas de uma lista conhecida, como Teams, Spotify, Discord, Steam e Chrome,
  e só sem nenhuma janela aberta. A lista está em `desempenho.py` e aparece no pedido.
- Um programa minimizado tem janela, então fica. Já uma música ou um download em um programa
  que você fechou no X e continuou ao lado do relógio para.
- Para poupar um deles: `manter spotify`. Para voltar atrás: `não manter spotify`.
- Nunca mexe no Windows, no antivírus, no OneDrive, no Tailscale, no Claude nem no Edge, que
  mostra a tela do Ultron. Programas que ele não conhece só aparecem no relatório.
- Alguns programas são instalados para todos os usuários. Ele não tira esses da partida, e diz
  onde você mesmo desliga.

## Gastos

Diga ou escreva `gastei 30 no mercado` ou `gastei 12,50 com lanche ontem`. Para ver, use
`gastos`, `quanto gastei esta semana?`, `gastos do mês` ou `gastos do mês passado`. `apagar
gasto 3` pede permissão. Funciona também no celular sem o notebook, com os gastos deste mês e
do passado. Os gastos só vão para o Gemini se você perguntar sobre eles de outro jeito e
autorizar.

**Limite do mês:** com "limite de gastos 1500", ele avisa, ao anotar um gasto, quando você passa
de 80% do valor. "limite de gastos" mostra quanto falta, e "limite de gastos nunca" tira.

## Avisos do notebook

Com a janela aberta, o Ultron avisa no notebook e no celular quando a bateria chega a 20% e a
10% fora da tomada, e quando restam menos de 5 GB no disco.

O celular fechado pergunta por novidades a cada 15 minutos, ou a cada 30 nos dados móveis. O
Android pode atrasar mais para economizar bateria. Com "Avisos em segundos", chega na hora. Fora de casa, isso depende da rede
particular de "Fora de casa".

## Volume e música

Só no Windows. Peça "abaixa o som", "volume em 30" ou "pausa a música", ou use `som 30`,
`som mais`, `som menos 20`, `som mudo`, `som pausar`, `som próxima` e `som anterior`.

O Ultron aperta as teclas de som do teclado. Ele não vê o volume nem a música: "pausar"
com nada tocando pode começar a tocar, e a porcentagem é aproximada.

## Google Agenda

O Ultron mostra os seus compromissos, mas não consegue criar, mudar nem apagar nenhum.

1. No **computador**, abra https://calendar.google.com, clique na engrenagem e em
   "Configurações".
2. À esquerda, clique no nome da sua agenda e depois em "Integrar agenda".
3. Copie o "Endereço secreto no formato iCal", que termina em `basic.ics`. Se ele
   estiver escondido, clique no desenho do olho.
4. Cole em `AGENDA_GOOGLE`, no `.env`, e abra o Ultron de novo.

Quem tiver esse endereço vê a sua agenda toda: não o envie a ninguém. Se ele vazar, use
"Redefinir", na mesma página do Google.

- `agenda` mostra os próximos 7 dias, sem usar o Gemini.
- Os compromissos também entram no resumo do dia.
- Se você perguntar na conversa, o Ultron pede permissão para enviar ao Gemini os
  compromissos daquele período.
- Ele enxerga 60 dias à frente. O Google pode demorar algumas horas para mostrar uma
  mudança recente por esse endereço.

## Arquivos

O Ultron alcança a sua pasta de usuário inteira: Documentos, Downloads, Imagens, Área de
Trabalho e as outras. Ficam de fora as pastas escondidas, as dos programas e a dele. Para
limitar a uma só, escreva o caminho dela em `PASTA_ARQUIVOS`, no `.env`.

- `procurar arquivo contrato` busca pelo nome, sem enviar nada ao Gemini.
- Na conversa, você pode pedir para procurar, abrir, ler um arquivo (PDF, Word, Excel,
  PowerPoint, `.txt`, `.md` ou `.csv`), ver uma foto ou criar uma nota nova. Isso pede a sua
  permissão.
- Um PDF longo é lido em partes. Um PDF digitalizado, que é só foto das páginas, ou com
  senha não pode ser lido.

- "Coloca o contrato na pasta casa" muda um arquivo de lugar ou de nome, com a sua
  permissão. Ele nunca fica por cima de outro.

- "Apaga o contrato antigo" manda o arquivo para a Lixeira, com a sua permissão. Dá para
  recuperar de lá.

O Ultron nunca muda o que está escrito em um arquivo.

## GitHub

O Ultron consulta repositórios, arquivos e problemas abertos. Se você quiser, também abre
problemas, comenta e propõe mudanças em arquivos. Tudo pede a sua permissão.

Uma mudança nunca vai direto para o projeto: ela vira um *pull request*, em um ramo
separado, e só entra quando você juntar no site do GitHub.

1. Crie um token em https://github.com/settings/personal-access-tokens/new
2. Escolha uma validade curta e só os repositórios que ele pode ver.
3. Em "Repository permissions", dê leitura (*Read-only*) a "Contents" e "Issues". Para o
   Ultron também propor mudanças, dê *Read and write* a "Contents", "Issues" e "Pull
   requests".
4. Cole o token em `GITHUB_TOKEN`, no `.env`.

O token não vai para o Gemini, mas o conteúdo que você autorizar, sim.

## Permissões

Antes de uma ação delicada, o Ultron para e mostra o que quer fazer:

```
>>> PERMISSÃO: o Ultron quer apagar a tarefa 2: ligar para a oficina
>>> Digite 'sim' para autorizar (Enter recusa):
```

Só a palavra `sim` autoriza, e ela vale para uma única ação. Veja o histórico com
`permissões`. Pedem permissão, na conversa: apagar tarefas e fatos, guardar o que leu em uma foto,
criar rotinas e marcar horários, abrir com o Windows, acordar o notebook, copiar a chave para o celular, abrir sites e programas fora da lista, procurar, abrir, ler, criar, mover ou
apagar arquivos, fechar programas, ver a agenda ou a tela, usar o mouse e o teclado, rodar códigos, mexer na energia do notebook, usar as conexões e tudo do
GitHub. Ao autorizar a leitura, o conteúdo é enviado ao Gemini.

Um arquivo, um convite ou uma foto podem trazer ordens escritas por outra pessoa. Por isso,
depois que o Ultron lê algo assim, **qualquer** ação da mesma resposta pede permissão, até
as mais simples.

## Chaves

Nunca cole chaves ou senhas na conversa. O Ultron bloqueia os formatos mais comuns
antes do envio, mas não reconhece todos. Chaves ficam só no arquivo `.env` e, se você quiser
conversar sem o notebook, no cofre do Android.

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
- [x] 17. Resumo do dia, rotinas, som, agenda, PDF, foto que vira tarefa e desfazer
- [x] 18. Conexões MCP e API, mudanças no GitHub, controle do notebook e do celular e
  Ultron dentro do Claude
- [x] 19. Comandos sem barra, modos com horário, timer, clima e voz no resumo, avisos do
  notebook e lembretes ao chegar em casa
- [x] 20. Celular que funciona sem o notebook, avisos em segundos, chegada pela localização,
  notebook que abre e acorda sozinho
- [x] 21. Mouse, teclado e códigos no notebook, sempre com autorização
- [x] 22. Automações que ele faz sozinho, boa noite, gastos e otimização do notebook
- [x] 23. Partida leve: menos programas em segundo plano e mais memória livre
- [x] 24. Janelas, ajustes e todos os arquivos do notebook; volume, brilho, fotos e mensagens
  do celular
- [x] 25. Interface nova: rede viva, anéis da voz e do dia, medidas do notebook, toque no globo
  e um lugar para cada assunto no celular
