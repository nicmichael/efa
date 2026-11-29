/**
 * Title:        efa - elektronisches Fahrtenbuch für Ruderer
 * Copyright:    Copyright (c) 2001-2011 by Nicolas Michael
 * Website:      http://efa.nmichael.de/
 * License:      GNU General Public License v2
 *
 * @author Nicolas Michael
 * @version 2
 */
package de.nmichael.efa.gui.widgets;

import java.awt.BorderLayout;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLConnection;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.swing.JDialog;
import javax.swing.JEditorPane;
import javax.swing.JScrollPane;
import javax.swing.SwingWorker;
import javax.swing.Timer;

import javax.swing.text.html.HTMLDocument;
import javax.swing.text.html.HTMLEditorKit;

import de.nmichael.efa.gui.BaseDialog;
import de.nmichael.efa.gui.EfaGuiUtils;
import de.nmichael.efa.util.EfaUtil;
import de.nmichael.efa.util.International;
import de.nmichael.efa.util.LogString;
import de.nmichael.efa.util.Logger;

public class HtmlPopupDialog extends BaseDialog {

	private static final long serialVersionUID = 8588651499936203196L;
	
	private String url;
    private int width;
    private int height;
    private int closeTimeoutSeconds;
    private boolean isClosed = false;
    // Auto-close timer; kept as a field so cancel() can stop it when the user closes the dialog first
    private Timer closeTimer;


    public HtmlPopupDialog(String title, String url, String cmd, int width, int height, int closeTimeoutSeconds) {
        super((JDialog) null, title, International.getStringWithMnemonic("Schließen"));
        this.url = url;
        this.width = width;
        this.height = height;
        this.closeTimeoutSeconds = closeTimeoutSeconds;
        this.setIconImage(EfaGuiUtils.getEfaMainIcon());
        if (cmd != null && cmd.length() > 0) {
            execCommandBeforePopup(cmd);
        }
    }

    private void execCommandBeforePopup(String cmd) {
        cmd = cmd.trim();
        Logger.log(Logger.INFO, Logger.MSG_CORE_RUNNINGCOMMAND,
                International.getMessage("Starte Kommando: {cmd}", cmd));
        try {
            // ProcessBuilder with an argument list keeps quoted paths with spaces intact,
            // whereas Runtime.exec(String) splits on every whitespace
            Process p = new ProcessBuilder(splitCommand(cmd))
                    // Merge stderr into stdout so only one stream has to be redirected
                    .redirectErrorStream(true)
                    // Java 8 has no Redirect.DISCARD; the null device prevents the child
                    // from blocking forever on a full output pipe that nobody reads
                    .redirectOutput(ProcessBuilder.Redirect.to(nullDevice()))
                    .start();
            // Wait synchronously, since the popup should only appear after the command finished,
            // but bounded by a timeout so a hanging command cannot freeze the UI indefinitely
            if (!p.waitFor(10, TimeUnit.SECONDS)) {
                // Kill the command on timeout, otherwise it keeps running in the background
                p.destroyForcibly();
                Logger.log(Logger.WARNING, Logger.MSG_WARN_CANTEXECCOMMAND,
                        LogString.cantExecCommand(cmd, International.getString("Kommando")));
            }
        } catch (InterruptedException eintr) {
            // Restore the interrupt flag instead of swallowing it, so the caller can react to it
            Thread.currentThread().interrupt();
            Logger.log(Logger.WARNING, Logger.MSG_WARN_CANTEXECCOMMAND,
                    LogString.cantExecCommand(cmd, International.getString("Kommando")));
        } catch (Exception ee) {
            Logger.log(Logger.WARNING, Logger.MSG_WARN_CANTEXECCOMMAND,
                    LogString.cantExecCommand(cmd, International.getString("Kommando")));
        }
    }

    /**
     * Splits a command line into arguments. Double-quoted segments stay together,
     * so a path like "C:\Program Files\tool.exe" remains a single argument.
     */
    private static List<String> splitCommand(String cmd) {
        List<String> args = new ArrayList<String>();
        Matcher m = Pattern.compile("\"([^\"]*)\"|(\\S+)").matcher(cmd);
        while (m.find()) {
            args.add(m.group(1) != null ? m.group(1) : m.group(2));
        }
        return args;
    }

    private static File nullDevice() {
        // The null device path differs per OS; a fixed path would fail on one of them
        boolean isWindows = System.getProperty("os.name", "").toLowerCase(Locale.ENGLISH).startsWith("windows");
        return new File(isWindows ? "NUL" : "/dev/null");
    }

