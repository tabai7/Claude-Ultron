"use strict";

const $ = (id) => document.getElementById(id);

// Sem o notebook, o aplicativo abre esta página de dentro dele mesmo, e quem responde é
// o cerebro.js.
const SOZINHO = location.protocol === "file:";

// A janela e o aplicativo entregam a chave ou a senha depois do "#", parte do
// endereço que não é enviada pela rede. Depois de lida, ela é apagada dali.
let acesso = SOZINHO ? "sozinho" : decodeURIComponent(location.hash.slice(1)) || sessionStorage.getItem("acesso") || "";
if (!SOZINHO) history.replaceState(null, "", location.pathname);

let ocupado = false;
let pedidoAtual = null;
let conectado = true;
let falandoAgora = false;
let ouvindo = false;
let porVoz = false; // a conversa por voz segue até você parar ou ficar em silêncio
let ocupadoEmOutro = false;
let sessao = null;
let ultimaFala = 0;
let ultimoEstado = {};
let envio = null; // a mensagem que ainda não sabemos se chegou: { texto, id, foto }
let foto = null; // a foto escolhida, já reduzida: { id, dados, imagem }

// Identifica este aparelho, para não repetir na tela o que você digitou aqui.
const novoNumero = () => Math.random().toString(36).slice(2);
const EU = novoNumero();

// No notebook, a página vem do próprio computador. No celular, vem pelo Wi-Fi ou, fora de
// casa, pela rede particular, que gasta os dados móveis.
const NO_NOTEBOOK = location.hostname === "127.0.0.1";
const FORA_DE_CASA = location.hostname.startsWith("100.");

const NOMES_DOS_ESTADOS = {
  espera: SOZINHO ? "Sem o notebook" : "Em espera",
  ouvindo: "Ouvindo",
  pensando: "Processando",
  falando: "Falando",
  permissao: "Aguardando sua autorização",
  desligado: NO_NOTEBOOK ? "O programa está fechado" : "Sem conexão com o notebook",
};

const CONVITE = $("mensagem").placeholder;

// Escolhe o estado atual e muda a cor da tela e o movimento do núcleo.
function mudarEstado() {
  let estado = "espera";
  if (falandoAgora) estado = "falando";
  if (ouvindo) estado = "ouvindo";
  if (ocupado || ocupadoEmOutro) estado = "pensando";
  if (pedidoAtual) estado = "permissao";
  if (!conectado) estado = "desligado";
  // O endereço do notebook pode ter mudado enquanto o aplicativo estava aberto.
  $("reconectar").hidden = (conectado && !SOZINHO) || !window.Aparelho?.reconectar;
  mudarBotao();
  if (document.body.dataset.estado === estado) return;
  document.body.dataset.estado = estado;
  $("estado").textContent = NOMES_DOS_ESTADOS[estado];
  nucleo.mudar(estado);
  desenharFios();
}

// O mesmo lugar serve para falar, parar ou enviar o que está escrito.
function mudarBotao() {
  const parar = porVoz || falandoAgora;
  const escrito = !ouvindo && Boolean(foto || $("mensagem").value.trim());
  $("falar").hidden = escrito || !(parar || voz.podeOuvir());
  $("falar").textContent = parar ? "Parar" : "Falar";
  $("falar").classList.toggle("parar", parar);
  $("enviar").hidden = !$("falar").hidden;
  $("toque").hidden = !(parar || (voz.podeOuvir() && !ocupado));
}

const contarTarefas = (n) => (n === 1 ? "1 tarefa" : `${n} tarefas`);

// O que aparece antes da primeira mensagem: o seu dia e alguns pedidos para experimentar.
function mostrarInicio({ tarefas, painel }) {
  const hora = new Date().getHours();
  const ola = hora >= 4 && hora < 12 ? "Bom dia" : hora >= 12 && hora < 18 ? "Boa tarde" : "Boa noite";
  const [atrasadas, hoje] = ["ATRASADA", "HOJE"].map((qual) => tarefas.filter((um) => um.situacao === qual).length);
  const contas = [hoje && `${contarTarefas(hoje)} para hoje`, atrasadas && `${contarTarefas(atrasadas)} com atraso`];
  const dia = contas.filter(Boolean).join(" e ") || "Nada para hoje";
  const texto = [`${ola}.`, painel?.clima && `${painel.clima}.`, `${dia}.`].filter(Boolean).join("\n");
  if ($("saudacao").textContent !== texto) $("saudacao").textContent = texto;
  if ($("sugestoes").children.length) return;
  const pedidos = SOZINHO ? ["Meu dia", "Ajuda"] : ["Meu dia", "Programas abertos", "Acelerar notebook"];
  $("sugestoes").replaceChildren(...pedidos.map((pedido) => {
    const botao = document.createElement("button");
    botao.textContent = pedido;
    botao.onclick = () => { if (!ocupado) enviarMensagem(pedido); };
    return botao;
  }));
}

