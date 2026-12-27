package app.ultron;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

import javax.net.ssl.HttpsURLConnection;

/**
 * Com o aplicativo fechado, pergunta ao notebook se há novidades: de tempos em tempos e
 * quando o celular entra em um Wi-Fi. Assim chegam os avisos do notebook, e ele percebe
 * que você voltou para casa. Não usa a localização: estar em casa é encontrar o seu
 * notebook, com a identidade conferida, no Wi-Fi.
 */
public class Vigia extends JobService {
    private static final int DE_TEMPOS_EM_TEMPOS = 1;
    private static final int ENTROU_NO_WIFI = 2;
    private static final long INTERVALO = 15 * 60_000;
    /** Nos dados móveis, pergunta menos, para gastar pouca internet. */
    private static final long INTERVALO_FORA = 28 * 60_000;
    /** Uma queda rápida do Wi-Fi não conta como sair de casa. */
    private static final long TEMPO_FORA = 20 * 60_000;
    private static final int ESPERA = 6000;
    /** Ao entrar no Wi-Fi, a conexão pode levar alguns segundos para funcionar. */
    private static final int TENTATIVAS = 3;
    private static final int TAMANHO_MAXIMO = 2_000_000;

    /** Começa a vigiar, se este celular já estiver ligado a um notebook. */
    static void ligar(Context contexto) {
        SharedPreferences dados = contexto.getSharedPreferences("ultron", MODE_PRIVATE);
        if (!dados.contains("identidade") || !dados.contains("senha")) return;
        JobScheduler agenda = contexto.getSystemService(JobScheduler.class);
        // Marcar de novo recomeçaria a contagem do tempo.
        if (agenda.getPendingJob(DE_TEMPOS_EM_TEMPOS) == null) {
            agenda.schedule(tarefa(contexto, DE_TEMPOS_EM_TEMPOS)
                    .setPeriodic(INTERVALO).setPersisted(true).build());
        }
    }

    static void desligar(Context contexto) {
        contexto.getSystemService(JobScheduler.class).cancelAll();
    }

    private static JobInfo.Builder tarefa(Context contexto, int numero) {
        return new JobInfo.Builder(numero, new ComponentName(contexto, Vigia.class));
    }

