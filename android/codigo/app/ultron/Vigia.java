package app.ultron;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.Build;
import android.os.SystemClock;
import android.provider.Settings;

import java.util.Set;

/**
 * Com o aplicativo fechado, pergunta ao notebook se há novidades: de tempos em tempos e
 * quando o celular entra em um Wi-Fi. Assim chegam os avisos do notebook, e ele percebe
 * que você voltou para casa. Aqui, estar em casa é encontrar o seu notebook, com a
 * identidade conferida, no Wi-Fi. Pela localização, quem percebe é Casa.java.
 */
public class Vigia extends JobService {
    private static final int DE_TEMPOS_EM_TEMPOS = 1;
    private static final int ENTROU_NO_WIFI = 2;
    private static final long INTERVALO = 15 * 60_000;
    /** Nos dados móveis, pergunta menos, para gastar pouca internet. */
    private static final long INTERVALO_FORA = 28 * 60_000;
    /** Uma queda rápida do Wi-Fi não conta como sair de casa. */
    private static final long TEMPO_FORA = 20 * 60_000;
    /** Ao entrar no Wi-Fi, a conexão pode levar alguns segundos para funcionar. */
    private static final int TENTATIVAS = 3;
    /** A próxima olhada demora: um tropeço da rede não pode atrasar um aviso até lá. */
    private static final int TENTATIVAS_COMUNS = 2;

    /** Começa a vigiar, se este celular já estiver ligado a um notebook. */
    static void ligar(Context contexto) {
        if (!Notebook.conhecido(contexto)) return;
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
            olhar(pedido.getJobId() == ENTROU_NO_WIFI ? TENTATIVAS : TENTATIVAS_COMUNS);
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
        if (!Notebook.conhecido(this)) return;
        Set<String> enderecos = Notebook.enderecos(this);
        boolean noWifi = Notebook.noWifi(this);
        long agora = System.currentTimeMillis();
        if (noWifi) {
            for (int vez = 1; vez <= tentativas; vez++) {
                if (vez > 1) SystemClock.sleep(5000);
                for (String um : enderecos) {
                    if (!um.startsWith("100.") && Notebook.sincronizar(this, um, 0)) {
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
            if (um.startsWith("100.") && Notebook.sincronizar(this, um, 0)) {
                saiu(dados, agora);
                return;
            }
        }
        // Em um Wi-Fi e sem o notebook, não dá para saber: ele pode só estar desligado.
    }

    private static void saiu(SharedPreferences dados, long agora) {
        if (!dados.contains("saiu_em")) dados.edit().putLong("saiu_em", agora).apply();
    }

    private void chegou(SharedPreferences dados, long agora) {
        boolean longe = dados.getBoolean("casa_fora", false);
        long quando = dados.getLong("saiu_em", agora);
        boolean naoSaiu = Casa.naoSaiu(this);
        dados.edit().remove("saiu_em").apply();
        if (longe || (agora - quando >= TEMPO_FORA && !naoSaiu)) Casa.chegou(this);
    }
}
