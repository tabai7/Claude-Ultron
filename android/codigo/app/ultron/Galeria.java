package app.ultron;

import android.Manifest;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.GeneralSecurityException;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.net.ssl.HttpsURLConnection;

/**
 * Copia para o notebook as fotos novas da câmera, se você ligar isso em "Sem limites". Só
 * acontece no Wi-Fi, com o notebook por perto. As fotos vão direto para ele, sem passar
 * pela internet, e nada muda no celular.
 */
class Galeria {
    private static final int POR_VEZ = 200;
    private static final long MAIOR = 60_000_000;
    private static final int ESPERA = 30_000;

    /** Só uma cópia de cada vez, mesmo que dois lugares peçam. */
    private static final AtomicBoolean copiando = new AtomicBoolean();

    static String[] permissoes() {
        if (Build.VERSION.SDK_INT >= 34) {
            // Pedir também a última é o que faz o Android contar que você escolheu só algumas.
            return new String[] {Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.ACCESS_MEDIA_LOCATION,
                    Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED};
        }
        if (Build.VERSION.SDK_INT >= 33) {
            return new String[] {Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.ACCESS_MEDIA_LOCATION};
        }
        if (Build.VERSION.SDK_INT >= 29) {
            return new String[] {Manifest.permission.READ_EXTERNAL_STORAGE, Manifest.permission.ACCESS_MEDIA_LOCATION};
        }
        return new String[] {Manifest.permission.READ_EXTERNAL_STORAGE};
    }

    /** Permitir só algumas fotos não basta: as novas ficariam de fora. */
    static boolean permitida(Context contexto) {
        return contexto.checkSelfPermission(permissoes()[0]) == PackageManager.PERMISSION_GRANTED;
    }

    static boolean ligada(Context contexto) {
        return Notebook.dados(contexto).getBoolean("fotos", false);
    }

    /** Começa a contar de agora: as fotos antigas não são copiadas. */
    static void ligar(Context contexto, boolean ligar) {
        SharedPreferences.Editor dados = Notebook.dados(contexto).edit().putBoolean("fotos", ligar);
        if (ligar) dados.putLong("foto_quando", System.currentTimeMillis() / 1000).putLong("foto_numero", 0);
        dados.apply();
    }

    /** Demora: use fora da tela. Se algo falhar, continua daqui na próxima vez. */
    static void copiar(Context contexto, String endereco) {
        if (!ligada(contexto) || !permitida(contexto) || endereco.isEmpty() || endereco.startsWith("100.")
                || !Notebook.noWifi(contexto) || !copiando.compareAndSet(false, true)) return;
        try {
            for (Foto uma : novas(contexto)) {
                if (!ligada(contexto) || !Notebook.noWifi(contexto) || !enviar(contexto, endereco, uma)) return;
                Notebook.dados(contexto).edit()
                        .putLong("foto_quando", uma.quando).putLong("foto_numero", uma.numero).commit();
            }
        } catch (IOException | GeneralSecurityException | RuntimeException semResposta) {
            // O notebook saiu do alcance, ou o Android tirou a permissão no meio.
        } finally {
            copiando.set(false);
        }
    }

    private static class Foto {
        long numero;
        long quando;
        long tirada;
        String nome;
    }

    /** Sem as capturas de tela, que alguns celulares guardam junto. As fotos da câmera que chegaram depois da última copiada, da mais antiga em diante. */
    private static List<Foto> novas(Context contexto) {
        SharedPreferences dados = Notebook.dados(contexto);
        String quando = String.valueOf(dados.getLong("foto_quando", 0));
        String numero = String.valueOf(dados.getLong("foto_numero", 0));
        boolean novo = Build.VERSION.SDK_INT >= 29;
        String filtro = "(date_added > ? OR (date_added = ? AND _id > ?)) AND "
                + (novo ? "relative_path LIKE 'DCIM/%' AND relative_path NOT LIKE '%screenshots%'"
                        : "_data LIKE '%/DCIM/%' AND _data NOT LIKE '%screenshots%'");
        List<Foto> lista = new ArrayList<>();
        try (Cursor linhas = contexto.getContentResolver().query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                new String[] {"_id", "_display_name", "date_added", "datetaken"},
                filtro, new String[] {quando, quando, numero}, "date_added, _id")) {
            while (linhas != null && linhas.moveToNext() && lista.size() < POR_VEZ) {
                Foto uma = new Foto();
                uma.numero = linhas.getLong(0);
                uma.nome = linhas.getString(1);
                uma.quando = linhas.getLong(2);
                uma.tirada = linhas.isNull(3) || linhas.getLong(3) <= 0 ? uma.quando * 1000 : linhas.getLong(3);
                lista.add(uma);
            }
        }
        return lista;
    }

    /** Devolve false se é melhor parar e tentar mais tarde. */
    private static boolean enviar(Context contexto, String endereco, Foto uma)
            throws IOException, GeneralSecurityException {
        Uri lugar = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, uma.numero);
        // Sem isto, o Android tira da cópia o lugar onde a foto foi feita.
        if (Build.VERSION.SDK_INT >= 29 && contexto.checkSelfPermission(
                Manifest.permission.ACCESS_MEDIA_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            lugar = MediaStore.setRequireOriginal(lugar);
        }
        long tamanho = tamanho(contexto.getContentResolver(), lugar);
        if (uma.nome == null || tamanho <= 0 || tamanho > MAIOR) return true; // apagada, vazia ou grande demais
        HttpsURLConnection conexao = Notebook.conexao(contexto, endereco, "/api/guardar-foto");
        try (InputStream foto = contexto.getContentResolver().openInputStream(lugar)) {
            if (foto == null) return true;
            conexao.setReadTimeout(ESPERA);
            conexao.setFixedLengthStreamingMode(tamanho);
            conexao.setRequestProperty("X-Nome", Uri.encode(uma.nome));
            conexao.setRequestProperty("X-Mes", DateTimeFormatter.ofPattern("yyyy-MM")
                    .format(Instant.ofEpochMilli(uma.tirada).atZone(ZoneId.systemDefault())));
            try (OutputStream saida = conexao.getOutputStream()) {
                byte[] parte = new byte[65536];
                for (int lidos; (lidos = foto.read(parte)) > 0; ) saida.write(parte, 0, lidos);
            }
            int codigo = conexao.getResponseCode();
            // 400 quer dizer que não é uma foto conhecida: segue para a próxima.
            return codigo == 200 || codigo == 400;
        } finally {
            conexao.disconnect();
        }
    }

    private static long tamanho(ContentResolver arquivos, Uri lugar) {
        try (android.os.ParcelFileDescriptor aberto = arquivos.openFileDescriptor(lugar, "r")) {
            return aberto == null ? 0 : aberto.getStatSize();
        } catch (IOException | RuntimeException sumiu) {
            return 0;
        }
    }
}
