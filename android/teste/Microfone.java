package app.vozfalsa;

import android.content.Intent;
import android.os.Bundle;
import android.os.RemoteException;
import android.provider.Settings;
import android.speech.RecognitionService;
import android.speech.SpeechRecognizer;
import android.util.Log;

import java.util.ArrayList;
import java.util.Collections;

/** "Ouve" a frase que o teste deixou nas configurações, uma vez só. Depois, silêncio. */
public class Microfone extends RecognitionService {
    private static String ultima = "";

    @Override
    protected void onStartListening(Intent pedido, Callback ouvinte) {
        String frase = Settings.Global.getString(getContentResolver(), "frase_falsa");
        Log.i("Microfone", "ouvindo: " + frase);
        try {
            ouvinte.readyForSpeech(new Bundle());
            if (frase == null || frase.equals(ultima)) {
                ouvinte.error(SpeechRecognizer.ERROR_NO_MATCH);
                return;
            }
            ultima = frase;
            Bundle resultado = new Bundle();
            resultado.putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION,
                    new ArrayList<>(Collections.singletonList(frase)));
            ouvinte.rmsChanged(8);
            ouvinte.partialResults(resultado);
            ouvinte.results(resultado);
        } catch (RemoteException saiu) {
            // O aplicativo fechou enquanto ouvia.
        }
    }

    @Override
    protected void onCancel(Callback ouvinte) {
    }

    @Override
    protected void onStopListening(Callback ouvinte) {
    }
}
