# Ultron

Assistente pessoal em Python que usa a Gemini API. Roda em um notebook com Windows e em um
aplicativo Android próprio, que também funciona sozinho. O `README.md` é o manual do usuário.

O repositório é público: nunca coloque nele chaves, `.pem`, `dados.db` ou dados pessoais.

## Antes de tudo: um push pode ser um lançamento

O Ultron instalado se atualiza pelo ramo `RAMO`, em `atualizar.py`
(`claude/sleepy-feynman-jdg7oo`), e não pela `main`.

- O que entra nesse ramo é oferecido ao usuário na próxima vez que ele abrir o programa.
- Trabalhe em outro ramo e só envie para esse com os testes passando.
- Não apague nem renomeie esse ramo: as cópias instaladas procuram por ele.
- Antes de instalar, o notebook roda `python -m unittest`. Teste quebrado impede a atualização.

## Comandos

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest                 # tudo, cerca de 30 s
.venv/bin/python -m unittest test_cerebro    # um arquivo só
```

- No Windows, `iniciar.bat` instala e abre a janela; `iniciar.bat terminal` abre no terminal.
- Os testes rodam no Linux, sem chave do Gemini. Os que dependem do Windows são pulados.
- `test_cerebro.py` precisa do Node.js e parte de `test_locutor.py`, do Java. Sem eles, esses
  testes são **pulados sem falhar**: confira o `skipped` antes de dizer que tudo passou.
- O que mexe no Windows de verdade só é testado em `.github/workflows/testes.yml`.
  O aplicativo é testado em um Android simulado por `android.yml`, com `android/testar.py`.

## Mapa

| Parte | Arquivos |
|---|---|
| Entradas | `tela.py` (servidor e janela), `terminal.py`, `ponte_claude.py` (MCP para o Claude) |
| Conversa com o Gemini | `conversa.py`; as ferramentas ficam em `ferramentas.py` |
| Comandos sem o Gemini | `comandos.py` (com `/`), `sem_barra.py` (frases sem `/`) |
| Travas | `permissoes.py`, `seguranca.py` |
| Dados | `banco.py` abre o SQLite; cada módulo de `MODULOS` cria a própria tabela |
| O que acontece sozinho | `vigia.py`, `automacoes.py`, `rotinas.py` |
| Celular | `celular.py` (conexão), `sincronia.py` (cópia e fila), `assinar.py` (APK) |
| Página | `web/`, em JavaScript puro, usada no notebook e no aplicativo |
| Aplicativo | `android/codigo` (Java), `android/telas/cerebro.js` (o Ultron sem o notebook) |

Cada módulo explica o que faz na docstring do começo.

## O que precisa mudar junto

- **Regras ou textos de tarefas, gastos, resumo e comandos:** `android/telas/cerebro.js`
  repete a lógica do Python e tem de dar respostas idênticas, até nas mensagens de erro. Ao
  mudar um lado, mude o outro e rode `test_cerebro.py`.
- **Qualquer arquivo de `web/` ou `android/`:** aumente `android/versao.txt`, rode
  `android/montar.sh` (Java 17+ e `ANDROID_HOME`) e inclua o novo `android/ultron-N.apk`. Um
  teste compara `web/` com o que está dentro do APK. Em `android/mensagens`, use o
  `versao.txt` e o `montar.sh` de lá.
- **Arquivo novo em `web/`:** registre em `PAGINAS`, em `tela.py`.
- **Comando novo:** `COMANDOS` em `comandos.py`, as frases em `sem_barra.py` e o `README.md`.
- **Ferramenta nova:** inclua na lista no fim de `criar_ferramentas`. O Gemini decide pelo
  nome, pelos parâmetros e pela docstring; escreva-os para ele.
- **Tabela nova:** `criar_tabela` no módulo e o módulo em `MODULOS`, em `banco.py`. O banco
  do usuário já existe: coluna nova entra com `ALTER TABLE`, como em `tarefas.py`.
- **Segredo novo no `.env`:** `.env.example` e `SEGREDOS_DO_ENV`, em `seguranca.py`. Se o
  prefixo for novo, também `PREFIXOS_DO_ENV`.

## Segurança: não afrouxe

- O Gemini só pede; quem autoriza é a pessoa, por `permissoes.pedir`. Cada "sim" vale para
  uma única ação, e o pedido mostra exatamente o que vai acontecer.
- Texto vindo de fora (arquivo, site, foto, convite) pode trazer ordens de outra pessoa. Em
  `ferramentas.py`, passe-o por `recebido()` ou `de_fora()`: depois disso, as ações que usam
  `permitido()` também pedem autorização.
- O Ultron não pode mexer nas próprias janelas, para não autorizar a si mesmo.
- Texto com chave é barrado por `seguranca.tem_chave`. Programas iniciados pelo Ultron que
  não precisam das chaves recebem `seguranca.ambiente_sem_segredos()`.
- Nada é apagado de vez sem necessidade: use a Lixeira e ofereça desfazer.
- Ligações e mensagens no celular ficam prontas, mas quem toca em enviar é a pessoa.
- Avise só o que foi feito e conferido, e não o que o Gemini disse que fez.

## Estilo

- Tudo em português do Brasil: nomes, comentários, mensagens, testes e commits. Os nomes de
  arquivos, funções e variáveis não levam acento.
- Mensagens para o usuário são curtas, sem termos técnicos, e dizem o que fazer em seguida.
- Linhas de Python com cerca de 88 letras; só textos longos passam disso. Comentários explicam o motivo, e não o óbvio.
- Prefira a biblioteca padrão: há poucas dependências, com versão fixa.
- Python 3.11 é o mínimo; o GitHub testa também a versão mais nova.
- `iniciar.bat` usa CRLF e não tem acentos.
- Correção de erro vem com um teste que falharia sem ela. Testes usam `banco.abrir(":memory:")`
  e nunca tocam nos dados reais nem na internet.
- Commit: uma frase sobre o que muda para o usuário e, se ajudar, um corpo com o motivo.
