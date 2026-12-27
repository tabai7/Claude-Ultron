package app.ultron;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;

/** Dá a uma voz comum o som grave e metálico do Ultron. O notebook faz igual em locutor.py. */
class Metal {
    private static final double GRAVE = 0.86;
    private static final double TUBO = 0.0053;
    private static final double[] REPETICOES = {0.7, 0.5, 0.35, 0.24};
    private static final int TREMOR = 60;
    private static final double FORCA_DO_TREMOR = 0.3;
    private static final double VOLUME = 0.7;
    private static final int TETO = 30000;
    private static final int PEDACO = 220;

    final short[] pontos;
    final int ritmo;

    private Metal(short[] pontos, int ritmo) {
        this.pontos = pontos;
        this.ritmo = ritmo;
    }

    /** Lê um arquivo WAV simples. Devolve null se ele estiver em outro formato. */
    static Metal abrir(byte[] arquivo) {
        ByteBuffer dados = ByteBuffer.wrap(arquivo).order(ByteOrder.LITTLE_ENDIAN);
        if (arquivo.length < 44 || dados.getInt(0) != 0x46464952) return null; // "RIFF"
        int ritmo = 0;
        for (int i = 12; i + 8 <= arquivo.length; ) {
            int nome = dados.getInt(i);
            int tamanho = dados.getInt(i + 4);
            if (nome == 0x20746d66) { // "fmt "
                if (dados.getShort(i + 10) != 1 || dados.getShort(i + 22) != 16) return null;
                ritmo = dados.getInt(i + 12);
            }
            if (nome == 0x61746164) { // "data"
                int resta = arquivo.length - i - 8;
                if (tamanho < 0 || tamanho > resta) tamanho = resta;
                short[] pontos = new short[tamanho / 2];
                dados.position(i + 8);
                dados.asShortBuffer().get(pontos);
                return ritmo < 4000 ? null : new Metal(pontos, ritmo);
            }
            if (tamanho < 0 || tamanho > arquivo.length) return null;
            i += 8 + tamanho + tamanho % 2;
        }
        return null;
    }

    Metal aplicar() {
        int volta = (int) ((double) ritmo / TREMOR + 0.5);
        double[] tremido = new double[pontos.length];
        for (int i = 0; i < pontos.length; i++) {
            double onda = Math.sin(2 * Math.PI * (i % volta) / volta);
            tremido[i] = pontos[i] * (1 - FORCA_DO_TREMOR + FORCA_DO_TREMOR * onda);
        }
        int atraso = (int) (ritmo * TUBO + 0.5);
        double[] novo = new double[pontos.length + atraso * REPETICOES.length];
        double maior = 0;
        for (int i = 0; i < novo.length; i++) {
            double soma = i < tremido.length ? tremido[i] : 0;
            for (int n = 0; n < REPETICOES.length; n++) {
                int antes = i - atraso * (n + 1);
                if (antes >= 0 && antes < tremido.length) soma += REPETICOES[n] * tremido[antes];
            }
            novo[i] = soma;
            maior = Math.max(maior, Math.abs(soma));
        }
        double volume = maior == 0 ? VOLUME : Math.min(VOLUME, TETO / maior);
        short[] pronto = new short[novo.length];
        for (int i = 0; i < novo.length; i++) pronto[i] = (short) (novo[i] * volume);
        return new Metal(pronto, (int) (ritmo * GRAVE + 0.5));
    }

    /** Separa em pedaços curtos, de preferência no fim de uma frase, para falar logo. */
    static List<String> dividir(String texto) {
        List<String> pedacos = new ArrayList<>();
        StringBuilder atual = new StringBuilder();
        for (String frase : texto.split("(?<=[.!?;\n])(?![.!?;\n])")) {
            if (atual.length() > 0 && atual.length() + frase.length() > PEDACO) {
                guardar(pedacos, atual);
            }
            atual.append(frase);
            while (atual.length() > PEDACO) {
                int corte = atual.lastIndexOf(" ", PEDACO);
                if (corte <= 0) corte = PEDACO;
                guardar(pedacos, new StringBuilder(atual.substring(0, corte)));
                atual.delete(0, corte);
            }
        }
        guardar(pedacos, atual);
        return pedacos;
    }

    private static void guardar(List<String> pedacos, StringBuilder atual) {
        String texto = atual.toString().trim();
        atual.setLength(0);
        if (texto.codePoints().anyMatch(Character::isLetterOrDigit)) pedacos.add(texto);
    }
}