// Memória, bateria e disco do notebook, medidos por ele. Sem o notebook, não há o que mostrar.
function mostrarLeituras(painel) {
  nucleo.marcarMemoria(painel?.memoria ? painel.memoria / 100 : null);
  const { memoria, livre, bateria, tomada, disco, espaco } = painel || {};
  const leituras = [
    memoria != null && ["Memória", memoria, `${livre} livres`, memoria >= 90, "/desempenho"],
    bateria != null && ["Bateria", bateria, tomada ? "na tomada" : "fora da tomada", bateria <= 20 && !tomada],
    disco != null && ["Disco", disco, `${espaco} livres`, disco >= 90, "/armazenamento"],
  ].filter(Boolean);
  const retrato = JSON.stringify(leituras);
  if ($("leituras").dataset.retrato === retrato) return;
  $("leituras").dataset.retrato = retrato;
  $("leituras").replaceChildren(...leituras.map(([nome, valor, nota, alerta, comando]) => {
    const item = document.createElement("li");
    item.dataset.situacao = alerta ? "ALERTA" : "";
    const area = document.createElement(comando ? "button" : "div");
    if (comando) area.onclick = () => enviar(comando);
    for (const [tipo, texto] of [["span", nome], ["small", nota], ["b", `${valor}%`]]) {
      const parte = document.createElement(tipo);
      parte.textContent = texto;
      area.append(parte, " ");
    }
    item.append(area);
    return item;
  }));
  desenharFios();
}

function mostrarHora() {
  const agora = new Date();
  const hora = agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if ($("hora").textContent === hora) return;
  $("hora").textContent = hora;
  $("data").textContent = agora.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
}

// Reduz a foto antes de enviar: gasta menos dados e tira dela o local onde foi feita.
async function lerFoto(arquivo) {
  const original = await createImageBitmap(arquivo);
  const escala = Math.min(1, 1600 / Math.max(original.width, original.height));
  const imagem = document.createElement("canvas");
  imagem.width = Math.round(original.width * escala);
  imagem.height = Math.round(original.height * escala);
  const desenho = imagem.getContext("2d");
  // Um fundo claro, para uma imagem transparente não ficar preta.
  desenho.fillStyle = "#fff";
  desenho.fillRect(0, 0, imagem.width, imagem.height);
  desenho.drawImage(original, 0, 0, imagem.width, imagem.height);
  original.close();
  return { id: novoNumero(), dados: imagem.toDataURL("image/jpeg", 0.85).split(",")[1], imagem };
}

function copiarImagem(imagem, destino, altura) {
  destino.height = altura;
  destino.width = Math.round((imagem.width * altura) / imagem.height);
  destino.getContext("2d").drawImage(imagem, 0, 0, destino.width, destino.height);
  return destino;
}

function mostrarFoto(nova) {
  foto = nova;
  $("anexo").hidden = !foto;
  if (foto) copiarImagem(foto.imagem, $("miniatura"), 128);
  mudarBotao();
}

async function chamar(caminho, dados) {
  if (SOZINHO) return cerebro.chamar(caminho, dados);
  // Fora do alcance, uma consulta pode ficar presa por minutos. Uma resposta do Gemini
  // pode demorar, então só as consultas têm limite.
  const controle = new AbortController();
  const limite = dados ? 0 : setTimeout(() => controle.abort(), 8000);
  const resposta = await fetch(caminho, {
    signal: controle.signal,
    method: dados ? "POST" : "GET",
    // Os cabeçalhos só aceitam letras simples; encodeURIComponent converte acentos.
    headers: { "X-Acesso": encodeURIComponent(acesso), "Content-Type": "application/json" },
    body: dados ? JSON.stringify(dados) : undefined,
  });
  const corpo = await resposta.json();
  clearTimeout(limite);
  if (resposta.status === 401) mostrarEntrada();
  if (!resposta.ok) throw new Error(corpo.erro || "Algo deu errado.");
  return corpo;
}

