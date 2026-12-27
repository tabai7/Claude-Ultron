package app.ultron;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.GeneralSecurityException;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Collection;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * Descobre por qual endereço o notebook responde agora: o de casa, pelo Wi-Fi, ou o da
 * sua rede particular, pela internet. Nenhuma senha é enviada nesta parte.
 */
class Caminhos {
    interface Retorno {
        /** "achado" é null se ninguém respondeu; "outro" diz se havia um aparelho estranho. */
        void pronto(String achado, boolean outro);
    }

    private static final int ESPERA = 5000;
    private static final int VANTAGEM = 400;

    /** Testa todos ao mesmo tempo e avisa uma vez só: o primeiro que der certo, ou nenhum. */
    static void testar(Collection<String> enderecos, String identidade, boolean noWifi, Retorno retorno) {
        AtomicBoolean avisou = new AtomicBoolean();
        AtomicBoolean outro = new AtomicBoolean();
        AtomicInteger faltam = new AtomicInteger(enderecos.size());
        if (enderecos.isEmpty()) retorno.pronto(null, false);
        for (String endereco : enderecos) {
            new Thread(() -> {
                boolean serve = false;
                try {
                    // Em casa os dois funcionam: o Wi-Fi sai na frente, por ser mais direto.
                    if (noWifi && endereco.startsWith("100.")) Thread.sleep(VANTAGEM);
                    conferir(endereco, identidade);
                    serve = true;
                } catch (IOException | GeneralSecurityException | InterruptedException falha) {
                    // Este caminho não funciona agora. Os outros ainda podem funcionar.
                    if (identidadeErrada(falha)) outro.set(true);
                }
                boolean ultimo = faltam.decrementAndGet() == 0;
                if ((serve || ultimo) && avisou.compareAndSet(false, true)) {
                    retorno.pronto(serve ? endereco : null, outro.get());
                }
            }).start();
        }
    }

    /** Separa um aparelho estranho de uma conexão que só caiu. */
    private static boolean identidadeErrada(Throwable falha) {
        for (Throwable causa = falha; causa != null; causa = causa.getCause()) {
            if (causa instanceof CertificateException) return true;
        }
        return false;
    }

    /** Dá erro se ninguém responder ou se não for o notebook conhecido. */
    private static void conferir(String endereco, String identidade)
            throws IOException, GeneralSecurityException {
        try (Socket conexao = new Socket()) {
            conexao.connect(new InetSocketAddress(endereco, Principal.PORTA), ESPERA);
            // Na primeira vez, quem confere o código é você, na tela.
            if (identidade == null) return;
            conexao.setSoTimeout(ESPERA);
            try (SSLSocket segura = (SSLSocket) seguranca(identidade).getSocketFactory()
                    .createSocket(conexao, endereco, Principal.PORTA, true)) {
                segura.startHandshake();
            }
        }
    }

    /** Conexão que só aceita o notebook com esta identidade. */
    static SSLContext seguranca(String identidade) throws GeneralSecurityException {
        SSLContext seguranca = SSLContext.getInstance("TLS");
        seguranca.init(null, new TrustManager[] {new SoMeuNotebook(identidade)}, null);
        return seguranca;
    }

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
