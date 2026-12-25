"use strict";

// "Aparelho" é a ponte com o código do aplicativo, em Principal.java.
const $ = (id) => document.getElementById(id);

function mudar(estado) {
  document.body.dataset.estado = estado;
  nucleo.mudar(estado);
}

// O aplicativo chama esta função para mostrar o que está acontecendo.
function mostrar(estado, texto, endereco, temSalvo) {
  mudar(estado);
  $("aviso").textContent = texto;
  if (endereco) $("endereco").value = endereco;
  $("esquecer").hidden = !temSalvo;
}

$("procurar").onclick = () => {
  mudar("pensando");
  $("aviso").textContent = "Procurando no Wi-Fi…";
  Aparelho.procurar();
};
$("manual").onsubmit = (evento) => {
  evento.preventDefault();
  mudar("pensando");
  $("aviso").textContent = "Conectando…";
  Aparelho.conectar($("endereco").value.trim());
};
$("esquecer").onclick = () => Aparelho.esquecer();
Aparelho.telaPronta();
