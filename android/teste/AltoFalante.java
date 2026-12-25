package app.vozfalsa;

import android.media.AudioFormat;
import android.speech.tts.SynthesisCallback;
import android.speech.tts.SynthesisRequest;
import android.speech.tts.TextToSpeech;
import android.speech.tts.TextToSpeechService;
import android.util.Log;

/** "Lê" em silêncio e anota no registro o texto recebido, para o teste conferir. */
public class AltoFalante extends TextToSpeechService {
    @Override
    protected int onIsLanguageAvailable(String lingua, String pais, String variante) {
        return "por".equals(lingua) ? TextToSpeech.LANG_COUNTRY_AVAILABLE : TextToSpeech.LANG_NOT_SUPPORTED;
    }

    @Override
    protected String[] onGetLanguage() {
        return new String[] {"por", "BRA", ""};
    }

    @Override
    protected int onLoadLanguage(String lingua, String pais, String variante) {
        return onIsLanguageAvailable(lingua, pais, variante);
    }

    @Override
    protected void onStop() {
    }

    @Override
    protected void onSynthesizeText(SynthesisRequest pedido, SynthesisCallback som) {
        Log.i("AltoFalante", "LEU: " + pedido.getCharSequenceText());
        som.start(16000, AudioFormat.ENCODING_PCM_16BIT, 1);
        som.audioAvailable(new byte[1024], 0, 1024);
        som.done();
    }
}
