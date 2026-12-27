package app.ultron;

import android.Manifest;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/**
 * Percebe que você chegou em casa pela localização, mesmo com o notebook desligado. O
 * lugar da casa fica só neste celular: não vai para o notebook nem para o Gemini.
 */
class Casa {
    private static final float RAIO = 150; // metros
    /** Um pouco mais longe, para não contar a saída e a volta quando o sinal balança. */
    private static final float SAIU = 300;
    private static final float IMPRECISO = 500;
    private static final long ESPERA = 30_000;
    private static final long MINUTO = 60_000;
    /** 90 km/h: mais rápido que isso, a chegada é percebida no minuto seguinte. */
    private static final float METROS_POR_SEGUNDO = 25;

    static boolean definida(Context contexto) {
        return Notebook.dados(contexto).contains("casa_lat");
    }

    static boolean permitida(Context contexto) {
        return tem(contexto, Manifest.permission.ACCESS_FINE_LOCATION)
                && (Build.VERSION.SDK_INT < 29 || tem(contexto, Manifest.permission.ACCESS_BACKGROUND_LOCATION));
    }

    static boolean tem(Context contexto, String permissao) {
        return contexto.checkSelfPermission(permissao) == PackageManager.PERMISSION_GRANTED;
    }

    static void esquecer(Context contexto) {
        Notebook.dados(contexto).edit().remove("casa_lat").remove("casa_lon").remove("casa_fora")
                .remove("casa_olhou").remove("casa_intervalo").apply();
    }

    /** Guarda o lugar onde você está agora. Devolve null, no retorno, se não conseguir. */
    static void definir(Context contexto, Consumer<Location> retorno) {
        procurar(contexto, local -> {
            if (local == null || local.getAccuracy() > IMPRECISO) {
                retorno.accept(null);
                return;
            }
            Notebook.dados(contexto).edit().putString("casa_lat", "" + local.getLatitude())
                    .putString("casa_lon", "" + local.getLongitude()).putBoolean("casa_fora", false).apply();
            retorno.accept(local);
        });
    }

    /** Vê onde o celular está e diz daqui a quantos milésimos vale a pena olhar de novo. */
    static void olhar(Context contexto, Consumer<Long> retorno) {
        if (!definida(contexto) || !permitida(contexto)) {
            retorno.accept(15 * MINUTO);
            return;
        }
        procurar(contexto, local -> {
            SharedPreferences dados = Notebook.dados(contexto);
            if (local == null || local.getAccuracy() > IMPRECISO) {
                retorno.accept(5 * MINUTO);
                return;
            }
            float[] distancia = new float[1];
            Location.distanceBetween(local.getLatitude(), local.getLongitude(),
                    Double.parseDouble(dados.getString("casa_lat", "0")),
                    Double.parseDouble(dados.getString("casa_lon", "0")), distancia);
            dados.edit().putLong("casa_olhou", System.currentTimeMillis()).apply();
            boolean fora = dados.getBoolean("casa_fora", false);
            if (distancia[0] - local.getAccuracy() > SAIU) {
                dados.edit().putBoolean("casa_fora", true).apply();
            } else if (fora && distancia[0] - Math.min(local.getAccuracy(), 100) < RAIO) {
                chegou(contexto);
            }
            retorno.accept(proximaVez(dados, distancia[0]));
        });
    }

    /** Quanto mais perto de casa, mais vezes olha. Parado no mesmo lugar, olha menos. */
    private static long proximaVez(SharedPreferences dados, float distancia) {
        if (distancia < SAIU) return 10 * MINUTO;
        float antes = dados.getFloat("casa_distancia", -1);
        long intervalo = (long) Math.max(MINUTO, Math.min(15 * MINUTO, distancia / METROS_POR_SEGUNDO * 1000));
        if (Math.abs(antes - distancia) < 100) {
            intervalo = Math.max(intervalo, Math.min(10 * MINUTO, 2 * dados.getLong("casa_intervalo", MINUTO)));
        }
        dados.edit().putFloat("casa_distancia", distancia).putLong("casa_intervalo", intervalo).apply();
        return intervalo;
    }

