"use strict";

// O painel "Voz": quem empresta a voz ao Ultron. O som grave é sempre o mesmo.
// A escolha vale só para este aparelho, porque cada um tem as suas vozes.
(() => {
  const EXEMPLO = "Eu sou o Ultron. É assim que vou falar com você.";
  const painel = $("painel-voz");
  const PRIVACIDADE = "Soam mais humanas, mas o texto de cada resposta é enviado "
    + (window.Aparelho ? "a quem as oferece, quase sempre o Google." : "à Microsoft, e elas não têm o som de metal.");
  const GEMINI = "Dirigidas para soar como uma IA de cinema. O texto de cada resposta vai para o Google, "
    + "e há um limite gratuito por dia. Podem levar alguns segundos para começar.";
  let retrato = "";

  function experimentar() {
    pararVoz();
    voz.dizer(EXEMPLO, () => {});
  }

  function opcao(uma, escolhida) {
    const linha = document.createElement("label");
    const marca = document.createElement("input");
    marca.type = "radio";
    marca.name = "quem-fala";
    marca.checked = uma.id === escolhida;
    // "click" também vale para a voz já marcada, para ouvir de novo.
    marca.onclick = async () => {
      await voz.escolher(uma.id);
      experimentar();
    };
    linha.append(marca, uma.nome);
    return linha;
  }

  function grupo(titulo, vozes, escolhida, aviso = "") {
    if (!vozes.length) return [];
    const nome = document.createElement("h3");
    nome.textContent = titulo;
    const nota = document.createElement("p");
    nota.textContent = aviso;
    return [nome, ...(aviso ? [nota] : []), ...vozes.map((uma) => opcao(uma, escolhida))];
  }

  function mostrar() {
    const vozes = voz.vozes();
    const agora = voz.emUso();
    const novo = JSON.stringify([vozes, agora]);
    $("ler-tudo").checked = vozLigada();
    $("voz-antiga").hidden = voz.podeEscolher();
    // Sem mudanças, não refaz a lista: você pode estar com o dedo nela.
    if (novo === retrato) return;
    retrato = novo;
    const doGemini = vozes.filter((uma) => uma.grupo === "gemini");
    const daqui = vozes.filter((uma) => !uma.internet && !uma.grupo);
    $("vozes").replaceChildren(
      ...grupo("Gemini", doGemini, agora, GEMINI),
      ...grupo("Neste aparelho", daqui, agora),
      ...grupo("Pela internet", vozes.filter((uma) => uma.internet), agora, PRIVACIDADE),
    );
  }

  $("voz").onclick = () => { mostrar(); painel.showModal(); };
  $("fechar-voz").onclick = () => painel.close();
  painel.onclose = () => { pararVoz(); prepararVoz(); };
  $("ler-tudo").onchange = () => {
    const ligar = $("ler-tudo").checked;
    if (window.Aparelho?.ligarVoz) window.Aparelho.ligarVoz(ligar);
    else localStorage.setItem("voz", ligar ? "sim" : "nao");
  };
  // O aparelho pode demorar para contar quais vozes existem.
  voz.aoMudar = () => {
    prepararVoz();
    if (painel.open) mostrar();
  };
})();
