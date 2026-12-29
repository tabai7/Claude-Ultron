package app.ultron;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.UUID;

import javax.net.ssl.HttpsURLConnection;

/** Entrega ao notebook o que mudou no celular e recebe dele a cópia nova e os avisos. */
class Notebook {
    private static final int ESPERA = 6000;
    private static final int POR_ENTREGA = 200;
    static final int TAMANHO_MAXIMO = 8_000_000;

    /** A ligação que está esperando uma novidade, para poder soltá-la se a rede mudar. */
    private static volatile HttpsURLConnection esperando;

    static SharedPreferences dados(Context contexto) {
        return contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE);
    }

    static boolean conhecido(Context contexto) {
        return dados(contexto).contains("identidade") && dados(contexto).contains("senha");
    }

    static Set<String> enderecos(Context contexto) {
        Set<String> todos = new LinkedHashSet<>();
        todos.add(dados(contexto).getString("endereco", ""));
        todos.addAll(dados(contexto).getStringSet("enderecos", Collections.emptySet()));
        todos.remove("");
        return todos;
    }

    static boolean noWifi(Context contexto) {
        ConnectivityManager redes = contexto.getSystemService(ConnectivityManager.class);
        NetworkCapabilities atual = redes.getNetworkCapabilities(redes.getActiveNetwork());
        return atual != null && atual.hasTransport(NetworkCapabilities.TRANSPORT_WIFI);
    }

    /**
     * Devolve false se o notebook não responder neste endereço. "segundos" é quanto ele
     * pode segurar a resposta, até ter uma novidade.
     */
    static boolean sincronizar(Context contexto, String endereco, int segundos) {
        try {
            JSONArray fila = Banco.fila(contexto, POR_ENTREGA);
            while (fila.length() > 0) {
                if (!trocar(contexto, endereco, fila, 0)) return false;
                fila = Banco.fila(contexto, POR_ENTREGA);
                segundos = 0;
            }
            return trocar(contexto, endereco, fila, segundos);
        } catch (IOException | GeneralSecurityException | JSONException semResposta) {
            // Só o tipo do problema: o registro do Android não deve guardar endereços.
            Log.i("app.ultron", "sem resposta do notebook: " + semResposta.getClass().getSimpleName());
            return false;
        }
    }

    static boolean temEntrega(Context contexto) {
        try {
            return Banco.fila(contexto, 1).length() > 0;
        } catch (JSONException erro) {
            return true;
        }
    }

    static void soltar() {
        HttpsURLConnection atual = esperando;
        if (atual != null) atual.disconnect();
    }

    private static boolean trocar(Context contexto, String endereco, JSONArray fila, int segundos)
            throws IOException, GeneralSecurityException, JSONException {
        SharedPreferences dados = dados(contexto);
        // Com mudanças a entregar, a cópia daqui já é outra: pede a do notebook inteira.
        String marca = fila.length() > 0 ? "" : dados.getString("marca", "");
        JSONObject pedido = new JSONObject().put("mudancas", fila).put("marca", marca).put("espera", segundos);
        HttpsURLConnection conexao = conexao(contexto, endereco, "/api/sincronizar");
        try {
            if (segundos > 0) esperando = conexao;
            conexao.setReadTimeout(ESPERA + segundos * 1000);
            try (OutputStream saida = conexao.getOutputStream()) {
                saida.write(pedido.toString().getBytes(StandardCharsets.UTF_8));
            }
            if (conexao.getResponseCode() != 200) return false;
            JSONObject resposta;
            try (InputStream entrada = conexao.getInputStream()) {
                resposta = new JSONObject(ler(entrada));
            }
            // O celular pode ter sido desligado do notebook enquanto isso.
            if (!conhecido(contexto)) return false;
            dados.edit().putLong("perguntou_em", System.currentTimeMillis()).apply();
            if (resposta.optBoolean("igual")) return true;
            Set<String> recebidas = new HashSet<>();
            JSONArray lista = resposta.getJSONArray("recebidas");
            for (int i = 0; i < lista.length(); i++) recebidas.add(lista.getString(i));
            Banco.receber(contexto, resposta.getJSONObject("espelho"), recebidas);
            Lembretes.agendar(contexto, resposta.getJSONArray("lembretes").toString());
            dados.edit().putString("marca", resposta.getString("marca"))
                    .putString("em_casa", resposta.getJSONArray("em_casa").toString()).apply();
            return true;
        } finally {
            if (segundos > 0) esperando = null;
            conexao.disconnect();
        }
    }

    /** Uma conexão com o notebook, com a identidade dele conferida e a sua senha. */
    static HttpsURLConnection conexao(Context contexto, String endereco, String caminho)
            throws IOException, GeneralSecurityException {
        SharedPreferences dados = dados(contexto);
        HttpsURLConnection conexao = (HttpsURLConnection) new URL(
                "https://" + endereco + ":" + Principal.PORTA + caminho).openConnection();
        conexao.setSSLSocketFactory(Caminhos.seguranca(dados.getString("identidade", "")).getSocketFactory());
        // O nome não importa: quem prova que é o notebook é a identidade.
        conexao.setHostnameVerifier((nome, sessao) -> true);
        conexao.setConnectTimeout(ESPERA);
        conexao.setReadTimeout(ESPERA);
        conexao.setRequestProperty("X-Acesso", Uri.encode(dados.getString("senha", "")));
        conexao.setRequestProperty("Content-Type", "application/json");
        conexao.setDoOutput(true);
        return conexao;
    }

    /** Envia um comando, por qualquer caminho que funcione. Devolve false se nenhum serviu. */
    static boolean mandar(Context contexto, String comando) {
        if (!conhecido(contexto)) return false;
        // Com o mesmo código, o notebook não faz duas vezes o que chegou por dois caminhos.
        String envio = UUID.randomUUID().toString();
        for (String um : enderecos(contexto)) {
            HttpsURLConnection conexao = null;
            try {
                JSONObject pedido = new JSONObject().put("texto", comando).put("envio", envio).put("origem", envio);
                conexao = conexao(contexto, um, "/api/mensagem");
                try (OutputStream saida = conexao.getOutputStream()) {
                    saida.write(pedido.toString().getBytes(StandardCharsets.UTF_8));
                }
                if (conexao.getResponseCode() == 200) return true;
            } catch (IOException | GeneralSecurityException | JSONException semResposta) {
                // Tenta o próximo endereço.
            } finally {
                if (conexao != null) conexao.disconnect();
            }
        }
        return false;
    }

    static String ler(InputStream resposta) throws IOException {
        ByteArrayOutputStream tudo = new ByteArrayOutputStream();
        byte[] parte = new byte[8192];
        for (int lidos; (lidos = resposta.read(parte)) > 0; ) {
            tudo.write(parte, 0, lidos);
            if (tudo.size() > TAMANHO_MAXIMO) throw new IOException("Resposta grande demais.");
        }
        return tudo.toString("UTF-8");
    }
}