    /** Diz se a localização garante que você não saiu, mesmo com o Wi-Fi desligado. */
    static boolean naoSaiu(Context contexto) {
        SharedPreferences dados = Notebook.dados(contexto);
        return definida(contexto) && !dados.getBoolean("casa_fora", false)
                && System.currentTimeMillis() - dados.getLong("casa_olhou", 0) < 30 * MINUTO;
    }

    /** Mostra o que você pediu para lembrar em casa, uma vez por chegada. */
    static synchronized void chegou(Context contexto) {
        SharedPreferences dados = Notebook.dados(contexto);
        long agora = System.currentTimeMillis();
        // O Wi-Fi e a localização podem perceber a mesma chegada quase juntos.
        boolean repetida = Math.abs(agora - dados.getLong("chegou_em", 0)) < MINUTO;
        dados.edit().remove("saiu_em").putBoolean("casa_fora", false).putLong("chegou_em", agora).apply();
        if (repetida) return;
        try {
            JSONArray lista = new JSONArray(dados.getString("em_casa", "[]"));
            StringBuilder texto = new StringBuilder();
            for (int i = 0; i < lista.length(); i++) {
                texto.append(i == 0 ? "" : "\n").append(lista.getString(i));
            }
            if (lista.length() > 0) Lembretes.chegouEmCasa(contexto, texto.toString());
        } catch (JSONException invalida) {
            throw new IllegalStateException(invalida);
        }
    }

    /** Tenta cada forma de localização que o celular tem, até uma responder. */
    private static void procurar(Context contexto, Consumer<Location> retorno) {
        LocationManager locais = contexto.getSystemService(LocationManager.class);
        List<String> formas = new ArrayList<>();
        if (Build.VERSION.SDK_INT >= 31) formas.add(LocationManager.FUSED_PROVIDER);
        formas.add(LocationManager.NETWORK_PROVIDER);
        formas.add(LocationManager.GPS_PROVIDER);
        formas.removeIf(uma -> !locais.getAllProviders().contains(uma) || !locais.isProviderEnabled(uma));
        tentar(locais, formas, retorno);
    }

    @SuppressWarnings("deprecation")
    private static void tentar(LocationManager locais, List<String> formas, Consumer<Location> retorno) {
        if (formas.isEmpty()) {
            retorno.accept(null);
            return;
        }
        String forma = formas.remove(0);
        Handler relogio = new Handler(Looper.getMainLooper());
        Consumer<Location> resposta = local -> {
            if (local == null) tentar(locais, formas, retorno);
            else retorno.accept(local);
        };
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                CancellationSignal desistir = new CancellationSignal();
                relogio.postDelayed(desistir::cancel, ESPERA);
                boolean[] respondeu = new boolean[1];
                Consumer<Location> umaVez = local -> {
                    if (respondeu[0]) return;
                    respondeu[0] = true;
                    relogio.removeCallbacksAndMessages(null);
                    resposta.accept(local);
                };
                // Cancelado, o Android pode não responder nada.
                relogio.postDelayed(() -> umaVez.accept(null), ESPERA + 1000);
                locais.getCurrentLocation(forma, desistir, relogio::post, umaVez);
                return;
            }
            LocationListener ouvinte = new LocationListener() {
                @Override
                public void onLocationChanged(Location local) {
                    relogio.removeCallbacksAndMessages(null);
                    resposta.accept(local);
                }

                @Override
                public void onStatusChanged(String nome, int estado, Bundle extras) {
                    // O Android antigo exige este método, que aqui não faz nada.
                }

                @Override
                public void onProviderEnabled(String nome) {
                    // Idem.
                }

                @Override
                public void onProviderDisabled(String nome) {
                    // Idem.
                }
            };
            relogio.postDelayed(() -> {
                locais.removeUpdates(ouvinte);
                resposta.accept(null);
            }, ESPERA);
            locais.requestSingleUpdate(forma, ouvinte, Looper.getMainLooper());
        } catch (SecurityException semPermissao) {
            retorno.accept(null);
        }
    }
}