function mostrarEntrada() {
  sessionStorage.removeItem("acesso");
  $("app").hidden = true;
  $("entrada").hidden = false;
  // No notebook não há senha: isto só acontece em uma janela que ficou de antes.
  if (!NO_NOTEBOOK) return;
  document.querySelectorAll("#entrada :is(label, input, button)").forEach((e) => { e.hidden = true; });
  $("erro-senha").textContent = "Esta janela ficou aberta de antes. Feche-a e use a nova.";
}

// textContent mostra tudo como texto puro: nada que o Gemini escreva vira código.
function falar(tipo, texto) {
  const fala = document.createElement("div");
  fala.className = `fala ${tipo}`;
  // Os botões da tela enviam comandos com a barra. Ela não precisa aparecer.
  fala.textContent = tipo === "minha" ? texto.replace(/^\//, "") : texto;
  if (tipo === "aviso") oferecerDesfazer(fala, texto);
  $("falas").append(fala);
  fala.scrollIntoView({ block: "end" });
  return fala;
}

// Concluir é um toque só, fácil de errar. O texto vem de tarefas.py.
function oferecerDesfazer(fala, texto) {
  const numero = /^Tarefa (\d+) concluída\./.exec(texto)?.[1];
  if (!numero) return;
  const botao = document.createElement("button");
  botao.className = "desfazer";
  botao.textContent = "Desfazer";
  botao.onclick = async () => { if (await enviar(`/reabrir ${numero}`)) botao.remove(); };
  fala.append(botao);
}

// Mostra o que ainda não apareceu aqui, venha do notebook ou do celular.
function mostrarFalas(falas) {
  falas.filter((fala) => fala.id > ultimaFala).forEach((fala) => {
    ultimaFala = fala.id;
    if (envio && fala.envio === envio.id) confirmarChegada();
    if (fala.tipo === "minha" && fala.origem === EU) return;
    const nova = falar(fala.tipo, fala.texto);
    // "Processando…" fica sempre por último, enquanto a resposta não termina.
    const espera = document.querySelector(".pensando");
    if (espera && fala.tipo === "minha") espera.before(nova);
  });
}

// A conexão caiu, mas a mensagem tinha chegado: tira do campo a cópia dela.
function confirmarChegada() {
  envio.chegou = true;
  if (ocupado) return;
  if ($("mensagem").value === envio.texto) $("mensagem").value = "";
  envio = null;
}

// O aplicativo chama esta função antes de abrir a página por outro caminho.
function guardarRascunho() {
  const texto = $("mensagem").value || (ocupado && envio?.texto) || "";
  window.Aparelho?.guardarRascunho?.(JSON.stringify({ texto, envio }));
}

function recuperarRascunho() {
  const guardado = JSON.parse(window.Aparelho?.rascunho?.() || "null");
  if (!guardado) return;
  $("mensagem").value = guardado.texto;
  envio = guardado.envio;
}

// Ao sair de casa ou voltar, o aplicativo procura sozinho um caminho que funcione.
let ultimaTroca = 0;
function trocarDeCaminho() {
  if (!window.Aparelho?.trocarDeCaminho || !$("entrada").hidden || Date.now() - ultimaTroca < 10000) return;
  ultimaTroca = Date.now();
  window.Aparelho.trocarDeCaminho();
}

let enderecosEnviados = "";
function guardarEnderecos(enderecos) {
  const lista = enderecos.join(" ");
  if (!lista || lista === enderecosEnviados) return;
  enderecosEnviados = lista;
  window.Aparelho?.guardarEnderecos?.(lista);
}

// O celular guarda uma cópia das tarefas, para funcionar também sem o notebook.
let copiado = "";
function copiarParaOCelular({ tarefas, lembretes, memorias, em_casa: emCasa }) {
  const retrato = JSON.stringify([tarefas, lembretes, memorias, emCasa]);
  if (!window.Aparelho?.espelhar || retrato === copiado) return;
  copiado = retrato;
  if (SOZINHO) window.Aparelho.guardarEmCasa(JSON.stringify(emCasa));
  else window.Aparelho.espelhar();
}

// O aplicativo usa esta função para contar algo na conversa.
const contar = (texto) => falar("aviso", texto);
window.contar = contar;

// O notebook oferece ao celular a versão nova do aplicativo.
function mostrarAtualizacao(versao) {
  const instalada = window.Aparelho?.versao?.();
  $("atualizar").hidden = !instalada || versao <= instalada;
}

function mostrarTarefas(tarefas) {
  $("total").textContent = tarefas.length || "";
  $("vazio").hidden = tarefas.length > 0;
  // Sem novidades, não mexe na lista: assim ela não perde a rolagem nem o foco.
  const retrato = JSON.stringify(tarefas);
  if ($("tarefas").dataset.retrato === retrato) return;
  $("tarefas").dataset.retrato = retrato;
  $("tarefas").replaceChildren(...tarefas.map((tarefa) => {
    const item = document.createElement("li");
    item.dataset.situacao = tarefa.situacao || "";
    const botao = document.createElement("button");
    botao.className = "marcar";
    botao.setAttribute("aria-label", `Concluir: ${tarefa.descricao}`);
    botao.onclick = () => enviar(`/concluir ${tarefa.numero}`);
    const texto = document.createElement("div");
    texto.textContent = tarefa.descricao;
    const nota = document.createElement("small");
    const situacao = { HOJE: "Hoje", ATRASADA: "Atrasada" }[tarefa.situacao];
    nota.textContent = [situacao, tarefa.detalhes].filter(Boolean).join(", ");
    nota.className = tarefa.situacao;
    texto.append(nota);
    item.append(botao, texto);
    return item;
  }));
  desenharFios();
}

// Liga cada tarefa e cada leitura à borda do holograma, como as anotações de um projeto.
function desenharFios() {
  const criar = (nome, dados) => {
    const forma = document.createElementNS("http://www.w3.org/2000/svg", nome);
    Object.entries(dados).forEach(([campo, valor]) => forma.setAttribute(campo, valor));
    return forma;
  };
  const palco = $("palco").getBoundingClientRect();
  // 0.48 é a borda da casca interna do holograma, desenhada em nucleo.js.
  const [x, y, raio] = [palco.left + palco.width / 2, palco.top + palco.height / 2, palco.width * 0.24];
  const itens = [$("tarefas"), $("leituras")].flatMap((lista) => {
    const { top, bottom } = lista.getBoundingClientRect();
    return [...lista.children].filter((item) => {
      const base = item.getBoundingClientRect().bottom;
      return base > top + 10 && base < bottom + 14;
    });
  });
  $("fios").replaceChildren(...itens.map((item) => {
    const area = item.getBoundingClientRect();
    const base = Math.round(area.bottom) - 0.5;
    // Cada fio toca a esfera perto da própria altura e chega a ela em 45 graus.
    const altura = 0.93 * Math.tanh((base - y) / (raio * 1.5));
    // As tarefas chegam pela esquerda; as leituras, pela direita.
    const lado = item.parentElement === $("tarefas") ? -1 : 1;
    const [inicio, borda] = lado < 0 ? [area.left, area.right] : [area.right, area.left];
    const fim = [x + lado * Math.sqrt(1 - altura ** 2) * raio, y + altura * raio];
    const dobra = -lado * Math.max(-lado * borda, -lado * fim[0] - Math.abs(fim[1] - base));
    const fio = criar("g", { class: item.dataset.situacao });
    fio.append(
      criar("path", { pathLength: 1, d: `M${inicio} ${base}H${dobra}L${fim[0]} ${fim[1]}` }),
      criar("circle", { cx: fim[0], cy: fim[1], r: 2.5 }),
    );
    item.onpointerenter = () => fio.classList.add("aceso");
    item.onpointerleave = () => fio.classList.remove("aceso");
    return fio;
  }));
  // Só na abertura os fios se desenham aos poucos.
  if (itens.length) setTimeout(() => $("fios").classList.add("prontos"), 1600);
}

// Um código ou uma lista grande não cabe inteira. Sem isto, daria para autorizar sem ver.
function conferirLeitura() {
  const texto = $("detalhes");
  const leu = texto.scrollHeight - texto.scrollTop - texto.clientHeight < 8;
  if (leu) $("autorizar").disabled = false;
  $("falta-ler").hidden = !$("autorizar").disabled;
}

function mostrarPedido(pedido) {
  const janela = $("permissao");
  if (!pedido) {
    pedidoAtual = null;
    nucleo.mostrarContagem(null);
    if (janela.open) janela.close();
    return;
  }
  $("resta").textContent = pedido.resta;
  nucleo.mostrarContagem(pedido.resta / pedido.espera);
  if (pedido.id !== pedidoAtual) {
    pedidoAtual = pedido.id;
    $("acao").textContent = pedido.acao;
    $("detalhes").textContent = pedido.detalhes;
    $("detalhes").hidden = !pedido.detalhes;
    if (!janela.open) janela.showModal();
    $("detalhes").scrollTop = 0;
    $("autorizar").disabled = true;
    conferirLeitura();
    // Avisa em voz alta, mas a autorização é sempre no botão.
    if (porVoz) dizer(`Preciso da sua autorização para ${pedido.acao}`);
  }
}

// Com a voz ligada, o Ultron também lê as respostas do que você escreveu.
// No celular, a escolha fica no aplicativo, para valer em casa e fora dela.
const vozLigada = () => (window.Aparelho?.vozLigada
  ? window.Aparelho.vozLigada()
  : localStorage.getItem("voz") === "sim");

function prepararVoz() {
  $("voz").hidden = !voz.podeFalar() && !voz.vozes().length;
  mudarBotao();
}

function ouvir() {
  porVoz = ouvindo = true;
  $("mensagem").blur();
  $("mensagem").value = "";
  $("mensagem").placeholder = "Pode falar";
  mudarEstado();
  voz.ouvir((texto) => { $("mensagem").value = texto; }, (texto, erro) => {
    ouvindo = false;
    $("mensagem").value = "";
    if (erro) falar("aviso", erro);
    if (texto && !ocupado) return enviarMensagem(texto);
    // Silêncio encerra a conversa. Se havia outro pedido em andamento, guarda o texto.
    $("mensagem").value = texto;
    return pararVoz();
  });
}

function pararVoz() {
  porVoz = ouvindo = falandoAgora = false;
  $("mensagem").placeholder = CONVITE;
  voz.parar();
  mudarEstado();
}

// Em uma conversa por voz, volta a ouvir depois de falar.
function dizer(texto, continua = true) {
  const audivel = texto && voz.podeFalar() && (porVoz || vozLigada());
  if (porVoz && !(audivel && continua)) pararVoz();
  if (!audivel) return;
  ouvindo = false;
  falandoAgora = true;
  mudarEstado();
  voz.dizer(texto, () => {
    falandoAgora = false;
    mudarEstado();
    // A pausa evita que o microfone pegue o fim da voz do próprio Ultron.
    setTimeout(() => {
      if (!porVoz || ocupado || falandoAgora || ouvindo) return;
      if (pedidoAtual) pararVoz(); else ouvir();
    }, 350);
  });
}

async function responderPedido(autorizo) {
  const id = pedidoAtual;
  $("permissao").close();
  if (id) await chamar("/api/permissao", { id, autorizo }).catch(() => {
    pedidoAtual = null; // A resposta não chegou: se o pedido ainda valer, volta a aparecer.
  });
}

// No celular, quem avisa é o próprio Android, mesmo com o aplicativo fechado. No
// notebook, é esta página, enquanto estiver aberta.
let lembretesEnviados = "";
function cuidarDosLembretes(lembretes, tarefas) {
  if (window.Aparelho?.agendar) {
    const lista = JSON.stringify(lembretes);
    if (lista !== lembretesEnviados) window.Aparelho.agendar(lista);
    lembretesEnviados = lista;
    $("avisos").hidden = !lembretes.length || window.Aparelho.avisosLigados();
    return;
  }
  const podeAvisar = "Notification" in window && isSecureContext;
  $("avisos").hidden = !podeAvisar || Notification.permission !== "default";
  const mostrados = JSON.parse(localStorage.getItem("mostrados") || "[]");
  lembretes.filter((lembrete) => lembrete.marcado).forEach(({ numero, titulo = "Lembrete", texto, quando }) => {
    const marca = `${numero} ${quando}`;
    if (new Date(quando) > new Date() || mostrados.includes(marca)) return;
    mostrados.push(marca);
    falar("aviso", numero > 0 ? `Lembrete: ${texto} (${quando.slice(11)})` : `${titulo}\n${texto}`);
    // O resumo do dia já conta o que é para hoje.
    if (!numero) localStorage.setItem("avisado", new Date().toDateString());
    if (podeAvisar && Notification.permission === "granted") {
      new Notification(titulo, { body: texto, icon: "icone.svg", tag: marca, requireInteraction: true });
    }
  });
  localStorage.setItem("mostrados", JSON.stringify(mostrados.slice(-50)));
  if (podeAvisar && Notification.permission === "granted") avisarUrgentes(tarefas);
}

// Um aviso por dia no notebook, com as tarefas atrasadas ou de hoje.
function avisarUrgentes(tarefas) {
  const urgentes = tarefas.filter((tarefa) => tarefa.situacao);
  const hoje = new Date().toDateString();
  if (!urgentes.length || localStorage.getItem("avisado") === hoje) return;
  localStorage.setItem("avisado", hoje);
  new Notification("Tarefas para hoje", {
    body: urgentes.map((tarefa) => `${tarefa.descricao} (${tarefa.situacao})`).join("\n"),
    icon: "icone.svg",
  });
}

// Na internet lenta, uma consulta antiga pode terminar depois de uma nova. Ela é ignorada,
// para a tela não voltar atrás.
let consultas = 0;
let ultimaMostrada = 0;
async function atualizar() {
  const consulta = ++consultas;
  try {
    const novo = await chamar(`/api/estado?desde=${ultimaFala}&marca=${ultimoEstado.marca || ""}`);
    if (consulta < ultimaMostrada) return true;
    ultimaMostrada = consulta;
    const estado = novo.igual ? { ...ultimoEstado, falas: [] } : novo;
    ultimoEstado = estado;
    sessao ??= estado.sessao;
    // O Ultron foi reaberto, talvez em outra versão: carrega a página de novo.
    if (sessao !== estado.sessao && !ocupado && !$("mensagem").value) {
      location.reload();
      return true;
    }
    sessionStorage.setItem("acesso", acesso);
    document.title = estado.nome;
    document.querySelectorAll("[data-nome]").forEach((e) => { e.textContent = estado.nome; });
    $("entrada").hidden = true;
    $("app").hidden = false;
    const memorias = estado.memorias === 1 ? "1 memória" : `${estado.memorias} memórias`;
    const copia = estado.copia ? `Última cópia: ${estado.copia}` : "Nenhuma cópia ainda";
    const fila = estado.fila === 1 ? "1 mudança espera o notebook" : `${estado.fila} mudanças esperam o notebook`;
    $("guardado").textContent = `${memorias}. ${SOZINHO ? (estado.fila ? fila : "Tudo entregue ao notebook") : copia}.`;
    conectado = true;
    ocupadoEmOutro = estado.ocupado && !ocupado;
    mostrarFalas(estado.falas);
    mostrarAtualizacao(estado.aplicativo);
    mostrarTarefas(estado.tarefas);
    mostrarLeituras(estado.painel);
    mostrarInicio(estado);
    mostrarPedido(estado.pedido);
    mudarEstado();
    cuidarDosLembretes(estado.lembretes, estado.tarefas);
    guardarEnderecos(estado.enderecos);
    copiarParaOCelular(estado);
    return true;
  } catch {
    if (consulta < ultimaMostrada) return true;
    conectado = false;
    mudarEstado();
    trocarDeCaminho();
    return false;
  }
}

// Pega uma foto do celular e a deixa pronta. Ela só é enviada se você tocar em enviar.
async function pegarFoto(ordem) {
  if (!window.Aparelho.verFoto) return "Atualize o Ultron no celular para eu pegar as suas fotos.";
  const achada = JSON.parse(window.Aparelho.verFoto(ordem.valor));
  if (achada.erro) return achada.erro;
  const bytes = Uint8Array.from(atob(achada.dados), (letra) => letra.charCodeAt(0));
  mostrarFoto(await lerFoto(new Blob([bytes], { type: "image/jpeg" })));
  $("mensagem").value ||= ordem.texto || "";
  mudarBotao();
  return `Peguei a foto de ${achada.quando}. Confira e toque em enviar, para o Gemini ver.`;
}

// O que o celular deve fazer. Mostra e devolve o resultado, ou o que faltou.
async function cumprir(ordem) {
  const recado = ordem.acao === "foto"
    ? await pegarFoto(ordem).catch(() => "Não consegui abrir essa foto.")
    : window.Aparelho.fazer(JSON.stringify(ordem)) || ordem.frase;
  falar("aviso", recado);
  // A voz pode passar pelo notebook e pela internet: o texto das mensagens não vai para ela.
  return ["mensagens", "notificacoes"].includes(ordem.acao) ? "Veja na tela do celular." : recado;
}

// Devolve false se a mensagem não chegou, para quem chamou poder guardar o texto.
async function enviar(texto, comFoto = null) {
  if (ocupado) return false;
  let chegou = true;
  ocupado = true;
  // Ao tentar de novo a mesma mensagem, usa o mesmo número: o notebook não a repete.
  if (envio?.texto !== texto || envio.foto !== comFoto?.id) envio = { texto, id: novoNumero(), foto: comFoto?.id };
  document.body.classList.add("ocupado");
  mudarEstado();
  if (falandoAgora) pararVoz();
  const minha = falar("minha", texto);
  if (comFoto) minha.prepend(copiarImagem(comFoto.imagem, document.createElement("canvas"), 288));
  const espera = falar("pensando", "Processando…");
  // Durante a resposta, pergunta sempre se há um pedido de permissão.
  const relogio = setInterval(atualizar, 700);
  try {
    const { falas } = await chamar(comFoto ? "/api/foto" : "/api/mensagem", {
      texto, origem: EU, voz: porVoz, envio: envio.id, foto: comFoto?.dados,
      app: Boolean(window.Aparelho?.fazer),
    });
    envio = null;
    await atualizar();
    espera.remove();
    const ordens = falas.filter((fala) => fala.tipo === "ordem").map((fala) => fala.ordem);
    const recados = [];
    for (const ordem of ordens) recados.push(await cumprir(ordem));
    const respostas = falas.filter((fala) => fala.tipo === "resposta").map((fala) => fala.texto);
    // Uma mensagem lida ou um problema importam mais do que "pedido enviado".
    const novidades = recados.filter((recado, i) => recado !== ordens[i].frase);
    dizer((novidades.length ? novidades : respostas.length ? respostas : recados).join(" "));
  } catch (erro) {
    espera.remove();
    const semRede = erro instanceof TypeError;
    const semNotebook = NO_NOTEBOOK
      ? "O programa está fechado. Abra o iniciar.bat de novo."
      : "Não consegui falar com o notebook. Ele está ligado, com o Ultron aberto e com internet?";
    chegou = Boolean(envio.chegou);
    if (chegou) envio = null;
    const caiu = "A conexão caiu, mas a mensagem chegou. A resposta aparece aqui quando a conexão voltar.";
    const motivo = semRede ? (chegou ? caiu : semNotebook) : erro.message;
    falar("aviso", motivo);
    dizer(motivo, false);
  }
  clearInterval(relogio);
  ocupado = false;
  document.body.classList.remove("ocupado");
  mudarEstado();
  atualizar();
  return chegou;
}

// Se não der certo, a mensagem volta para o campo, para você não escrever de novo.
async function enviarMensagem(texto) {
  const comFoto = foto;
  mostrarFoto(null);
  if (await enviar(texto || "Veja esta foto.", comFoto)) return;
  if (comFoto && !foto) mostrarFoto(comFoto);
  if (!$("mensagem").value) $("mensagem").value = texto;
  mudarBotao();
}

$("formulario").onsubmit = (evento) => {
  evento.preventDefault();
  const texto = $("mensagem").value.trim();
  if (!(texto || foto) || ocupado) return;
  if (porVoz) pararVoz();
  $("mensagem").value = "";
  enviarMensagem(texto);
};
$("mensagem").oninput = mudarBotao;

// Uma versão antiga do aplicativo do celular ainda não sabe abrir a câmera.
$("foto").hidden = Boolean(window.Aparelho) && !window.Aparelho.temFotos;
$("foto").onclick = () => { if (!ocupado) $("arquivo").click(); };
$("arquivo").onchange = async () => {
  const [arquivo] = $("arquivo").files;
  if (!arquivo) return;
  try {
    // Às vezes, a primeira leitura falha no celular e a segunda funciona.
    mostrarFoto(await lerFoto(arquivo).catch(async () => {
      await new Promise((pronto) => setTimeout(pronto, 700));
      return lerFoto(arquivo);
    }));
  } catch (erro) {
    console.warn("foto:", erro.name, erro.message, arquivo.size, arquivo.type);
    falar("aviso", "Não consegui abrir esta foto. Tente outra, em JPG ou PNG.");
  }
  $("arquivo").value = "";
  window.Aparelho?.apagarFoto?.();
};
$("tirar").onclick = () => mostrarFoto(null);
$("falar").onclick = () => {
  if (porVoz || falandoAgora) pararVoz();
  else if (!ocupado) ouvir();
};

// Arrastar gira o holograma. Só um toque curto conta como "Falar".
$("toque").onclick = () => { if (!nucleo.arrastou()) $("falar").onclick(); };

$("mensagem").onkeydown = (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    $("formulario").requestSubmit();
  }
};

