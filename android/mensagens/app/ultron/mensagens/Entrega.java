package app.ultron.mensagens;

import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.service.notification.NotificationListenerService;

/** Entrega as mensagens ao Ultron, e a mais ninguém: confere a assinatura de quem pede. */
public class Entrega extends ContentProvider {
    private boolean eOUltron() {
        return getContext().getPackageManager().checkSignatures(Binder.getCallingUid(), Process.myUid())
                == PackageManager.SIGNATURE_MATCH;
    }

    @Override
    public Bundle call(String pedido, String nada, Bundle dados) {
        if (!eOUltron()) throw new SecurityException();
        Bundle resposta = new Bundle();
        if (pedido.equals("ler")) resposta.putString("lista", Ouvinte.ler());
        else resposta.putBoolean("ligado", ligado());
        return resposta;
    }

    private boolean ligado() {
        if (Build.VERSION.SDK_INT < 27) return Ouvinte.vivo;
        Context contexto = getContext();
        ComponentName ouvinte = new ComponentName(contexto, Ouvinte.class);
        long eu = Binder.clearCallingIdentity();
        try {
            boolean liberado = contexto.getSystemService(NotificationManager.class)
                    .isNotificationListenerAccessGranted(ouvinte);
            // Depois de uma atualização, o Android às vezes esquece de chamar o ouvinte.
            if (liberado && !Ouvinte.vivo) NotificationListenerService.requestRebind(ouvinte);
            return liberado;
        } finally {
            Binder.restoreCallingIdentity(eu);
        }
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Cursor query(Uri endereco, String[] colunas, String filtro, String[] valores, String ordem) {
        return null;
    }

    @Override
    public String getType(Uri endereco) {
        return null;
    }

    @Override
    public Uri insert(Uri endereco, ContentValues valores) {
        return null;
    }

    @Override
    public int update(Uri endereco, ContentValues valores, String filtro, String[] dados) {
        return 0;
    }

    @Override
    public int delete(Uri endereco, String filtro, String[] dados) {
        return 0;
    }
}