    /** Pede ao Android para olhar assim que o celular entrar em um Wi-Fi. */
    private void esperarWifi() {
        JobInfo.Builder tarefa = tarefa(this, ENTROU_NO_WIFI).setPersisted(true);
        if (Build.VERSION.SDK_INT >= 28) {
            // Com o Tailscale ligado, o Wi-Fi aparece como uma VPN.
            tarefa.setRequiredNetwork(new NetworkRequest.Builder()
                    .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                    .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build());
        } else {
            tarefa.setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED);
        }
        getSystemService(JobScheduler.class).schedule(tarefa.build());
    }

    @Override
    public boolean onStartJob(JobParameters pedido) {
        new Thread(() -> {
            olhar(pedido.getJobId() == ENTROU_NO_WIFI ? TENTATIVAS : 1);
            jobFinished(pedido, false);
        }).start();
        return true;
    }

    /** Sem tempo para terminar, tenta na próxima vez. */
    @Override
    public boolean onStopJob(JobParameters pedido) {
        return false;
    }

    private void olhar(int tentativas) {
        SharedPreferences dados = getSharedPreferences("ultron", MODE_PRIVATE);
        if (!dados.contains("identidade") || !dados.contains("senha")) return;
        Set<String> enderecos = new LinkedHashSet<>(
                dados.getStringSet("enderecos", Collections.emptySet()));
        enderecos.add(dados.getString("endereco", ""));
        enderecos.remove("");
        boolean noWifi = noWifi();
        long agora = System.currentTimeMillis();
        if (noWifi) {
            for (int vez = 1; vez <= tentativas; vez++) {
                if (vez > 1) SystemClock.sleep(5000);
                for (String um : enderecos) {
                    if (!um.startsWith("100.") && perguntar(dados, um)) {
                        chegou(dados, agora);
                        return;
                    }
                }
            }
        } else {
            // No modo avião, você pode só estar dormindo.
            if (Settings.Global.getInt(getContentResolver(), Settings.Global.AIRPLANE_MODE_ON, 0) == 0) {
                saiu(dados, agora);
            }
            esperarWifi();
            if (agora - dados.getLong("perguntou_em", 0) < INTERVALO_FORA) return;
        }
        for (String um : enderecos) {
            if (um.startsWith("100.") && perguntar(dados, um)) {
                saiu(dados, agora);
                return;
            }
        }
        // Em um Wi-Fi e sem o notebook, não dá para saber: ele pode só estar desligado.
    }

    private boolean noWifi() {
        ConnectivityManager redes = getSystemService(ConnectivityManager.class);
        NetworkCapabilities atual = redes.getNetworkCapabilities(redes.getActiveNetwork());
        return atual != null && atual.hasTransport(NetworkCapabilities.TRANSPORT_WIFI);
    }

    private static void saiu(SharedPreferences dados, long agora) {
        if (!dados.contains("saiu_em")) dados.edit().putLong("saiu_em", agora).apply();
    }

    private void chegou(SharedPreferences dados, long agora) {
        long quando = dados.getLong("saiu_em", agora);
        dados.edit().remove("saiu_em").apply();
        if (agora - quando < TEMPO_FORA) return;
        try {
            JSONArray lista = new JSONArray(dados.getString("em_casa", "[]"));
            StringBuilder texto = new StringBuilder();
            for (int i = 0; i < lista.length(); i++) {
                texto.append(i == 0 ? "" : "\n").append(lista.getString(i));
            }
            if (lista.length() > 0) Lembretes.chegouEmCasa(this, texto.toString());
        } catch (JSONException invalida) {
            throw new IllegalStateException(invalida);
        }
    }

    /** Pede o estado ao notebook. Devolve false se ele não responder neste endereço. */
    private boolean perguntar(SharedPreferences dados, String endereco) {
        HttpsURLConnection conexao = null;
        try {
            // A marca faz o notebook responder em uma linha quando nada mudou. O número alto
            // pede para deixar a conversa de fora.
            conexao = (HttpsURLConnection) new URL("https://" + endereco + ":" + Principal.PORTA
                    + "/api/estado?desde=999999999&marca=" + dados.getString("marca", "")).openConnection();
            conexao.setSSLSocketFactory(Caminhos.seguranca(dados.getString("identidade", "")).getSocketFactory());
            // O nome não importa: quem prova que é o notebook é a identidade.
            conexao.setHostnameVerifier((nome, sessao) -> true);
            conexao.setConnectTimeout(ESPERA);
            conexao.setReadTimeout(ESPERA);
            conexao.setRequestProperty("X-Acesso", Uri.encode(dados.getString("senha", "")));
            if (conexao.getResponseCode() != 200) return false;
            JSONObject estado;
            try (InputStream resposta = conexao.getInputStream()) {
                estado = new JSONObject(ler(resposta));
            }
            // O celular pode ter sido desligado do notebook enquanto isso.
            if (!dados.contains("identidade")) return false;
            dados.edit().putLong("perguntou_em", System.currentTimeMillis()).apply();
            if (!estado.optBoolean("igual")) {
                Lembretes.agendar(this, estado.getJSONArray("lembretes").toString());
                JSONArray emCasa = estado.optJSONArray("em_casa");
                dados.edit().putString("marca", estado.optString("marca"))
                        .putString("em_casa", emCasa == null ? "[]" : emCasa.toString()).apply();
            }
            return true;
        } catch (IOException | GeneralSecurityException | JSONException semResposta) {
            return false;
        } finally {
            if (conexao != null) conexao.disconnect();
        }
    }

    private static String ler(InputStream resposta) throws IOException {
        ByteArrayOutputStream tudo = new ByteArrayOutputStream();
        byte[] parte = new byte[8192];
        for (int lidos; (lidos = resposta.read(parte)) > 0; ) {
            tudo.write(parte, 0, lidos);
            if (tudo.size() > TAMANHO_MAXIMO) throw new IOException("Resposta grande demais.");
        }
        return tudo.toString("UTF-8");
    }
}
