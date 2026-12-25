package app.ultron;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.media.AudioManager;
import android.net.Uri;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.SslErrorHandler;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.MessageDigest;
import java.util.Arrays;

/**
 * O aplicativo inteiro. Ele encontra o notebook no Wi-Fi, confere a identidade dele e
 * mostra o Ultron. A conversa e as tarefas ficam no notebook; só os próximos lembretes são
 * guardados aqui, em Lembretes.java.
 */
public class Principal extends Activity {
    static final int PORTA = 8766;
    static final int PORTA_BUSCA = 8767;
    static final String TELA_CONECTAR = "file:///android_asset/conectar.html";

    private static final int PEDIU_AVISOS = 0;
    private static final int PEDIU_MICROFONE = 1;

    private WebView tela;
    private Voz voz;
    private int vezEsperando;
    private SharedPreferences dados;
    private String endereco = "";
    private String[] recado = {"espera", "Abra o Ultron no notebook e use o mesmo Wi-Fi."};
    private boolean conectado;
    private boolean jaProcurou;

    @Override
    protected void onCreate(Bundle salvo) {
        super.onCreate(salvo);
        // Só este aplicativo consegue ler estes dados: endereço, identidade e senha.
        dados = getSharedPreferences("ultron", MODE_PRIVATE);
        tela = new WebView(this);
        tela.setBackgroundColor(getColor(R.color.fundo));
        WebSettings opcoes = tela.getSettings();
        opcoes.setJavaScriptEnabled(true);
        opcoes.setDomStorageEnabled(true);
        opcoes.setAllowFileAccess(false);
        opcoes.setTextZoom(100);
        tela.addJavascriptInterface(new Ponte(), "Aparelho");
        tela.setWebViewClient(new Navegacao());
        setContentView(tela);
        voz = new Voz(this, this::avisarPagina);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);

