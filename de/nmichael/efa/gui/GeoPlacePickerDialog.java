/**
 * Title:        efa - elektronisches Fahrtenbuch für Ruderer
 * Copyright:    Copyright (c) 2001-2011 by Nicolas Michael
 * Website:      http://efa.nmichael.de/
 * License:      GNU General Public License v2
 *
 * @author Nicolas Michael
 * @version 2
 */

package de.nmichael.efa.gui;

import java.awt.AWTEvent;
import java.awt.Cursor;
import java.awt.GridBagConstraints;
import java.awt.event.ActionEvent;
import java.awt.event.ItemEvent;
import java.awt.event.KeyEvent;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Hashtable;
import java.util.List;
import java.util.Locale;
import java.util.TreeSet;
import java.util.Vector;

import javax.swing.JDialog;
import javax.swing.JTabbedPane;
import javax.swing.ListSelectionModel;
import javax.swing.SwingUtilities;
import javax.swing.SwingWorker;
import javax.swing.Timer;

import de.nmichael.efa.core.items.GeoPlace;
import de.nmichael.efa.core.items.GeoPlaceDatabase;
import de.nmichael.efa.core.items.IItemListener;
import de.nmichael.efa.core.items.IItemType;
import de.nmichael.efa.core.items.ItemTypeButton;
import de.nmichael.efa.core.items.ItemTypeLabel;
import de.nmichael.efa.core.items.ItemTypeString;
import de.nmichael.efa.core.items.ItemTypeStringList;
import de.nmichael.efa.core.items.ItemTypeTable;
import de.nmichael.efa.gui.util.EfaMouseListener;
import de.nmichael.efa.gui.util.TableItem;
import de.nmichael.efa.util.Dialog;
import de.nmichael.efa.util.International;
import de.nmichael.efa.util.Logger;

// @i18n complete

/*
 * Modal dialog to choose a place (or a user place) and to take over its coordinates.
 *
 * Built on BaseTabbedDialog: the tab "Ortsliste" selects a place, the tab "Eigenen Ort erfassen"
 * stores a user place. All input and output elements are efa item types. File access and
 * searches run in SwingWorkers, and a busy cursor is shown while they run.
 * 
 * See GeoPlaceDatabase for the source of the place list, the format of the user place file
 * and how to create such a GeoPlaceDatabase.
 * 
 */
public class GeoPlacePickerDialog extends BaseTabbedDialog implements IItemListener {

    // Prefixes control the tab order, because BaseTabbedDialog sorts the category keys.
    // getCatName() strips them again, so the tabs show the plain names.
    private static final String TAB_PREFIX_LIST = "%01%";
    private static final String TAB_PREFIX_OWN = "%02%";

    // Delay after the last keystroke before a search starts. Searching on every keystroke would
    // restart the search for each typed letter, while waiting too long makes the dialog feel slow.
    private static final int SEARCH_DELAY_MS = 300;

    // Width of the zero-padded table keys. Equal widths make the lexical key order (which the
    // table uses) match the index order of the search result.
    private static final int KEY_DIGITS = 8;

    // Search radius for coordinate input. The status text shows the same value, so both are kept
    // in one constant to avoid a mismatch when the radius changes. Integer, because the status
    // text shows the radius without a decimal part.
    private static final int RADIUS_KM = 2;

    // License attribution is kept in its original English wording, because CC BY 4.0 requires
    // the provider text unchanged. It is therefore not passed through International.
    private static final String ATTRIBUTION =
            "GeoNames (https://www.geonames.org/), Lizenz CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)";

    private final Double currentLatitude;
    private final Double currentLongitude;

    private List<GeoPlace> allPlaces = new ArrayList<GeoPlace>();
    private List<GeoPlace> shownPlaces = new ArrayList<GeoPlace>(); // same order as the table rows
    private boolean initialLoadDone = false;
    private GeoPlace pendingSelection;  // place to select after the next table update
    private GeoPlace selectedPlace;     // result, null if cancelled
    private int busyCount = 0;
    private int searchGeneration = 0;   // identifies the newest search, older results are discarded
    // Remembers a failed load, so later searches do not overwrite the error message.
    private boolean loadFailed = false;

