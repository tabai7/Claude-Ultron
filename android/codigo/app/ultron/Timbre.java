package app.ultron;

import java.util.Arrays;

/** Mede se uma voz é grave ou aguda. O Android não conta se ela é de homem ou de mulher. */
class Timbre {
    /** Vozes de homem ficam perto de 120 vibrações por segundo, e as de mulher, de 210. */
    static final double LIMITE = 165;
    private static final int GRAVE = 70;
    private static final int AGUDO = 350;

    private Timbre() {
    }

    /** Vibrações por segundo da voz, ou 0 se não der para saber. */
    static double medir(short[] som, int ritmo) {
        int salto = Math.max(1, ritmo / 8000);
        double[] pontos = new double[som.length / salto];
        for (int i = 0; i < pontos.length; i++) {
            for (int n = 0; n < salto; n++) pontos[i] += som[i * salto + n];
        }
        double passos = (double) ritmo / salto;
        int maior = (int) (passos / GRAVE);
        int menor = (int) (passos / AGUDO);
        int janela = maior * 2;
        double[] alturas = new double[pontos.length / janela + 1];
        int achadas = 0;
        double forte = 0;
        for (int i = 0; i + janela + maior <= pontos.length; i += janela) {
            forte = Math.max(forte, semelhanca(pontos, i, janela, 0));
        }
        for (int i = 0; i + janela + maior <= pontos.length; i += janela) {
            double energia = semelhanca(pontos, i, janela, 0);
            if (energia == 0 || energia < forte * 0.05) continue; // silêncio
            double[] iguais = new double[maior + 1];
            double melhor = 0;
            for (int atraso = menor; atraso <= maior; atraso++) {
                double outra = semelhanca(pontos, i + atraso, janela, 0);
                iguais[atraso] = outra == 0 ? 0
                        : semelhanca(pontos, i, janela, atraso) / Math.sqrt(energia * outra);
                melhor = Math.max(melhor, iguais[atraso]);
            }
            if (melhor < 0.6) continue; // um som sem tom, como "s"
            for (int atraso = menor + 1; atraso < maior; atraso++) {
                // O primeiro pico alto. Os seguintes são repetições dele, mais graves.
                if (iguais[atraso] >= melhor * 0.88 && iguais[atraso] >= iguais[atraso - 1]
                        && iguais[atraso] >= iguais[atraso + 1]) {
                    alturas[achadas++] = passos / atraso;
                    break;
                }
            }
        }
        if (achadas < 3) return 0;
        Arrays.sort(alturas, 0, achadas);
        return alturas[achadas / 2];
    }

    private static double semelhanca(double[] pontos, int inicio, int quantos, int atraso) {
        double soma = 0;
        for (int i = inicio; i < inicio + quantos; i++) soma += pontos[i] * pontos[i + atraso];
        return soma;
    }
}
