package app.ultron.mensagens;

import android.app.Notification;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Parcelable;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Recebe do Android as notificações, depois que você libera. Guarda as últimas só na
 * memória, por até 24 horas: nada é escrito no celular.
 */
public class Ouvinte extends NotificationListenerService {
    private static final int MAXIMO = 200;
    private static final long VALIDADE = 24 * 60 * 60 * 1000L;
    /** Da mais antiga para a mais nova. */
    private static final List<JSONObject> LISTA = new ArrayList<>();
    static volatile boolean vivo;

    /** A lista em texto, da mais nova para a mais antiga. */
    static String ler() {
        synchronized (LISTA) {
            limpar();
            JSONArray todas = new JSONArray();
            for (int i = LISTA.size() - 1; i >= 0; i--) todas.put(LISTA.get(i));
            return todas.toString();
        }
    }

    private static void limpar() {
        long limite = System.currentTimeMillis() - VALIDADE;
        LISTA.removeIf(uma -> uma.optLong("quando") < limite);
        while (LISTA.size() > MAXIMO) LISTA.remove(0);
    }

    @Override
    public void onListenerConnected() {
        vivo = true;
        StatusBarNotification[] agora = getActiveNotifications();
        if (agora != null) for (StatusBarNotification uma : agora) anotar(uma);
    }

    @Override
    public void onListenerDisconnected() {
        vivo = false;
        // Você tirou a permissão: o que estava guardado também some.
        synchronized (LISTA) {
            LISTA.clear();
        }
    }

    @Override
    public void onNotificationPosted(StatusBarNotification uma) {
        anotar(uma);
    }

    private void anotar(StatusBarNotification uma) {
        Notification aviso = uma.getNotification();
        // Um download ou uma música tocando não é uma mensagem, e o resumo de um grupo repete as outras.
        if (uma.isOngoing() || (aviso.flags & Notification.FLAG_GROUP_SUMMARY) != 0
                || uma.getPackageName().startsWith("app.ultron")) return;
        try {
            Bundle dados = aviso.extras;
            String titulo = texto(dados, Notification.EXTRA_TITLE);
            String grupo = texto(dados, Notification.EXTRA_CONVERSATION_TITLE);
            Parcelable[] conversa = dados.getParcelableArray(Notification.EXTRA_MESSAGES);
            boolean mensagem = conversa != null || Notification.CATEGORY_MESSAGE.equals(aviso.category)
                    || Notification.CATEGORY_EMAIL.equals(aviso.category);
            if (conversa != null && Build.VERSION.SDK_INT >= 28) {
                for (Notification.MessagingStyle.Message cada
                        : Notification.MessagingStyle.Message.getMessagesFromBundleArray(conversa)) {
                    // Sem o nome, foi você quem escreveu.
                    CharSequence quem = cada.getSenderPerson() == null ? null : cada.getSenderPerson().getName();
                    String de = quem == null ? "você" : quem.toString();
                    String onde = grupo.isEmpty() ? (quem == null ? titulo : "") : grupo;
                    guardar(uma.getPackageName(), onde.isEmpty() ? de : onde + " (" + de + ")",
                            cada.getText() == null ? "" : cada.getText().toString(), cada.getTimestamp(), true);
                }
                return;
            }
            String texto = texto(dados, Notification.EXTRA_BIG_TEXT);
            if (texto.isEmpty()) texto = texto(dados, Notification.EXTRA_TEXT);
            guardar(uma.getPackageName(), titulo, texto, uma.getPostTime(), mensagem);
        } catch (JSONException | RuntimeException estranha) {
            // Uma notificação com defeito não pode impedir as outras.
        }
    }

    private static String texto(Bundle dados, String nome) {
        CharSequence valor = dados.getCharSequence(nome);
        return valor == null ? "" : valor.toString().trim();
    }

    private void guardar(String pacote, String de, String texto, long quando, boolean mensagem) throws JSONException {
        if (texto.isEmpty()) return;
        String nome = pacote;
        try {
            PackageManager aplicativos = getPackageManager();
            nome = aplicativos.getApplicationLabel(aplicativos.getApplicationInfo(pacote, 0)).toString();
        } catch (PackageManager.NameNotFoundException escondido) {
            // Fica o código do aplicativo.
        }
        synchronized (LISTA) {
            // O mesmo aviso chega de novo a cada mensagem da conversa.
            for (JSONObject outra : LISTA) {
                if (outra.optString("pacote").equals(pacote) && outra.optString("de").equals(de)
                        && outra.optString("texto").equals(texto)
                        && (!mensagem || outra.optLong("quando") == quando)) return;
            }
            LISTA.add(new JSONObject().put("pacote", pacote).put("aplicativo", nome).put("de", de)
                    .put("texto", texto).put("quando", quando).put("mensagem", mensagem));
            limpar();
        }
    }
}