    private ItemTypeStringList countryItem;
    private ItemTypeString nameItem;
    private ItemTypeTable resultItem;
    private ItemTypeLabel statusItem;
    private ItemTypeButton okItem;
    private ItemTypeString ownCountryItem;
    private ItemTypeString ownNameItem;
    private ItemTypeString ownCoordinateItem;
    private ItemTypeButton saveOwnItem;

    private final Timer searchTimer = new Timer(SEARCH_DELAY_MS, null);

    /**
     * @param owner dialog the picker belongs to, may be null. The picker is modal to it.
     * @param currentLatitude current latitude in decimal degrees, or null if not set.
     *        Used to preselect the nearest place and to prefill the coordinate field.
     * @param currentLongitude current longitude in decimal degrees, or null if not set
     */
    public GeoPlacePickerDialog(JDialog owner, Double currentLatitude, Double currentLongitude) {
        // Items are created after super(), because BaseTabbedDialog builds its GUI from the items
        // passed to setItems(). Passing null here follows the pattern of OnlineUpdateSourceSelectionDialog.
        super(owner, International.getString("Ort auswählen"), International.getString("Abbrechen"), null, true);
        this.currentLatitude = currentLatitude;
        this.currentLongitude = currentLongitude;
        iniItems();
    }

    /** @return the chosen place, or null if the dialog was cancelled */
    public GeoPlace getSelectedPlace() {
        return selectedPlace;
    }

    // ActionHandler looks up keyAction via getDeclaredMethod(), which does not find inherited methods.
    // Declaring it here makes the lookup succeed; the call is forwarded to the base implementation,
    // so ESC and F1 work as in the other dialogs.
    @Override
    public void keyAction(ActionEvent evt) {
        _keyAction(evt);
    }

    /**
     * Releases the place lists when the dialog closes. All close paths (ESC, close button, window
     * close, accept) end in dispose(). Only the database's SoftReference keeps the list afterwards,
     * so the JVM can reclaim it, and reopening the dialog reloads it if needed.
     */
    @Override
    public void dispose() {
        searchTimer.stop();
        allPlaces = new ArrayList<GeoPlace>();
        shownPlaces = new ArrayList<GeoPlace>();
        pendingSelection = null;
        super.dispose();
    }

    /** Creates the items and assigns them to the two tabs. */
    private void iniItems() {
        searchTimer.setRepeats(false);
        searchTimer.addActionListener(e -> startSearch());

        String catList = TAB_PREFIX_LIST + International.getString("Ortsliste");
        String catOwn = TAB_PREFIX_OWN + International.getString("Eigenen Ort erfassen");
        Vector<IItemType> guiItems = new Vector<IItemType>();

        // Country filter: the empty code means "all countries", so it is the first list entry.
        countryItem = new ItemTypeStringList("GEO_COUNTRY", "",
                new String[] { "" }, new String[] { International.getString("Alle Länder") },
                IItemType.TYPE_PUBLIC, catList, International.getString("Land"));
        countryItem.registerItemListener(this);
        guiItems.add(countryItem);

        // The coordinates start in the "Ort" field, so the radius search runs right away.
        String initialCoordinates = (currentLatitude != null && currentLongitude != null
                ? GeoPlaceDatabase.formatCoordinates(currentLatitude, currentLongitude) : "");
        nameItem = new ItemTypeString("GEO_NAME", initialCoordinates, IItemType.TYPE_PUBLIC, catList,
                International.getString("Ortname"));
        nameItem.registerItemListener(this);
        guiItems.add(nameItem);

        // Starts with no rows; the rows are set once the places are loaded.
        resultItem = new ItemTypeTable("GEO_RESULTS",
                new String[] {
                    International.getString("Ort"),
                    International.getString("Land"),
                    International.getString("Koordinaten"),
                },
                null, null, IItemType.TYPE_PUBLIC, catList, International.getString("Orte"));
        // The search already sorts by name. Sorting by column would break the index mapping of the keys.
        resultItem.setSortingEnabled(false);
        resultItem.setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
        resultItem.setFieldGrid(3, GridBagConstraints.CENTER, GridBagConstraints.BOTH);
        resultItem.registerItemListener(this);
        guiItems.add(resultItem);

        // Status line for the mandatory CC BY 4.0 attribution and for load errors.
        statusItem = new ItemTypeLabel("GEO_STATUS", IItemType.TYPE_PUBLIC, catList, ATTRIBUTION);
        statusItem.setFieldGrid(3, GridBagConstraints.WEST, GridBagConstraints.HORIZONTAL);
        guiItems.add(statusItem);

        // "Übernehmen" takes over the selected place. It is an item of the list tab, because the
        // selection only exists there. "Abbrechen" is the close button of BaseTabbedDialog.
        okItem = new ItemTypeButton("GEO_OK", IItemType.TYPE_PUBLIC, catList,
                International.getString("Übernehmen"));
        okItem.registerItemListener(this);
        okItem.setFieldGrid(3, GridBagConstraints.CENTER, GridBagConstraints.NONE);
        guiItems.add(okItem);

        // Own places: the user enters country, name and pastes the coordinates.
        // The coordinates reuse initialCoordinates from above, so the prefill is saved and not typed again.
        ownCountryItem = new ItemTypeString("GEO_OWN_COUNTRY", "", IItemType.TYPE_PUBLIC, catOwn,
                International.getString("Land (Kürzel)"));
        ownCountryItem.setToUpperCase(true);
        ownCountryItem.setFieldSize(40);
        guiItems.add(ownCountryItem);

        ownNameItem = new ItemTypeString("GEO_OWN_NAME", "", IItemType.TYPE_PUBLIC, catOwn,
                International.getString("Ortname"));
        guiItems.add(ownNameItem);

        ownCoordinateItem = new ItemTypeString("GEO_OWN_COORD", initialCoordinates, IItemType.TYPE_PUBLIC, catOwn,
                International.getString("Koordinaten"));
        ownCoordinateItem.setFieldSize(240);
        guiItems.add(ownCoordinateItem);

        saveOwnItem = new ItemTypeButton("GEO_OWN_SAVE", IItemType.TYPE_PUBLIC, catOwn,
                International.getString("Speichern"));
        saveOwnItem.registerItemListener(this);
        saveOwnItem.setFieldGrid(2, GridBagConstraints.CENTER, GridBagConstraints.NONE);
        guiItems.add(saveOwnItem);

        setItems(guiItems);
    }

