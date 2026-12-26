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

/**
 * Avisa na hora marcada, mesmo com o aplicativo fechado e o notebook desligado. A lista é
 * renovada cada vez que o aplicativo se conecta ao notebook.
 */
public class Lembretes extends BroadcastReceiver {
    private static final String AVISAR = "app.ultron.AVISAR";
    private static final String CANAL = "lembretes";
    private static final int LIMITE = 100;

    /** Troca todos os lembretes marcados por esta lista. */
    static void agendar(Context contexto, String lista) {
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
                }
                PendingIntent marcado = PendingIntent.getBroadcast(contexto, i, aviso,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                despertador.cancel(marcado);
                if (lembrete == null) continue;
                long quando = LocalDateTime.parse(lembrete.getString("quando"))
                        .atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
                if (quando <= System.currentTimeMillis()) continue;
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
            mostrar(contexto, aviso.getStringExtra("titulo"), aviso.getStringExtra("texto"),
                    aviso.getIntExtra("numero", 0));
        } else {
            // O celular reiniciou, mudou de horário ou o aplicativo foi atualizado: nesses
            // casos o Android esquece os avisos, e é preciso marcar de novo.
            agendar(contexto, contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE)
                    .getString("lembretes", "[]"));
        }
    }

    /** Só o resumo do dia tem título. O texto dele ocupa várias linhas. */
    private static void mostrar(Context contexto, String titulo, String texto, int numero) {
        boolean resumo = titulo != null && !titulo.isEmpty();
        NotificationManager avisos = contexto.getSystemService(NotificationManager.class);
        avisos.createNotificationChannel(new NotificationChannel(
                CANAL, "Lembretes", NotificationManager.IMPORTANCE_HIGH));
        PendingIntent abrir = PendingIntent.getActivity(contexto, 0,
                new Intent(contexto, Principal.class), PendingIntent.FLAG_IMMUTABLE);
        avisos.notify(numero, new Notification.Builder(contexto, CANAL)
                .setSmallIcon(R.drawable.aviso)
                .setColor(contexto.getColor(R.color.destaque))
                .setContentTitle(resumo ? titulo : texto)
                .setContentText(resumo ? texto : "Lembrete do Ultron")
                .setStyle(resumo ? new Notification.BigTextStyle().bigText(texto) : null)
                .setCategory(Notification.CATEGORY_REMINDER)
                .setContentIntent(abrir)
                .setAutoCancel(true)
                .build());
    }
}
