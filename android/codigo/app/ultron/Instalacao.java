package app.ultron;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.widget.Toast;

/** Recebe do Android o andamento da atualização. Outros aplicativos não chegam aqui. */
public class Instalacao extends BroadcastReceiver {
    @Override
    public void onReceive(Context contexto, Intent aviso) {
        int situacao = aviso.getIntExtra(
                PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (situacao == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            // O Android mostra a pergunta dele: "Quer atualizar este aplicativo?"
            Intent pergunta = aviso.getParcelableExtra(Intent.EXTRA_INTENT);
            contexto.startActivity(pergunta.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (situacao != PackageInstaller.STATUS_SUCCESS
                && situacao != PackageInstaller.STATUS_FAILURE_ABORTED) {
            String texto = situacao == PackageInstaller.STATUS_FAILURE_CONFLICT
                    || situacao == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE
                    ? "O Android recusou: a assinatura não é a mesma deste aplicativo."
                    : situacao == PackageInstaller.STATUS_FAILURE_BLOCKED
                    ? "O Android bloqueou esta instalação." : "O Android não instalou.";
            Toast.makeText(contexto, texto, Toast.LENGTH_LONG).show();
        }
    }
}
