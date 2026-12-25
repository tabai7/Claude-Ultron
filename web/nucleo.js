"use strict";

// O núcleo: uma esfera de pontos ligados, desenhada na tela a cada instante.
// A cor e o ritmo mostram o estado do assistente. No anel de fora, cada traço
// comprido é uma tarefa pendente. Para poupar o notebook, desenha poucos quadros por
// segundo em espera, menos ainda sem foco, e nenhum com a janela escondida.
const nucleo = (() => {
  const tela = document.getElementById("nucleo");
  const ctx = tela.getContext("2d");
  const parado = matchMedia("(prefers-reduced-motion: reduce)");
  const VOLTA = Math.PI * 2;

  // cor, velocidade do giro, agitação da superfície e tamanho
  const ESTADOS = {
    espera: { cor: [118, 205, 255], giro: 0.16, agito: 0.035, raio: 1 },
    pensando: { cor: [255, 186, 92], giro: 1.1, agito: 0.13, raio: 1.05 },
    falando: { cor: [168, 226, 255], giro: 0.3, agito: 0.09, raio: 1.03 },
    permissao: { cor: [255, 84, 76], giro: 0.05, agito: 0.015, raio: 0.86 },
    desligado: { cor: [104, 118, 136], giro: 0.02, agito: 0, raio: 0.9 },
  };
  const COR_TAREFA = { ATRASADA: "255,84,76", HOJE: "255,186,92", "": "118,205,255" };

  let alvo = ESTADOS.espera;
  const agora = { cor: [...alvo.cor], giro: alvo.giro, agito: alvo.agito, raio: 0 };
  let tarefas = [];
  let resta = null;
  let angulo = 0;
  let ultimo = 0;
  let mudou = performance.now();
  let lado = 0;

  // Espalha pontos por igual em uma esfera (espiral de Fibonacci).
  function esfera(quantidade) {
    return Array.from({ length: quantidade }, (_, i) => {
      const y = 1 - (2 * (i + 0.5)) / quantidade;
      const raio = Math.sqrt(1 - y * y);
      const giro = i * Math.PI * (3 - Math.sqrt(5));
      return [Math.cos(giro) * raio, y, Math.sin(giro) * raio];
    });
  }

  // Liga cada ponto aos três vizinhos mais próximos.
  function ligar(pontos) {
    const ligacoes = new Map();
    pontos.forEach((a, i) => {
      pontos
        .map((b, j) => [(a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2, j])
        .sort((x, y) => x[0] - y[0])
        .slice(1, 4)
        .forEach(([, j]) => ligacoes.set(Math.min(i, j) * 1000 + Math.max(i, j), [i, j]));
    });
    return [...ligacoes.values()];
  }

  const casca = esfera(230);
  const teia = ligar(casca);
  const miolo = esfera(50);
  const teiaMiolo = ligar(miolo);

  const tom = (forca) => `rgba(${agora.cor.map(Math.round)},${forca})`;

  function projetar(pontos, raio, giro, inclinacao, tempo, agito) {
    const [sg, cg, si, ci] = [Math.sin(giro), Math.cos(giro), Math.sin(inclinacao), Math.cos(inclinacao)];
    return pontos.map(([x, y, z]) => {
      const onda = 1 + agito * (Math.sin(5 * y + tempo * 3) + Math.sin(4 * x - tempo * 2.2));
      const x1 = x * cg + z * sg;
      const z1 = z * cg - x * sg;
      const r = raio * onda;
      return [x1 * r, (y * ci - z1 * si) * r, y * si + z1 * ci];
    });
  }

  // Junta as linhas em 4 grupos, do fundo para a frente, cada um mais claro.
  // Desenhar por grupo custa bem menos do que desenhar linha por linha.
  function desenharTeia(pontos, ligacoes, forca) {
    const grupos = [new Path2D(), new Path2D(), new Path2D(), new Path2D()];
    for (const [i, j] of ligacoes) {
      const [a, b] = [pontos[i], pontos[j]];
      const grupo = grupos[Math.max(0, Math.min(3, Math.floor(a[2] + b[2] + 2)))];
      grupo.moveTo(a[0], a[1]);
      grupo.lineTo(b[0], b[1]);
      grupo.rect(a[0] - 0.6, a[1] - 0.6, 1.2, 1.2);
    }
    grupos.forEach((grupo, i) => {
      ctx.strokeStyle = tom(forca * (0.1 + i * 0.2));
      ctx.stroke(grupo);
    });
  }

  function desenharAneis(raio) {
    // Os 60 traços marcam os segundos; em uma permissão, viram a contagem.
    const segundo = new Date().getSeconds();
    const tracos = { fraco: new Path2D(), medio: new Path2D(), aceso: new Path2D() };
    for (let i = 0; i < 60; i++) {
      const aceso = resta === null ? i === segundo : i / 60 < resta;
      const direcao = (i / 60) * VOLTA - Math.PI / 2;
      const dentro = raio * (i % 5 ? 0.975 : 0.955);
      const traco = tracos[aceso ? "aceso" : i % 5 ? "fraco" : "medio"];
      traco.moveTo(Math.cos(direcao) * dentro, Math.sin(direcao) * dentro);
      traco.lineTo(Math.cos(direcao) * raio, Math.sin(direcao) * raio);
    }
    ctx.lineWidth = 1;
    ctx.strokeStyle = tom(0.22);
    ctx.stroke(tracos.fraco);
    ctx.strokeStyle = tom(0.45);
    ctx.stroke(tracos.medio);
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = tom(1);
    ctx.stroke(tracos.aceso);
    // Uma fatia do anel para cada tarefa pendente.
    const total = Math.max(tarefas.length, 1);
    const folga = total > 1 ? Math.min(0.06, (VOLTA / total) * 0.3) : 0;
    for (let i = 0; i < total; i++) {
      const inicio = (i / total) * VOLTA - Math.PI / 2 + folga / 2;
      ctx.beginPath();
      ctx.arc(0, 0, raio * 0.885, inicio, inicio + VOLTA / total - folga);
      const situacao = tarefas[i];
      ctx.strokeStyle = situacao === undefined ? tom(0.16) : `rgba(${COR_TAREFA[situacao]},${situacao ? 0.95 : 0.5})`;
      ctx.lineWidth = situacao ? 4 : 2;
      ctx.stroke();
    }
    ctx.lineWidth = 1;
    // Duas órbitas inclinadas, com uma abertura que gira.
    [[0.77, 0.24, 0.5], [0.8, 0.3, -0.75]].forEach(([tamanho, achatado, inclinado], i) => {
      const inicio = angulo * (i ? -1.4 : 1.1);
      ctx.beginPath();
      ctx.ellipse(0, 0, raio * tamanho, raio * achatado, inclinado, inicio, inicio + VOLTA * 0.72);
      ctx.strokeStyle = tom(0.32);
      ctx.stroke();
    });
  }

  function desenhar(tempo) {
    const raio = lado / 2 - 4;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, tela.width, tela.height);
    const escala = Math.min(tela.width, tela.height) / lado;
    ctx.setTransform(escala, 0, 0, escala, tela.width / 2, tela.height / 2);

    const brilho = ctx.createRadialGradient(0, 0, 0, 0, 0, raio * 0.85);
    brilho.addColorStop(0, tom(0.5));
    brilho.addColorStop(0.22, tom(0.16));
    brilho.addColorStop(1, tom(0));
    ctx.fillStyle = brilho;
    ctx.fillRect(-raio, -raio, raio * 2, raio * 2);

    desenharAneis(raio);
    const tamanho = raio * 0.6 * agora.raio;
    const fora = projetar(casca, tamanho, angulo, 0.42, tempo, agora.agito);
    const dentro = projetar(miolo, tamanho * 0.42, -angulo * 1.7, -0.3, tempo, agora.agito * 1.6);
    desenharTeia(dentro, teiaMiolo, 1.5);
    desenharTeia(fora, teia, 1);
  }

  function quadro(instante) {
    let intervalo = alvo === ESTADOS.espera && instante - mudou > 1500 ? 62 : 31;
    if (!document.hasFocus()) intervalo = 120;
    if (parado.matches) intervalo = 1000;
    // Espera antes de pedir o próximo quadro: pedir sempre, mesmo sem desenhar,
    // já manteria o processador acordado.
    setTimeout(() => requestAnimationFrame(quadro), intervalo - 8);
    if (document.hidden || !lado) return;
    const passou = Math.min((instante - ultimo) / 1000, 0.15);
    ultimo = instante;
    const passo = parado.matches ? 1 : 1 - Math.exp(-passou * 4);
    agora.cor = agora.cor.map((valor, i) => valor + (alvo.cor[i] - valor) * passo);
    for (const campo of ["giro", "agito", "raio"]) agora[campo] += (alvo[campo] - agora[campo]) * passo;
    if (!parado.matches) angulo += agora.giro * passou;
    desenhar(parado.matches ? 0 : instante / 1000);
  }

  new ResizeObserver(([medida]) => {
    lado = Math.min(medida.contentRect.width, medida.contentRect.height);
    const nitidez = Math.min(devicePixelRatio || 1, 1.5);
    tela.width = medida.contentRect.width * nitidez;
    tela.height = medida.contentRect.height * nitidez;
    ultimo = 0;
  }).observe(tela);
  requestAnimationFrame(quadro);

  return {
    mudar(nome) { alvo = ESTADOS[nome]; mudou = performance.now(); },
    mostrarTarefas(situacoes) { tarefas = situacoes; },
    mostrarContagem(parte) { resta = parte; },
  };
})();
