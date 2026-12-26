package app.ultron;

import android.app.Service;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.widget.Toast;

/** Lê o resumo do dia em voz alta quando você toca em "Ouvir" no aviso. */
public class Leitura extends Service {
    private static final int ESPERA = 8000;

    private final Handler relogio = new Handler(Looper.getMainLooper());
    private Voz voz;
    private String texto = "";
    private boolean pronta;

    @Override
    public void onCreate() {
        super.onCreate();
        voz = new Voz(this, (tipo, vez, dado) -> relogio.post(() -> avisar(tipo)));
        relogio.postDelayed(() -> {
            if (pronta) return;
            Toast.makeText(this, "Instale uma voz em português do Brasil no Android.", Toast.LENGTH_LONG).show();
            stopSelf();
        }, ESPERA);
    }

    private void avisar(String tipo) {
        if (tipo.equals("calado")) stopSelf();
        if (!tipo.equals("pronta")) return;
        pronta = true;
        if (!texto.isEmpty()) voz.dizer(texto, 1);
    }

    @Override
    public int onStartCommand(Intent pedido, int opcoes, int numero) {
        texto = pedido.getStringExtra("texto");
        if (pronta) voz.dizer(texto, 1);
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        relogio.removeCallbacksAndMessages(null);
        voz.encerrar();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent pedido) {
        return null;
    }
}
