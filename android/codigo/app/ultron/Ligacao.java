package app.ultron;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * Fica ligado o tempo todo, se você quiser. Ele espera pelas novidades do notebook, que
 * assim chegam em segundos, e percebe a chegada em casa pela localização. O Android exige
 * um aviso fixo, para você sempre saber que ele está ligado.
 */
public class Ligacao extends Service {
    private static final String CANAL = "ligacao";
    private static final int AVISO = Integer.MIN_VALUE + 1;
    private static final String OLHAR = "olhar";
    private static final String PARAR = "parar";
    /** Quanto o notebook segura cada pergunta, em segundos. */
    private static final int ESPERA = 230;
    private static final long PAUSA_MINIMA = 5_000;
    private static final long PAUSA_MAXIMA = 5 * 60_000;

    private final Object campainha = new Object();
    private PowerManager.WakeLock acordado;
    private ConnectivityManager.NetworkCallback rede;
    private volatile Thread conversa;
    private boolean mudouDeRede;
    private String texto = "";

    static boolean desejada(Context contexto) {
        return Notebook.dados(contexto).getBoolean("ligacao", false) || Casa.definida(contexto);
    }

    /** Liga ou desliga, conforme o que você escolheu em "Sem limites". */
    static void ajustar(Context contexto) {
        Intent servico = new Intent(contexto, Ligacao.class);
        if (!desejada(contexto)) {
            contexto.stopService(servico);
            return;
        }
        try {
            contexto.startForegroundService(servico);
        } catch (IllegalStateException agoraNao) {
            // O Android não deixa começar com o aplicativo fechado, a não ser ao ligar o
            // celular. O vigia de 15 minutos continua, e a próxima abertura liga de novo.
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        acordado = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ultron:ligacao");
        acordado.setReferenceCounted(false);
        rede = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network nova) {
                tocar();
            }

            @Override
            public void onLost(Network velha) {
                tocar();
            }
        };
        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(rede);
    }

    /** A rede mudou: a pergunta que estava esperando pode nunca ter resposta. */
    private void tocar() {
        synchronized (campainha) {
            mudouDeRede = true;
            campainha.notifyAll();
        }
        Notebook.soltar();
    }

    @Override
    public int onStartCommand(Intent pedido, int opcoes, int numero) {
        mostrar(texto.isEmpty() ? "Ligado" : texto);
        String acao = pedido == null ? null : pedido.getAction();
        if (PARAR.equals(acao)) {
            Notebook.dados(this).edit().putBoolean("ligacao", false).apply();
            Casa.esquecer(this);
        }
        if (!desejada(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (Casa.definida(this)) olharCasa();
        if (Notebook.dados(this).getBoolean("ligacao", false)) conversar();
        else if (conversa != null) calar();
        if (conversa == null) mostrar("Atento à sua chegada em casa");
        return START_STICKY;
    }

    private void olharCasa() {
        acordado.acquire(100_000);
        Casa.olhar(this, daqui -> {
            if (!Casa.definida(this)) return;
            AlarmManager despertador = getSystemService(AlarmManager.class);
            PendingIntent olhar = pedido(OLHAR);
            long quando = System.currentTimeMillis() + daqui;
            if (Build.VERSION.SDK_INT < 31 || despertador.canScheduleExactAlarms()) {
                despertador.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, olhar);
            } else {
                despertador.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, olhar);
            }
        });
    }

    private PendingIntent pedido(String acao) {
        return PendingIntent.getForegroundService(this, 0,
                new Intent(this, Ligacao.class).setAction(acao), PendingIntent.FLAG_IMMUTABLE);
    }

    private synchronized void conversar() {
        if (conversa != null) return;
        conversa = new Thread(this::esperarNovidades, "ligacao");
        conversa.start();
    }

    private synchronized void calar() {
        conversa = null;
        tocar();
    }

    private void esperarNovidades() {
        long pausa = PAUSA_MINIMA;
        while (conversa == Thread.currentThread()) {
            synchronized (campainha) {
                mudouDeRede = false;
            }
            if (perguntar()) {
                // Dá tempo de mostrar o aviso antes de o celular voltar a dormir.
                acordado.acquire(5_000);
                pausa = PAUSA_MINIMA;
                continue;
            }
            if (conversa != Thread.currentThread()) return;
            mostrar("Procurando o notebook");
            synchronized (campainha) {
                try {
                    // Logo depois de trocar de rede, a conexão ainda está começando.
                    campainha.wait(mudouDeRede ? 2_000 : pausa);
                    if (mudouDeRede) pausa = PAUSA_MINIMA;
                } catch (InterruptedException fim) {
                    return;
                }
            }
            pausa = Math.min(PAUSA_MAXIMA, pausa * 2);
        }
    }

    private boolean perguntar() {
        boolean emWifi = Notebook.noWifi(this);
        for (String um : Notebook.enderecos(this)) {
            if (!emWifi && !um.startsWith("100.")) continue;
            // A primeira resposta é na hora: ela mostra que este caminho funciona.
            if (!Notebook.sincronizar(this, um, 0)) continue;
            mostrar("Ligado ao notebook");
            do {
                // À parte, para as fotos não atrasarem os avisos.
                if (Galeria.ligada(this)) new Thread(() -> Galeria.copiar(this, um)).start();
                acordado.acquire(5_000);
            } while (conversa == Thread.currentThread() && Notebook.sincronizar(this, um, ESPERA));
            return true;
        }
        return false;
    }

    private void mostrar(String novo) {
        texto = novo;
        NotificationManager avisos = getSystemService(NotificationManager.class);
        avisos.createNotificationChannel(new NotificationChannel(
                CANAL, "Ultron ligado", NotificationManager.IMPORTANCE_MIN));
        Notification aviso = new Notification.Builder(this, CANAL)
                .setSmallIcon(R.drawable.aviso)
                .setColor(getColor(R.color.destaque))
                .setContentTitle(novo)
                .setOngoing(true)
                .setShowWhen(false)
                .setContentIntent(PendingIntent.getActivity(this, 0,
                        new Intent(this, Principal.class), PendingIntent.FLAG_IMMUTABLE))
                .addAction(new Notification.Action.Builder(null, "Desligar", pedido(PARAR)).build())
                .build();
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(AVISO, aviso, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(AVISO, aviso);
        }
    }

    @Override
    public void onDestroy() {
        calar();
        getSystemService(AlarmManager.class).cancel(pedido(OLHAR));
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(rede);
        if (acordado.isHeld()) acordado.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent pedido) {
        return null;
    }
}
