package app.ultron;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.widget.Toast;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.security.GeneralSecurityException;

import javax.net.ssl.HttpsURLConnection;

/**
 * Baixa a versão nova do aplicativo, direto do seu notebook, e pede ao Android para
 * instalar. O Android recusa um aplicativo que não tenha a mesma assinatura deste.
 * O Ultron Mensagens, que é opcional, chega pelo mesmo caminho.
 */
class Atualizacao {
    static int versao(Context contexto) {
        try {
            return contexto.getPackageManager()
                    .getPackageInfo(contexto.getPackageName(), 0).versionCode;
        } catch (PackageManager.NameNotFoundException impossivel) {
            throw new IllegalStateException(impossivel);
        }
    }

    static void baixar(Activity tela, String arquivo, String pacote, String endereco, String identidade, String senha) {
        Toast.makeText(tela, "Baixando do notebook…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                HttpsURLConnection conexao = (HttpsURLConnection) new URL(
                        "https://" + endereco + ":" + Principal.PORTA + arquivo).openConnection();
                conexao.setSSLSocketFactory(Caminhos.seguranca(identidade).getSocketFactory());
                // O nome não importa: quem prova que é o notebook é a identidade.
                conexao.setHostnameVerifier((nome, sessao) -> true);
                conexao.setConnectTimeout(10000);
                conexao.setReadTimeout(30000);
                conexao.setRequestProperty("X-Acesso", Uri.encode(senha));
                if (conexao.getResponseCode() == 409) {
                    avisar(tela, "Falta o arquivo assinatura.pem na pasta do Ultron, no notebook.");
                } else {
                    try (InputStream aplicativo = conexao.getInputStream()) {
                        instalar(tela, pacote, aplicativo);
                    }
                }
            } catch (IOException | GeneralSecurityException erro) {
                avisar(tela, "Não consegui baixar do notebook. Tente de novo.");
            }
        }).start();
    }

    private static void avisar(Activity tela, String texto) {
        tela.runOnUiThread(() -> Toast.makeText(tela, texto, Toast.LENGTH_LONG).show());
    }

    private static void instalar(Context contexto, String pacote, InputStream aplicativo) throws IOException {
        PackageInstaller instalador = contexto.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams opcoes = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        opcoes.setAppPackageName(pacote);
        int numero = instalador.createSession(opcoes);
        try (PackageInstaller.Session sessao = instalador.openSession(numero)) {
            try (OutputStream saida = sessao.openWrite("ultron", 0, -1)) {
                byte[] parte = new byte[8192];
                for (int lidos; (lidos = aplicativo.read(parte)) > 0; ) saida.write(parte, 0, lidos);
                sessao.fsync(saida);
            }
            // O resultado chega em Instalacao.java.
            PendingIntent resultado = PendingIntent.getBroadcast(contexto, 0,
                    new Intent(contexto, Instalacao.class),
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
            sessao.commit(resultado.getIntentSender());
        }
    }
}
