package app.vozfalsa;

import android.media.AudioFormat;
import android.speech.tts.SynthesisCallback;
import android.speech.tts.SynthesisRequest;
import android.speech.tts.TextToSpeech;
import android.speech.tts.TextToSpeechService;
import android.speech.tts.Voice;
import android.util.Log;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;

/** "Lê" em silêncio e anota no registro o texto recebido, para o teste conferir. */
public class AltoFalante extends TextToSpeechService {
    private static final String NOME = "pt-br-x-abc-";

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

    /** Uma voz do aparelho e outra da internet, como as do Google. */
    @Override
    public List<Voice> onGetVoices() {
        Locale brasil = new Locale("pt", "BR");
        return Arrays.asList(
                new Voice(NOME + "local", brasil, Voice.QUALITY_NORMAL, Voice.LATENCY_NORMAL, false, new HashSet<>()),
                new Voice(NOME + "network", brasil, Voice.QUALITY_NORMAL, Voice.LATENCY_NORMAL, true, new HashSet<>()));
    }

    @Override
    public String onGetDefaultVoiceNameFor(String lingua, String pais, String variante) {
        return NOME + "local";
    }

    @Override
    public int onIsValidVoiceName(String nome) {
        return nome.startsWith(NOME) ? TextToSpeech.SUCCESS : TextToSpeech.ERROR;
    }

    @Override
    public int onLoadVoice(String nome) {
        return onIsValidVoiceName(nome);
    }

    @Override
    protected void onStop() {
    }

    @Override
    protected void onSynthesizeText(SynthesisRequest pedido, SynthesisCallback som) {
        Log.i("AltoFalante", "LEU: " + pedido.getCharSequenceText());
        Log.i("AltoFalante", "VOZ: " + pedido.getVoiceName() + " " + pedido.getPitch()
                + " " + pedido.getSpeechRate());
        // A voz da internet falha, como em um celular sem conexão.
        if (pedido.getVoiceName().endsWith("network")) {
            som.error(TextToSpeech.ERROR_NETWORK);
            return;
        }
        som.start(16000, AudioFormat.ENCODING_PCM_16BIT, 1);
        byte[] silencio = new byte[1024];
        for (int i = 0; i < 16; i++) som.audioAvailable(silencio, 0, silencio.length);
        som.done();
    }
}
