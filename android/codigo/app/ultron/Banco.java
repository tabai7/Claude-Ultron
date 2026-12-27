package app.ultron;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Set;

/**
 * A cópia das tarefas que fica no celular e a fila do que mudou longe do notebook. Quem
 * entende as tarefas é cerebro.js; aqui elas só são guardadas e trocadas.
 *
 * Cada gravação aumenta a versão. Assim, a página percebe se o notebook trocou a cópia
 * enquanto ela fazia uma mudança, e refaz a mudança na cópia nova.
 */
class Banco {
    private static SharedPreferences dados(Context contexto) {
        return contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE);
    }

    static synchronized String ler(Context contexto) {
        try {
            return aberto(contexto).put("versao", dados(contexto).getInt("versao_banco", 0)).toString();
        } catch (JSONException impossivel) {
            throw new IllegalStateException(impossivel);
        }
    }

    static synchronized boolean guardar(Context contexto, int versao, String novo) {
        if (versao != dados(contexto).getInt("versao_banco", 0)) return false;
        // "commit" espera o arquivo ser salvo: uma tarefa não pode se perder.
        return dados(contexto).edit().putString("banco", novo).putInt("versao_banco", versao + 1).commit();
    }

    /** O começo da fila, para entregar ao notebook. */
    static synchronized JSONArray fila(Context contexto, int maximo) throws JSONException {
        JSONArray inteira = aberto(contexto).optJSONArray("fila");
        JSONArray parte = new JSONArray();
        for (int i = 0; inteira != null && i < Math.min(maximo, inteira.length()); i++) parte.put(inteira.get(i));
        return parte;
    }

    /** Troca a cópia pela do notebook e tira da fila o que ele já recebeu. */
    static synchronized void receber(Context contexto, JSONObject espelho, Set<String> recebidas)
            throws JSONException {
        JSONObject banco = aberto(contexto);
        JSONArray fila = banco.optJSONArray("fila");
        JSONArray resta = new JSONArray();
        for (int i = 0; fila != null && i < fila.length(); i++) {
            if (!recebidas.contains(fila.getJSONObject(i).getString("codigo"))) resta.put(fila.get(i));
        }
        banco.put("espelho", espelho).put("fila", resta);
        guardar(contexto, dados(contexto).getInt("versao_banco", 0), banco.toString());
    }

    private static JSONObject aberto(Context contexto) throws JSONException {
        return new JSONObject(dados(contexto).getString("banco", "{}"));
    }
}
