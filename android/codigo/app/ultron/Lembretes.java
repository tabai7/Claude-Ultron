package app.ultron;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.HashSet;
import java.util.Set;

/**
 * Avisa na hora marcada, mesmo com o aplicativo fechado e o notebook desligado. A lista é
 * renovada cada vez que o aplicativo se conecta ao notebook.
 */
public class Lembretes extends BroadcastReceiver {
    private static final String AVISAR = "app.ultron.AVISAR";
    private static final String CANAL = "lembretes";
    private static final int LIMITE = 100;
    private static final int EM_CASA = Integer.MIN_VALUE;
    /** Um aviso do notebook ainda interessa se chegar com este atraso. */
    private static final long ATRASO_MAXIMO = 60 * 60_000;

    /** Troca todos os lembretes marcados por esta lista. */
    static synchronized void agendar(Context contexto, String lista) {
        SharedPreferences dados = contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE);
        dados.edit().putString("lembretes", lista).apply();
        AlarmManager despertador = contexto.getSystemService(AlarmManager.class);
        boolean exato = Build.VERSION.SDK_INT < 31 || despertador.canScheduleExactAlarms();
        try {
            JSONArray lembretes = new JSONArray(lista);
            for (int i = 0; i < LIMITE; i++) {
                JSONObject lembrete = lembretes.optJSONObject(i);
                Intent aviso = new Intent(contexto, Lembretes.class).setAction(AVISAR);
                if (lembrete != null) {
                    aviso.putExtra("titulo", lembrete.optString("titulo"));
                    aviso.putExtra("texto", lembrete.getString("texto"));
                    aviso.putExtra("numero", lembrete.getInt("numero"));
                    aviso.putExtra("quando", lembrete.getString("quando"));
                }
                PendingIntent marcado = PendingIntent.getBroadcast(contexto, i, aviso,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                despertador.cancel(marcado);
                if (lembrete == null) continue;
                long quando = LocalDateTime.parse(lembrete.getString("quando"))
                        .atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
                long atraso = System.currentTimeMillis() - quando;
                if (atraso >= 0) {
                    // Um número negativo é um timer ou um problema do notebook.
                    if (lembrete.getInt("numero") < 0 && atraso < ATRASO_MAXIMO) mostrar(contexto, aviso);
                    continue;
                }
                if (exato) {
                    despertador.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, marcado);
                } else {
                    despertador.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, marcado);
                }
            }
        } catch (JSONException invalida) {
            throw new IllegalArgumentException(invalida);
        }
    }

    @Override
    public void onReceive(Context contexto, Intent aviso) {
        if (AVISAR.equals(aviso.getAction())) {
            mostrar(contexto, aviso);
        } else {
            // O celular reiniciou, mudou de horário ou o aplicativo foi atualizado: nesses
            // casos o Android esquece os avisos, e é preciso marcar de novo.
            agendar(contexto, contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE)
                    .getString("lembretes", "[]"));
            Vigia.ligar(contexto);
            Ligacao.ajustar(contexto);
        }
    }

    /** Mostra cada aviso uma vez só, mesmo que o notebook o envie de novo. */
    private static synchronized void mostrar(Context contexto, Intent aviso) {
        int numero = aviso.getIntExtra("numero", 0);
        if (numero < 0) {
            SharedPreferences dados = contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE);
            String marca = aviso.getStringExtra("quando") + " " + numero;
            Set<String> vistos = new HashSet<>(dados.getStringSet("vistos", new HashSet<>()));
            if (!vistos.add(marca)) return;
            // Os antigos não voltam mais: guarda só os de um dia para cá.
            String ontem = LocalDateTime.now().minusDays(1).toString();
            vistos.removeIf(um -> um.compareTo(ontem) < 0);
            dados.edit().putStringSet("vistos", vistos).apply();
        }
        mostrar(contexto, aviso.getStringExtra("titulo"), aviso.getStringExtra("texto"), numero);
    }

    static void chegouEmCasa(Context contexto, String texto) {
        mostrar(contexto, "Você chegou em casa", texto, EM_CASA);
    }

    /** Uma tarefa não tem título. Os outros têm, e o texto deles ocupa várias linhas. */
    private static void mostrar(Context contexto, String titulo, String texto, int numero) {
        boolean comTitulo = titulo != null && !titulo.isEmpty();
        NotificationManager avisos = contexto.getSystemService(NotificationManager.class);
        avisos.createNotificationChannel(new NotificationChannel(
                CANAL, "Lembretes", NotificationManager.IMPORTANCE_HIGH));
        PendingIntent abrir = PendingIntent.getActivity(contexto, 0,
                new Intent(contexto, Principal.class), PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder aviso = new Notification.Builder(contexto, CANAL)
                .setSmallIcon(R.drawable.aviso)
                .setColor(contexto.getColor(R.color.destaque))
                .setContentTitle(comTitulo ? titulo : texto)
                .setContentText(comTitulo ? texto : "Lembrete do Ultron")
                .setStyle(comTitulo ? new Notification.BigTextStyle().bigText(texto) : null)
                .setCategory(Notification.CATEGORY_REMINDER)
                .setContentIntent(abrir)
                .setAutoCancel(true);
        if (comTitulo && numero == 0) {
            // O número 0 é o resumo do dia, que também pode ser ouvido.
            PendingIntent ouvir = PendingIntent.getService(contexto, 0,
                    new Intent(contexto, Leitura.class).putExtra("texto", texto),
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            aviso.addAction(new Notification.Action.Builder(null, "Ouvir", ouvir).build());
        }
        avisos.notify(numero, aviso.build());
    }
}