    /**
     * Loads the places once the GUI exists. Doing this in the constructor would start searches
     * before the items have their components.
     */
    @Override
    protected void preShowCallback() {
        reloadPlaces();
        // The dialog is not visible yet at this point. The request is queued, so it runs
        // after setVisible(true) has started the event loop, when the focus can be taken.
        SwingUtilities.invokeLater(() -> nameItem.requestFocus());
    }

    /** Loads base and user places in the background. */
    private void reloadPlaces() {
        busyStarted();
        new SwingWorker<List<GeoPlace>, Void>() {
            @Override
            protected List<GeoPlace> doInBackground() {
                return GeoPlaceDatabase.loadAll();
            }

            @Override
            protected void done() {
                busyFinished();
                try {
                    allPlaces = get();
                } catch (Exception e) {
                    Logger.logdebug(e);
                    allPlaces = new ArrayList<GeoPlace>();
                    statusItem.setDescription(International.getString("Ortsdaten konnten nicht geladen werden"));
                }
                refreshCountryBox();
                if (!initialLoadDone) {
                    initialLoadDone = true;
                    // Preselect the place nearest to the current coordinate, so the user
                    // starts from the position already in the item.
                    if (currentLatitude != null && currentLongitude != null) {
                        pendingSelection = GeoPlaceDatabase.findNearest(allPlaces, currentLatitude, currentLongitude);
                    }
                }
                startSearch();
            }
        }.execute();
    }

    /** Rebuilds the country filter from the loaded places and keeps the current choice if still valid. */
    private void refreshCountryBox() {
        countryItem.getValueFromGui();
        String previous = countryItem.getValue();
        TreeSet<String> codes = new TreeSet<String>();
        for (GeoPlace place : allPlaces) {
            codes.add(place.getCountry());
        }
        String[] values = new String[codes.size() + 1];
        String[] display = new String[codes.size() + 1];
        values[0] = "";
        display[0] = International.getString("Alle Länder");
        int i = 1;
        for (String code : codes) {
            values[i] = code;
            display[i] = code;
            i++;
        }
        countryItem.setListData(values, display);
        // Falling back to "" (all countries) if the previous country no longer exists
        // keeps the item value and the displayed selection in sync.
        countryItem.parseAndShowValue(previous != null && codes.contains(previous) ? previous : "");
    }

