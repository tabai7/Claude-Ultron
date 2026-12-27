package app.ultron;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.HttpsURLConnection;

/**
 * Fala com o Gemini quando o notebook não está por perto. A chave fica criptografada por
 * outra chave, que o Android guarda e não entrega a ninguém. Ela só sai daqui na conexão
 * com o Google.
 */
class Gemini {
    interface Retorno {
        /** O código 0 quer dizer que não há internet. */
        void pronto(int codigo, String corpo);
    }

    private static final String ENDERECO = "https://generativelanguage.googleapis.com/v1beta/models/";
    private static final String COFRE = "AndroidKeyStore";
    private static final String CIFRA = "AES/GCM/NoPadding";

    static boolean temChave(Context contexto) {
        return Notebook.dados(contexto).contains("chave");
    }

    static void apagarChave(Context contexto) {
        Notebook.dados(contexto).edit().remove("chave").apply();
    }

    /** Devolve false se o texto não parecer uma chave ou se o Android não puder guardá-la. */
    static boolean guardarChave(Context contexto, String chave) {
        if (!chave.trim().matches("[\\w.-]{20,200}")) return false;
        try {
            Cipher cifra = Cipher.getInstance(CIFRA);
            cifra.init(Cipher.ENCRYPT_MODE, segredo());
            byte[] guardada = cifra.doFinal(chave.trim().getBytes(StandardCharsets.UTF_8));
            Notebook.dados(contexto).edit().putString("chave", Base64.encodeToString(cifra.getIV(), Base64.NO_WRAP)
                    + " " + Base64.encodeToString(guardada, Base64.NO_WRAP)).apply();
            return true;
        } catch (GeneralSecurityException | IOException erro) {
            return false;
        }
    }

    private static String chave(Context contexto) throws GeneralSecurityException, IOException {
        String[] partes = Notebook.dados(contexto).getString("chave", " ").split(" ");
        if (partes.length != 2) throw new GeneralSecurityException("Sem chave.");
        Cipher cifra = Cipher.getInstance(CIFRA);
        cifra.init(Cipher.DECRYPT_MODE, segredo(), new GCMParameterSpec(128, Base64.decode(partes[0], Base64.NO_WRAP)));
        return new String(cifra.doFinal(Base64.decode(partes[1], Base64.NO_WRAP)), StandardCharsets.UTF_8);
    }

    private static synchronized SecretKey segredo() throws GeneralSecurityException, IOException {
        KeyStore cofre = KeyStore.getInstance(COFRE);
        cofre.load(null);
        SecretKey salvo = (SecretKey) cofre.getKey("ultron", null);
        if (salvo != null) return salvo;
        KeyGenerator gerador = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, COFRE);
        gerador.init(new KeyGenParameterSpec.Builder("ultron", KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build());
        return gerador.generateKey();
    }

    static void perguntar(Context contexto, String modelo, String corpo, Retorno retorno) {
        new Thread(() -> {
            HttpsURLConnection conexao = null;
            try {
                if (!modelo.matches("[a-z0-9.-]+")) throw new IOException("Modelo inválido.");
                conexao = (HttpsURLConnection) new URL(ENDERECO + modelo + ":generateContent").openConnection();
                conexao.setConnectTimeout(10_000);
                conexao.setReadTimeout(45_000);
                conexao.setInstanceFollowRedirects(false); // a chave só vai para este endereço
                conexao.setRequestProperty("Content-Type", "application/json");
                conexao.setRequestProperty("x-goog-api-key", chave(contexto));
                conexao.setDoOutput(true);
                try (OutputStream saida = conexao.getOutputStream()) {
                    saida.write(corpo.getBytes(StandardCharsets.UTF_8));
                }
                int codigo = conexao.getResponseCode();
                try (InputStream resposta = codigo < 400 ? conexao.getInputStream() : conexao.getErrorStream()) {
                    retorno.pronto(codigo, resposta == null ? "" : Notebook.ler(resposta));
                }
            } catch (SocketTimeoutException demorou) {
                retorno.pronto(504, "");
            } catch (GeneralSecurityException semChave) {
                // O Android pode perder a chave dele, como ao tirar o bloqueio de tela.
                apagarChave(contexto);
                retorno.pronto(401, "");
            } catch (IOException semInternet) {
                retorno.pronto(0, "");
            } finally {
                if (conexao != null) conexao.disconnect();
            }
        }).start();
    }
}