    /**
     * Loads the page in a background worker so network I/O never blocks the EDT.
     * The pane shows a loading hint until the result arrives.
     */
    private void loadPageInBackground(final JEditorPane htmlPane, final String pageUrl) {
        new SwingWorker<String, Void>() {
            @Override
            protected String doInBackground() throws Exception {
                URLConnection con = new URL(pageUrl).openConnection();
                // Timeouts stop the worker from waiting forever on an unreachable host
                con.setConnectTimeout(10000);
                con.setReadTimeout(10000);
                return readFully(con);
            }

            @Override
            protected void done() {
                try {
                    // The base URL must be set before the content is shown, so that
                    // relative links and images in the page can be resolved
                    ((HTMLDocument) htmlPane.getDocument()).setBase(new URL(pageUrl));
                    htmlPane.setText(get());
                } catch (Exception ee) {
                    // get() wraps the real failure in ExecutionException; report the cause instead
                    Throwable cause = (ee instanceof ExecutionException && ee.getCause() != null) ? ee.getCause() : ee;
                    htmlPane.setText(International.getString("FEHLER") + ": "
                            + International.getMessage("Kann Adresse '{url}' nicht öffnen: {message}", pageUrl, cause.toString()));
                }
            }
        }.execute();
    }

    private static String readFully(URLConnection con) throws IOException {
        // Java 8 has no InputStream.readAllBytes(), so the stream is copied in chunks
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        try (InputStream in = con.getInputStream()) {
            byte[] chunk = new byte[8192];
            int n;
            while ((n = in.read(chunk)) != -1) {
                buffer.write(chunk, 0, n);
            }
        }
        return buffer.toString(charsetOf(con).name());
    }

    private static Charset charsetOf(URLConnection con) {
        // Use the charset declared by the server; decoding with the wrong one garbles umlauts
        String contentType = con.getContentType();
        if (contentType != null) {
            Matcher m = Pattern.compile("charset=([^;\\s]+)", Pattern.CASE_INSENSITIVE).matcher(contentType);
            if (m.find()) {
                try {
                    return Charset.forName(m.group(1));
                } catch (IllegalArgumentException e) {
                    // Log the bad header value, so a misconfigured server is visible in the log
                    Logger.log(e);
                }
            }
        }
        // ISO-8859-1 is the HTML default when no charset is declared
        return Charset.forName("ISO-8859-1");
    }

    protected void iniDialog() throws Exception {
        JScrollPane scrollPane = new JScrollPane();
        JEditorPane htmlPane = new JEditorPane();
        mainPanel.setLayout(new BorderLayout());
        
        htmlPane.setContentType("text/html");
        htmlPane.putClientProperty("html.disable", Boolean.TRUE); 
        htmlPane.setFont(htmlPane.getFont().deriveFont(Font.PLAIN,14));


        htmlPane.setEditable(false);
        EfaGuiUtils.addHyperlinkAction(htmlPane);
        // following hyperlinks is automatically "disabled" (if no HyperlinkListener is taking care of it)
        // But we also need to disable submiting of form data:
        ((HTMLEditorKit) htmlPane.getEditorKit()).setAutoFormSubmission(false);
        if (url != null && url.length() > 0) {
            url = EfaUtil.correctUrl(url);
            // Show a hint immediately, since loading may take a while and the pane would look empty
            htmlPane.setText(International.getMessage("Lade '{url}' ...", url));
            loadPageInBackground(htmlPane, url);
        }

        if (width > 0 && height > 0) {
            scrollPane.setPreferredSize(new Dimension(width, height));
        }
        scrollPane.getViewport().add(htmlPane, null);
        mainPanel.add(scrollPane, BorderLayout.CENTER);
        if (closeTimeoutSeconds >= 0) {
            // Clamp the delay: seconds * 1000 overflows int for large values, and Timer rejects negatives
            int delayMs = (int) Math.min(Integer.MAX_VALUE, closeTimeoutSeconds * 1000L);
            // A Swing Timer fires on the EDT, so cancel() needs no extra synchronization
            closeTimer = new Timer(delayMs, new ActionListener() {
                public void actionPerformed(ActionEvent e) {
                    cancel();
                }
            });
            closeTimer.setRepeats(false);
            closeTimer.start();
        }
    }

    public void keyAction(ActionEvent evt) {
        _keyAction(evt);
    }

    public boolean cancel() {
        if (!isClosed) {
            isClosed = true;
            return super.cancel();
        }
        return true;
    }
}