$("nova").onsubmit = async (evento) => {
  evento.preventDefault();
  const texto = $("nova-tarefa").value.trim();
  if (!texto || ocupado) return;
  $("nova-tarefa").value = "";
  if (!(await enviar(`/tarefa ${texto}`))) $("nova-tarefa").value ||= texto;
};

$("entrada").onsubmit = async (evento) => {
  evento.preventDefault();
  acesso = $("senha").value;
  const entrou = await atualizar();
  // No aplicativo, guarda a senha para não pedir de novo.
  if (entrou) window.Aparelho?.guardarSenha(acesso);
  $("senha").value = "";
  $("erro-senha").textContent = entrou ? "" : "Não entrou. Confira a senha; após 5 erros, espere 1 minuto.";
};

$("detalhes").onscroll = conferirLeitura;
$("autorizar").onclick = () => responderPedido(true);
$("recusar").onclick = () => responderPedido(false);
$("permissao").oncancel = () => responderPedido(false);
$("avisos").onclick = async () => {
  if (window.Aparelho?.agendar) window.Aparelho.ligarAvisos();
  else await Notification.requestPermission();
  atualizar();
};
$("reconectar").onclick = () => {
  guardarRascunho();
  window.Aparelho.reconectar();
};
$("atualizar").onclick = () => window.Aparelho.atualizar();
$("ver-tarefas").onclick = () => {
  const aberto = document.body.classList.toggle("com-tarefas");
  $("ver-tarefas").setAttribute("aria-expanded", aberto);
};

