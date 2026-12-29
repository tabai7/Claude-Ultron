package app.ultron;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.net.Uri;
import android.provider.AlarmClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Cumpre os pedidos que o Ultron faz ao celular. Só existe o que está nesta lista. Nada
 * aqui liga para alguém nem envia mensagens: a tela abre preenchida, e você confirma.
 */
class Acoes {
    private static final String[] WHATSAPP = {"com.whatsapp", "com.whatsapp.w4b"};

    /** Devolve um texto vazio se deu certo, ou a explicação do problema. */
    static String fazer(Activity app, String pedido) {
        try {
            JSONObject ordem = new JSONObject(pedido);
            String valor = ordem.optString("valor");
            String texto = ordem.optString("texto");
            switch (ordem.getString("acao")) {
                case "alarme":
                    String[] hora = valor.split(":");
                    return abrir(app, new Intent(AlarmClock.ACTION_SET_ALARM)
                            .putExtra(AlarmClock.EXTRA_HOUR, Integer.parseInt(hora[0]))
                            .putExtra(AlarmClock.EXTRA_MINUTES, Integer.parseInt(hora[1]))
                            .putExtra(AlarmClock.EXTRA_MESSAGE, texto)
                            .putExtra(AlarmClock.EXTRA_SKIP_UI, true));
                case "timer":
                    return abrir(app, new Intent(AlarmClock.ACTION_SET_TIMER)
                            .putExtra(AlarmClock.EXTRA_LENGTH, Integer.parseInt(valor) * 60)
                            .putExtra(AlarmClock.EXTRA_MESSAGE, texto)
                            .putExtra(AlarmClock.EXTRA_SKIP_UI, true));
                case "lanterna":
                    return lanterna(app, valor.equals("ligar"));
                case "ligar":
                    return abrir(app, new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", valor, null)));
                case "whatsapp":
                    return whatsapp(app, valor, texto);
                case "mapa":
                    return abrir(app, new Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(valor))));
                case "aplicativo":
                    return aplicativo(app, valor);
                case "mensagens":
                    return Mensagens.ler(app, true, valor);
                case "notificacoes":
                    return Mensagens.ler(app, false, valor);
                case "volume":
                case "som":
                case "nao_perturbe":
                case "brilho":
                case "girar_tela":
                case "tela_acesa":
                case "musica":
                case "bateria":
                case "configuracao":
                    return Controles.fazer(app, ordem.getString("acao"), valor, texto);
                default:
                    return "Este aplicativo ainda não sabe fazer isso. Atualize o Ultron no celular.";
            }
        } catch (JSONException | RuntimeException erro) {
            return "O celular não conseguiu fazer isso.";
        }
    }

    private static String abrir(Activity app, Intent pedido) {
        try {
            app.startActivity(pedido);
            return "";
        } catch (ActivityNotFoundException erro) {
            return "O celular não tem um aplicativo para isso.";
        }
    }

    private static String lanterna(Activity app, boolean ligada) {
        CameraManager cameras = (CameraManager) app.getSystemService(Context.CAMERA_SERVICE);
        try {
            for (String uma : cameras.getCameraIdList()) {
                Boolean temLuz = cameras.getCameraCharacteristics(uma).get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                if (Boolean.TRUE.equals(temLuz)) {
                    cameras.setTorchMode(uma, ligada);
                    return "";
                }
            }
            return "Este celular não tem lanterna.";
        } catch (CameraAccessException erro) {
            return "A câmera está em uso. Feche-a e tente de novo.";
        }
    }

    private static String whatsapp(Activity app, String numero, String texto) {
        for (String pacote : WHATSAPP) {
            Intent pedido = numero.isEmpty()
                    ? new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto)
                    : new Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/" + numero + "?text=" + Uri.encode(texto)));
            if (abrir(app, pedido.setPackage(pacote)).isEmpty()) return "";
        }
        return "Não encontrei o WhatsApp neste celular.";
    }

    /** Um nome igual vale mais que um parecido. Com vários parecidos, você escolhe. */
    private static String aplicativo(Activity app, String nome) {
        Intent todos = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> parecidos = new ArrayList<>();
        List<String> nomes = new ArrayList<>();
        for (ResolveInfo um : app.getPackageManager().queryIntentActivities(todos, 0)) {
            String este = um.loadLabel(app.getPackageManager()).toString();
            if (simples(este).equals(simples(nome))) return iniciar(app, um);
            if (simples(este).contains(simples(nome))) {
                parecidos.add(um);
                nomes.add(este);
            }
        }
        if (parecidos.size() == 1) return iniciar(app, parecidos.get(0));
        if (parecidos.isEmpty()) return "Não encontrei esse aplicativo no celular: " + nome;
        return "Qual deles? " + String.join(", ", nomes.subList(0, Math.min(10, nomes.size())));
    }

    private static String iniciar(Activity app, ResolveInfo um) {
        return abrir(app, new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClassName(um.activityInfo.packageName, um.activityInfo.name)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    static String simples(String texto) {
        return Normalizer.normalize(texto, Normalizer.Form.NFD).replaceAll("\\p{M}", "").trim().toLowerCase(Locale.ROOT);
    }
}
