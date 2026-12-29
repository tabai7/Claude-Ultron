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

// No celular, cada assunto tem o seu lugar, e o holograma viaja com você.
const LUGARES = { notebook: "Notebook", tarefas: "Tarefas", inicio: "Início", conversa: "Conversa", ajustes: "Ajustes" };
if (SOZINHO) delete LUGARES.notebook; // sem ele, não há medidas nem pedidos para fazer
const ESTREITA = matchMedia("(max-width: 1000px)");
const PASSO = 12.5; // graus do disco entre um lugar e o outro

function irPara(lugar) {
  document.body.dataset.lugar = lugar;
  $("recado").hidden = true;
  Object.keys(LUGARES).forEach((nome, i) => {
    if (nome === lugar) {
      $("roda").style.setProperty("--volta", `${-i * PASSO}deg`);
      $("roda").children[i].setAttribute("aria-current", "page");
    } else $("roda").children[i].removeAttribute("aria-current");
  });
  $("fios").classList.remove("prontos");
  desenharFios();
  $("falas").lastElementChild?.scrollIntoView({ block: "end" });
}

// Só as marcas que podem aparecer: da ponta de um lado até a ponta do outro.
function marcasDoDisco(lugares) {
  let d = "";
  for (let graus = -28; graus < lugares * PASSO + 16; graus += 1.25) {
    const [x, y] = [Math.sin(graus * Math.PI / 180), -Math.cos(graus * Math.PI / 180)];
    d += `M${(x * 480).toFixed(1)} ${(y * 480).toFixed(1)}L${(x * 472).toFixed(1)} ${(y * 472).toFixed(1)}`;
  }
  const marcas = aneis.criar("svg", { viewBox: "-480 -480 960 960", "aria-hidden": "true" });
  marcas.append(aneis.criar("path", { d }));
  return marcas;
}

function montarDisco() {
  const nomes = Object.keys(LUGARES);
  $("roda").replaceChildren(...nomes.map((nome, i) => {
    const botao = document.createElement("button");
    botao.textContent = LUGARES[nome];
    botao.style.setProperty("--angulo", `${i * PASSO}deg`);
    if (nome === "tarefas") {
      const total = document.createElement("b");
      total.id = "total";
      botao.append(" ", total);
    }
    botao.onclick = () => irPara(nome);
    return botao;
  }), marcasDoDisco(nomes.length));
  // Arrastar gira o disco, e ele para no lugar mais perto.
  let inicio = null;
  let puxou = 0;
  const atual = () => nomes.indexOf(document.body.dataset.lugar);
  $("disco").onpointerdown = (evento) => { inicio = evento.clientX; puxou = 0; };
  $("disco").onpointermove = (evento) => {
    if (inicio === null) return;
    // 30rem é o raio do disco, em estilo.css.
    puxou = ((evento.clientX - inicio) / (30 * 16)) * (180 / Math.PI);
    if (Math.abs(evento.clientX - inicio) < 8) return;
    // Só agora: antes disso, pode ser um toque em um dos nomes.
    $("disco").setPointerCapture(evento.pointerId);
    $("disco").classList.add("puxando");
    $("roda").style.setProperty("--volta", `${puxou - atual() * PASSO}deg`);
  };
  $("disco").onpointerup = $("disco").onpointercancel = () => {
    if (inicio === null) return;
    inicio = null;
    if (!$("disco").classList.contains("puxando")) return;
    $("disco").classList.remove("puxando");
    const andou = Math.sign(puxou) * Math.max(1, Math.round(Math.abs(puxou) / PASSO));
    irPara(nomes[Math.max(0, Math.min(nomes.length - 1, atual() - andou))]);
  };
}

function fazerBotoes(lugar, pedidos) {
  lugar.replaceChildren(...pedidos.map((pedido) => {
    const botao = document.createElement("button");
    botao.textContent = pedido;
    botao.onclick = () => {
      if (ocupado) return;
      irPara("conversa");
      enviarMensagem(pedido);
    };
    return botao;
  }));
}

