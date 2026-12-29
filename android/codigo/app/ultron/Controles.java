package app.ultron;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.provider.Settings;
import android.view.KeyEvent;

/**
 * Muda o volume, o toque, o brilho e outros ajustes do celular. Alguns só funcionam depois
 * que você libera em uma tela do Android: quando falta, ela abre sozinha.
 */
class Controles {
    /** Devolve um texto vazio se deu certo, ou o que você precisa saber. */
    static String fazer(Activity app, String acao, String valor, String texto) {
        switch (acao) {
            case "volume": return volume(app, texto, valor);
            case "som": return som(app, valor);
            case "nao_perturbe": return naoPerturbe(app, valor.equals("ligar"));
            case "brilho": return brilho(app, valor);
            case "girar_tela":
                return ajustar(app, Settings.System.ACCELEROMETER_ROTATION, valor.equals("ligar") ? 1 : 0);
            case "tela_acesa":
                return ajustar(app, Settings.System.SCREEN_OFF_TIMEOUT, Integer.parseInt(valor) * 60_000);
            case "musica": return musica(app, valor);
            case "bateria": return bateria(app);
            case "configuracao": return configuracao(app, valor);
            default: throw new IllegalArgumentException(acao);
        }
    }

    // ---------------------------------------------------------------- som
    private static int canal(String nome) {
        switch (nome) {
            case "toque": return AudioManager.STREAM_RING;
            case "notificacao": return AudioManager.STREAM_NOTIFICATION;
            case "alarme": return AudioManager.STREAM_ALARM;
            case "ligacao": return AudioManager.STREAM_VOICE_CALL;
            default: return AudioManager.STREAM_MUSIC;
        }
    }

    private static String volume(Activity app, String qual, String valor) {
        AudioManager som = app.getSystemService(AudioManager.class);
        int canal = canal(qual);
        int maximo = som.getStreamMaxVolume(canal);
        int minimo = Build.VERSION.SDK_INT >= 28 ? som.getStreamMinVolume(canal) : 0;
        int passo = Math.max(1, Math.round(maximo * 0.15f));
        int novo;
        if (valor.equals("aumentar")) novo = som.getStreamVolume(canal) + passo;
        else if (valor.equals("diminuir")) novo = som.getStreamVolume(canal) - passo;
        else novo = Math.round(maximo * Integer.parseInt(valor) / 100f);
        novo = Math.max(minimo, Math.min(maximo, novo));
        boolean toca = canal == AudioManager.STREAM_RING || canal == AudioManager.STREAM_NOTIFICATION;
        try {
            // No silencioso ou no vibrar, o Android não deixa subir o volume do toque.
            if (toca && novo > 0 && som.getRingerMode() != AudioManager.RINGER_MODE_NORMAL) {
                som.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
            }
            som.setStreamVolume(canal, novo, AudioManager.FLAG_SHOW_UI);
        } catch (SecurityException semPermissao) {
            return pedirPerturbe(app);
        }
        int ficou = som.getStreamVolume(canal);
        if (ficou != novo) {
            return "O Android não deixou: o volume ficou em " + Math.round(100f * ficou / maximo) + "%.";
        }
        return Character.isDigit(valor.charAt(0)) ? ""
                : "Volume do celular agora em " + Math.round(100f * ficou / maximo) + "%.";
    }

    private static String som(Activity app, String modo) {
        AudioManager som = app.getSystemService(AudioManager.class);
        int qual = modo.equals("normal") ? AudioManager.RINGER_MODE_NORMAL
                : modo.equals("vibrar") ? AudioManager.RINGER_MODE_VIBRATE : AudioManager.RINGER_MODE_SILENT;
        try {
            som.setRingerMode(qual);
        } catch (SecurityException semPermissao) {
            return pedirPerturbe(app);
        }
        return som.getRingerMode() == qual ? "" : "O Android não deixou mudar o modo do toque.";
    }

    static boolean podePerturbe(Context contexto) {
        return contexto.getSystemService(NotificationManager.class).isNotificationPolicyAccessGranted();
    }

    private static String naoPerturbe(Activity app, boolean ligar) {
        if (!podePerturbe(app)) return pedirPerturbe(app);
        // Os contatos favoritos e os alarmes continuam tocando, como você escolheu no Android.
        app.getSystemService(NotificationManager.class).setInterruptionFilter(ligar
                ? NotificationManager.INTERRUPTION_FILTER_PRIORITY : NotificationManager.INTERRUPTION_FILTER_ALL);
        return "";
    }

