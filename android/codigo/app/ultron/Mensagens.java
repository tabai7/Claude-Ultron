package app.ultron;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Lê as mensagens que chegaram nas notificações. Quem as recebe do Android é outro
 * aplicativo, o "Ultron Mensagens", pequeno e opcional: assim, se o Android não gostar
 * dele, o Ultron continua funcionando e se atualizando.
 *
 * O texto só aparece nesta tela. Ele não vai para o notebook nem para o Gemini.
 */
class Mensagens {
    static final String PACOTE = "app.ultron.mensagens";
    private static final Uri ENTREGA = Uri.parse("content://app.ultron.mensagens");
    private static final int MOSTRAR = 10;

    /** "falta", "instalado" (falta liberar) ou "ligado". */
    static String situacao(Context contexto) {
        PackageManager aplicativos = contexto.getPackageManager();
        if (aplicativos.checkSignatures(contexto.getPackageName(), PACOTE) != PackageManager.SIGNATURE_MATCH) {
            return "falta";
        }
        try {
            Bundle resposta = contexto.getContentResolver().call(ENTREGA, "ligado", null, null);
            return resposta != null && resposta.getBoolean("ligado") ? "ligado" : "instalado";
        } catch (RuntimeException semResposta) {
            return "instalado";
        }
    }

    /** Abre a tela do Android em que só você pode dar este acesso. */
    static void liberar(Activity app) {
        ComponentName ouvinte = new ComponentName(PACOTE, PACOTE + ".Ouvinte");
        Intent direto = new Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
                .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, ouvinte.flattenToString());
        if (Build.VERSION.SDK_INT < 30 || !Controles.abrir(app, direto)) {
            Controles.abrir(app, new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
        }
    }

    static String ler(Activity app, boolean soMensagens, String quem) {
        String situacao = situacao(app);
        if (situacao.equals("falta")) {
            return "Para isso, falta instalar o Ultron Mensagens. No aplicativo do celular, abra \"Sem limites\" "
                    + "e toque em Instalar, em \"Mensagens dos aplicativos\".";
        }
        if (situacao.equals("instalado")) {
            liberar(app);
            return "Falta uma permissão do Android. Na tela que abriu, permita o Ultron Mensagens. As mensagens "
                    + "que chegarem depois disso aparecem aqui.";
        }
        Bundle resposta = app.getContentResolver().call(ENTREGA, "ler", null, null);
        String procurado = Acoes.simples(quem);
        List<String> linhas = new ArrayList<>();
        SimpleDateFormat hora = new SimpleDateFormat("dd/MM HH:mm", Locale.ROOT);
        try {
            JSONArray todas = new JSONArray(resposta.getString("lista"));
            // A mais nova está no começo.
            for (int i = 0; i < todas.length() && linhas.size() < MOSTRAR; i++) {
                JSONObject uma = todas.getJSONObject(i);
                if (soMensagens && !uma.getBoolean("mensagem")) continue;
                String de = uma.getString("de");
                String onde = uma.getString("aplicativo");
                if (!Acoes.simples(onde + " " + de).contains(procurado)) continue;
                linhas.add(hora.format(new Date(uma.getLong("quando"))) + ", " + onde + ", " + de + ": "
                        + uma.getString("texto"));
            }
        } catch (JSONException | NullPointerException erro) {
            return "Não consegui ler as mensagens agora. Tente de novo.";
        }
        if (linhas.isEmpty()) {
            return "Nada " + (quem.isEmpty() ? "novo" : "de " + quem) + " nas últimas 24 horas. Só vejo o que chegou "
                    + "como notificação depois que você liberou.";
        }
        return String.join("\n", linhas);
    }
}
