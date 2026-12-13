/**
 * Title:        efa - elektronisches Fahrtenbuch für Ruderer
 * Copyright:    Copyright (c) 2001-2011 by Nicolas Michael
 * Website:      http://efa.nmichael.de/
 * License:      GNU General Public License v2
 *
 * @author Nicolas Michael
 * @version 2
 */

package de.nmichael.efa.gui.onlineupdate;

import de.nmichael.efa.Daten;
import de.nmichael.efa.core.update.OnlineUpdate;
import de.nmichael.efa.core.update.OnlineUpdateChangeItem;
import de.nmichael.efa.gui.BaseDialog;
import de.nmichael.efa.util.Dialog;
import de.nmichael.efa.util.EfaUtil;
import de.nmichael.efa.util.International;
import de.nmichael.efa.util.Mnemonics;
import java.awt.*;
import java.awt.event.ActionEvent;
import java.awt.event.MouseEvent;
// Explicit import: java.awt.* also contains a List class, so the java.util one must be named directly
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Vector;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.swing.*;

public class OnlineUpdateDialog extends BaseDialog {

    // Matches the "Neu:" / "New:" prefix of new-feature entries. Case-insensitive, because
    // the update file mixes capitalization in its prefixes.
    private static final Pattern NEW_ENTRY_PREFIX = Pattern.compile("^\\s*(neu|new)\\s*:\\s*", Pattern.CASE_INSENSITIVE);

    private String newVersionName;
    private String newVersionDate;
    private long downloadSize;
    private List<OnlineUpdateChangeItem> changes;
    // section key -> translated display name
    private Map<String,String> sectionNames;
    JButton downloadButton = new JButton();
    JScrollPane infoScrollPane = new JScrollPane();
    JEditorPane infoEditorPane = new JEditorPane();
    JCheckBox submitUserInfo = new JCheckBox();

    public OnlineUpdateDialog(JDialog parent, String newVersionName, String newVersionDate, long downloadSize, List<OnlineUpdateChangeItem> changes, Map<String,String> sectionNames) {
        super(parent,
                International.getStringWithMnemonic("Online-Update"),
                International.getStringWithMnemonic("Abbruch"));
        this.newVersionName = newVersionName;
        this.newVersionDate = newVersionDate;
        this.downloadSize = downloadSize;
        this.changes = changes;
        this.sectionNames = sectionNames;
    }

    protected void iniDialog() throws Exception {
        mainPanel.setLayout(new BorderLayout());

        JPanel versionPanel = new JPanel();
        versionPanel.setLayout(new GridBagLayout());
        JLabel currentVersionLabel = new JLabel();
        currentVersionLabel.setText(International.getString("installierte Version") + ": ");
        JLabel currentVersionValue = new JLabel();
        currentVersionValue.setText(Daten.VERSIONID + " (" + Daten.VERSIONRELEASEDATE + ")");
        JLabel newVersionLabel = new JLabel();
        newVersionLabel.setText(International.getString("verfügbare Version") + ": ");
        JLabel newVersionValue = new JLabel();
        newVersionValue.setText(newVersionName + " (" + newVersionDate + ")");
        newVersionValue.setForeground(Color.blue);
        newVersionValue.setFont(newVersionValue.getFont().deriveFont(Font.BOLD));
        JLabel downloadSizeLabel = new JLabel();
        downloadSizeLabel.setText(International.getString("Downloadgröße") + ": ");
        JLabel downloadSizeValue = new JLabel();
        downloadSizeValue.setText(downloadSize + " byte");
        versionPanel.add(currentVersionLabel, new GridBagConstraints(0, 0, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(20, 0, 0, 0), 0, 0));
        versionPanel.add(currentVersionValue, new GridBagConstraints(1, 0, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(20, 10, 0, 0), 0, 0));
        versionPanel.add(newVersionLabel, new GridBagConstraints(0, 1, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(0, 0, 0, 0), 0, 0));
        versionPanel.add(newVersionValue, new GridBagConstraints(1, 1, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(0, 10, 0, 0), 0, 0));
        versionPanel.add(downloadSizeLabel, new GridBagConstraints(0, 2, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(0, 0, 20, 0), 0, 0));
        versionPanel.add(downloadSizeValue, new GridBagConstraints(1, 2, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(0, 10, 20, 0), 0, 0));

        StringBuffer info = new StringBuffer();
        info.append("<html><body>");
        info.append("<p><b>" + International.getString("Änderungen gegenüber der installierten Version") + ":</b></p>");
        info.append(buildChangesHtml());
        info.append("</body></html>");
        infoEditorPane.setEditable(false);
        infoEditorPane.setContentType("text/html");
        infoEditorPane.setText(info.toString());
        infoEditorPane.setCaretPosition(0);

        Mnemonics.setButton(this, downloadButton,
                International.getString("Version aktualisieren"),
                BaseDialog.IMAGE_DOWNLOAD);
        downloadButton.setHorizontalAlignment(SwingConstants.CENTER);
        downloadButton.addActionListener(new java.awt.event.ActionListener() {
            public void actionPerformed(ActionEvent e) {
                downloadButton_actionPerformed(e);
            }
        });

        infoScrollPane.setMinimumSize(new Dimension(300, 250));
        infoScrollPane.setPreferredSize(new Dimension(600, 250));
        infoScrollPane.getViewport().add(infoEditorPane, null);
        infoEditorPane.scrollRectToVisible(new Rectangle(0, 0, 0, 0));

        JPanel userInfoPanel = new JPanel();
        userInfoPanel.setLayout(new GridBagLayout());
        submitUserInfo.setText(International.getString("Vereinsdaten für Nutzerstatistik übermitteln"));
        submitUserInfo.setSelected(true);
        JLabel detailsUserInfo = new JLabel("(" + International.getString("Details") + ")");
        detailsUserInfo.setForeground(Color.blue);
        detailsUserInfo.setFont(detailsUserInfo.getFont().deriveFont(8));
        detailsUserInfo.addMouseListener(new java.awt.event.MouseAdapter() {
            public void mouseClicked(MouseEvent e) {
                showTransmittedUserInfo();
            }
            public void mouseEntered(MouseEvent e) {
                try {
                    JLabel label = (JLabel) e.getSource();
                    label.setForeground(Color.red);
                } catch (Exception eignore) {
                }
            }
            public void mouseExited(MouseEvent e) {
                try {
                    JLabel label = (JLabel) e.getSource();
                    label.setForeground(Color.blue);
                } catch (Exception eignore) {
                }
            }
        });
        detailsUserInfo.setVisible(OnlineUpdate.getTransmitUserInfo(newVersionName) != null);
        userInfoPanel.add(submitUserInfo, new GridBagConstraints(0, 0, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(5, 0, 5, 0), 0, 0));
        userInfoPanel.add(detailsUserInfo, new GridBagConstraints(1, 0, 1, 1, 0.0, 0.0,
                    GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(5, 10, 5, 0), 0, 0));

        JPanel centerPanel = new JPanel();
        centerPanel.setLayout(new BorderLayout());
        centerPanel.add(infoScrollPane, BorderLayout.CENTER);
        if (Daten.project != null && Daten.project.isOpen()) {
            centerPanel.add(userInfoPanel, BorderLayout.SOUTH);
        }

        mainPanel.add(versionPanel, BorderLayout.NORTH);
        mainPanel.add(centerPanel, BorderLayout.CENTER);
        mainPanel.add(downloadButton, BorderLayout.SOUTH);
    }

