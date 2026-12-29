"use strict";

// Os anéis em volta do holograma e os fios que saem dele. Cada um mostra algo de verdade:
// o de fora é o seu dia, com o meio-dia no alto e a meia-noite embaixo; os arcos ao lado
// são a memória, a bateria e o disco do notebook.
const aneis = (() => {
  const desenho = document.getElementById("aneis");
  const palco = document.getElementById("palco");
  const DIA = 92; // raio, em centésimos da metade do palco
  const MEDIDAS = 101;
  const MEIO_ARCO = 12; // graus
  const LUGARES = [-31, 0, 31]; // onde fica cada medida, em graus

  const criar = (nome, dados, texto) => {
    const forma = document.createElementNS("http://www.w3.org/2000/svg", nome);
    Object.entries(dados).forEach(([campo, valor]) => forma.setAttribute(campo, valor));
    if (texto) forma.textContent = texto;
    return forma;
  };
  const ponto = (raio, graus) => {
    const angulo = (graus * Math.PI) / 180;
    return [Math.cos(angulo) * raio, Math.sin(angulo) * raio].map((um) => um.toFixed(2)).join(" ");
  };
  const arco = (raio, de, ate) => `M${ponto(raio, de)}A${raio} ${raio} 0 ${ate - de > 180 ? 1 : 0} 1 ${ponto(raio, ate)}`;
  const naHora = (hora) => hora * 15 + 90;

  // As marcas não mudam: uma a cada quinze minutos, maior nas horas.
  const marcas = criar("g", { class: "marcas" });
  marcas.append(
    criar("circle", { r: DIA, pathLength: 960, "stroke-dasharray": "1 9", "stroke-dashoffset": 0.5, "stroke-width": 1.4 }),
    criar("circle", { r: DIA - 0.8, pathLength: 960, "stroke-dasharray": "1.4 38.6", "stroke-dashoffset": 0.7, "stroke-width": 3 }),
    ...[0, 6, 12, 18].map((hora) => {
      const [x, y] = ponto(DIA - 8, naHora(hora)).split(" ");
      return criar("text", { x, y }, String(hora));
    }),
  );
  const passado = criar("path", { class: "passado" });
  const marcados = criar("g", { class: "marcados" });
  const agora = criar("g", { class: "agora" });
  agora.append(criar("path", { d: `M0 ${-DIA + 4}V${-DIA - 4}` }));
  const relogio = criar("text", { class: "hora" });
  const dia = criar("g", { class: "dia" });
  dia.append(marcas, passado, marcados, agora, relogio);
  const medidas = criar("g", { class: "medidas" });
  desenho.append(dia, medidas);

  /** Anda com o ponteiro do agora, uma vez por minuto. */
  function andar(data) {
    const graus = naHora(data.getHours() + data.getMinutes() / 60);
    passado.setAttribute("d", arco(DIA, 90, Math.max(graus, 90.1)));
    agora.setAttribute("transform", `rotate(${graus + 90})`);
    const [x, y] = ponto(DIA - 17, graus).split(" ");
    relogio.setAttribute("x", x);
    relogio.setAttribute("y", y);
    relogio.textContent = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  }

  /** Põe no anel o que tem hora marcada para hoje. */
  function marcar(horas) {
    const retrato = JSON.stringify(horas);
    if (marcados.dataset.retrato === retrato) return;
    marcados.dataset.retrato = retrato;
    marcados.replaceChildren(...horas.map(({ numero, hora, minuto, situacao }) => {
      const [x, y] = ponto(DIA, naHora(hora + minuto / 60)).split(" ");
      return criar("circle", { cx: x, cy: y, r: 2, class: situacao, "data-numero": numero });
    }));
  }

  function acender(numero, aceso) {
    marcados.querySelector(`[data-numero="${numero}"]`)?.classList.toggle("aceso", aceso);
  }

  /** Desenha os arcos de "valores", de 0 a 100. */
  function medir(valores) {
    medidas.replaceChildren(...valores.flatMap(({ valor, alerta }, i) => {
      const caminho = arco(MEDIDAS, LUGARES[i] - MEIO_ARCO, LUGARES[i] + MEIO_ARCO);
      return [
        criar("path", { d: caminho, class: "trilho" }),
        criar("path", { d: caminho, class: alerta ? "ALERTA" : "", pathLength: 100, "stroke-dasharray": `${valor} 200` }),
      ];
    }));
  }

  // As letras têm o mesmo tamanho em qualquer tela, por maior que seja o anel.
  new ResizeObserver(() => {
    if (palco.clientWidth) desenho.style.setProperty("--unidade", 200 / palco.clientWidth);
  }).observe(palco);

  return { andar, marcar, acender, medir, criar };
})();
