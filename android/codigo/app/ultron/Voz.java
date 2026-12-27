package app.ultron;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;

import java.util.ArrayList;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentSkipListMap;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Ouve o que você fala e lê as respostas, com os serviços de voz do próprio Android. Só
 * ouve depois de um toque em "Falar", e para quando o aplicativo sai da tela.
 *
 * <p>Cada vez que ouve ou fala tem um número, que volta nos avisos para a página saber a
 * qual pedido eles pertencem.
 */
class Voz implements RecognitionListener {
    interface Retorno {
        void avisar(String tipo, int vez, String texto);
    }

    private static final String FIM = " fim";

    private final Context contexto;
    private final Retorno retorno;
    private final TextToSpeech leitor;
    private SpeechRecognizer escuta;
    private final Handler tela = new Handler(Looper.getMainLooper());
    private final Map<String, Voice> vozes = new ConcurrentSkipListMap<>();
    private volatile Voice padrao;
    private volatile boolean temVoz;
    private boolean daInternet;
    private String ultimo = "";
    private int vez;

    Voz(Context contexto, Retorno retorno) {
        this.contexto = contexto;
        this.retorno = retorno;
        leitor = new TextToSpeech(contexto, this::prepararLeitor);
    }

    private void prepararLeitor(int situacao) {
        if (situacao != TextToSpeech.SUCCESS) return;
        Set<Voice> todas = leitor.getVoices();
        if (todas != null) {
            for (Voice uma : todas) {
                if (brasileira(uma)) vozes.put(uma.getName(), uma);
            }
        }
        padrao = acharPadrao();
        if (vozes.isEmpty() && padrao == null) return;
        leitor.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String nome) {
            }

            @Override
            public void onRangeStart(String nome, int inicio, int fim, int quadro) {
                retorno.avisar("nivel", numero(nome), "0.6");
            }

            @Override
            public void onDone(String nome) {
                if (nome.endsWith(FIM)) retorno.avisar("calado", numero(nome), "");
            }

            @Override
            public void onError(String nome) {
                // Sem internet, a voz escolhida falha: tenta com a do próprio celular.
                tela.post(() -> {
                    if (numero(nome) != vez) return;
                    if (daInternet && padrao != null) dizerCom(padrao, ultimo);
                    else retorno.avisar("calado", vez, "");
                });
            }