    /**
     * Builds one HTML block per section. Within a section, "Neu:"/"New:" entries come first
     * (without their prefix), followed by all other entries such as "Bugfix:" (prefix kept).
     * Sections appear in the order of the Sections block in eou.xml; sections without changes are skipped.
     */
    private String buildChangesHtml() {
        // Pre-create one group per known section, so the order of the Sections block is kept
        Map<String,Vector<OnlineUpdateChangeItem>> groups = new LinkedHashMap<String,Vector<OnlineUpdateChangeItem>>();
        if (sectionNames != null) {
            for (String section : sectionNames.keySet()) {
                groups.put(section, new Vector<OnlineUpdateChangeItem>());
            }
        }
        // Group by section key; sections not listed in the Sections block are appended in first-occurrence order
        for (int i = 0; changes != null && i < changes.size(); i++) {
            OnlineUpdateChangeItem item = changes.get(i);
            Vector<OnlineUpdateChangeItem> group = groups.get(item.getSection());
            if (group == null) {
                group = new Vector<OnlineUpdateChangeItem>();
                groups.put(item.getSection(), group);
            }
            group.add(item);
        }

        StringBuilder html = new StringBuilder();
        for (Map.Entry<String,Vector<OnlineUpdateChangeItem>> entry : groups.entrySet()) {
            if (entry.getValue().isEmpty()) {
                // Sections without changes in the selected version range are not shown
                continue;
            }
            String displayName = (sectionNames != null ? sectionNames.get(entry.getKey()) : null);
            if (displayName == null) {
                // Untranslated key: fall back to the raw key so the entry is still identifiable
                displayName = entry.getKey();
            }
            html.append("<p><b>").append(EfaUtil.escapeHtml(displayName)).append("</b></p>");
            html.append("<ul>");
            // New features first, with prefix removed as the section heading already implies the topic
            for (OnlineUpdateChangeItem item : entry.getValue()) {
                Matcher m = NEW_ENTRY_PREFIX.matcher(item.getText());
                if (m.find()) {
                    html.append("<li>").append(EfaUtil.escapeHtml(item.getText().substring(m.end()))).append("</li>");
                }
            }
            // Remaining entries (e.g. Bugfix) keep their prefix so the type stays visible
            for (OnlineUpdateChangeItem item : entry.getValue()) {
                if (!NEW_ENTRY_PREFIX.matcher(item.getText()).find()) {
                    html.append("<li>").append(EfaUtil.escapeHtml(item.getText())).append("</li>");
                }
            }
            html.append("</ul>");
        }
        return html.toString();
    }

    public void keyAction(ActionEvent evt) {
        _keyAction(evt);
    }

    void showTransmittedUserInfo() {
        String s = OnlineUpdate.getTransmitUserInfo(newVersionName);
        if (s != null) {
            Dialog.infoDialog(International.getString("Folgende Daten werden übermittelt") + ":\n" +
                    s);
        }
    }

    void downloadButton_actionPerformed(ActionEvent e) {
        if (submitUserInfo.isSelected()) {
            OnlineUpdate.submitUserInfos(newVersionName);
        }
        setDialogResult(true);
        cancel();
    }



}
