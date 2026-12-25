"use strict";

const $ = (id) => document.getElementById(id);

// Na janela do notebook, a chave chega depois do "#". Tiramos da barra de endereço.
let acesso = location.hash.slice(1) || sessionStorage.getItem("acesso") || "";
history.replaceState(null, "", location.pathname);

let ocupado = false;
let pedidoAtual = null;

async function chamar(caminho, dados) {
  const resposta = await fetch(caminho, {
    method: dados ? "POST" : "GET",
    // Os cabeçalhos só aceitam letras simples; encodeURIComponent converte acentos.
    headers: { "X-Acesso": encodeURIComponent(acesso), "Content-Type": "application/json" },
    body: dados ? JSON.stringify(dados) : undefined,
  });
  const corpo = await resposta.json();
  if (resposta.status === 401) mostrarEntrada();
  if (!resposta.ok) throw new Error(corpo.erro || "Algo deu errado.");
  return corpo;
}

function mostrarEntrada() {
  sessionStorage.removeItem("acesso");
  $("app").hidden = true;
  $("entrada").hidden = false;
}

// textContent mostra tudo como texto puro: nada que o Gemini escreva vira código.
function falar(tipo, texto) {
  const fala = document.createElement("div");
  fala.className = `fala ${tipo}`;
  fala.textContent = texto;
  $("falas").append(fala);
  fala.scrollIntoView({ block: "end" });
  return fala;
}

function mostrarTarefas(tarefas) {
  const pendentes = tarefas.filter((tarefa) => !tarefa.concluida);
  $("total").textContent = pendentes.length || "";
  $("vazio").hidden = pendentes.length > 0;
  $("tarefas").replaceChildren(...pendentes.map((tarefa) => {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.className = "marcar";
    botao.setAttribute("aria-label", `Concluir: ${tarefa.descricao}`);
    botao.onclick = () => enviar(`/concluir ${tarefa.numero}`);
    const texto = document.createElement("div");
    texto.textContent = tarefa.descricao;
    const nota = document.createElement("small");
    nota.textContent = [tarefa.situacao, tarefa.detalhes].filter(Boolean).join(" · ");
    if (tarefa.situacao) nota.className = "urgente";
    texto.append(nota);
    item.append(botao, texto);
    return item;
  }));
}

function mostrarPedido(pedido) {
  const janela = $("permissao");
  if (!pedido) {
    pedidoAtual = null;
    if (janela.open) janela.close();
  } else if (pedido.id !== pedidoAtual) {
    pedidoAtual = pedido.id;
    $("acao").textContent = pedido.acao;
    $("detalhes").textContent = pedido.detalhes;
    $("detalhes").hidden = !pedido.detalhes;
    if (!janela.open) janela.showModal();
  }
}

async function responderPedido(autorizo) {
  const id = pedidoAtual;
  $("permissao").close();
  if (id) await chamar("/api/permissao", { id, autorizo }).catch(() => {});
}

// Um aviso do sistema por dia, só no notebook, para tarefas atrasadas ou de hoje.
function avisarUrgentes(tarefas) {
  if (!("Notification" in window) || !isSecureContext) return;
  $("avisos").hidden = Notification.permission !== "default";
  const urgentes = tarefas.filter((tarefa) => tarefa.situacao);
  const hoje = new Date().toDateString();
  if (Notification.permission !== "granted" || !urgentes.length) return;
  if (localStorage.getItem("avisado") === hoje) return;
  localStorage.setItem("avisado", hoje);
  new Notification("Tarefas para hoje", {
    body: urgentes.map((tarefa) => `${tarefa.descricao} (${tarefa.situacao})`).join("\n"),
    icon: "icone.svg",
  });
}

async function atualizar() {
  try {
    const estado = await chamar("/api/estado");
    sessionStorage.setItem("acesso", acesso);
    document.title = estado.nome;
    document.querySelectorAll("[data-nome]").forEach((e) => { e.textContent = estado.nome; });
    $("entrada").hidden = true;
    $("app").hidden = false;
    $("conexao").textContent = "";
    mostrarTarefas(estado.tarefas);
    mostrarPedido(estado.pedido);
    avisarUrgentes(estado.tarefas);
    return true;
  } catch {
    $("conexao").textContent = "sem conexão com o notebook";
    return false;
  }
}

async function enviar(texto) {
  if (ocupado) return;
  ocupado = true;
  document.body.classList.add("ocupado");
  falar("minha", texto);
  const espera = falar("resposta pensando", "Pensando…");
  // Durante a resposta, pergunta sempre se há um pedido de permissão.
  const relogio = setInterval(atualizar, 700);
  try {
    const { falas } = await chamar("/api/mensagem", { texto });
    espera.remove();
    falas.forEach((fala) => falar(fala.tipo, fala.texto));
  } catch (erro) {
    espera.remove();
    const semRede = erro instanceof TypeError;
    falar("aviso", semRede ? "Não consegui falar com o notebook. Ele está ligado e no mesmo Wi-Fi?" : erro.message);
  }
  clearInterval(relogio);
  ocupado = false;
  document.body.classList.remove("ocupado");
  atualizar();
}

$("formulario").onsubmit = (evento) => {
  evento.preventDefault();
  const texto = $("mensagem").value.trim();
  if (!texto || ocupado) return;
  $("mensagem").value = "";
  enviar(texto);
};

$("mensagem").onkeydown = (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    $("formulario").requestSubmit();
  }
};

$("nova").onsubmit = (evento) => {
  evento.preventDefault();
  const texto = $("nova-tarefa").value.trim();
  if (!texto || ocupado) return;
  $("nova-tarefa").value = "";
  enviar(`/tarefa ${texto}`);
};

$("entrada").onsubmit = async (evento) => {
  evento.preventDefault();
  acesso = $("senha").value;
  const entrou = await atualizar();
  $("senha").value = "";
  $("erro-senha").textContent = entrou ? "" : "Não entrou. Confira a senha; após 5 erros, espere 1 minuto.";
};

$("autorizar").onclick = () => responderPedido(true);
$("recusar").onclick = () => responderPedido(false);
$("permissao").oncancel = () => responderPedido(false);
$("avisos").onclick = async () => { await Notification.requestPermission(); atualizar(); };
$("ver-tarefas").onclick = () => {
  const aberto = document.body.classList.toggle("com-tarefas");
  $("ver-tarefas").setAttribute("aria-expanded", aberto);
};

if (acesso) atualizar(); else mostrarEntrada();
setInterval(() => { if (acesso && !ocupado && !$("app").hidden) atualizar(); }, 15000);
