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
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * Baixa a versão nova do aplicativo, direto do seu notebook, e pede ao Android para
 * instalar. O Android recusa um aplicativo que não tenha a mesma assinatura deste.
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

    static void baixar(Activity tela, String endereco, String identidade, String senha) {
        Toast.makeText(tela, "Baixando do notebook…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                HttpsURLConnection conexao = (HttpsURLConnection) new URL(
                        "https://" + endereco + ":" + Principal.PORTA + "/ultron.apk").openConnection();
                SSLContext seguranca = SSLContext.getInstance("TLS");
                seguranca.init(null, new TrustManager[] {new SoMeuNotebook(identidade)}, null);
                conexao.setSSLSocketFactory(seguranca.getSocketFactory());
                // O nome não importa: quem prova que é o notebook é a identidade.
                conexao.setHostnameVerifier((nome, sessao) -> true);
                conexao.setConnectTimeout(10000);
                conexao.setReadTimeout(30000);
                conexao.setRequestProperty("X-Acesso", Uri.encode(senha));
                if (conexao.getResponseCode() == 409) {
                    avisar(tela, "Falta o arquivo assinatura.pem na pasta do Ultron, no notebook.");
                } else {
                    try (InputStream aplicativo = conexao.getInputStream()) {
                        instalar(tela, aplicativo);
                    }
                }
            } catch (IOException | GeneralSecurityException erro) {
                avisar(tela, "Não consegui baixar a atualização. Tente de novo.");
            }
        }).start();
    }

    private static void avisar(Activity tela, String texto) {
        tela.runOnUiThread(() -> Toast.makeText(tela, texto, Toast.LENGTH_LONG).show());
    }

    private static void instalar(Context contexto, InputStream aplicativo) throws IOException {
        PackageInstaller instalador = contexto.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams opcoes = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        opcoes.setAppPackageName(contexto.getPackageName());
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

    /** Só aceita a conexão se do outro lado estiver o notebook já conhecido. */
    private static class SoMeuNotebook implements X509TrustManager {
        private final String identidade;

        SoMeuNotebook(String identidade) {
            this.identidade = identidade;
        }

        @Override
        public void checkServerTrusted(X509Certificate[] recebidos, String tipo)
                throws CertificateException {
            if (!Principal.identidade(recebidos[0].getEncoded()).equals(identidade)) {
                throw new CertificateException("Não é o seu notebook.");
            }
        }

        @Override
        public void checkClientTrusted(X509Certificate[] recebidos, String tipo)
                throws CertificateException {
            throw new CertificateException("Este aplicativo não recebe conexões.");
        }

        @Override
        public X509Certificate[] getAcceptedIssuers() {
            return new X509Certificate[0];
        }
    }
}
