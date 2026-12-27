"use strict";

// O holograma. É feito de camadas independentes, de dentro para fora: um miolo denso,
// duas cascas de arcos, blocos soltos, uma régua, arcos longos e poeira. Cada camada
// gira no próprio eixo; o conjunto muda de cor, ritmo e forma conforme o estado.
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
  const parado = matchMedia("(prefers-reduced-motion: reduce)");
  const VOLTA = Math.PI * 2;

  // alinhar: 0 deixa cada camada no seu eixo; 1 vira todas de frente, como um alvo.
  const ESTADOS = {
    espera: { cor: [1, 0.55, 0.17], ritmo: 1, agito: 0.012, alinhar: 0, luz: 1.5 },
    pensando: { cor: [0.32, 0.66, 1], ritmo: 6, agito: 0.1, alinhar: 0, luz: 1.75 },
    ouvindo: { cor: [1, 0.9, 0.74], ritmo: 0.45, agito: 0.012, alinhar: 0, luz: 1.6 },
    falando: { cor: [1, 0.62, 0.25], ritmo: 1.6, agito: 0.045, alinhar: 0, luz: 1.7 },
    permissao: { cor: [1, 0.2, 0.13], ritmo: 0.7, agito: 0, alinhar: 1, luz: 1.5 },
    desligado: { cor: [0.5, 0.5, 0.52], ritmo: 0.15, agito: 0, alinhar: 0, luz: 0.55 },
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
  ];

  let alvo = ESTADOS.espera;
  const agora = { ...alvo, cor: [...alvo.cor], luz: 0 };
  const giros = CAMADAS.map((_, i) => i * 1.7);
  giros[7] = Math.PI / 2; // a contagem começa no alto, como em um relógio
  const mouse = { x: 0, y: 0 };
  const olhar = { x: 0, y: 0 };
  // Com o dedo, o holograma gira junto e, ao soltar, continua no embalo até parar.
  const dedo = { id: null, x: 0, y: 0, giro: 0, embalo: 0, quando: -1000 };
  let resta = -1;
  let vibracao = 0; // sobe com a voz e se acalma sozinha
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

  // 0. Miolo: uma nuvem densa com filamentos curtos.
  for (let i = 0; i < 640; i++) {
    const raio = 0.25 * sorte() ** 0.8;
    const ponto = naEsfera(raio, Math.asin(sorte(-1, 1)), sorte(0, VOLTA));
    por(formas.pontos, ponto, 0, sorte(0.25, 0.95), sorte(), sorte(1, 2.6));
    if (i % 3) continue;
    const longe = sorte(1.15, 1.9);
    por(formas.linhas, ponto, 0, sorte(0.1, 0.45), 0.5);
    por(formas.linhas, ponto.map((v) => v * longe), 0, 0.02, 0.5);
  }
  // Alguns pontos enormes e bem fracos formam o clarão do centro.
  for (const tamanho of [90, 170, 300]) por(formas.pontos, [0, 0, 0], 0, 0.075, 0.5, tamanho);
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
    por(formas.linhas, naEsfera(0.79, 0, angulo), 4, i % 20 ? 0.32 : 0.9, 0);
    por(formas.linhas, naEsfera(0.79, altura, angulo), 4, i % 20 ? 0.32 : 0.9, 0);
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
  // 7. Contagem da permissão: só aparece nesse estado e vai se apagando.
  for (let i = 0; i < 120; i++) {
    const inicio = (i / 120) * VOLTA;
    faixa(7, 0.93, 0, i % 10 ? 0.022 : 0.045, inicio, (VOLTA / 120) * 0.55, 0.9, (i + 0.5) / 120);
  }

  const VERTICES = `
    attribute vec3 posicao; attribute vec4 dados;
    uniform mat3 giros[8]; uniform vec2 centro, escala;
    uniform float tempo, agito, montagem, resta, ponto;
    varying float forca;
    void main() {
      int camada = int(dados.x + 0.5);
      vec3 p = posicao;
      p *= 1.0 + agito * (sin(p.y * 9.0 + tempo * 5.0) + sin(p.x * 7.0 - tempo * 3.7 + dados.z * 6.0)) * 0.5;
      p *= 1.0 + (1.0 - montagem) * (0.5 + dados.z * 2.2);
      p = giros[camada] * p;
      float perto = 2.7 / (2.7 - p.z);
      gl_Position = vec4(centro + p.xy * perto * escala, 0.0, 1.0);
      gl_PointSize = dados.w * ponto * perto;
      forca = dados.y * mix(0.16, 1.0, smoothstep(-0.8, 0.75, p.z)) * montagem;
      forca *= 0.86 + 0.14 * sin(tempo * (1.0 + dados.z * 3.0) + dados.z * 40.0);
      if (camada == 7) forca = resta < 0.0 ? 0.0 : dados.y * (dados.z < resta ? 0.95 : 0.1);
    }`;
  const CORES = `
    precision mediump float;
    uniform vec3 cor; uniform float luz, redondo;
    varying float forca;
    void main() {
      float f = forca * luz;
      if (redondo > 0.5) f *= smoothstep(0.5, 0.1, distance(gl_PointCoord, vec2(0.5)));
      // Onde a luz é mais forte, a cor clareia, como em uma projeção de verdade.
      gl_FragColor = vec4(mix(cor, vec3(1.0, 0.96, 0.9), f * f * 0.55) * f, 1.0);
    }`;

  // Sem placa de vídeo disponível, a tela funciona igual, só que sem o holograma.
  if (!gl) return { mudar() {}, mostrarContagem() {} };

  const dados = new Float32Array([...formas.faixas, ...formas.linhas, ...formas.pontos]);
  const quantos = Object.fromEntries(Object.entries(formas).map(([nome, lista]) => [nome, lista.length / 7]));
  const NOMES = ["giros", "centro", "escala", "tempo", "agito", "montagem", "resta", "ponto", "cor", "luz", "redondo"];
  let lugar = {};

  function preparar() {
    const programa = gl.createProgram();
    [[gl.VERTEX_SHADER, VERTICES], [gl.FRAGMENT_SHADER, CORES]].forEach(([tipo, texto]) => {
      const parte = gl.createShader(tipo);
      gl.shaderSource(parte, texto);
      gl.compileShader(parte);
      gl.attachShader(programa, parte);
    });
    gl.linkProgram(programa);
    gl.useProgram(programa);
    lugar = Object.fromEntries(NOMES.map((nome) => [nome, gl.getUniformLocation(programa, nome)]));
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, dados, gl.STATIC_DRAW);
    [["posicao", 3, 0], ["dados", 4, 12]].forEach(([nome, tamanho, salto]) => {
      const atributo = gl.getAttribLocation(programa, nome);
      gl.enableVertexAttribArray(atributo);
      gl.vertexAttribPointer(atributo, tamanho, gl.FLOAT, false, 28, salto);
    });
    // As luzes se somam: onde as linhas se cruzam, brilha mais.
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.clearColor(0.0235, 0.0235, 0.0314, 1);
  }
  preparar();
  // O Android pode apagar o desenho quando o aplicativo fica em segundo plano.
  tela.addEventListener("webglcontextlost", (evento) => evento.preventDefault());
  tela.addEventListener("webglcontextrestored", preparar);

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
    const nitidez = Math.min(devicePixelRatio || 1, nitidezMaxima);
    const [largura, altura] = [Math.round(tela.clientWidth * nitidez), Math.round(tela.clientHeight * nitidez)];
    if (tela.width !== largura || tela.height !== altura) {
      tela.width = largura;
      tela.height = altura;
      gl.viewport(0, 0, largura, altura);
      lugarAtual = null;
    }
    const area = palco.getBoundingClientRect();
    const destino = [area.left + area.width / 2, area.top + area.height / 2, Math.min(area.width, area.height) / 2];
    lugarAtual = lugarAtual ? lugarAtual.map((v, i) => v + (destino[i] - v) * passo) : destino;
  }

  function desenhar(tempo) {
    const matrizes = CAMADAS.flatMap(([x, z], i) => matriz(
      giros[i],
      x + (Math.PI / 2 - x) * agora.alinhar + olhar.y * (1 - agora.alinhar),
      z * (1 - agora.alinhar) + olhar.x * (1 - agora.alinhar),
    ));
    const [x, y, raio] = lugarAtual;
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniformMatrix3fv(lugar.giros, false, matrizes);
    gl.uniform2f(lugar.centro, (x / innerWidth) * 2 - 1, 1 - (y / innerHeight) * 2);
    gl.uniform2f(lugar.escala, (raio * 2) / innerWidth, (raio * 2) / innerHeight);
    gl.uniform1f(lugar.tempo, tempo);
    gl.uniform1f(lugar.agito, agora.agito + vibracao * 0.12);
    gl.uniform1f(lugar.montagem, montagem);
    gl.uniform1f(lugar.resta, resta);
    gl.uniform1f(lugar.ponto, (tela.width / tela.clientWidth) * Math.max(0.7, raio / 260));
    gl.uniform3fv(lugar.cor, agora.cor);
    gl.uniform1f(lugar.luz, agora.luz + vibracao * 0.35);
    gl.uniform1f(lugar.redondo, 0);
    gl.drawArrays(gl.TRIANGLES, 0, quantos.faixas);
    gl.drawArrays(gl.LINES, quantos.faixas, quantos.linhas);
    gl.uniform1f(lugar.redondo, 1);
    gl.drawArrays(gl.POINTS, quantos.faixas + quantos.linhas, quantos.pontos);
  }

  function quadro(instante) {
    let espera = alvo === ESTADOS.espera && instante - mudou > 2500 ? 50 : 30;
    if (instante - dedo.quando < 1000 || Math.abs(dedo.embalo) > 0.05) espera = 16;
    if (!rapido) espera *= 2.5;
    if (!document.hasFocus()) espera = Math.max(espera, 110);
    if (parado.matches) espera = 1000;
    // Só pede o próximo quadro quando precisa, para o processador poder descansar.
    setTimeout(() => requestAnimationFrame(quadro), espera - 8);
    if (document.hidden || !tela.clientWidth || !palco.clientWidth || gl.isContextLost()) return;
    const passou = Math.min((instante - ultimo) / 1000, 0.12);
    ultimo = instante;
    const passo = parado.matches ? 1 : 1 - Math.exp(-passou * 3.2);
    medir(passo);
    vibracao *= Math.exp(-passou * 5);
    agora.cor = agora.cor.map((v, i) => v + (alvo.cor[i] - v) * passo);
    for (const campo of ["ritmo", "agito", "alinhar", "luz"]) agora[campo] += (alvo[campo] - agora[campo]) * passo;
    const firme = dedo.id === null ? passo : 1 - Math.exp(-passou * 14);
    olhar.x += (mouse.x - olhar.x) * firme;
    olhar.y += (mouse.y - olhar.y) * firme;
    if (dedo.id === null) {
      dedo.giro += dedo.embalo * passou;
      dedo.embalo *= Math.exp(-passou * 1.6);
    }
    // A última camada é a contagem da permissão, que não pode sair do lugar.
    for (let i = 0; i < 7; i++) giros[i] += dedo.giro;
    dedo.giro = 0;
    montagem += (1 - montagem) * (parado.matches ? 1 : 1 - Math.exp(-passou * 2.4));
    if (!parado.matches) CAMADAS.forEach(([, , ritmo], i) => { giros[i] += ritmo * agora.ritmo * passou; });
    desenhar(parado.matches ? 0 : instante / 1000);
  }

  // O holograma se inclina de leve na direção do mouse.
  addEventListener("pointermove", (evento) => {
    if (evento.pointerType !== "mouse" || parado.matches) return;
    mouse.x = (evento.clientX / innerWidth - 0.5) * 0.35;
    mouse.y = (evento.clientY / innerHeight - 0.5) * 0.35;
  });

  // Vale para qualquer lugar da tela, e rolar a conversa continua funcionando: por isso
  // "touch", que avisa até o fim, e não "pointer", que para quando a rolagem começa.
  const achar = (toques) => [...toques].find((um) => um.identifier === dedo.id);
  addEventListener("touchstart", (evento) => {
    // O item tocado pode sumir da tela e nunca avisar que o dedo saiu: confere os de agora.
    if (parado.matches || (dedo.id !== null && achar(evento.touches))) return;
    const toque = evento.changedTouches[0];
    Object.assign(dedo, { id: toque.identifier, x: toque.clientX, y: toque.clientY, embalo: 0, quando: evento.timeStamp });
  }, { passive: true });
  addEventListener("touchmove", (evento) => {
    const toque = achar(evento.changedTouches);
    if (!toque) return;
    const giro = ((toque.clientX - dedo.x) / innerWidth) * 3.5;
    const passou = Math.max(evento.timeStamp - dedo.quando, 1) / 1000;
    dedo.giro += giro;
    dedo.embalo += (Math.max(-6, Math.min(6, giro / passou)) - dedo.embalo) * 0.4;
    mouse.y = Math.max(-0.9, Math.min(0.9, mouse.y + ((toque.clientY - dedo.y) / innerHeight) * 2.2));
    mouse.x = (toque.clientX / innerWidth - 0.5) * 0.35;
    Object.assign(dedo, { x: toque.clientX, y: toque.clientY, quando: evento.timeStamp });
  }, { passive: true });
  const soltar = (evento) => {
    if (!achar(evento.changedTouches)) return;
    // Se o dedo parou antes de soltar, não há embalo.
    if (evento.timeStamp - dedo.quando > 80) dedo.embalo = 0;
    dedo.id = null;
    mouse.x = 0;
    mouse.y = 0;
  };
  addEventListener("touchend", soltar, { passive: true });
  addEventListener("touchcancel", soltar, { passive: true });
  requestAnimationFrame(quadro);

  return {
    mudar(nome) { alvo = ESTADOS[nome]; mudou = performance.now(); },
    vibrar(forca) { if (!parado.matches) vibracao = Math.max(vibracao, Math.min(forca, 1)); },
    mostrarContagem(parte) { resta = parte === null ? -1 : parte; },
  };
})();
