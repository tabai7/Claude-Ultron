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
  let contexto = null;
  let fonte = null;
  const LIMITE = 12000;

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

  const podeEscolher = !celular || Boolean(celular.vozes);
  // As vozes do Windows e a que está em uso, contadas pelo notebook.
  let doNotebook = { vozes: [], voz: "" };
  let avisouReserva = false;
  // No celular, as do Gemini também vêm do notebook, que guarda a chave e a escolha. Sem
  // ele, ou se a do Gemini falhar, quem fala é a voz do Android.
  const emprestada = () => Boolean(celular && !SOZINHO && doNotebook.voz);
  const ESPERA_DO_CELULAR = 20000;

  // O Edge tem vozes bem humanas, como a do Antônio, mas envia o texto à Microsoft. Por
  // isso, só são usadas se você escolher uma. Elas não aceitam o som de metal.
  const doEdge = (daqui) => (sintese?.getVoices() || [])
    .filter((uma) => uma.localService === daqui && /^pt[-_]BR/i.test(uma.lang));
  // O Ultron tem voz de homem. Das vozes do Edge em português, é a do Antônio.
  const homensDoEdge = () => doEdge(false).filter((uma) => /Ant[oô]nio/i.test(uma.name));
  const natural = () => {
    const escolhida = localStorage.getItem("voz natural");
    return escolhida && homensDoEdge().find((uma) => uma.voiceURI === escolhida);
  };
  // Só para uma emergência, se o notebook não conseguir falar.
  const vozDoEdge = () => doEdge(true).find((uma) => /Daniel/.test(uma.name)) || doEdge(true)[0];

  // O Android dá códigos, como "pt-br-x-afs-local", e não conta se a voz é de homem ou de
  // mulher. Estes nomes são do Ultron. A mesma voz tem o mesmo nome nos dois grupos.
  const NOMES = ["Órion", "Vega", "Atlas", "Nova", "Sirius", "Lira", "Titã", "Aurora"];

  function batizar(vozes) {
    const codigo = (id) => id.replace(/-(local|network)$/, "");
    const comum = (id) => /-language$/i.test(codigo(id));
    const codigos = [...new Set(vozes.filter((uma) => !comum(uma.id)).map((uma) => codigo(uma.id)))].sort();
    const nome = (id) => {
      const qual = codigos.indexOf(codigo(id));
      return comum(id) ? "Padrão do celular" : NOMES[qual] || `Voz ${qual + 1}`;
    };
    return vozes
      .map((uma) => ({ ...uma, nome: nome(uma.id) }))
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

  function dizerNoEdge(texto, numero, quem, falhou) {
    const esta = new SpeechSynthesisUtterance(texto);
    leitura = esta; // sem guardar, o navegador pode apagar a leitura no meio
    let comecou = false;
    esta.voice = quem;
    esta.lang = "pt-BR";
    esta.pitch = 0.85;
    esta.rate = 0.95;
    esta.onstart = () => { comecou = true; };
    esta.onboundary = () => nucleo.vibrar(0.6);
    esta.onend = () => acabar(numero);
    // Sem internet, a voz natural falha ou nunca começa.
    const desistir = () => {
      if (numero !== vez || leitura !== esta) return;
      leitura = null;
      sintese.cancel();
      if (comecou) acabar(numero); else falhou();
    };
    esta.onerror = desistir;
    setTimeout(() => { if (!comecou) desistir(); }, 5000);
    sintese.speak(esta);
  }

  // Pedaços curtos, de preferência frases inteiras, para começar a falar logo.
  // O primeiro é sempre curto. Os outros podem crescer: são pedidos enquanto ele toca.
  function dividir(texto, maior) {
    const pedacos = [""];
    for (const frase of texto.match(/[^.!?;\n]+[.!?;\n]*\s*/g) || []) {
      const limite = pedacos.length > 1 ? maior : 220;
      for (const parte of frase.match(new RegExp(`.{1,${limite}}(?=\\s|$)|.{1,${limite}}`, "gs")) || []) {
        if ((pedacos.at(-1) + parte).length > limite) pedacos.push("");
        pedacos[pedacos.length - 1] += parte;
      }
    }
    return pedacos.map((um) => um.trim()).filter((um) => /[\p{L}\p{N}]/u.test(um));
  }

  async function buscar(texto) {
    const controle = new AbortController();
    const limite = celular && setTimeout(() => controle.abort(), ESPERA_DO_CELULAR);
    const resposta = await fetch("/api/falar", {
      method: "POST",
      signal: controle.signal,
      headers: { "X-Acesso": encodeURIComponent(acesso), "Content-Type": "application/json" },
      body: JSON.stringify({ texto, celular: Boolean(celular) }),
    });
    if (!resposta.ok) throw new Error("O notebook não conseguiu falar.");
    if (resposta.headers.get("Content-Type").startsWith("audio/x-wav") && !avisouReserva) {
      avisouReserva = true;
      falar("aviso", "A voz do Gemini não respondeu ou chegou ao limite gratuito. Usei a do Windows.");
    }
    const som = await resposta.arrayBuffer();
    clearTimeout(limite);
    return contexto.decodeAudioData(som);
  }

  function tocar(som) {
    return new Promise((fim) => {
      const medidor = contexto.createAnalyser();
      const ondas = new Float32Array(medidor.fftSize);
      medidor.connect(contexto.destination);
      fonte = contexto.createBufferSource();
      fonte.buffer = som;
      fonte.connect(medidor);
      const ritmo = setInterval(() => {
        medidor.getFloatTimeDomainData(ondas);
        nucleo.vibrar(Math.max(...ondas));
      }, 60);
      fonte.onended = () => { clearInterval(ritmo); medidor.disconnect(); fim(); };
      fonte.start();
    });
  }

  async function dizerNoNotebook(texto, numero) {
    // O limite gratuito do Gemini conta os pedidos: com ele, pedaços maiores.
    const pedacos = dividir(texto, doNotebook.voz.startsWith("gemini:") ? 500 : 220);
    contexto ||= new AudioContext();
    const ligado = Promise.race([contexto.resume(), new Promise((fim) => { setTimeout(fim, 2000); })]);
    let i = 0;
    try {
      // Enquanto toca um pedaço, já pede o próximo.
      let proximo = pedacos.length ? buscar(pedacos[0]) : null;
      for (; i < pedacos.length; i += 1) {
        const som = await proximo;
        await ligado;
        if (numero !== vez) return;
        if (contexto.state !== "running") throw new Error("O aparelho não liberou o som.");
        proximo = i + 1 < pedacos.length ? buscar(pedacos[i + 1]) : null;
        proximo?.catch(() => {}); // o erro aparece quando chegar a vez dele
        await tocar(som);
        if (numero !== vez) return;
      }
    } catch {
      if (numero !== vez) return;
      if (celular) {
        if (!avisouReserva) falar("aviso", "A voz do Gemini não respondeu ou chegou ao limite gratuito. Usei a do celular.");
        avisouReserva = true;
        celular.dizer(pedacos.slice(i).join(" "), numero);
        return;
      }
      const reserva = vozDoEdge();
      if (reserva) {
        dizerNoEdge(pedacos.slice(i).join(" "), numero, reserva, () => acabar(numero));
        return;
      }
    }
    acabar(numero);
  }

  function parar() {
    vez += 1;
    terminar = null;
    clearTimeout(vigia);
    if (celular) celular.calar();
    escuta?.abort();
    escuta = null;
    if (fonte) { fonte.onended?.(); fonte.onended = null; fonte.stop(); }
    fonte = null;
    sintese?.cancel();
  }

  // O aplicativo chama esta função para contar o que está acontecendo.
  window.daVoz = (tipo, numero, texto) => {
    if (tipo === "pronta" || tipo === "vozes") return api.aoMudar();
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
    podeFalar: () => (celular ? emprestada() || celular.podeFalar() : Boolean(doNotebook.vozes.length || natural() || vozDoEdge())),
    podeEscolher: () => podeEscolher,
    parar,

    // Pergunta ao notebook quais vozes ele tem. Também o deixa pronto para falar.
    async preparar() {
      if (SOZINHO || !acesso) return;
      doNotebook = await chamar(celular ? "/api/vozes/celular" : "/api/vozes").catch(() => doNotebook);
      api.aoMudar();
    },

    vozes: () => (celular ? [...doNotebook.vozes, ...batizar(JSON.parse(celular.vozes?.() || "[]"))] : [
      ...doNotebook.vozes,
      ...homensDoEdge().map((uma) => ({
        id: uma.voiceURI, nome: uma.name.replace(/^Microsoft | Online.*$/g, ""), internet: true,
      })),
    ]),
    emUso: () => (emprestada() ? doNotebook.voz : celular ? celular.vozEmUso?.() : natural()?.voiceURI || doNotebook.voz),

    async escolher(id) {
      if (celular) {
        const doGemini = doNotebook.vozes.some((uma) => uma.id === id);
        if (!doGemini) celular.escolherVoz(id);
        doNotebook.voz = doGemini ? id : "";
        return !SOZINHO ? chamar("/api/voz", { voz: id, celular: true }).catch(() => {}) : undefined;
      }
      if (homensDoEdge().some((uma) => uma.voiceURI === id)) return localStorage.setItem("voz natural", id);
      localStorage.removeItem("voz natural");
      doNotebook.voz = id;
      return chamar("/api/voz", { voz: id });
    },

    // Avisa em "enquanto" o que já entendeu e, no fim, chama fim(texto, erro). Sem texto
    // e sem erro, foi só silêncio.
    ouvir(enquanto, fim) {
      parar();
      api.preparar();
      [parcial, terminar] = [enquanto, fim];
      if (celular) celular.ouvir(vez);
      else ouvirNoNavegador(vez);
    },

    dizer(texto, fim) {
      parar();
      terminar = fim;
      // Endereços e símbolos soam mal quando lidos em voz alta.
      const limpo = texto.replace(/https?:\/\/\S+/g, "o endereço na tela").replace(/[*_#`[\]|]/g, " ").trim();
      if (emprestada()) {
        celular.manterAcesa?.();
        dizerNoNotebook(limpo, vez);
      } else if (celular) celular.dizer(limpo, vez);
      else if (natural()) {
        const esta = vez;
        dizerNoEdge(limpo, esta, natural(), () => dizerNoNotebook(limpo, esta));
      } else dizerNoNotebook(limpo, vez);
    },
  };
  if (sintese && !celular) sintese.onvoiceschanged = () => api.aoMudar();
  return api;
})();
