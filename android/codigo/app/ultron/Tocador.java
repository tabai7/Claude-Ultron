package app.ultron;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.util.Locale;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;

/** Toca, um atrás do outro, os pedaços que o Android leu, já com a voz do Ultron. */
class Tocador extends Thread {
    private static final int ESPERA = 20;

    private final BlockingQueue<File> fila = new LinkedBlockingQueue<>();
    private final int total;
    private final Consumer<String> nivel;
    private final Runnable fim;
    private volatile boolean parado;

    /** "fim" não é chamado se alguém mandar parar. */
    Tocador(int total, Consumer<String> nivel, Runnable fim) {
        this.total = total;
        this.nivel = nivel;
        this.fim = fim;
    }

    void receber(File arquivo) {
        fila.add(arquivo);
    }

    void parar() {
        parado = true;
        interrupt();
    }

    @Override
    public void run() {
        AudioTrack saida = null;
        try {
            for (int i = 0; i < total && !parado; i++) {
                File arquivo = fila.poll(ESPERA, TimeUnit.SECONDS);
                if (arquivo == null) break;
                Metal som = Metal.abrir(Files.readAllBytes(arquivo.toPath()));
                arquivo.delete();
                if (som == null) break;
                som = som.aplicar();
                if (saida == null || saida.getSampleRate() != som.ritmo) {
                    encerrar(saida);
                    saida = abrir(som.ritmo);
                }
                tocar(saida, som);
            }
        } catch (InterruptedException aviso) {
            parado = true;
        } catch (IOException | RuntimeException erro) {
            // Sem o arquivo ou sem alto-falante: o texto continua na tela.
        }
        if (parado && saida != null) saida.pause();
        else encerrar(saida);
        if (parado && saida != null) saida.release();
        if (!parado) fim.run();
    }

    private static AudioTrack abrir(int ritmo) {
        int minimo = AudioTrack.getMinBufferSize(ritmo, AudioFormat.CHANNEL_OUT_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        AudioTrack saida = new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(ritmo)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(Math.max(minimo, ritmo / 2)).build();
        saida.play();
        return saida;
    }

    private void tocar(AudioTrack saida, Metal som) {
        int bloco = som.ritmo / 15;
        for (int i = 0; i < som.pontos.length && !parado; i += bloco) {
            int tamanho = Math.min(bloco, som.pontos.length - i);
            int maior = 0;
            for (int n = i; n < i + tamanho; n++) maior = Math.max(maior, Math.abs(som.pontos[n]));
            nivel.accept(String.format(Locale.ROOT, "%.2f", maior / 32768f));
            if (saida.write(som.pontos, i, tamanho) < 0) throw new IllegalStateException("sem som");
        }
    }

    /** Espera terminar de tocar o que já foi entregue ao alto-falante. */
    private static void encerrar(AudioTrack saida) {
        if (saida == null) return;
        saida.stop();
        try {
            Thread.sleep(1000L * saida.getBufferSizeInFrames() / saida.getSampleRate() + 100);
        } catch (InterruptedException aviso) {
            Thread.currentThread().interrupt();
        }
        saida.release();
    }
}
