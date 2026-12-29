"use strict";

// O painel "Sem limites" do aplicativo: o que o celular faz além do comum. Tudo começa
// desligado, e cada item diz o que custa. No notebook, ele não aparece.
const limites = (() => {
  const app = window.Aparelho?.limites ? window.Aparelho : null;
  let retrato = "";

  async function copiarChave() {
    painel.close(); // o pedido de permissão aparece no lugar dele
    try {
      const { chave } = await chamar("/api/chave", { app: true });
      if (!chave) return contar("Certo. A chave não foi copiada.");
      return contar(app.guardarChave(chave)
        ? "Pronto. Agora eu converso com você mesmo sem o notebook."
        : "O Android não conseguiu guardar a chave.");
    } catch (erro) {
      return contar(erro instanceof TypeError ? "Não consegui falar com o notebook." : erro.message);
    }
  }

  function digitarChave(item) {
    const campo = document.createElement("input");
    campo.type = "password";
    campo.autocomplete = "off";
    campo.placeholder = "Cole aqui a chave do Gemini";
    campo.setAttribute("aria-label", "Chave do Gemini");
    item.append(campo);
    return () => {
      if (app.guardarChave(campo.value)) return mostrar(true);
      campo.value = "";
      campo.placeholder = "Isto não parece uma chave";
      return campo.focus();
    };
  }

  /** O que o Android só libera em uma tela dele. Para desligar, é na mesma tela. */
  function acessos(agora) {
    const abrir = (qual) => () => { painel.close(); app.liberar(qual); };
    const acesso = (qual, titulo, ligado, desligado) => ({
      titulo, texto: agora[qual] ? `Liberado. ${ligado}` : desligado, botao: agora[qual] ? "Mudar" : "Liberar", fazer: abrir(qual),
    });
    const lista = [
      acesso("som", "Volume e Não perturbe", "Exemplo: celular no silencioso",
        "O volume já funciona. Isto permite também o silencioso e o Não perturbe."),
      acesso("tela", "Brilho e tela", "Exemplo: brilho do celular em 40",
        "Mudar o brilho, girar a tela e escolher quando ela apaga."),
      acesso("fotos", "Suas fotos", "Exemplo: o que tem na minha última foto?",
        "Eu pego a foto, e ela só vai para o Gemini se você tocar em enviar."),
    ];
    const mensagens = {
      falta: ["Um aplicativo pequeno e sem internet lê as notificações do WhatsApp e dos outros. O texto fica só neste celular.",
        "Instalar", () => { painel.close(); app.instalarMensagens(); }],
      instalado: ["Instalado. Falta permitir o Ultron Mensagens na tela do Android.", "Liberar", abrir("mensagens")],
      ligado: ["Liberado. Exemplo: mensagens da Ana", "Mudar", abrir("mensagens")],
    }[agora.mensagens];
    // Ele vem do notebook: sem ele, não há de onde baixar.
    if (!SOZINHO || agora.mensagens !== "falta") lista.push({ titulo: "Mensagens dos aplicativos", texto: mensagens[0], botao: mensagens[1], fazer: mensagens[2] });
    return lista;
  }

  function linhas(agora) {
    const lista = [
      {
        titulo: "Avisos em segundos",
        texto: agora.ligacao
          ? "Ligado. O celular espera pelas novidades do notebook."
          : "O celular fica ligado ao notebook. Gasta um pouco mais de bateria e mostra um aviso fixo.",
        botao: agora.ligacao ? "Desligar" : "Ligar",
        fazer: () => app.ligarLigacao(!agora.ligacao),
      },
      {
        titulo: "Chegada em casa",
        texto: agora.casa
          ? (agora.casaPermitida ? "Ligado pela localização, mesmo com o notebook desligado." : "Falta permitir a localização o tempo todo.")
          : "Usa a localização, que fica só neste celular. Toque quando estiver em casa.",
        botao: agora.casa ? "Esquecer" : "Estou em casa",
        fazer: () => { if (agora.casa) app.esquecerCasa(); else { painel.close(); app.marcarCasa(); } },
      },
      {
        titulo: "Conversar sem o notebook",
        texto: agora.chave
          ? "Ligado. A chave do Gemini está protegida pelo Android."
          : "Guarda a chave do Gemini neste celular, protegida pelo Android.",
        botao: agora.chave ? "Apagar a chave" : (SOZINHO ? "Guardar" : "Copiar do notebook"),
        digitar: SOZINHO && !agora.chave,
        fazer: () => (agora.chave ? app.apagarChave() : copiarChave()),
      },
    ];
    // Uma versão antiga do aplicativo ainda não sabe fazer estes.
    if (agora.mensagens) lista.push(...acessos(agora));
    if ((agora.ligacao || agora.casa) && !agora.bateria) {
      lista.push({
        titulo: "Não ser fechado pelo Android",
        texto: "Para economizar bateria, o Android pode fechar o Ultron e atrasar os avisos.",
        botao: "Permitir",
        fazer: () => app.liberarBateria(),
      });
    }
    return lista;
  }

  function mostrar(sempre = false) {
    const novo = app.limites();
    // Sem mudanças, não refaz a lista: você pode estar colando a chave.
    if (novo === retrato && !sempre) return;
    retrato = novo;
    $("lista-limites").replaceChildren(...linhas(JSON.parse(novo)).map((linha) => {
      const item = document.createElement("li");
      const titulo = document.createElement("strong");
      titulo.textContent = linha.titulo;
      const texto = document.createElement("p");
      texto.textContent = linha.texto;
      const botao = document.createElement("button");
      botao.className = "principal";
      botao.textContent = linha.botao;
      item.append(titulo, texto);
      const guardar = linha.digitar ? digitarChave(item) : null;
      botao.onclick = guardar || (() => { linha.fazer(); setTimeout(mostrar, 300); });
      item.append(botao);
      return item;
    }));
  }

  const painel = $("limites");
  if (app) {
    $("abrir-limites").hidden = false;
    $("abrir-limites").onclick = () => { mostrar(true); painel.showModal(); };
    $("fechar-limites").onclick = () => painel.close();
    // Você pode mudar algo nas telas do Android e voltar.
    setInterval(() => { if (painel.open && !document.hidden) mostrar(); }, 1000);
  }
  return { mostrar };
})();