const contarTarefas = (n) => (n === 1 ? "1 tarefa" : `${n} tarefas`);

// O que ele diz antes da primeira mensagem: como está o seu dia.
function saudar({ tarefas, painel }) {
  const hora = new Date().getHours();
  const ola = hora >= 4 && hora < 12 ? "Bom dia" : hora >= 12 && hora < 18 ? "Boa tarde" : "Boa noite";
  const [atrasadas, hoje] = ["ATRASADA", "HOJE"].map((qual) => tarefas.filter((um) => um.situacao === qual).length);
  const contas = [hoje && `${contarTarefas(hoje)} para hoje`, atrasadas && `${hoje ? atrasadas : contarTarefas(atrasadas)} com atraso`];
  const dia = contas.filter(Boolean).join(" e ") || "Nada para hoje";
  const texto = [`${ola}. ${dia}.`, painel?.clima && `${painel.clima}.`].filter(Boolean).join("\n");
  if ($("saudacao").textContent !== texto) $("saudacao").textContent = texto;
}

// Memória, bateria e disco do notebook, medidos por ele. Sem o notebook, não há o que mostrar.
function mostrarLeituras(painel) {
  nucleo.marcarMemoria(painel?.memoria ? painel.memoria / 100 : null);
  const { memoria, livre, bateria, tomada, disco, espaco } = painel || {};
  const leituras = [
    memoria != null && { nome: "Memória", valor: memoria, nota: `${livre} livres`, alerta: memoria >= 90, comando: "/desempenho" },
    bateria != null && { nome: "Bateria", valor: bateria, nota: tomada ? "na tomada" : "fora da tomada", alerta: bateria <= 20 && !tomada },
    disco != null && { nome: "Disco", valor: disco, nota: `${espaco} livres`, alerta: disco >= 90, comando: "/armazenamento" },
  ].filter(Boolean);
  const retrato = JSON.stringify(leituras);
  if ($("leituras").dataset.retrato === retrato) return;
  $("leituras").dataset.retrato = retrato;
  aneis.medir(leituras);
  $("leituras").replaceChildren(...leituras.map(({ nome, valor, nota, alerta, comando }) => {
    const item = document.createElement("li");
    item.dataset.situacao = alerta ? "ALERTA" : "";
    const area = document.createElement(comando ? "button" : "div");
    if (comando) area.onclick = () => { if (!ocupado) { irPara("conversa"); enviar(comando); } };
    for (const [tipo, texto] of [["b", `${valor}%`], ["span", nome], ["small", nota]]) {
      const parte = document.createElement(tipo);
      parte.textContent = texto;
      area.append(parte, " ");
    }
    item.append(area);
    return item;
  }));
}

let minutoMostrado = "";
function mostrarHora() {
  const agora = new Date();
  const minuto = agora.toLocaleString("pt-BR");
  if (minuto.slice(0, -3) === minutoMostrado) return;
  minutoMostrado = minuto.slice(0, -3);
  aneis.andar(agora);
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
  // No início só cabe pouco texto: para uma resposta longa, o globo abre espaço.
  const cheio = $("falas").scrollHeight > $("falas").clientHeight + 2;
  if (cheio && ESTREITA.matches && document.body.dataset.lugar === "inicio") irPara("conversa");
  if (["aviso", "resposta"].includes(tipo)) deixarRecado(tipo, texto);
  return fala;
}