            private int numero(String nome) {
                return Integer.parseInt(nome.replace(FIM, ""));
            }
        });
        temVoz = true;
        retorno.avisar("pronta", 0, "");
    }

    /** Procura uma voz que funcione sem enviar o texto a ninguém. */
    private Voice acharPadrao() {
        Voice preferida = leitor.getDefaultVoice();
        if (brasileira(preferida) && !preferida.isNetworkConnectionRequired()) return preferida;
        for (Voice uma : vozes.values()) {
            if (!uma.isNetworkConnectionRequired()) return uma;
        }
        return null;
    }

    /** A voz que você escolheu ou, se ela não existir mais, a padrão. */
    private Voice escolhida() {
        Voice uma = vozes.get(guardado().optString("voz"));
        return uma == null ? padrao : uma;
    }

    private JSONObject guardado() {
        try {
            return new JSONObject(contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE)
                    .getString("fala", "{}"));
        } catch (JSONException erro) {
            return new JSONObject();
        }
    }

    /** A escolha guardada, com o nome da voz que está em uso de verdade. */
    String ajustes() {
        JSONObject agora = guardado();
        Voice uma = escolhida();
        try {
            agora.put("voz", uma == null ? "" : uma.getName());
        } catch (JSONException impossivel) {
            throw new IllegalStateException(impossivel);
        }
        return agora.toString();
    }

    String vozes() {
        JSONArray lista = new JSONArray();
        try {
            for (Voice uma : vozes.values()) {
                lista.put(new JSONObject().put("id", uma.getName())
                        .put("internet", uma.isNetworkConnectionRequired()));
            }
        } catch (JSONException impossivel) {
            throw new IllegalStateException(impossivel);
        }
        return lista.toString();
    }

    private static boolean brasileira(Voice voz) {
        if (voz == null) return false;
        Set<String> recursos = voz.getFeatures();
        if (recursos != null && recursos.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)) return false;
        // Alguns fabricantes escrevem "por" e "BRA" em vez de "pt" e "BR".
        Locale lugar = voz.getLocale();
        return lugar.getLanguage().matches("pt|por") && lugar.getCountry().matches("BR|BRA");
    }

    boolean podeFalar() {
        return temVoz && escolhida() != null;
    }

    boolean podeOuvir() {
        return SpeechRecognizer.isRecognitionAvailable(contexto);
    }

    void dizer(String texto, int novaVez) {
        calar();
        vez = novaVez;
        dizerCom(escolhida(), texto);
    }

    private void dizerCom(Voice quem, String texto) {
        if (quem == null) {
            retorno.avisar("calado", vez, "");
            return;
        }
        JSONObject ajustes = guardado();
        ultimo = texto;
        daInternet = quem.isNetworkConnectionRequired();
        leitor.stop();
        leitor.setVoice(quem);
        leitor.setPitch((float) ajustes.optDouble("tom", 1));
        leitor.setSpeechRate((float) ajustes.optDouble("ritmo", 1));
        // O Android limita o tamanho de cada leitura; textos longos vão em partes.
        int limite = TextToSpeech.getMaxSpeechInputLength() - 1;
        for (int i = 0; i == 0 || i < texto.length(); i += limite) {
            boolean ultima = i + limite >= texto.length();
            leitor.speak(texto.substring(i, Math.min(texto.length(), i + limite)),
                    TextToSpeech.QUEUE_ADD, null, vez + (ultima ? FIM : ""));
        }
    }

    void ouvir(int novaVez) {
        calar();
        vez = novaVez;
        escuta = SpeechRecognizer.createSpeechRecognizer(contexto);
        escuta.setRecognitionListener(this);
        escuta.startListening(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true));
        // A partir daqui, a página conta o tempo sem ouvir nada.
        retorno.avisar("ouvindo", vez, "");
    }

    /** Para de ouvir e de falar. */
    void calar() {
        leitor.stop();
        if (escuta == null) return;
        escuta.cancel();
        escuta.destroy();
        escuta = null;
    }

    void encerrar() {
        calar();
        leitor.shutdown();
    }

    private static String melhor(Bundle resultado) {
        ArrayList<String> textos = resultado.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return textos == null || textos.isEmpty() ? "" : textos.get(0).trim();
    }

    @Override
    public void onPartialResults(Bundle resultado) {
        if (!melhor(resultado).isEmpty()) retorno.avisar("parcial", vez, melhor(resultado));
    }

    @Override
    public void onResults(Bundle resultado) {
        retorno.avisar("ouvido", vez, melhor(resultado));
    }

    /** Usa os mesmos nomes de erro do navegador, para a página tratar os dois igual. */
    @Override
    public void onError(int erro) {
        String nome;
        switch (erro) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                nome = "no-speech";
                break;
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
            case SpeechRecognizer.ERROR_SERVER:
            case SpeechRecognizer.ERROR_SERVER_DISCONNECTED:
                nome = "network";
                break;
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                // O Ultron só começa a ouvir com a permissão dada. Quem não tem acesso ao
                // microfone, neste caso, é o serviço de voz do Android.
                nome = "service-not-allowed";
                break;
            case SpeechRecognizer.ERROR_AUDIO:
                nome = "audio-capture";
                break;
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                nome = "language-not-supported";
                break;
            default:
                nome = "erro " + erro;
        }
        retorno.avisar("erro", vez, nome);
    }

    /** O volume da sua voz, que faz o holograma vibrar. Vai de -2 a 10, mais ou menos. */
    @Override
    public void onRmsChanged(float volume) {
        if (volume > 1) retorno.avisar("nivel", vez, String.valueOf(volume / 10));
    }

    @Override
    public void onReadyForSpeech(Bundle dados) {
    }

    @Override
    public void onBeginningOfSpeech() {
    }

    @Override
    public void onBufferReceived(byte[] som) {
    }

    @Override
    public void onEndOfSpeech() {
    }

    @Override
    public void onEvent(int tipo, Bundle dados) {
    }
}
