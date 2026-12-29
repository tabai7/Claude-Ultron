"use strict";

// O holograma. Dentro dele há uma mente, uma rede de conexões que cresce e se refaz. Em
// volta, a máquina: duas cascas de arcos, blocos soltos, uma régua, arcos longos e poeira.
// Cada camada gira no próprio eixo. Quando ele pensa, a mente toma conta da máquina.
//
// O que ele mostra é de verdade: a régua marca a memória do notebook, e o anel de barras
// é o som. A sua voz entra no anel; a dele sai.
//
// Quem desenha é a placa de vídeo (WebGL). As formas são criadas uma vez só; a cada
// quadro, mudam apenas os giros. Fica centrado no elemento com id "palco".
const nucleo = (() => {
  const tela = document.getElementById("nucleo");
  const palco = document.getElementById("palco");
  const gl = tela.getContext("webgl", { alpha: false, powerPreference: "low-power" });
  // Sem placa de vídeo, o processador faz todo o desenho. Nesse caso, entra o modo
  // leve: imagem menos nítida e menos quadros por segundo.
  const placa = gl?.getExtension("WEBGL_debug_renderer_info");
  const nomeDaPlaca = placa ? gl.getParameter(placa.UNMASKED_RENDERER_WEBGL) : "";
  const rapido = !/swiftshader|basic render|llvmpipe|software/i.test(nomeDaPlaca);
  const nitidezMaxima = rapido ? 1.5 : 0.8;
  const maximo = rapido ? 1 : 0;
  let capricho = maximo; // 1: com o clarão. 0: sem ele. -1: também menos nítido.
  const parado = matchMedia("(prefers-reduced-motion: reduce)");
  const VOLTA = Math.PI * 2;

  // cor é a da máquina, e mente, a da rede. alinhar: 0 deixa cada camada no seu eixo; 1
  // vira todas de frente, como um alvo. rede é até onde a mente cresce.
  const ESTADOS = {
    espera: { cor: [1, 0.55, 0.17], mente: [0.42, 0.72, 1], ritmo: 1, agito: 0.012, alinhar: 0, luz: 1.5, rede: 0.62 },
    pensando: { cor: [0.3, 0.62, 1], mente: [0.5, 0.8, 1], ritmo: 5, agito: 0.1, alinhar: 0, luz: 1.7, rede: 1.3 },
    ouvindo: { cor: [1, 0.86, 0.66], mente: [0.7, 0.88, 1], ritmo: 0.45, agito: 0.012, alinhar: 0, luz: 1.35, rede: 0.42 },
    falando: { cor: [1, 0.6, 0.23], mente: [0.5, 0.78, 1], ritmo: 1.6, agito: 0.035, alinhar: 0, luz: 1.6, rede: 0.9 },
    permissao: { cor: [1, 0.2, 0.13], mente: [1, 0.36, 0.26], ritmo: 0.7, agito: 0, alinhar: 1, luz: 1.5, rede: 0.5 },
    desligado: { cor: [0.5, 0.5, 0.52], mente: [0.5, 0.5, 0.52], ritmo: 0.15, agito: 0, alinhar: 0, luz: 0.55, rede: 0.2 },
  };
  // Inclinação (x, z) e velocidade de cada camada.
  const CAMADAS = [
    [0.3, 0.2, 0.5],
    [0.42, -0.3, 0.16],
    [-0.75, 0.55, -0.11],
    [1.15, 0.2, 0.08],
    [0.28, -0.42, -0.05],
    [-0.5, -0.9, 0.035],
    [0.2, 0.1, 0.02],
    [Math.PI / 2, 0, 0],
    [0, 0, 0],
    [0.3, 0.2, -0.22],
  ];
  const CONTAGEM = 7;
  const SOM = 8;
  const MENTE = 9;
  const PRESAS = [CONTAGEM, SOM]; // ficam sempre de frente para você

  let alvo = ESTADOS.espera;
  const agora = { ...alvo, cor: [...alvo.cor], mente: [...alvo.mente], luz: 0, rede: 0 };
  const giros = CAMADAS.map((_, i) => i * 1.7);
  giros[CONTAGEM] = Math.PI / 2; // a contagem começa no alto, como em um relógio
  giros[SOM] = 0;
  const mouse = { x: 0, y: 0 };
  const olhar = { x: 0, y: 0 };
  // Com o dedo, o holograma gira junto e, ao soltar, continua no embalo até parar.
  const dedo = { id: null, x: 0, y: 0, giro: 0, embalo: 0, quando: -1000, andou: 0 };
  let resta = -1;
  let memoria = -1; // quanto da memória do notebook está em uso, de 0 a 1
  let fluxo = 0; // anda mais depressa quando ele pensa
  // O som dos últimos instantes. O mais novo fica no alto do anel e desce pelos dois lados.
  const INSTANTES = 30;
  const som = new Float32Array(INSTANTES + 1);
  let somAte = 0;
  let vibracao = 0; // sobe com a voz e se acalma sozinha
  let volume = 0; // o mesmo, mas se acalma mais depressa: é o que o anel desenha
  let montagem = parado.matches ? 1 : 0;
  let ultimo = 0;
  let mudou = 0;

  // Sorteio com semente fixa: o desenho é irregular, mas sempre o mesmo.
  let semente = 20;
  const sorte = (de = 0, ate = 1) => {
    semente = (semente + 0x6d2b79f5) | 0;
    let n = Math.imul(semente ^ (semente >>> 15), 1 | semente);
    n = (n + Math.imul(n ^ (n >>> 7), 61 | n)) ^ n;
    return de + (((n ^ (n >>> 14)) >>> 0) / 4294967296) * (ate - de);
  };

  // Cada ponto leva: posição (3), camada, força, fase e tamanho.
  const formas = { faixas: [], linhas: [], pontos: [] };
  const naEsfera = (raio, altura, angulo) => {
    const largura = Math.cos(altura) * raio;
    return [Math.cos(angulo) * largura, Math.sin(altura) * raio, Math.sin(angulo) * largura];
  };
  const por = (lista, posicao, camada, forca, fase, tamanho = 1) => lista.push(...posicao, camada, forca, fase, tamanho);

  function arco(camada, raio, altura, inicio, tamanho, forca, fase) {
    const passos = Math.max(2, Math.ceil(tamanho / 0.05));
    for (let i = 0; i < passos; i++) {
      por(formas.linhas, naEsfera(raio, altura, inicio + (tamanho * i) / passos), camada, forca, fase);
      por(formas.linhas, naEsfera(raio, altura, inicio + (tamanho * (i + 1)) / passos), camada, forca, fase);
    }
  }

  function faixa(camada, raio, altura, largura, inicio, tamanho, forca, fase) {
    const passos = Math.max(1, Math.ceil(tamanho / 0.06));
    for (let i = 0; i < passos; i++) {
      const a = inicio + (tamanho * i) / passos;
      const b = inicio + (tamanho * (i + 1)) / passos;
      const cantos = [[altura, a], [altura + largura, a], [altura, b], [altura, b], [altura + largura, a], [altura + largura, b]];
      for (const [h, g] of cantos) por(formas.faixas, naEsfera(raio, h, g), camada, forca, fase);
    }
  }

  // 0. Miolo: uma nuvem densa de pontos.
  for (let i = 0; i < 420; i++) {
    const raio = 0.2 * sorte() ** 0.8;
    por(formas.pontos, naEsfera(raio, Math.asin(sorte(-1, 1)), sorte(0, VOLTA)), 0, sorte(0.2, 0.8), sorte(), sorte(1, 2.4));
  }
  // Alguns pontos enormes e bem fracos formam o clarão do centro.
  for (const tamanho of [90, 170, 300]) por(formas.pontos, [0, 0, 0], 0, 0.06, 0.5, tamanho);
  // 9. Mente: ramos que nascem no centro, se dividem e quase tocam a casca.
  const ALCANCE = 0.45;
  const somar = (a, b, quanto) => a.map((v, i) => v + b[i] * quanto);
  const unitario = (v) => { const n = Math.hypot(...v); return v.map((um) => um / n); };
  const aoAcaso = () => naEsfera(1, Math.asin(sorte(-1, 1)), sorte(0, VOLTA));
  const nos = [];
  function ramo(inicio, rumo, fase, forca) {
    let [ponto, direcao] = [inicio, rumo];
    for (let passo = 0; passo < 26; passo++) {
      direcao = unitario(somar(somar(direcao, aoAcaso(), 0.55), unitario(ponto), 0.22));
      const novo = somar(ponto, direcao, sorte(0.018, 0.034));
      const [de, ate] = [Math.hypot(...ponto) / ALCANCE, Math.hypot(...novo) / ALCANCE];
      if (ate > 1) return;
      por(formas.linhas, ponto, MENTE, forca * (1.1 - de * 0.6), fase);
      por(formas.linhas, novo, MENTE, forca * (1.1 - ate * 0.6), fase);
      ponto = novo;
      if (sorte() < 0.13 && forca > 0.3) {
        nos.push([ponto, fase]);
        ramo(ponto, unitario(somar(direcao, aoAcaso(), 0.9)), fase + sorte(-0.06, 0.06), forca * 0.8);
      }
    }
    nos.push([ponto, fase]);
  }
  for (let i = 0; i < 30; i++) {
    const rumo = aoAcaso();
    ramo(rumo.map((v) => v * 0.04), rumo, sorte(), sorte(0.55, 0.95));
  }
  // As pontas dos ramos se ligam às vizinhas mais próximas.
  nos.forEach(([ponto, fase], i) => {
    const longe = (outro) => Math.hypot(...somar(ponto, outro, -1));
    const perto = nos.slice(i + 1).filter(([outro]) => longe(outro) < 0.09).slice(0, 2);
    for (const [outro] of perto) {
      for (const um of [ponto, outro]) por(formas.linhas, um, MENTE, 0.3, fase);
    }
    por(formas.pontos, ponto, MENTE, sorte(0.5, 1), fase, sorte(2, 4.6));
  });
  // 1. Casca interna: muitos arcos paralelos, de comprimentos e pesos diferentes.
  for (let i = -19; i <= 19; i++) {
    const altura = (i / 19) * 1.36;
    let angulo = sorte(0, VOLTA);
    const fim = angulo + VOLTA;
    while (angulo < fim) {
      const tamanho = Math.min(sorte(0.12, 1.7), fim - angulo);
      const peso = sorte();
      const fase = sorte();
      if (peso > 0.72) faixa(1, 0.47, altura, sorte(0.012, 0.055), angulo, tamanho, sorte(0.16, 0.5), fase);
      else if (peso > 0.2) arco(1, 0.47, altura, angulo, tamanho, sorte(0.22, 0.85), fase);
      angulo += tamanho + sorte(0.04, 0.5);
    }
  }
  // 2. Segunda casca: mais aberta e quebrada, em outro eixo.
  for (let i = -8; i <= 8; i++) {
    const altura = (i / 8) * 1.2 + sorte(-0.03, 0.03);
    for (let n = 0; n < 3; n++) {
      const inicio = sorte(0, VOLTA);
      arco(2, 0.57, altura, inicio, sorte(0.2, 1.2), sorte(0.15, 0.6), sorte());
      if (n) continue;
      faixa(2, 0.575, altura, 0.018, inicio + sorte(0.2, 1), sorte(0.05, 0.35), sorte(0.3, 0.75), sorte());
    }
  }
  // 3. Blocos soltos, em grupos, como trechos de informação sendo lidos.
  for (let grupo = 0; grupo < 22; grupo++) {
    const centro = sorte(0, VOLTA);
    const altura = sorte(-0.95, 0.95);
    for (let linha = 0; linha < 5; linha++) {
      let angulo = centro + sorte(0, 0.04);
      for (let n = 0; n < sorte(1, 6); n++) {
        const tamanho = sorte(0.012, 0.075);
        faixa(3, 0.69, altura + linha * 0.034, 0.013, angulo, tamanho, sorte(0.12, 0.6), sorte());
        angulo += tamanho + 0.016;
      }
    }
    arco(3, 0.69, altura - 0.03, centro - 0.03, sorte(0.2, 0.5), 0.35, sorte());
  }
  // 4. Régua: um anel fino com marcas, interrompido em dois trechos.
  for (let i = 0; i < 240; i++) {
    const angulo = (i / 240) * VOLTA;
    if ((i > 58 && i < 84) || (i > 170 && i < 180)) continue;
    const altura = i % 20 ? (i % 5 ? 0.012 : 0.024) : 0.05;
    // A segunda parte da fase é o lugar da marca: a memória em uso acende até ali.
    por(formas.linhas, naEsfera(0.79, 0, angulo), 4, i % 20 ? 0.32 : 0.9, i / 240, 2);
    por(formas.linhas, naEsfera(0.79, altura, angulo), 4, i % 20 ? 0.32 : 0.9, i / 240, 2);
  }
  arco(4, 0.79, 0, 2.22, 2.2, 0.75, 0);
  arco(4, 0.79, -0.02, 4.75, 3.0, 0.3, 0);
  faixa(4, 0.79, -0.05, 0.022, 4.8, 0.85, 0.5, 0);
  faixa(4, 0.79, -0.05, 0.022, 5.72, 0.1, 0.9, 0);
  // 5. Arcos longos e muito finos; alguns passam da borda da tela e dão escala.
  [[0.9, 0.1, 0.4, 2.6, 0.45], [0.92, 0.1, 0.9, 0.5, 0.95], [0.97, -0.2, 3.4, 1.9, 0.32], [1, 0, 1, 4.4, 0.16],
    [1.75, 0.12, 0, 2.3, 0.14], [1.78, 0.12, 0.6, 0.35, 0.5], [2.15, -0.1, 2.9, 1.8, 0.1]].forEach((a) => {
    arco(5, a[0], a[1], a[2], a[3], a[4], 0);
  });
  faixa(5, 0.95, 0.02, 0.012, 5.1, 0.7, 0.55, 0);
  // 6. Poeira.
  for (let i = 0; i < 260; i++) {
    por(formas.pontos, naEsfera(sorte(0.45, 1.5), Math.asin(sorte(-1, 1)), sorte(0, VOLTA)), 6, sorte(0.08, 0.5), sorte(), sorte(0.8, 2.4));
  }
  // Alguns pontos perto de você, grandes e desfocados, como em uma lente.
  for (let i = 0; i < 16; i++) {
    por(formas.pontos, naEsfera(sorte(1, 1.5), sorte(-0.9, 0.9), sorte(0, VOLTA)), 6, sorte(0.02, 0.06), sorte(), sorte(12, 34));
  }
  // 8. Som: barras finas em volta da casca. Aqui, a posição é o ângulo e o lado da barra;
  // a fase diz de qual instante ela é.
  const BARRAS = 160;
  for (let i = 0; i < BARRAS; i++) {
    for (const lado of [1, -1]) {
      const instante = (i / BARRAS) * (INSTANTES - 1);
      const peso = i % 4 ? sorte(0.3, 0.75) : 1;
      const canto = (n, fora) => {
        const angulo = Math.PI / 2 + lado * ((i + 0.5 + n * 0.3) / BARRAS) * Math.PI;
        por(formas.faixas, [Math.cos(angulo), Math.sin(angulo), fora ? peso : -0.35 * peso], SOM, 0.95 - 0.75 * (i / BARRAS), instante);
      };
      for (const [n, fora] of [[0, 0], [0, 1], [1, 0], [1, 0], [0, 1], [1, 1]]) canto(n, fora);
    }
  }
  // 7. Contagem da permissão: só aparece nesse estado e vai se apagando.
  for (let i = 0; i < 120; i++) {
    const inicio = (i / 120) * VOLTA;
    faixa(7, 0.93, 0, i % 10 ? 0.022 : 0.045, inicio, (VOLTA / 120) * 0.55, 0.9, (i + 0.5) / 120);
  }

  const VERTICES = `
    attribute vec3 posicao; attribute vec4 dados;
    uniform mat3 giros[${CAMADAS.length}]; uniform vec2 centro, escala; uniform vec4 apaga;
    uniform float tempo, agito, montagem, resta, ponto, rede, fluxo, memoria, sentido;
    uniform float som[${INSTANTES + 1}];
    varying float forca, tinta;
    void main() {
      int camada = int(dados.x + 0.5);
      vec3 p = posicao;
      float brilho = dados.y, volume = 0.0;
      if (camada == ${SOM}) {
        int i = int(dados.z);
        volume = mix(som[i], som[i + 1], fract(dados.z));
        p = vec3(p.xy * (0.7 + sentido * p.z * volume * 0.16), 0.0);
      } else {
        // Cada arco vai e volta no seu tempo, como se ele se refizesse o tempo todo.
        p *= 1.0 + agito * (sin(p.y * 9.0 + tempo * 5.0) + sin(p.x * 7.0 - tempo * 3.7 + dados.z * 6.0)) * 0.4;
        p *= 1.0 + agito * sin(fluxo * 0.8 + dados.z * 40.0) * 0.9;
        // Ao abrir, as peças chegam de fora, uma depois da outra.
        float chegou = smoothstep(dados.z * 0.45, dados.z * 0.45 + 0.55, montagem);
        p *= 1.0 + (1.0 - chegou) * (0.35 + dados.z * 1.6);
        brilho *= chegou;
      }
      p = giros[camada] * p;
      float perto = 2.7 / (2.7 - p.z);
      gl_Position = vec4(centro + p.xy * perto * escala, 0.0, 1.0);
      gl_PointSize = dados.w * ponto * perto;
      forca = brilho * mix(0.16, 1.0, smoothstep(-0.8, 0.75, p.z));
      forca *= 0.86 + 0.14 * sin(tempo * (1.0 + dados.z * 3.0) + dados.z * 40.0);
      tinta = camada == ${MENTE} || camada == 0 ? 1.0 : 0.0;
      if (camada == ${MENTE}) {
        float longe = length(posicao) / ${ALCANCE};
        // Um sinal corre do centro para fora por cada ramo.
        float sinal = pow(fract(dados.z * 7.0 + longe * 0.9 - fluxo * 0.16), 9.0);
        forca = brilho * (0.3 + 1.5 * sinal) * (1.0 - smoothstep(rede - 0.3, rede, longe));
      }
      if (camada == 4 && dados.w > 1.5 && memoria >= 0.0) forca *= dados.z < memoria ? 1.7 : 0.45;
      if (camada == ${SOM}) forca = brilho * smoothstep(0.01, 0.2, volume) * 0.62;
      if (camada == ${CONTAGEM}) forca = resta < 0.0 ? 0.0 : dados.y * (dados.z < resta ? 0.95 : 0.1);
      // Some aos poucos atrás dos textos, para nunca disputar com a leitura.
      float lugar = dot(vec2(gl_Position.x * 0.5 + 0.5, 0.5 - gl_Position.y * 0.5), apaga.zw);
      forca *= mix(1.0, 0.06, smoothstep(apaga.x, apaga.y, lugar));
    }`;
  const CORES = `
    precision mediump float;
    uniform vec3 cor, mente; uniform float luz, redondo;
    varying float forca, tinta;
    void main() {
      float f = forca * luz;
      if (redondo > 0.5) f *= smoothstep(0.5, 0.1, distance(gl_PointCoord, vec2(0.5)));
      // Onde a luz é mais forte, a cor clareia, como em uma projeção de verdade.
      gl_FragColor = vec4(mix(mix(cor, mente, tinta), vec3(1.0, 0.97, 0.93), f * f * 0.55) * f, 1.0);
    }`;
  // O clarão: uma cópia pequena do desenho, borrada e somada por cima dele.
  const QUADRO = `
    attribute vec2 canto; varying vec2 onde;
    void main() { onde = canto * 0.5 + 0.5; gl_Position = vec4(canto, 0.0, 1.0); }`;
  const BORRAR = `
    precision mediump float;
    uniform sampler2D imagem; uniform vec2 passo; varying vec2 onde;
    void main() {
      vec3 c = texture2D(imagem, onde).rgb * 0.227;
      c += (texture2D(imagem, onde + passo * 1.385).rgb + texture2D(imagem, onde - passo * 1.385).rgb) * 0.316;
      c += (texture2D(imagem, onde + passo * 3.231).rgb + texture2D(imagem, onde - passo * 3.231).rgb) * 0.0702;
      gl_FragColor = vec4(c, 1.0);
    }`;
  const SOMAR = `
    precision mediump float;
    uniform sampler2D imagem; uniform float ganho; varying vec2 onde;
    void main() {
      // O grão bem fino esconde os degraus que um brilho tão fraco teria.
      float grao = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
      gl_FragColor = vec4(texture2D(imagem, onde).rgb * ganho + grao / 160.0, 1.0);
    }`;

  // Sem placa de vídeo disponível, a tela funciona igual, só que sem o holograma.
  if (!gl) return { mudar() {}, vibrar() {}, marcarMemoria() {}, mostrarContagem() {}, arrastou: () => false };

  const dados = new Float32Array([...formas.faixas, ...formas.linhas, ...formas.pontos]);
  const quantos = Object.fromEntries(Object.entries(formas).map(([nome, lista]) => [nome, lista.length / 7]));
  let desenho;
  let borrar;
  let somarLuz;
  let formasNaPlaca;
  let quadrado;
  let clarao = null; // as duas cópias pequenas do desenho

  /** Devolve o programa e o lugar de cada número que ele recebe. */
  function montar(vertices, cores) {
    const programa = gl.createProgram();
    [[gl.VERTEX_SHADER, vertices], [gl.FRAGMENT_SHADER, cores]].forEach(([tipo, texto]) => {
      const parte = gl.createShader(tipo);
      gl.shaderSource(parte, texto);
      gl.compileShader(parte);
      gl.attachShader(programa, parte);
    });
    gl.linkProgram(programa);
    const lugar = {};
    for (let i = 0; i < gl.getProgramParameter(programa, gl.ACTIVE_UNIFORMS); i++) {
      const nome = gl.getActiveUniform(programa, i).name.replace("[0]", "");
      lugar[nome] = gl.getUniformLocation(programa, nome);
    }
    return { programa, lugar };
  }

  function guardar(numeros) {
    const lista = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, lista);
    gl.bufferData(gl.ARRAY_BUFFER, numeros, gl.STATIC_DRAW);
    return lista;
  }

  function usar({ programa }, lista, campos, salto) {
    gl.useProgram(programa);
    gl.bindBuffer(gl.ARRAY_BUFFER, lista);
    campos.forEach(([nome, tamanho, comeco]) => {
      const atributo = gl.getAttribLocation(programa, nome);
      gl.enableVertexAttribArray(atributo);
      gl.vertexAttribPointer(atributo, tamanho, gl.FLOAT, false, salto, comeco);
    });
  }

  function preparar() {
    clarao = null;
    desenho = montar(VERTICES, CORES);
    borrar = montar(QUADRO, BORRAR);
    somarLuz = montar(QUADRO, SOMAR);
    formasNaPlaca = guardar(dados);
    quadrado = guardar(new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]));
    // As luzes se somam: onde as linhas se cruzam, brilha mais.
    gl.blendFunc(gl.ONE, gl.ONE);
  }
  preparar();
  // O Android pode apagar o desenho quando o aplicativo fica em segundo plano.
  tela.addEventListener("webglcontextlost", (evento) => evento.preventDefault());
  tela.addEventListener("webglcontextrestored", preparar);

  /** Cria as cópias pequenas, com um quarto do tamanho da tela. */
  function prepararClarao() {
    const [largura, altura] = [Math.max(1, tela.width >> 2), Math.max(1, tela.height >> 2)];
    if (clarao?.largura === largura && clarao.altura === altura) return;
    clarao?.lados.forEach(({ imagem, saida }) => { gl.deleteTexture(imagem); gl.deleteFramebuffer(saida); });
    const lados = [0, 1].map(() => {
      const imagem = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, imagem);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, largura, altura, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      for (const lado of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, lado, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      const saida = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, saida);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, imagem, 0);
      return { imagem, saida };
    });
    clarao = { largura, altura, lados };
  }

  // Giro em y, depois inclinação em x e em z.
  function matriz(y, x, z) {
    const [sy, cy, sx, cx, sz, cz] = [Math.sin(y), Math.cos(y), Math.sin(x), Math.cos(x), Math.sin(z), Math.cos(z)];
    return [
      cz * cy - sz * sx * sy, sz * cy + cz * sx * sy, -cx * sy,
      -sz * cx, cz * cx, sx,
      cz * sy + sz * sx * cy, sz * sy - cz * sx * cy, cx * cy,
    ];
  }

  // Acompanha o palco: quando a tela muda de arrumação, o holograma desliza até lá.
  let lugarAtual = null;
  function medir(passo) {
    const nitidez = Math.min(devicePixelRatio || 1, capricho < 0 ? nitidezMaxima * 0.67 : nitidezMaxima);
    const [largura, altura] = [Math.round(tela.clientWidth * nitidez), Math.round(tela.clientHeight * nitidez)];
    if (tela.width !== largura || tela.height !== altura) {
      tela.width = largura;
      tela.height = altura;
      gl.viewport(0, 0, largura, altura);
      lugarAtual = null;
    }
    const area = palco.getBoundingClientRect();
    // Onde ele some, em estilo.css: começo e fim, e o lado, em x e em y.
    const apaga = getComputedStyle(palco).getPropertyValue("--apaga").trim().split(/\s+/).map(Number);
    const destino = [area.left + area.width / 2, area.top + area.height / 2, Math.min(area.width, area.height) / 2, ...apaga];
    lugarAtual = lugarAtual ? lugarAtual.map((v, i) => v + (destino[i] - v) * passo) : destino;
    moverAneis(destino);
  }

  // Os anéis são desenhados pela página: aqui, eles acompanham a viagem e a inclinação.
  const aneis = document.getElementById("aneis");
  let ultimoGesto = "";
  function moverAneis([x, y, raio]) {
    if (!aneis) return;
    const [ax, ay, a] = lugarAtual;
    const longe = Math.abs(ax - x) + Math.abs(ay - y) + Math.abs(a - raio) > 0.5;
    const viagem = longe ? `translate(${(ax - x).toFixed(1)}px, ${(ay - y).toFixed(1)}px) scale(${(a / raio).toFixed(3)}) ` : "";
    const gesto = `${viagem}perspective(900px) rotateX(${(-olhar.y * 24).toFixed(1)}deg) rotateY(${(olhar.x * 40).toFixed(1)}deg)`;
    if (gesto !== ultimoGesto) aneis.style.transform = ultimoGesto = gesto;
  }

  /** Desenha as formas. "reduzido" vale para a cópia pequena, que vira o clarão. */
  function desenharFormas(tempo, reduzido) {
    const matrizes = CAMADAS.flatMap(([x, z], i) => {
      // O anel do som acompanha o seu gesto só de leve, para continuar parecendo um anel.
      const solto = i === SOM ? 0.35 : 1 - agora.alinhar;
      if (i === SOM) return matriz(0, olhar.y * solto, olhar.x * solto);
      return matriz(giros[i], x + (Math.PI / 2 - x) * agora.alinhar + olhar.y * solto, z * solto + olhar.x * solto);
    });
    const [x, y, raio, ...apaga] = lugarAtual;
    const { lugar } = desenho;
    usar(desenho, formasNaPlaca, [["posicao", 3, 0], ["dados", 4, 12]], 28);
    gl.uniformMatrix3fv(lugar.giros, false, matrizes);
    gl.uniform2f(lugar.centro, (x / innerWidth) * 2 - 1, 1 - (y / innerHeight) * 2);
    gl.uniform2f(lugar.escala, (raio * 2) / innerWidth, (raio * 2) / innerHeight);
    gl.uniform4f(lugar.apaga, ...apaga);
    gl.uniform1f(lugar.tempo, tempo);
    gl.uniform1f(lugar.fluxo, fluxo);
    gl.uniform1f(lugar.agito, agora.agito + vibracao * 0.07);
    gl.uniform1f(lugar.montagem, montagem);
    gl.uniform1f(lugar.resta, resta);
    gl.uniform1f(lugar.rede, agora.rede + vibracao * 0.35);
    gl.uniform1f(lugar.memoria, memoria);
    gl.uniform1f(lugar.sentido, alvo === ESTADOS.ouvindo ? -1 : 1);
    gl.uniform1fv(lugar.som, som);
    gl.uniform1f(lugar.ponto, (tela.width / tela.clientWidth) * Math.max(0.7, raio / 260) * reduzido);
    gl.uniform3fv(lugar.cor, agora.cor);
    gl.uniform3fv(lugar.mente, agora.mente);
    gl.uniform1f(lugar.luz, agora.luz + vibracao * 0.25);
    gl.uniform1f(lugar.redondo, 0);
    gl.enable(gl.BLEND);
    gl.drawArrays(gl.TRIANGLES, 0, quantos.faixas);
    gl.drawArrays(gl.LINES, quantos.faixas, quantos.linhas);
    gl.uniform1f(lugar.redondo, 1);
    gl.drawArrays(gl.POINTS, quantos.faixas + quantos.linhas, quantos.pontos);
  }

  function passar(programa, imagem) {
    usar(programa, quadrado, [["canto", 2, 0]], 0);
    gl.bindTexture(gl.TEXTURE_2D, imagem);
    return programa.lugar;
  }

  function desenharClarao(tempo) {
    prepararClarao();
    const { largura, altura, lados: [um, outro] } = clarao;
    gl.viewport(0, 0, largura, altura);
    gl.bindFramebuffer(gl.FRAMEBUFFER, um.saida);
    gl.clearColor(0, 0, 0, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    desenharFormas(tempo, 0.25);
    gl.disable(gl.BLEND);
    // Duas voltas: a segunda, mais aberta, só funciona bem em cima da primeira.
    for (const [x, y, de, para] of [[1, 0, um, outro], [0, 1, outro, um], [2.2, 0, um, outro], [0, 2.2, outro, um]]) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, para.saida);
      gl.uniform2f(passar(borrar, de.imagem).passo, x / largura, y / altura);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, tela.width, tela.height);
  }

  function desenhar(tempo) {
    if (capricho > 0) desenharClarao(tempo);
    gl.clearColor(0.0235, 0.0235, 0.0314, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    desenharFormas(tempo, 1);
    if (capricho <= 0) return;
    gl.uniform1f(passar(somarLuz, clarao.lados[0].imagem).ganho, 0.7);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  // Se a placa de vídeo não estiver dando conta, primeiro sai o clarão e depois a nitidez.
  // De tempos em tempos, tenta de novo: o notebook pode só estar ocupado, como ao ligar.
  let atraso = 0;
  let quandoCaiu = 0;
  let quedas = 0;
  function cuidarDoPeso(instante, pedido) {
    const demorou = instante - ultimo;
    if (demorou > 400 || !document.hasFocus()) return; // estava escondido ou descansando
    atraso += (demorou - pedido - atraso) * 0.05;
    if (atraso > 28 && capricho > -1) {
      capricho -= 1;
      atraso = 0;
      quandoCaiu = instante;
      quedas += 1;
    } else if (capricho < maximo && quedas < 4 && instante - quandoCaiu > 120000) {
      capricho += 1;
      quandoCaiu = instante;
    }
  }

  /** A cada 45 ms, o som mais novo entra no alto do anel e empurra os outros. */
  function ouvirOSom(instante) {
    if (instante - somAte < 45) return;
    somAte = instante;
    som.copyWithin(1, 0, INSTANTES);
    som[0] = volume;
  }

  let pedido = 50;
  function quadro(instante) {
    let espera = alvo === ESTADOS.espera && instante - mudou > 2500 ? 50 : 30;
    if (instante - dedo.quando < 1000 || Math.abs(dedo.embalo) > 0.05) espera = 16;
    if (!rapido) espera *= 2.5;
    if (!document.hasFocus()) espera = Math.max(espera, 110);
    if (parado.matches) espera = 1000;
    // Só pede o próximo quadro quando precisa, para o processador poder descansar.
    setTimeout(() => requestAnimationFrame(quadro), espera - 8);
    if (document.hidden || !tela.clientWidth || !palco.clientWidth || gl.isContextLost()) return;
    cuidarDoPeso(instante, pedido);
    pedido = espera;
    const passou = Math.min((instante - ultimo) / 1000, 0.12);
    ultimo = instante;
    const passo = parado.matches ? 1 : 1 - Math.exp(-passou * 3.2);
    medir(passo);
    vibracao *= Math.exp(-passou * 5);
    volume *= Math.exp(-passou * 11);
    ouvirOSom(instante);
    for (const campo of ["cor", "mente"]) agora[campo] = agora[campo].map((v, i) => v + (alvo[campo][i] - v) * passo);
    for (const campo of ["ritmo", "agito", "alinhar", "luz", "rede"]) agora[campo] += (alvo[campo] - agora[campo]) * passo;
    const firme = dedo.id === null ? passo : 1 - Math.exp(-passou * 14);
    olhar.x += (mouse.x - olhar.x) * firme;
    olhar.y += (mouse.y - olhar.y) * firme;
    if (dedo.id === null) {
      dedo.giro += dedo.embalo * passou;
      dedo.embalo *= Math.exp(-passou * 1.6);
    }
    CAMADAS.forEach((_, i) => { if (!PRESAS.includes(i)) giros[i] += dedo.giro; });
    dedo.giro = 0;
    montagem = parado.matches ? 1 : Math.min(1, montagem + passou / 1.7);
    if (!parado.matches) fluxo += agora.ritmo * passou;
    if (!parado.matches) CAMADAS.forEach(([, , ritmo], i) => { giros[i] += ritmo * agora.ritmo * passou; });
    desenhar(parado.matches ? 0 : instante / 1000);
  }

  function pegar(id, { clientX: x, clientY: y }, quando) {
    Object.assign(dedo, { id, x, y, embalo: 0, quando, andou: 0 });
  }

  function levar({ clientX: x, clientY: y }, quando) {
    const giro = ((x - dedo.x) / innerWidth) * 3.5;
    const passou = Math.max(quando - dedo.quando, 1) / 1000;
    dedo.giro += giro;
    dedo.embalo += (Math.max(-6, Math.min(6, giro / passou)) - dedo.embalo) * 0.4;
    mouse.y = Math.max(-0.9, Math.min(0.9, mouse.y + ((y - dedo.y) / innerHeight) * 2.2));
    mouse.x = (x / innerWidth - 0.5) * 0.35;
    dedo.andou += Math.hypot(x - dedo.x, y - dedo.y);
    Object.assign(dedo, { x, y, quando });
  }

  function soltar(quando) {
    // Se parou antes de soltar, não há embalo.
    if (quando - dedo.quando > 80) dedo.embalo = 0;
    dedo.id = null;
    mouse.x = 0;
    mouse.y = 0;
  }

  // O holograma se inclina de leve na direção do mouse e gira se você o arrastar.
  const toque = document.getElementById("toque");
  toque?.addEventListener("pointerdown", (evento) => {
    if (evento.pointerType !== "mouse" || evento.button || parado.matches) return;
    toque.setPointerCapture(evento.pointerId);
    pegar("mouse", evento, evento.timeStamp);
  });
  addEventListener("pointermove", (evento) => {
    if (evento.pointerType !== "mouse" || parado.matches) return;
    if (dedo.id === "mouse") return void levar(evento, evento.timeStamp);
    mouse.x = (evento.clientX / innerWidth - 0.5) * 0.35;
    mouse.y = (evento.clientY / innerHeight - 0.5) * 0.35;
  });
  for (const nome of ["pointerup", "pointercancel"]) {
    addEventListener(nome, (evento) => { if (dedo.id === "mouse") soltar(evento.timeStamp); });
  }

  // Com o dedo, vale em qualquer lugar da tela, e rolar a conversa continua funcionando: por
  // isso "touch", que avisa até o fim, e não "pointer", que para quando a rolagem começa.
  const achar = (toques) => [...toques].find((um) => um.identifier === dedo.id);
  addEventListener("touchstart", (evento) => {
    // O item tocado pode sumir da tela e nunca avisar que o dedo saiu: confere os de agora.
    if (parado.matches || (dedo.id !== null && achar(evento.touches))) return;
    const [novo] = evento.changedTouches;
    pegar(novo.identifier, novo, evento.timeStamp);
  }, { passive: true });
  addEventListener("touchmove", (evento) => {
    const meu = achar(evento.changedTouches);
    if (meu) levar(meu, evento.timeStamp);
  }, { passive: true });
  for (const nome of ["touchend", "touchcancel"]) {
    addEventListener(nome, (evento) => { if (achar(evento.changedTouches)) soltar(evento.timeStamp); }, { passive: true });
  }
  requestAnimationFrame(quadro);

  return {
    mudar(nome) { alvo = ESTADOS[nome]; mudou = performance.now(); },
    vibrar(forca) {
      if (parado.matches) return;
      vibracao = Math.max(vibracao, Math.min(forca, 1));
      volume = Math.max(volume, Math.min(forca, 1));
    },
    mostrarContagem(parte) { resta = parte === null ? -1 : parte; },
    marcarMemoria(parte) { memoria = parte ?? -1; },
    /** Diz se o último gesto girou o holograma, e não foi só um toque. */
    arrastou: () => dedo.andou > 10,
  };
})();
