package app.ultron;

import android.content.Context;
import android.net.Uri;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Entrega à página os arquivos que já vieram no aplicativo, em vez de baixá-los do notebook.
 * O notebook diz a marca do conteúdo de cada um. Se o daqui for diferente, vale o de lá.
 */
class Guardados {
    private final Context contexto;
    private final Map<String, String> marcas = new ConcurrentHashMap<>();

    Guardados(Context contexto) {
        this.contexto = contexto;
    }

    /** Devolve null se o arquivo precisar vir do notebook. */
    WebResourceResponse procurar(WebResourceRequest pedido) {
        Uri endereco = pedido.getUrl();
        String caminho = endereco.getPath();
        if (!"https".equals(endereco.getScheme()) || !"GET".equals(pedido.getMethod()) || caminho == null) return null;
        String nome = caminho.substring(Math.min(1, caminho.length()));
        String tipo = tipo(nome);
        if (tipo == null) return null;
        try {
            // As letras nunca mudaram, e quem as pede é o estilo, que não sabe a marca.
            if (!nome.startsWith("fontes/")) {
                String marca = endereco.getQueryParameter("v");
                if (marca == null || !marca.equals(marca(nome))) return null;
            }
            return new WebResourceResponse(tipo, "utf-8", contexto.getAssets().open(nome));
        } catch (IOException | NoSuchAlgorithmException naoTem) {
            return null;
        }
    }

    private static String tipo(String nome) {
        if (nome.contains("..")) return null;
        if (nome.endsWith(".js")) return "text/javascript";
        if (nome.endsWith(".css")) return "text/css";
        if (nome.endsWith(".svg")) return "image/svg+xml";
        return nome.startsWith("fontes/") && nome.endsWith(".woff2") ? "font/woff2" : null;
    }

    private String marca(String nome) throws IOException, NoSuchAlgorithmException {
        String pronta = marcas.get(nome);
        if (pronta != null) return pronta;
        MessageDigest conta = MessageDigest.getInstance("SHA-256");
        try (InputStream arquivo = contexto.getAssets().open(nome)) {
            byte[] parte = new byte[8192];
            for (int lidos; (lidos = arquivo.read(parte)) > 0; ) conta.update(parte, 0, lidos);
        }
        StringBuilder marca = new StringBuilder();
        for (byte um : conta.digest()) marca.append(String.format("%02x", um));
        marcas.put(nome, marca.substring(0, 16));
        return marca.substring(0, 16);
    }
}