    static String pedirPerturbe(Activity app) {
        abrir(app, new Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS));
        return "Falta uma permissão do Android. Na tela que abriu, toque em Ultron, permita o acesso ao "
                + "\"Não perturbe\" e peça de novo.";
    }

    /** Aperta as teclas de música: servem para o aplicativo que tocou por último. */
    private static String musica(Activity app, String acao) {
        int tecla = acao.equals("tocar") ? KeyEvent.KEYCODE_MEDIA_PLAY
                : acao.equals("pausar") ? KeyEvent.KEYCODE_MEDIA_PAUSE
                : acao.equals("proxima") ? KeyEvent.KEYCODE_MEDIA_NEXT : KeyEvent.KEYCODE_MEDIA_PREVIOUS;
        AudioManager som = app.getSystemService(AudioManager.class);
        som.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, tecla));
        som.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, tecla));
        return "";
    }

    // ---------------------------------------------------------------- tela
    static String pedirAjustes(Activity app) {
        abrir(app, new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.parse("package:" + app.getPackageName())));
        return "Falta uma permissão do Android. Na tela que abriu, ligue \"Permitir modificar configurações\" "
                + "e peça de novo.";
    }

    private static String ajustar(Activity app, String nome, int valor) {
        if (!Settings.System.canWrite(app)) return pedirAjustes(app);
        Settings.System.putInt(app.getContentResolver(), nome, valor);
        return "";
    }

    private static String brilho(Activity app, String valor) {
        boolean automatico = valor.equals("automatico");
        String falta = ajustar(app, Settings.System.SCREEN_BRIGHTNESS_MODE, automatico
                ? Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC : Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL);
        if (automatico || !falta.isEmpty()) return falta;
        // Nunca totalmente escura: você precisa enxergar para voltar atrás.
        return ajustar(app, Settings.System.SCREEN_BRIGHTNESS, Math.max(5, Math.round(2.55f * Integer.parseInt(valor))));
    }

    // ---------------------------------------------------------------- outros
    private static String bateria(Activity app) {
        BatteryManager bateria = app.getSystemService(BatteryManager.class);
        int resta = bateria.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        if (resta < 0 || resta > 100) return "O celular não informou a bateria.";
        return "Bateria do celular: " + resta + "%" + (bateria.isCharging() ? ", carregando." : ".");
    }

    /** O que o Android não deixa nenhum aplicativo mudar abre na tela certa. */
    private static String configuracao(Activity app, String qual) {
        String tela;
        switch (qual) {
            case "wi-fi":
                tela = Build.VERSION.SDK_INT >= 29 ? Settings.Panel.ACTION_WIFI : Settings.ACTION_WIFI_SETTINGS;
                break;
            case "internet":
                tela = Build.VERSION.SDK_INT >= 29 ? Settings.Panel.ACTION_INTERNET_CONNECTIVITY
                        : Settings.ACTION_WIRELESS_SETTINGS;
                break;
            case "bluetooth": tela = Settings.ACTION_BLUETOOTH_SETTINGS; break;
            case "localizacao": tela = Settings.ACTION_LOCATION_SOURCE_SETTINGS; break;
            case "aviao": tela = Settings.ACTION_AIRPLANE_MODE_SETTINGS; break;
            case "som": tela = Settings.ACTION_SOUND_SETTINGS; break;
            case "tela": tela = Settings.ACTION_DISPLAY_SETTINGS; break;
            case "bateria": tela = Settings.ACTION_BATTERY_SAVER_SETTINGS; break;
            case "aplicativos": tela = Settings.ACTION_APPLICATION_SETTINGS; break;
            case "armazenamento": tela = Settings.ACTION_INTERNAL_STORAGE_SETTINGS; break;
            case "data e hora": tela = Settings.ACTION_DATE_SETTINGS; break;
            case "acessibilidade": tela = Settings.ACTION_ACCESSIBILITY_SETTINGS; break;
            case "seguranca": tela = Settings.ACTION_SECURITY_SETTINGS; break;
            case "idioma": tela = Settings.ACTION_LOCALE_SETTINGS; break;
            case "roteador": tela = "android.settings.TETHER_SETTINGS"; break;
            default: tela = Settings.ACTION_SETTINGS;
        }
        // Alguns celulares não têm a tela exata: a geral sempre existe.
        if (!abrir(app, new Intent(tela))) abrir(app, new Intent(Settings.ACTION_SETTINGS));
        return "";
    }

    static boolean abrir(Activity app, Intent pedido) {
        try {
            app.startActivity(pedido);
            return true;
        } catch (ActivityNotFoundException | SecurityException semEssaTela) {
            return false;
        }
    }
}