        endereco = dados.getString("endereco", "");
        if (dados.contains("identidade")) abrirNotebook(endereco);
        else tela.loadUrl(TELA_CONECTAR);
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true);
    }

    /** Fora da tela, o aplicativo não ouve nem fala. */
    @Override
    protected void onStop() {
        voz.calar();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        voz.encerrar();
        tela.destroy();
        super.onDestroy();
    }

    /** Confere se o notebook responde antes de abrir, para não deixar a tela vazia. */
    private void abrirNotebook(String novo) {
        endereco = novo;
        mostrarConexao("pensando", "Conectando…");
        new Thread(() -> {
            boolean responde;
            try (Socket conexao = new Socket()) {
                conexao.connect(new InetSocketAddress(novo, PORTA), 5000);
                responde = true;
            } catch (java.io.IOException semResposta) {
                responde = false;
            }
            boolean respondeu = responde;
            runOnUiThread(() -> {
                if (isDestroyed() || !novo.equals(endereco)) return;
                if (respondeu) carregarNotebook();
                else semResposta();
            });
        }).start();
    }

    private void carregarNotebook() {
        // Faz o Android conferir a identidade de novo, em vez de lembrar a última.
        tela.clearSslPreferences();
        // O que vem depois do "#" não é enviado pela rede: só a página o lê, e ela só
        // abre depois que a identidade do notebook foi conferida.
        String senha = Uri.encode(dados.getString("senha", ""));
        tela.loadUrl("https://" + endereco + ":" + PORTA + "/#" + senha);
    }

    /** O endereço do notebook pode ter mudado: procura uma vez antes de desistir. */
    private void semResposta() {
        if (!jaProcurou && dados.contains("identidade")) {
            jaProcurou = true;
            mostrarConexao("pensando", "Procurando o notebook no Wi-Fi…");
            procurar();
        } else {
            mostrarConexao("desligado", "Não consegui conectar em " + endereco
                    + ". O Ultron está aberto no notebook? No Windows, o Wi-Fi precisa estar "
                    + "como rede privada.");
        }
    }

    private void mostrarConexao(String estado, String texto) {
        recado = new String[] {estado, texto};
        conectado = false;
        tela.loadUrl(TELA_CONECTAR);
    }

    /** Desde o Android 13, cada aplicativo precisa pedir para mostrar avisos. */
    private void pedirAvisos() {
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, PEDIU_AVISOS);
        }
    }

    /** Na primeira vez, o Android pergunta se o aplicativo pode usar o microfone. */
    private void ouvir(int vez) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            voz.ouvir(vez);
        } else {
            vezEsperando = vez;
            requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, PEDIU_MICROFONE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int pedido, String[] nomes, int[] respostas) {
        if (pedido != PEDIU_MICROFONE) return;
        if (respostas.length > 0 && respostas[0] == PackageManager.PERMISSION_GRANTED) voz.ouvir(vezEsperando);
        else avisarPagina("erro", vezEsperando, "not-allowed");
    }

    /** Conta à página o que a voz está fazendo. */
    private void avisarPagina(String tipo, int vez, String texto) {
        runOnUiThread(() -> {
            if (isDestroyed()) return;
            if (tipo.equals("calado") || tipo.equals("erro")) tela.setKeepScreenOn(false);
            tela.evaluateJavascript(String.format("window.daVoz?.(%s, %s, %s)",
                    JSONObject.quote(tipo), vez, JSONObject.quote(texto)), null);
        });
    }

    /** Pergunta a todos os aparelhos do Wi-Fi qual deles é o notebook. */
    private void procurar() {
        new Thread(() -> {
            String achado = null;
            try (DatagramSocket conexao = new DatagramSocket()) {
                conexao.setBroadcast(true);
                conexao.setSoTimeout(1000);
                byte[] pergunta = "ULTRON?".getBytes();
                InetAddress todos = InetAddress.getByName("255.255.255.255");
                for (int vez = 0; vez < 3 && achado == null; vez++) {
                    conexao.send(new DatagramPacket(pergunta, pergunta.length, todos, PORTA_BUSCA));
                    DatagramPacket resposta = new DatagramPacket(new byte[64], 64);
                    try {
                        conexao.receive(resposta);
                        String texto = new String(resposta.getData(), 0, resposta.getLength());
                        if (texto.equals("ULTRON!")) achado = resposta.getAddress().getHostAddress();
                    } catch (java.net.SocketTimeoutException semResposta) {
                        // Tenta de novo: no Wi-Fi, uma mensagem pode se perder.
                    }
                }
            } catch (java.io.IOException semRede) {
                achado = null;
            }
            String resultado = achado;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                if (resultado != null) abrirNotebook(resultado);
                else mostrarConexao("desligado", "Não encontrei o notebook. Ele está ligado, com o "
                        + "Ultron aberto e no mesmo Wi-Fi?");
            });
        }).start();
    }

    private static String identidade(SslCertificate certificado) {
        return identidade(SslCertificate.saveState(certificado).getByteArray("x509-certificate"));
    }

    /** Resumo do certificado: é a identidade do notebook, impossível de imitar. */
    static String identidade(byte[] documento) {
        try {
            StringBuilder texto = new StringBuilder();
            for (byte parte : MessageDigest.getInstance("SHA-256").digest(documento)) {
                texto.append(String.format("%02X", parte));
            }
            return texto.toString();
        } catch (java.security.NoSuchAlgorithmException impossivel) {
            throw new IllegalStateException(impossivel);
        }
    }

    private class Navegacao extends WebViewClient {
        /** O certificado é do próprio notebook, então quem confere é o aplicativo. */
        @Override
        public void onReceivedSslError(WebView v, SslErrorHandler decisao, SslError erro) {
            String recebida = identidade(erro.getCertificate());
            String salva = dados.getString("identidade", null);
            if (recebida.equals(salva)) {
                decisao.proceed();
            } else if (salva != null) {
                decisao.cancel();
                mostrarConexao("permissao", "Bloqueado: o aparelho em " + endereco
                        + " não é o seu notebook. Nada foi enviado.");
            } else {
                conferirCodigo(recebida, decisao);
            }
        }

        private void conferirCodigo(String recebida, SslErrorHandler decisao) {
            String codigo = recebida.substring(0, 16).replaceAll("(.{4})(?!$)", "$1 ");
            new AlertDialog.Builder(Principal.this)
                    .setTitle("É o seu notebook?")
                    .setMessage("Compare com o código de segurança mostrado na janela preta do "
                            + "notebook:\n\n" + codigo)
                    .setCancelable(false)
                    .setPositiveButton("É igual", (d, b) -> {
                        dados.edit().putString("identidade", recebida).apply();
                        decisao.proceed();
                    })
                    .setNegativeButton("É diferente", (d, b) -> {
                        decisao.cancel();
                        mostrarConexao("permissao", "Conexão recusada. Nada foi enviado.");
                    })
                    .show();
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest pedido, WebResourceError erro) {
            if (!pedido.isForMainFrame() || pedido.getUrl().toString().startsWith("file:")) return;
            semResposta();
        }

        @Override
        public void onPageFinished(WebView v, String pagina) {
            if (!pagina.startsWith("https:") || conectado) return;
            conectado = true;
            jaProcurou = false;
            tela.clearHistory();
            if (dados.contains("identidade")) dados.edit().putString("endereco", endereco).apply();
        }

        /** O sistema encerrou a tela para liberar memória: começa de novo. */
        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detalhe) {
            recreate();
            return true;
        }

        /** Nunca sai do notebook para outro site. */
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest pedido) {
            return true;
        }
    }

    /** As funções que as telas podem chamar. */
    private class Ponte {
        @JavascriptInterface
        public void telaPronta() {
            runOnUiThread(() -> tela.evaluateJavascript(String.format("mostrar(%s, %s, %s, %s)",
                    JSONObject.quote(recado[0]), JSONObject.quote(recado[1]),
                    JSONObject.quote(endereco), dados.contains("identidade")), null));
        }

        @JavascriptInterface
        public void procurar() {
            runOnUiThread(Principal.this::procurar);
        }

        @JavascriptInterface
        public void conectar(String digitado) {
            runOnUiThread(() -> {
                if (enderecoDeCasa(digitado)) abrirNotebook(digitado);
                else mostrarConexao("desligado", "Endereço inválido. Ele se parece com 192.168.0.10.");
            });
        }

        /** Tenta o endereço atual e, se não der, procura o notebook no Wi-Fi. */
        @JavascriptInterface
        public void reconectar() {
            runOnUiThread(() -> {
                jaProcurou = false;
                abrirNotebook(endereco);
            });
        }

        @JavascriptInterface
        public void guardarSenha(String senha) {
            dados.edit().putString("senha", senha).apply();
        }

        @JavascriptInterface
        public int versao() {
            return Atualizacao.versao(Principal.this);
        }

        @JavascriptInterface
        public void atualizar() {
            runOnUiThread(() -> Atualizacao.baixar(Principal.this, endereco,
                    dados.getString("identidade", ""), dados.getString("senha", "")));
        }

        /** Recebe do notebook os próximos lembretes. */
        @JavascriptInterface
        public void agendar(String lista) {
            runOnUiThread(() -> {
                Lembretes.agendar(Principal.this, lista);
                // Pergunta uma única vez; depois disso, fica o botão "Ativar avisos".
                if (!lista.equals("[]") && !avisosLigados() && !dados.getBoolean("perguntou", false)) {
                    dados.edit().putBoolean("perguntou", true).apply();
                    pedirAvisos();
                }
            });
        }

        @JavascriptInterface
        public boolean avisosLigados() {
            return getSystemService(NotificationManager.class).areNotificationsEnabled();
        }

        /** Se o Android não perguntar mais, abre a tela onde se ligam os avisos. */
        @JavascriptInterface
        public void ligarAvisos() {
            runOnUiThread(() -> startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName())));
        }

        @JavascriptInterface
        public boolean podeOuvir() {
            return voz.podeOuvir();
        }

        @JavascriptInterface
        public boolean podeFalar() {
            return voz.podeFalar();
        }

        /** Durante a conversa por voz, a tela não se apaga sozinha. */
        @JavascriptInterface
        public void ouvir(int vez) {
            runOnUiThread(() -> {
                tela.setKeepScreenOn(true);
                Principal.this.ouvir(vez);
            });
        }

        @JavascriptInterface
        public void dizer(String texto, int vez) {
            runOnUiThread(() -> {
                tela.setKeepScreenOn(true);
                voz.dizer(texto, vez);
            });
        }

        @JavascriptInterface
        public void calar() {
            runOnUiThread(() -> {
                tela.setKeepScreenOn(false);
                voz.calar();
            });
        }

        @JavascriptInterface
        public void esquecer() {
            runOnUiThread(() -> {
                Lembretes.agendar(Principal.this, "[]");
                dados.edit().clear().apply();
                endereco = "";
                mostrarConexao("espera", "Pronto. Abra o Ultron no notebook e conecte de novo.");
            });
        }
    }

    /** Aceita só endereços de redes locais, como a da sua casa. */
    static boolean enderecoDeCasa(String texto) {
        if (!texto.matches("\\d{1,3}(\\.\\d{1,3}){3}")) return false;
        int[] n = Arrays.stream(texto.split("\\.")).mapToInt(Integer::parseInt).toArray();
        if (Arrays.stream(n).anyMatch(parte -> parte > 255)) return false;
        return n[0] == 10 || (n[0] == 192 && n[1] == 168) || (n[0] == 172 && n[1] >= 16 && n[1] <= 31);
    }
}
