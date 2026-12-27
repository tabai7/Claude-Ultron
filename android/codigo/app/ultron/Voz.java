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

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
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

    private static final int ESPERA_DA_INTERNET = 6000;
    private static final String MEDIDA = "medida ";
    private static final String AMOSTRA = "Bom dia. Eu leio as suas respostas com esta voz.";

    private final Context contexto;
    private final Retorno retorno;
    private final TextToSpeech leitor;
    private SpeechRecognizer escuta;
    private final Handler tela = new Handler(Looper.getMainLooper());
    private final Map<String, Voice> vozes = new ConcurrentSkipListMap<>();
    private volatile Voice padrao;
    private volatile boolean temVoz;
    private Tocador tocador;
    private List<String> pedacos = new ArrayList<>();
    private int tentativa;
    private int esperado;
    private boolean daInternet;
    private int vez;

    Voz(Context contexto, Retorno retorno) {
        this.contexto = contexto;
        this.retorno = retorno;
        leitor = new TextToSpeech(contexto, this::prepararLeitor);
    }

    private void prepararLeitor(int situacao) {
        if (situacao != TextToSpeech.SUCCESS) return;
        try {
            Set<Voice> todas = leitor.getVoices();
            if (todas != null) {
                for (Voice uma : todas) {
                    if (brasileira(uma)) vozes.put(uma.getName(), uma);
                }
            }
            padrao = acharPadrao();
        } catch (RuntimeException erro) {
            return; // O serviço de voz deste celular está com defeito: fica sem falar.
        }
        if (vozes.isEmpty() && padrao == null) return;
        leitor.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String nome) {
            }

            @Override
            public void onDone(String nome) {
                if (nome.startsWith(MEDIDA)) medir(nome.substring(MEDIDA.length()));
                else tela.post(() -> leuPedaco(nome));
            }

            @Override
            public void onError(String nome) {
                if (nome.startsWith(MEDIDA)) amostra(nome.substring(MEDIDA.length())).delete();
                else tela.post(() -> falhou(nome));
            }
        });
        temVoz = true;
        pedirAmostras();
        retorno.avisar("pronta", 0, "");
    }

    /**
     * Grava uma frase, sem tocar, com cada voz do celular que ainda não foi medida. A da
     * internet é a mesma pessoa, com outra qualidade: nada sai do celular. Se uma leitura
     * de verdade começar no meio, o que faltou fica para a próxima vez.
     */
    private void pedirAmostras() {
        for (Voice uma : vozes.values()) {
            if (uma.isNetworkConnectionRequired() || altura(uma) > 0) continue;
            leitor.setVoice(uma);
            leitor.synthesizeToFile(AMOSTRA, new Bundle(), amostra(uma.getName()), MEDIDA + uma.getName());
        }
    }

    private File amostra(String nome) {
        return new File(contexto.getCacheDir(), MEDIDA + nome.replaceAll("[^A-Za-z0-9-]", "_"));
    }

    private void medir(String nome) {
        File arquivo = amostra(nome);
        try {
            Metal som = Metal.abrir(Files.readAllBytes(arquivo.toPath()));
            double altura = som == null ? 0 : Timbre.medir(som.pontos, som.ritmo);
            if (altura == 0) return;
            contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE).edit()
                    .putFloat(MEDIDA + pessoa(nome), (float) altura).apply();
        } catch (IOException erro) {
            return; // Fica para a próxima vez.
        } finally {
            arquivo.delete();
        }
        tela.post(() -> {
            padrao = acharPadrao();
            retorno.avisar("vozes", 0, "");
        });
    }

    /** O nome sem o final, que é igual na voz do celular e na da internet. */
    private static String pessoa(String nome) {
        return nome.replaceAll("-(local|network)$", "");
    }

    /** Vibrações por segundo, ou 0 se a voz ainda não foi medida. */
    private float altura(Voice uma) {
        return contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE)
                .getFloat(MEDIDA + pessoa(uma.getName()), 0);
    }

    private boolean deHomem(Voice uma) {
        float altura = altura(uma);
        return altura > 0 && altura < Timbre.LIMITE;
    }

    /** Só as vozes de homem. Se o celular não tiver nenhuma, todas, para não ficar mudo. */
    private List<Voice> oferecidas() {
        List<Voice> todas = new ArrayList<>(vozes.values());
        List<Voice> homens = new ArrayList<>();
        boolean noCelular = false;
        for (Voice uma : todas) {
            if (!deHomem(uma)) continue;
            homens.add(uma);
            noCelular |= !uma.isNetworkConnectionRequired();
        }
        return noCelular ? homens : todas;
    }

    /** Procura uma voz que funcione sem enviar o texto a ninguém. */
    private Voice acharPadrao() {
        Voice preferida = leitor.getDefaultVoice();
        List<Voice> lista = oferecidas();
        boolean serve = brasileira(preferida) && !preferida.isNetworkConnectionRequired();
        if (serve && (lista.contains(preferida) || lista.size() == vozes.size())) return preferida;
        for (Voice uma : lista) {
            if (!uma.isNetworkConnectionRequired()) return uma;
        }
        return null;
    }

    /** A voz que você escolheu ou, se ela não existir mais, a padrão. */
    private Voice escolhida() {
        Voice uma = vozes.get(guardada());
        return uma == null || !oferecidas().contains(uma) ? padrao : uma;
    }

    private String guardada() {
        return contexto.getSharedPreferences("ultron", Context.MODE_PRIVATE).getString("quem fala", "");
    }

    /** O nome da voz que está em uso de verdade. */
    String emUso() {
        Voice uma = escolhida();
        return uma == null ? "" : uma.getName();
    }

    String vozes() {
        JSONArray lista = new JSONArray();
        try {
            for (Voice uma : oferecidas()) {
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

    /** O Android grava cada pedaço em um arquivo, e o Tocador dá a ele a voz do Ultron. */
    void dizer(String texto, int novaVez) {
        calar();
        vez = novaVez;
        pedacos = Metal.dividir(texto);
        Voice quem = escolhida();
        if (quem == null || pedacos.isEmpty()) {
            retorno.avisar("calado", vez, "");
            return;
        }
        tocador = new Tocador(pedacos.size(),
                (nivel) -> retorno.avisar("nivel", novaVez, nivel),
                () -> tela.post(() -> acabou(novaVez)));
        tocador.start();
        pedir(quem, 0);
    }

    private void pedir(Voice quem, int primeiro) {
        tentativa++;
        daInternet = quem.isNetworkConnectionRequired();
        leitor.stop();
        leitor.setVoice(quem);
        for (int i = primeiro; i < pedacos.size(); i++) {
            leitor.synthesizeToFile(pedacos.get(i), new Bundle(), arquivo(i), tentativa + " " + i);
        }
        vigiar(primeiro);
    }

    /** O Android nem sempre conta que a voz da internet falhou: espera um pouco e troca. */
    private void vigiar(int numero) {
        esperado = numero;
        if (!daInternet || numero >= pedacos.size()) return;
        String nome = tentativa + " " + numero;
        tela.postDelayed(() -> {
            if (esperado == numero) falhou(nome);
        }, ESPERA_DA_INTERNET);
    }

    private File arquivo(int pedaco) {
        return new File(contexto.getCacheDir(), "fala-" + tentativa + "-" + pedaco + ".wav");
    }

    /** O número do pedaço, ou -1 se ele for de uma leitura que já foi interrompida. */
    private int pedaco(String nome) {
        String[] partes = nome.split(" ");
        return tocador != null && partes[0].equals(String.valueOf(tentativa))
                ? Integer.parseInt(partes[1]) : -1;
    }

    private void leuPedaco(String nome) {
        int numero = pedaco(nome);
        if (numero < 0) return;
        tocador.receber(arquivo(numero));
        vigiar(numero + 1);
    }

    private void falhou(String nome) {
        int numero = pedaco(nome);
        if (numero < 0) return;
        // Sem internet, a voz escolhida falha: continua com a do próprio celular.
        if (daInternet && padrao != null) {
            pedir(padrao, numero);
            return;
        }
        calar();
        retorno.avisar("calado", vez, "");
    }

    private void acabou(int qual) {
        if (qual != vez || tocador == null) return;
        calar();
        retorno.avisar("calado", vez, "");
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
        if (tocador != null) {
            tocador.parar();
            tocador = null;
            tentativa++;
            apagarSobras();
        }
        if (escuta == null) return;
        escuta.cancel();
        escuta.destroy();
        escuta = null;
    }

    private void apagarSobras() {
        File[] sobras = contexto.getCacheDir().listFiles((pasta, nome) -> nome.startsWith("fala-"));
        if (sobras == null) return;
        for (File uma : sobras) uma.delete();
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
