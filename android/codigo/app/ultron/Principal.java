package app.ultron;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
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
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * O aplicativo inteiro. Ele encontra o notebook, em casa ou pela internet, confere a
 * identidade dele e mostra o Ultron. A conversa e as tarefas ficam no notebook; só os
 * próximos lembretes são guardados aqui, em Lembretes.java.
 */
public class Principal extends Activity {
    static final int PORTA = 8766;
    static final int PORTA_BUSCA = 8767;
    static final String TELA_CONECTAR = "file:///android_asset/conectar.html";

    private static final int PEDIU_AVISOS = 0;
    private static final int PEDIU_MICROFONE = 1;
    private static final int PEDIU_FOTO = 2;

    private WebView tela;
    private Voz voz;
    private int vezEsperando;
    private ValueCallback<Uri[]> esperaFoto;
    private SharedPreferences dados;
    private String endereco = "";
    private String[] recado;
    private boolean naTelaDeConexao;
    private boolean conectado;
    private boolean jaProcurou;
    private int tentativa;
    private volatile String rascunho = "";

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
        tela.setWebChromeClient(new Arquivos());
        setContentView(tela);
        voz = new Voz(this, this::avisarPagina);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);

        Vigia.ligar(this);
        endereco = dados.getString("endereco", "");
        if (dados.contains("identidade")) abrirPor(conhecidos());
        else mostrarConexao("espera", "Abra o Ultron no notebook. Na primeira vez, use o mesmo Wi-Fi.");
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
    private void abrirPor(Collection<String> caminhos) {
        mostrarConexao("pensando", "Conectando…");
        int esta = ++tentativa;
        Caminhos.testar(caminhos, dados.getString("identidade", null), (achado, outro) -> runOnUiThread(() -> {
            if (isDestroyed() || esta != tentativa) return;
            if (achado != null) carregarNotebook(achado);
            else if (outro) bloquear();
            else semResposta();
        }));
    }

    private void carregarNotebook(String achado) {
        endereco = achado;
        conectado = false;
        voz.calar();
        // Faz o Android conferir a identidade de novo, em vez de lembrar a última.
        tela.clearSslPreferences();
        // O que vem depois do "#" não é enviado pela rede: só a página o lê, e ela só
        // abre depois que a identidade do notebook foi conferida.
        String pagina = "https://" + achado + ":" + PORTA + "/#" + Uri.encode(dados.getString("senha", ""));
        // Antes de sair, a página atual guarda o que você estava escrevendo.
        tela.evaluateJavascript("window.guardarRascunho?.()", pronto -> {
            naTelaDeConexao = false;
            tela.loadUrl(pagina);
        });
    }

    /** O último endereço que funcionou e os outros que o notebook informou. */
    private Set<String> conhecidos() {
        Set<String> todos = new LinkedHashSet<>();
        if (!endereco.isEmpty()) todos.add(endereco);
        todos.addAll(dados.getStringSet("enderecos", Collections.emptySet()));
        return todos;
    }

    private void bloquear() {
        mostrarConexao("permissao", "Bloqueado: o aparelho que respondeu não é o seu notebook. "
                + "Nada foi enviado.");
    }

    /** O endereço do notebook pode ter mudado: procura uma vez antes de desistir. */
    private void semResposta() {
        if (!jaProcurou && dados.contains("identidade")) {
            jaProcurou = true;
            mostrarConexao("pensando", "Procurando o notebook no Wi-Fi…");
            procurar();
        } else {
            naoEncontrei();
        }
    }

    private void naoEncontrei() {
        boolean temOutroCaminho = conhecidos().stream().anyMatch(um -> um.startsWith("100."));
        mostrarConexao("desligado", "Não encontrei o notebook. Ele está ligado, com o Ultron aberto? "
                + (temOutroCaminho
                ? "Fora de casa, ligue também o Tailscale neste celular."
                : "Use o mesmo Wi-Fi, que no Windows precisa estar como rede privada."));
    }

    /** Se a tela de conexão já estiver aberta, troca só o recado, sem carregá-la de novo. */
    private void mostrarConexao(String estado, String texto) {
        recado = new String[] {estado, texto};
        conectado = false;
        if (naTelaDeConexao) {
            enviarRecado();
        } else {
            naTelaDeConexao = true;
            tela.loadUrl(TELA_CONECTAR);
        }
    }

    /** Enquanto a tela ainda carrega, nada acontece: ela pede o recado ao ficar pronta. */
    private void enviarRecado() {
        tela.evaluateJavascript(String.format("window.mostrar?.(%s, %s, %s, %s)",
                JSONObject.quote(recado[0]), JSONObject.quote(recado[1]),
                JSONObject.quote(endereco), dados.contains("identidade")), null);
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

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent resposta) {
        if (pedido != PEDIU_FOTO) return;
        if (esperaFoto == null) {
            // O Android fechou o aplicativo enquanto a câmera estava aberta.
            Fotos.apagar(this);
            return;
        }
        ValueCallback<Uri[]> espera = esperaFoto;
        esperaFoto = null;
        new Thread(() -> {
            Uri foto = resultado == RESULT_OK ? Fotos.recebida(this, resposta) : null;
            // Sem uma resposta, mesmo vazia, o botão "Foto" pararia de funcionar.
            runOnUiThread(() -> espera.onReceiveValue(foto == null ? null : new Uri[] {foto}));
        }).start();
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
                if (resultado != null) abrirPor(Collections.singleton(resultado));
                else naoEncontrei();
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

    /** O botão "Foto" da página abre a escolha entre a câmera e as fotos do celular. */
    private class Arquivos extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> resposta, FileChooserParams opcoes) {
            if (esperaFoto != null) esperaFoto.onReceiveValue(null);
            esperaFoto = resposta;
            try {
                startActivityForResult(Fotos.escolher(Principal.this), PEDIU_FOTO);
            } catch (ActivityNotFoundException semAplicativo) {
                esperaFoto = null;
                return false;
            }
            return true;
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
                bloquear();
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
            runOnUiThread(Principal.this::enviarRecado);
        }

        @JavascriptInterface
        public void procurar() {
            runOnUiThread(Principal.this::procurar);
        }

        @JavascriptInterface
        public void conectar(String digitado) {
            runOnUiThread(() -> {
                if (!enderecoPermitido(digitado)) {
                    mostrarConexao("desligado", "Endereço inválido. Ele se parece com 192.168.0.10.");
                    return;
                }
                endereco = digitado;
                abrirPor(Collections.singleton(digitado));
            });
        }

        /** Tenta os endereços conhecidos e, se não der, procura o notebook no Wi-Fi. */
        @JavascriptInterface
        public void reconectar() {
            runOnUiThread(() -> {
                jaProcurou = false;
                abrirPor(conhecidos());
            });
        }

        /** Você saiu ou voltou para casa: troca de caminho sozinho, se outro funcionar. */
        @JavascriptInterface
        public void trocarDeCaminho() {
            runOnUiThread(() -> {
                int esta = ++tentativa;
                Caminhos.testar(conhecidos(), dados.getString("identidade", ""), (achado, outro) -> runOnUiThread(() -> {
                    if (isDestroyed() || esta != tentativa || achado == null) return;
                    if (!achado.equals(endereco)) carregarNotebook(achado);
                }));
            });
        }

        /** Recebe do notebook os endereços dele, para usar quando o atual não funcionar. */
        @JavascriptInterface
        public void guardarEnderecos(String lista) {
            Set<String> novos = new HashSet<>();
            for (String um : lista.split(" ")) {
                if (enderecoPermitido(um)) novos.add(um);
            }
            // O da rede particular não muda. Fica guardado mesmo se ela estiver desligada agora.
            for (String um : dados.getStringSet("enderecos", Collections.emptySet())) {
                if (um.startsWith("100.") && novos.stream().noneMatch(novo -> novo.startsWith("100."))) novos.add(um);
            }
            dados.edit().putStringSet("enderecos", novos).apply();
        }

        /** Guarda o que você estava escrevendo enquanto a tela é aberta de novo. */
        @JavascriptInterface
        public void guardarRascunho(String texto) {
            rascunho = texto;
        }

        @JavascriptInterface
        public String rascunho() {
            String guardado = rascunho;
            rascunho = "";
            return guardado;
        }

        @JavascriptInterface
        public void ligarVoz(boolean ligada) {
            dados.edit().putBoolean("voz", ligada).apply();
        }

        @JavascriptInterface
        public boolean vozLigada() {
            return dados.getBoolean("voz", false);
        }

        @JavascriptInterface
        public void guardarSenha(String senha) {
            dados.edit().putString("senha", senha).apply();
            Vigia.ligar(Principal.this);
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
                // O vigia não pode mais supor que nada mudou desde a última vez dele.
                dados.edit().remove("marca").apply();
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

        /** Diz à página que este aplicativo sabe escolher fotos. */
        @JavascriptInterface
        public boolean temFotos() {
            return true;
        }

        /** A página já leu a foto: apaga o arquivo temporário. */
        @JavascriptInterface
        public void apagarFoto() {
            Fotos.apagar(Principal.this);
        }

        /** Cumpre um pedido do Ultron, como criar um alarme. Devolve o erro, se houver. */
        @JavascriptInterface
        public String fazer(String pedido) {
            return Acoes.fazer(Principal.this, pedido);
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
                tentativa++;
                Vigia.desligar(Principal.this);
                Lembretes.agendar(Principal.this, "[]");
                dados.edit().clear().apply();
                endereco = "";
                mostrarConexao("espera", "Pronto. Abra o Ultron no notebook e conecte de novo.");
            });
        }
    }

    /**
     * Aceita só redes particulares: a da sua casa ou a que começa com 100.64 até 100.127,
     * usada pelo Tailscale para ligar os seus aparelhos pela internet.
     */
    static boolean enderecoPermitido(String texto) {
        if (!texto.matches("\\d{1,3}(\\.\\d{1,3}){3}")) return false;
        int[] n = Arrays.stream(texto.split("\\.")).mapToInt(Integer::parseInt).toArray();
        if (Arrays.stream(n).anyMatch(parte -> parte > 255)) return false;
        return n[0] == 10 || (n[0] == 192 && n[1] == 168) || (n[0] == 172 && n[1] >= 16 && n[1] <= 31)
                || (n[0] == 100 && n[1] >= 64 && n[1] <= 127);
    }
}
