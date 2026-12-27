"use strict";

// Ouve o que você fala e lê as respostas em voz alta. No celular, quem faz isso é o
// Android, por Voz.java. No notebook, é o Edge.
const voz = (() => {
  const celular = window.Aparelho?.ouvir ? window.Aparelho : null;
  const Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
  const sintese = window.speechSynthesis;
  const ERROS = {
    "no-speech": "",
    aborted: "",
    "not-allowed": celular
      ? "O microfone está bloqueado. Libere nas configurações do Android: Aplicativos, Ultron, Permissões."
      : "O microfone está bloqueado. Libere nas permissões do site, no menu do alto da janela.",
    "service-not-allowed": celular
      ? "O aplicativo que entende a sua voz, quase sempre o Google, está sem acesso ao microfone. Libere nas configurações do Android: Aplicativos, Google, Permissões."
      : "O navegador não liberou o reconhecimento de voz.",
    "audio-capture": "Não consegui usar o microfone. Ele está conectado e livre?",
    network: "Para entender a sua voz, preciso de internet.",
    "language-not-supported": "O reconhecimento de voz em português não está instalado neste aparelho.",
  };

  // Cada vez que ouve ou fala ganha um número. Avisos de uma vez antiga são ignorados.
  let vez = 0;
  let parcial = null;
  let terminar = null;
  let escuta = null;
  let leitura = null;
  let vigia = null;
  const LIMITE = 12000;
  const ESPERA_DA_VOZ = 5000;

  function acabar(numero, ...dados) {
    if (numero !== vez || !terminar) return;
    const avisar = terminar;
    terminar = null;
    avisar(...dados);
  }
  const falhar = (numero, erro) => acabar(numero, "", ERROS[erro] ?? "Não consegui ouvir. Toque em Falar para tentar de novo.");

  // Se o reconhecimento travar, como em uma internet ruim, termina com o que já entendeu.
  function vigiar(numero, texto) {
    clearTimeout(vigia);
    vigia = setTimeout(() => {
      if (numero !== vez || !terminar) return;
      const avisar = terminar;
      parar();
      avisar(texto, "");
    }, LIMITE);
  }

  // As vozes da internet soam melhor, mas a resposta é enviada a quem as oferece. Por
  // isso, só são usadas depois de você escolher uma delas no painel "Voz".
  const PADRAO = { voz: "", tom: 1, ritmo: 1 };
  const podeAjustar = !celular || Boolean(celular.vozes);

  function ajustes() {
    let guardado = null;
    try {
      guardado = JSON.parse(celular ? celular.ajustesDaVoz() : localStorage.getItem("fala"));
    } catch { /* Um aplicativo antigo ou algo ilegível: usa o padrão. */ }
    const agora = { ...PADRAO, ...guardado };
    // Mostra qual voz está em uso, mesmo que você ainda não tenha escolhido.
    if (!celular) agora.voz = acharVoz(agora.voz)?.voiceURI || "";
    return agora;
  }

  const brasileiras = () => (sintese?.getVoices() || []).filter((uma) => /^pt[-_]BR/i.test(uma.lang));
  function acharVoz(escolhida) {
    const vozes = brasileiras();
    const daqui = vozes.filter((uma) => uma.localService);
    return vozes.find((uma) => uma.voiceURI === escolhida)
      || daqui.find((uma) => /Daniel|Ant[oô]nio/.test(uma.name)) || daqui[0];
  }

  // "Microsoft Antonio Online (Natural) - Portuguese (Brazil)" vira "Antonio".
  const nomeCurto = (nome) => nome.replace(/^(Microsoft|Google) | - .*$| Online| \(Natural\)|Multilingual/g, "").trim() || nome;

  // O Android dá códigos, como "pt-br-x-afs-local", em vez de nomes.
  function numerar(vozes) {
    const codigo = (id) => id.replace(/-(local|network)$/, "");
    const codigos = [...new Set(vozes.map((uma) => codigo(uma.id)))].sort();
    return vozes
      .map((uma) => ({ ...uma, nome: `Voz ${codigos.indexOf(codigo(uma.id)) + 1}` }))
      .sort((a, b) => (a.id < b.id ? -1 : 1));
  }

  function ouvirNoNavegador(numero) {
    let texto = "";
    let erro = "no-speech";
    escuta = new Reconhecimento();
    escuta.lang = "pt-BR";
    escuta.interimResults = true;
    escuta.onstart = () => vigiar(numero, "");
    escuta.onresult = ({ results }) => {
      if (numero !== vez) return;
      texto = [...results].map((trecho) => trecho[0].transcript).join("").trim();
      vigiar(numero, texto);
      nucleo.vibrar(0.7);
      parcial(texto);
    };
    escuta.onerror = (falha) => { erro = falha.error; };
    escuta.onend = () => (texto ? acabar(numero, texto, "") : falhar(numero, erro));
    escuta.start();
  }

  function dizerNoNavegador(texto, numero, reserva = false) {
    const { voz: escolhida, tom, ritmo } = ajustes();
    const quem = acharVoz(reserva ? "" : escolhida);
    let comecou = false;
    leitura = new SpeechSynthesisUtterance(texto);
    leitura.voice = quem || null;
    leitura.lang = "pt-BR";
    leitura.pitch = tom;
    leitura.rate = ritmo;
    leitura.onstart = () => { comecou = true; };
    leitura.onboundary = () => nucleo.vibrar(0.6);
    leitura.onend = () => acabar(numero);
    // Sem internet, a voz escolhida pode falhar ou nunca começar: usa a do aparelho.
    const desistir = () => {
      if (numero !== vez || !terminar) return;
      if (comecou || !quem || quem.localService || !acharVoz("")) return acabar(numero);
      leitura.onend = leitura.onerror = null;
      sintese.cancel();
      dizerNoNavegador(texto, numero, true);
    };
    leitura.onerror = desistir;
    if (quem && !quem.localService) {
      clearTimeout(vigia);
      vigia = setTimeout(() => { if (!comecou) desistir(); }, ESPERA_DA_VOZ);
    }
    sintese.speak(leitura);
  }

  function parar() {
    vez += 1;
    terminar = null;
    clearTimeout(vigia);
    if (celular) celular.calar();
    escuta?.abort();
    escuta = null;
    sintese?.cancel();
  }

  // O aplicativo chama esta função para contar o que está acontecendo.
  window.daVoz = (tipo, numero, texto) => {
    if (tipo === "pronta") return api.aoMudar();
    if (numero !== vez) return undefined;
    if (tipo === "nivel") nucleo.vibrar(Number(texto));
    if (tipo === "ouvindo" || tipo === "parcial") vigiar(numero, texto);
    if (tipo === "parcial") parcial(texto);
    if (tipo === "ouvido") acabar(numero, texto, "");
    if (tipo === "erro") falhar(numero, texto);
    if (tipo === "calado") acabar(numero);
    return undefined;
  };

  const api = {
    aoMudar() {},
    podeOuvir: () => (celular ? celular.podeOuvir() : Boolean(Reconhecimento) && isSecureContext),
    podeFalar: () => (celular ? celular.podeFalar() : Boolean(acharVoz(ajustes().voz))),
    podeAjustar: () => podeAjustar,
    ajustes,
    parar,

    vozes() {
      if (celular) return podeAjustar ? numerar(JSON.parse(celular.vozes())) : [];
      return brasileiras().map((uma) => ({ id: uma.voiceURI, nome: nomeCurto(uma.name), internet: !uma.localService }));
    },

    ajustar(mudanca) {
      const novo = JSON.stringify({ ...ajustes(), ...mudanca });
      if (celular) celular.ajustarVoz(novo);
      else localStorage.setItem("fala", novo);
    },

    // Avisa em "enquanto" o que já entendeu e, no fim, chama fim(texto, erro). Sem texto
    // e sem erro, foi só silêncio.
    ouvir(enquanto, fim) {
      parar();
      [parcial, terminar] = [enquanto, fim];
      if (celular) celular.ouvir(vez);
      else ouvirNoNavegador(vez);
    },

    dizer(texto, fim) {
      parar();
      terminar = fim;
      // Endereços e símbolos soam mal quando lidos em voz alta.
      const limpo = texto.replace(/https?:\/\/\S+/g, "o endereço na tela").replace(/[*_#`[\]|]/g, " ").trim();
      if (celular) celular.dizer(limpo, vez);
      else dizerNoNavegador(limpo, vez);
    },
  };
  if (sintese && !celular) sintese.onvoiceschanged = () => api.aoMudar();
  return api;
})();