    /** Runs the filter in the background. Only the newest search may update the table. */
    private void startSearch() {
        countryItem.getValueFromGui();
        String country = countryItem.getValue();
        final String countryFilter = (country == null || country.isEmpty() ? null : country);
        final String query = textOf(nameItem);
        // A coordinate in the name field switches to the radius search, because no place name
        // contains a coordinate pair. Any other text is a normal name search.
        final double[] center = GeoPlaceDatabase.tryParseCoordinates(query);
        final int generation = ++searchGeneration;
        final List<GeoPlace> source = allPlaces;
        busyStarted();
        new SwingWorker<List<GeoPlace>, Void>() {
            @Override
            protected List<GeoPlace> doInBackground() {
                if (center == null) {
                    return GeoPlaceDatabase.filter(source, countryFilter, query);
                }
                return GeoPlaceDatabase.filterByRadius(
                        GeoPlaceDatabase.filter(source, countryFilter, null),
                        center[0], center[1], RADIUS_KM);
            }

            @Override
            protected void done() {
                busyFinished();
                if (generation != searchGeneration) {
                    return;
                }
                try {
                    showResults(get(), query.trim(), center);
                } catch (Exception e) {
                    Logger.logdebug(e);
                }
            }
        }.execute();
    }

    /**
     * Fills the table and the status line with the search result.
     * @param query the trimmed name search text, empty if none
     * @param center {latitude, longitude} of a coordinate search, or null for a name search.
     *        An empty coordinate result gets its own hint instead of the attribution.
     */
    private void showResults(List<GeoPlace> results, String query, double[] center) {
        shownPlaces = results;
        Hashtable<String, TableItem[]> rows = new Hashtable<String, TableItem[]>();
        for (int i = 0; i < results.size(); i++) {
            GeoPlace place = results.get(i);
            String name = (place.isOwnPlace()
                    ? place.getName() + " (" + International.getString("eigener Ort") + ")"
                    : place.getName());
            rows.put(keyFor(i), new TableItem[] {
                    new TableItem(name),
                    new TableItem(place.getCountry()),
                    new TableItem(GeoPlaceDatabase.formatCoordinates(place.getLatitude(), place.getLongitude())),
            });
        }
        resultItem.setValues(rows);

        updateStatus(results, center);

        selectRow(results, query, center);
    }

    /**
     * Sets the status line. A load error has priority, because it explains an empty list and
     * must not be hidden by the next search. The attribution is shown otherwise, as it is mandatory.
     */
    private void updateStatus(List<GeoPlace> results, double[] center) {
        if (loadFailed) {
            statusItem.setDescription(International.getString("Ortsdaten konnten nicht geladen werden"));
        } else if (center != null && results.isEmpty()) {
            statusItem.setDescription(International.getMessage("Keine Orte im Umkreis von {anzahl} km", ""+RADIUS_KM ));
        } else {
            statusItem.setDescription(ATTRIBUTION);
        }
    }

    /**
     * Selects one row of the result. A pending place (after loading or saving) wins. Otherwise
     * coordinate searches select the nearest place, and name searches select the first name
     * prefix match, or the first entry if none matches. An empty name search selects nothing.
     */
    private void selectRow(List<GeoPlace> results, String query, double[] center) {
        if (results.isEmpty()) {
            return;
        }
        int index = -1;
        // A pending selection is the place that was just saved or was nearest at start. The user
        // expects exactly this place, so it is checked before the search rules.
        GeoPlace toSelect = pendingSelection;
        pendingSelection = null;
        if (toSelect != null) {
            index = indexOfPlace(results, toSelect);
        }
        if (index < 0 && center != null) {
            index = GeoPlaceDatabase.indexOfNearest(results, center[0], center[1]);
        } else if (index < 0 && query.length() > 0) {
            index = GeoPlaceDatabase.indexOfNamePrefix(results, query);
        }
        if (index >= 0) {
            resultItem.selectValue(keyFor(index));
        }
    }

    /** @return the index of the place in the list, or -1 if it is not part of the list */
    private static int indexOfPlace(List<GeoPlace> results, GeoPlace place) {
        for (int i = 0; i < results.size(); i++) {
            GeoPlace candidate = results.get(i);
            if (candidate.getName().equalsIgnoreCase(place.getName())
                    && candidate.getCountry().equalsIgnoreCase(place.getCountry())) {
                return i;
            }
        }
        return -1;
    }

