"""Abre o Ultron com um Gemini de mentira, que obedece a pedidos ao celular.

Só o teste do aplicativo usa este arquivo. "celular timer 5" vira a ordem que o Gemini
de verdade daria; qualquer outra mensagem segue o caminho normal. A bateria também é de
mentira: está fraca enquanto existir o arquivo "bateria_fraca".
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# Só funciona depois da linha acima, que mostra onde eles estão.
import conversa
import ferramentas
import notebook
import tela

original = conversa.Conversa.enviar


def enviar(self, banco, mensagem, avisar, perguntar, voz, foto, celular):
    nome, _, resto = mensagem.partition(" ")
    if nome != "celular" or celular is None:
        yield from original(
            self, banco, mensagem, avisar, perguntar, voz, foto, celular
        )
        return
    acao, _, valor = resto.partition(" ")
    lista = ferramentas.criar_ferramentas(banco, avisar, perguntar, celular=celular)
    usar = next(uma for uma in lista if uma.__name__ == "usar_celular")
    usar(acao, valor, "teste")
    yield "Certo."


ler_pagina = tela.Atendente.do_GET


def do_GET(self):
    # Anota os arquivos baixados, para o teste conferir se o celular usa os que já tem.
    if not self.path.startswith("/api/"):
        with Path("baixados.txt").open("a", encoding="utf-8") as lista:
            lista.write(f"{self.path}\n")
    ler_pagina(self)


conversa.Conversa.enviar = enviar
tela.Atendente.do_GET = do_GET
notebook.bateria = lambda: (15, not Path("bateria_fraca").exists())
tela.main()