// Em Tarefas, Notebook e Ajustes, a conversa não aparece: o que ele disse passa por ali.
function deixarRecado(tipo, texto) {
  if (!ESTREITA.matches || ["inicio", "conversa"].includes(document.body.dataset.lugar)) return;
  const recado = $("recado");
  const ler = document.createElement("button");
  ler.textContent = texto;
  ler.onclick = () => irPara("conversa");
  recado.replaceChildren(ler);
  if (tipo === "aviso") oferecerDesfazer(recado, texto);
  recado.hidden = false;
  clearTimeout(deixarRecado.fim);
  deixarRecado.fim = setTimeout(() => { recado.hidden = true; }, 8000);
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
    item.dataset.numero = tarefa.numero;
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
  // O que tem hora marcada para hoje aparece no anel do dia.
  aneis.marcar(tarefas.flatMap(({ numero, situacao, detalhes }) => {
    const [, hora, minuto] = (situacao && /às (\d\d):(\d\d)/.exec(detalhes)) || [];
    return hora ? [{ numero, situacao, hora: Number(hora), minuto: Number(minuto) }] : [];
  }));
  desenharFios();
}

// Liga cada tarefa à borda do holograma, como as anotações de um projeto.
function desenharFios() {
  const { criar } = aneis;
  const lista = $("tarefas").getBoundingClientRect();
  const palco = $("palco").getBoundingClientRect();
  // 0.48 é a borda da casca interna do holograma, desenhada em nucleo.js.
  const [x, y, raio] = [palco.left + palco.width / 2, palco.top + palco.height / 2, palco.width * 0.24];
  const itens = [...$("tarefas").children].filter((item) => {
    const base = item.getBoundingClientRect().bottom;
    return base > lista.top + 10 && base < lista.bottom + 14;
  });
  $("fios").replaceChildren(...itens.map((item) => {
    const area = item.getBoundingClientRect();
    const base = Math.round(area.bottom) - 0.5;
    // Cada fio toca a esfera perto da própria altura e chega a ela em 45 graus.
    const altura = 0.93 * Math.tanh((base - y) / (raio * 1.5));
    const fim = [x - Math.sqrt(1 - altura ** 2) * raio, y + altura * raio];
    const dobra = Math.max(area.right, fim[0] - Math.abs(fim[1] - base));
    const fio = criar("g", { class: item.dataset.situacao });
    fio.append(
      criar("path", { pathLength: 1, d: `M${area.left} ${base}H${dobra}L${fim[0]} ${fim[1]}` }),
      criar("circle", { cx: fim[0], cy: fim[1], r: 2.5 }),
    );
    const acender = (aceso) => { fio.classList.toggle("aceso", aceso); aneis.acender(item.dataset.numero, aceso); };
    item.onpointerenter = () => acender(true);
    item.onpointerleave = () => acender(false);
    return fio;
  }));
  // Os fios só se desenham aos poucos na abertura e quando você muda de lugar.
  clearTimeout(desenharFios.fim);
  if (itens.length) desenharFios.fim = setTimeout(() => $("fios").classList.add("prontos"), 1600);
}

// Um código ou uma lista grande não cabe inteira. Sem isto, daria para autorizar sem ver.
// A frase da ação também rola, em uma tela baixa: valem as duas, uma de cada vez.
const porLer = new Set();
function conferirLeitura() {
  for (const texto of porLer) {
    if (texto.scrollHeight - texto.scrollTop - texto.clientHeight < 8) porLer.delete(texto);
  }
  $("autorizar").disabled = porLer.size > 0;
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
    // O aviso ocupa lugar: precisa estar na tela na hora de medir o que coube.
    $("falta-ler").hidden = false;
    for (const texto of [$("frase"), $("detalhes")]) {
      texto.scrollTop = 0;
      porLer.add(texto);
    }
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
    saudar(estado);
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

$("frase").onscroll = $("detalhes").onscroll = conferirLeitura;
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
$("tarefas").onscroll = desenharFios;
addEventListener("resize", desenharFios);
document.fonts.ready.then(desenharFios);

montarDisco();
irPara("inicio");
fazerBotoes($("sugestoes"), SOZINHO ? ["Meu dia", "Ajuda"] : ["Meu dia", "Programas abertos", "Ajuda"]);
fazerBotoes($("acoes"), ["Programas abertos", "Acelerar notebook", "Armazenamento"]);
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