    /**
     * Saves the own place in the user file. The coordinates are parsed and validated, and the
     * place is added to the database. The list is reloaded, and the saved place is preselected.
     */
    private void saveOwnPlace() {
        String countryText = textOf(ownCountryItem);
        String nameText = textOf(ownNameItem);
        String coordinateText = textOf(ownCoordinateItem);
        try {
            double[] coordinates = GeoPlaceDatabase.parseCoordinates(coordinateText);
            GeoPlaceDatabase.addOwnPlace(countryText, nameText, coordinates[0], coordinates[1]);

            // Show the saved place right away: clear the filters so it cannot be hidden.
            String country = countryText.trim().toUpperCase(Locale.ROOT);
            String name = nameText.trim();
            pendingSelection = new GeoPlace(name, country, coordinates[0], coordinates[1], true);
            ownNameItem.parseAndShowValue("");
            nameItem.parseAndShowValue("");
            countryItem.parseAndShowValue("");
            reloadPlaces();
            showListTab();
        } catch (IllegalArgumentException e) {
            Dialog.error(e.getMessage());
        } catch (IOException e) {
            Logger.logdebug(e);
            Dialog.error(International.getString("Eigener Ort konnte nicht gespeichert werden") + "\n" + e.getMessage());
        }
    }

    /**
     * Switches to the list tab, so the saved place is visible with its preselection.
     * Index 0 is the list tab, because its key sorts first (see TAB_PREFIX_LIST).
     */
    private void showListTab() {
        if (topLevelPane instanceof JTabbedPane) {
            ((JTabbedPane) topLevelPane).setSelectedIndex(0);
        }
    }

    private void accept() {
        String[] keys = resultItem.getSelectedKeys();
        if (keys == null || keys.length == 0) {
            Dialog.error(International.getString("Bitte zuerst einen Ort auswählen"));
            return;
        }
        selectedPlace = shownPlaces.get(Integer.parseInt(keys[0]));
        // cancel() is the inherited close method of BaseDialog. It also updates the dialog stack,
        // which dispose() alone would skip.
        cancel();
    }

    @Override
    public void itemListenerAction(IItemType itemType, AWTEvent event) {
        if (itemType == countryItem) {
            // The combo box sends SELECTED and DESELECTED events; only a new selection changes the filter.
            if (event instanceof ItemEvent && ((ItemEvent) event).getStateChange() == ItemEvent.SELECTED) {
                startSearch();
            }
        } else if (itemType == nameItem) {
            if (event instanceof KeyEvent) {
                handleNameKey((KeyEvent) event);
            }
        } else if (itemType == resultItem) {
            // The table forwards double-clicks as an ActionEvent with this command.
            if (event instanceof ActionEvent
                    && EfaMouseListener.EVENT_MOUSECLICKED_2x.equals(((ActionEvent) event).getActionCommand())) {
                accept();
            }
        } else if (itemType == saveOwnItem) {
            if (event instanceof ActionEvent) {
                saveOwnPlace();
            }
        } else if (itemType == okItem) {
            if (event instanceof ActionEvent) {
                accept();
            }
        }
    }

    private void handleNameKey(KeyEvent e) {
        if (e.getKeyCode() == KeyEvent.VK_ENTER) {
            // Enter starts the search at once. Only the press counts, so the release does not search again.
            if (e.getID() == KeyEvent.KEY_PRESSED) {
                searchTimer.stop();
                startSearch();
            }
        } else if (e.getID() == KeyEvent.KEY_RELEASED) {
            // Released keys have already changed the text, so the delayed search sees the full input.
            searchTimer.restart();
        }
    }

    /** @return the trimmed text of a string item, read from the GUI, never null */
    private static String textOf(ItemTypeString item) {
        item.getValueFromGui();
        String value = item.getValue();
        return (value == null ? "" : value);
    }

    /** @return a zero-padded table key for the index, so that lexical and index order agree */
    private static String keyFor(int index) {
        return String.format(Locale.ROOT, "%0" + KEY_DIGITS + "d", index);
    }

    private void busyStarted() {
        busyCount++;
        updateCursor();
    }

    private void busyFinished() {
        busyCount--;
        updateCursor();
    }

    private void updateCursor() {
        // Set on the root pane, so all child components show the wait cursor.
        getRootPane().setCursor(Cursor.getPredefinedCursor(
                busyCount > 0 ? Cursor.WAIT_CURSOR : Cursor.DEFAULT_CURSOR));
    }
}