$("tarefas").onscroll = desenharFios;
addEventListener("resize", desenharFios);
// O campo cresce, as leituras aparecem: o lugar delas muda, e os fios vão junto.
new ResizeObserver(desenharFios).observe($("leituras"));
document.fonts.ready.then(desenharFios);

recuperarRascunho();
prepararVoz();
mostrarHora();
setInterval(mostrarHora, 1000);
if (acesso) atualizar(); else mostrarEntrada();
voz.preparar();
// Mantém o notebook e o celular iguais. Com a tela escondida, o notebook consulta
// menos e o celular para, para poupar bateria e dados.
let ultimaConsulta = 0;
let consultando = false;
setInterval(async () => {
  const visivel = FORA_DE_CASA ? 4000 : 2000;
  const espera = document.hidden ? (window.Aparelho ? Infinity : 30000) : visivel;
  if (!acesso || ocupado || consultando || !$("entrada").hidden || Date.now() - ultimaConsulta < espera) return;
  ultimaConsulta = Date.now();
  consultando = true;
  await atualizar();
  consultando = false;
}, 2500);

// Sem o notebook, procura por ele de vez em quando, sem interromper você.
if (SOZINHO) {
  $("estado").textContent = NOMES_DOS_ESTADOS.espera;
  $("reconectar").textContent = "Buscar notebook";
  if (!window.Aparelho.temChave()) {
    contar("Estou sem o notebook. Já cuido das tarefas e dos lembretes aqui no celular. Para conversar, guarde a chave do Gemini em \"Sem limites\".");
  }
  setInterval(() => {
    if (document.hidden || ocupado || pedidoAtual || porVoz || falandoAgora || foto || $("limites").open) return;
    trocarDeCaminho();
  }, 3000);
}
document.onvisibilitychange = () => {
  // O Ultron nunca ouve com a tela escondida.
  if (document.hidden && (porVoz || (falandoAgora && window.Aparelho))) pararVoz();
  if (acesso && !document.hidden) atualizar();
};
