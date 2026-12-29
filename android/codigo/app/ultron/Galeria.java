package app.ultron;

import android.Manifest;
import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageDecoder;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import android.util.Base64;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Pega uma foto que já está no celular. Ela aparece na conversa, e só sai do aparelho se
 * você tocar em enviar.
 */
class Galeria {
    private static final int LADO = 1600;

    private static String[] permissoes() {
        if (Build.VERSION.SDK_INT >= 34) {
            return new String[] {Manifest.permission.READ_MEDIA_IMAGES,
                    Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED};
        }
        return new String[] {Build.VERSION.SDK_INT >= 33
                ? Manifest.permission.READ_MEDIA_IMAGES : Manifest.permission.READ_EXTERNAL_STORAGE};
    }

    /** No Android 14, você também pode liberar só algumas fotos. */
    static boolean permitida(Context contexto) {
        for (String uma : permissoes()) {
            if (contexto.checkSelfPermission(uma) == PackageManager.PERMISSION_GRANTED) return true;
        }
        return false;
    }

    static void pedir(Activity app) {
        app.requestPermissions(permissoes(), Principal.PEDIU_GALERIA);
    }

    /** "qual" é como "camera 2": de onde veio e qual delas, da mais nova para a mais antiga. */
    static String buscar(Activity app, String qual) {
        try {
            if (!permitida(app)) {
                app.runOnUiThread(() -> pedir(app));
                return erro("Falta a permissão para ver as fotos. Permita na pergunta do Android e peça de novo.");
            }
            String[] partes = qual.split(" ");
            return procurar(app.getContentResolver(), partes[0], Integer.parseInt(partes[1]));
        } catch (IOException | RuntimeException falha) {
            return erro("Não consegui abrir essa foto.");
        }
    }

    private static String procurar(ContentResolver fotos, String origem, int vez) throws IOException {
        String lugar = MediaStore.Images.Media.DATA;
        String filtro = null;
        if (origem.equals("camera")) filtro = lugar + " LIKE '%/DCIM/Camera/%'";
        if (origem.equals("captura")) filtro = lugar + " LIKE '%screenshot%' OR " + lugar + " LIKE '%captura%'";
        if (origem.equals("whatsapp")) filtro = lugar + " LIKE '%whatsapp%'";
        String[] colunas = {MediaStore.Images.Media._ID, MediaStore.Images.Media.DATE_ADDED};
        try (Cursor lista = fotos.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, colunas, filtro, null,
                MediaStore.Images.Media.DATE_ADDED + " DESC, " + MediaStore.Images.Media._ID + " DESC")) {
            if (lista == null || !lista.moveToPosition(vez - 1)) {
                return erro("Não achei essa foto entre as que você liberou para o Ultron.");
            }
            Uri foto = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, lista.getLong(0));
            String quando = new SimpleDateFormat("dd/MM 'às' HH:mm", Locale.ROOT)
                    .format(new Date(lista.getLong(1) * 1000));
            Bitmap imagem = ler(fotos, foto);
            if (imagem == null) return erro("Não consegui abrir essa foto.");
            ByteArrayOutputStream saida = new ByteArrayOutputStream();
            imagem.compress(Bitmap.CompressFormat.JPEG, 88, saida);
            imagem.recycle();
            return new JSONObject().put("quando", quando)
                    .put("dados", Base64.encodeToString(saida.toByteArray(), Base64.NO_WRAP)).toString();
        } catch (JSONException impossivel) {
            throw new IllegalStateException(impossivel);
        }
    }

    /** Lê a foto já reduzida: a original encheria a memória. */
    private static Bitmap ler(ContentResolver fotos, Uri foto) throws IOException {
        if (Build.VERSION.SDK_INT >= 28) {
            return ImageDecoder.decodeBitmap(ImageDecoder.createSource(fotos, foto), (leitor, dados, origem) -> {
                int maior = Math.max(dados.getSize().getWidth(), dados.getSize().getHeight());
                if (maior > LADO) {
                    leitor.setTargetSize(Math.max(1, dados.getSize().getWidth() * LADO / maior),
                            Math.max(1, dados.getSize().getHeight() * LADO / maior));
                }
                leitor.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            });
        }
        BitmapFactory.Options opcoes = new BitmapFactory.Options();
        opcoes.inJustDecodeBounds = true;
        try (InputStream medida = fotos.openInputStream(foto)) {
            BitmapFactory.decodeStream(medida, null, opcoes);
        }
        opcoes.inJustDecodeBounds = false;
        opcoes.inSampleSize = Math.max(1, Math.max(opcoes.outWidth, opcoes.outHeight) / LADO);
        try (InputStream inteira = fotos.openInputStream(foto)) {
            return BitmapFactory.decodeStream(inteira, null, opcoes);
        }
    }

    private static String erro(String motivo) {
        try {
            return new JSONObject().put("erro", motivo).toString();
        } catch (JSONException impossivel) {
            throw new IllegalStateException(impossivel);
        }
    }
}
