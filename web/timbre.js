"use strict";

// O painel "Voz": quem fala, o tom e a velocidade. A escolha vale só para este aparelho,
// porque cada um tem as suas vozes.
(() => {
  const EXEMPLO = "Eu sou o Ultron. É assim que vou falar com você.";
  const painel = $("painel-voz");
  const PRIVACIDADE = "Soam mais naturais, mas o texto de cada resposta é enviado a quem as oferece: "
    + (window.Aparelho ? "quase sempre o Google." : "a Microsoft.");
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
    marca.onclick = () => {
      voz.ajustar({ voz: uma.id });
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
    const agora = voz.ajustes();
    const novo = JSON.stringify([vozes, agora.voz]);
    $("ler-tudo").checked = vozLigada();
    $("tom-voz").value = agora.tom;
    $("ritmo-voz").value = agora.ritmo;
    $("regular-voz").hidden = !voz.podeAjustar();
    $("voz-antiga").hidden = voz.podeAjustar();
    // Sem mudanças, não refaz a lista: você pode estar com o dedo nela.
    if (novo === retrato) return;
    retrato = novo;
    $("vozes").replaceChildren(
      ...grupo("Neste aparelho", vozes.filter((uma) => !uma.internet), agora.voz),
      ...grupo("Pela internet", vozes.filter((uma) => uma.internet), agora.voz, PRIVACIDADE),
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
  $("tom-voz").onchange = () => { voz.ajustar({ tom: Number($("tom-voz").value) }); experimentar(); };
  $("ritmo-voz").onchange = () => { voz.ajustar({ ritmo: Number($("ritmo-voz").value) }); experimentar(); };
  // Uma voz própria, grave e calma. Fica com a voz que você escolheu.
  function usarEstilo(tom, ritmo) {
    voz.ajustar({ tom, ritmo });
    mostrar();
    experimentar();
  }
  $("estilo-ultron").onclick = () => usarEstilo(0.8, 0.9);
  $("estilo-natural").onclick = () => usarEstilo(1, 1);
  // O navegador pode demorar para contar quais vozes existem.
  voz.aoMudar = () => {
    prepararVoz();
    if (painel.open) mostrar();
  };
})();
