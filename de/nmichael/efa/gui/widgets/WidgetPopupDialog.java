package de.nmichael.efa.gui.widgets;

import java.awt.BorderLayout;
import java.awt.Dimension;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;

import javax.swing.BorderFactory;
import javax.swing.JDialog;
import javax.swing.JScrollPane;
import javax.swing.Timer;

import de.nmichael.efa.gui.BaseDialog;
import de.nmichael.efa.gui.EfaGuiUtils;
import de.nmichael.efa.util.International;

public class WidgetPopupDialog extends BaseDialog {

    private static final long serialVersionUID = 5167039692898335001L;
    private WidgetInstance widgetInstance;
    private int width;
    private int height;
    private int closeTimeoutSeconds;
    private boolean isClosed = false;
    // Swing timer runs on the EDT and can be stopped when the dialog closes by any path.
    private Timer closeTimer;

    public WidgetPopupDialog(String title, WidgetInstance widget, int width, int height, int closeTimeoutSeconds) {
        super((JDialog) null, title, International.getStringWithMnemonic("Schließen"));
        this.widgetInstance = widget;
        this.width = width;
        this.height = height;
        this.closeTimeoutSeconds = closeTimeoutSeconds;
        this.setIconImage(EfaGuiUtils.getEfaMainIcon());
    }


    protected void iniDialog() throws Exception {
        JScrollPane scrollPane = new JScrollPane();
        mainPanel.setLayout(new BorderLayout());

        if (width > 0 && height > 0) {
            scrollPane.setPreferredSize(new Dimension(width, height));
        }
        widgetInstance.construct();
        // setViewportView is the idiomatic way to set the scrolled content of a JScrollPane.
        scrollPane.setViewportView(widgetInstance.getComponent());
        scrollPane.setBorder(BorderFactory.createEmptyBorder());
        mainPanel.add(scrollPane, BorderLayout.CENTER);

        // A timeout of 0 or less means "no automatic close", so no timer is started.
        if (closeTimeoutSeconds <= 0) {
            return;
        }
        // Compute in long to avoid silent integer overflow for large timeout values.
        long delayMillis = closeTimeoutSeconds * 1000L;
        // Swing Timer takes an int delay, so clamp instead of overflowing to a negative value.
        int clampedDelay = (int) Math.min(delayMillis, Integer.MAX_VALUE);
        closeTimer = new Timer(clampedDelay, new ActionListener() {
            public void actionPerformed(ActionEvent e) {
                cancel();
            }
        });
        closeTimer.setRepeats(false);
        closeTimer.start();
    }

    public void keyAction(ActionEvent evt) {
        _keyAction(evt);
    }

    // BaseDialog routes the ESC key to cancel(boolean) instead of cancel(),
    // so the guard in cancel() must also cover this entry point.
    @Override
    public boolean cancel(boolean keyESCAction) {
        return cancel();
    }

    public boolean cancel() {
        if (isClosed) {
            return true;
        }
        isClosed = true;
        // Stop the pending timer so it cannot fire on an already closed dialog.
        if (closeTimer != null) {
            closeTimer.stop();
        }
        return super.cancel();
    }

}