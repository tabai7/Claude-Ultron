package app.ultron;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * Deixa a câmera do celular salvar a foto em um arquivo temporário deste aplicativo, que
 * não aparece na galeria. Cada foto nova substitui a anterior.
 */
public class Fotos extends ContentProvider {
    private static final Uri ENDERECO = Uri.parse("content://app.ultron.fotos/foto.jpg");

    private static File arquivo(Context contexto) {
        return new File(contexto.getCacheDir(), "foto.jpg");
    }

    static void apagar(Context contexto) {
        arquivo(contexto).delete();
    }

    /** Pergunta se a foto vem da câmera ou de uma que já existe. */
    static Intent escolher(Context contexto) {
        apagar(contexto);
        Intent existente = new Intent(Intent.ACTION_GET_CONTENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
        Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                .putExtra(MediaStore.EXTRA_OUTPUT, ENDERECO)
                .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return Intent.createChooser(existente, "Foto para o Ultron")
                .putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[] {camera});
    }

    /** Devolve a foto escolhida, a que a câmera salvou ou, se não houver nenhuma, null. */
    static Uri recebida(Context contexto, Intent resposta) {
        if (resposta != null && resposta.getData() != null) return resposta.getData();
        return arquivo(contexto).length() > 0 ? ENDERECO : null;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri endereco, String modo) throws FileNotFoundException {
        if (!ENDERECO.equals(endereco)) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(arquivo(getContext()), ParcelFileDescriptor.parseMode(modo));
    }

    @Override
    public Cursor query(Uri endereco, String[] colunas, String filtro, String[] valores, String ordem) {
        MatrixCursor dados = new MatrixCursor(new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        dados.addRow(new Object[] {"foto.jpg", arquivo(getContext()).length()});
        return dados;
    }

    @Override
    public String getType(Uri endereco) {
        return "image/jpeg";
    }

    @Override
    public boolean onCreate() {
        return true;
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
