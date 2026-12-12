/**
 * Title:        efa - elektronisches Fahrtenbuch für Ruderer
 * Copyright:    Copyright (c) 2001-2011 by Nicolas Michael
 * Website:      http://efa.nmichael.de/
 * License:      GNU General Public License v2
 *
 * @author Nicolas Michael
 * @version 2
 */

package de.nmichael.efa.core.items;

import java.awt.BorderLayout;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Window;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;

import javax.swing.JButton;
import javax.swing.JDialog;
import javax.swing.JPanel;
import javax.swing.SwingUtilities;

import de.nmichael.efa.gui.GeoPlacePickerDialog;
import de.nmichael.efa.util.*;


// @i18n complete

public class ItemTypeLongLat extends ItemTypeLabelTextfield {

    private static final int TYPE_LATITUDE  = 0;
    private static final int TYPE_LONGITUDE = 1;

    public static final int ORIENTATION_NORTH = 0; // TYPE_LATITUDE  (even number)
    public static final int ORIENTATION_WEST  = 1; // TYPE_LONGITUDE (odd number)
    public static final int ORIENTATION_SOUTH = 2; // TYPE_LATITUDE  (even number)
    public static final int ORIENTATION_EAST  = 3; // TYPE_LONGITUDE (odd number)

    public static final String[] ORIENTATION = { "N", "W", "S", "E" };

    private int typeLongLat = -1;
    private int orientation = -1;
    private int[] coordinates = new int[3];
    
    // A latitude and a longitude field can be paired together. 
    // When the user picks a place, both fields are updated to the same position. 
    // The partner ItemTypeLongLat is set by setOtherField() or pair().
    private ItemTypeLongLat otherField;

    // "..." button which opens the place picker. Created in displayOnGui().
    // @see GeoPlaceDatabase for further information on building the place list 
    // and GeoPlacePickerDialog for the place picker implementation.
    private JButton pickerButton;

    /**
	 * Creates a new ItemTypeLongLat. The orientation is used to determine whether the item
	 * holds a latitude or a longitude. The coordinates are stored as degrees, minutes and seconds.
	 * 
	 * @param name the name of the item, used for configuration and persistence
	 * @param orientation one of ORIENTATION_NORTH, ORIENTATION_WEST, ORIENTATION_SOUTH, ORIENTATION_EAST
	 * @param c1 degrees (0..90 for latitude, 0..180 for longitude)
	 * @param c2 minutes (0..59)
	 * @param c3 seconds (0..59)
	 * @param type the type of the item, e.g. IItemType.TYPE_PUBLIC
	 * @param category the category of the item, e.g. "MeteoAstro"
	 * @param description a human-readable description of the item
	 */
    public ItemTypeLongLat(String name, int orientation, int c1, int c2, int c3,
            int type, String category, String description) {
        this.name = name;
        this.type = type;
        this.category = category;
        this.description = description;
        try {
            iniValue(orientation, c1, c2, c3);
        } catch(Exception e) {
            Logger.log(Logger.ERROR, Logger.MSG_CORE_UNSUPPORTEDDATATYPE,
                    "Invalid values for parameter " + name + "!");
        }
    }

    /**
	 * Creates a copy of this item. The copy has the same name, type, category and description,
	 * but is not linked to the same partner coordinate item. The caller must pair the copies
	 * again with pair(). 
	 * 
	 * For instance, EfaConfig.getGuiItems() creates copies of the configuration items, 
	 * so the copies need to be paired again to keep the latitude and longitude fields in sync.
	 */
    public IItemType copyOf() {        
        ItemTypeLongLat copy = new ItemTypeLongLat(name, orientation, coordinates[0], coordinates[1], coordinates[2], type, category, description);
        copy.setFieldSize(fieldWidth, fieldHeight);
        copy.setPadding(padXbefore, padXafter, padYbefore, padYafter);
        copy.setIcon((label == null ? null : label.getIcon()));
        copy.setIsItemOnSameRowAsPreviousItem(itemOnSameRowAsPreviousItem);
        copy.setItemOnNewRow(itemOnNewRow);
        copy.setFieldGrid(fieldGridWidth,fieldGridHeight,fieldGridAnchor,fieldGridFill); 
        copy.setIndent(this.isIndent());
        // The partner is not copied: it would still point to the original item, not to the copy
        // shown in the GUI. The owner of the copies must pair them again with pair().
        return copy;
    }

    /** Initializes the orientation and coordinates. 
     * The type is derived from the orientation. 
     */
    private void iniValue(int orientation, int c1, int c2, int c3) throws Exception {
        int type;
        switch(orientation) {
            case ORIENTATION_NORTH:
            case ORIENTATION_SOUTH:
                type = TYPE_LATITUDE;
                break;
            case ORIENTATION_WEST:
            case ORIENTATION_EAST:
                type = TYPE_LONGITUDE;
                break;
            default:
                throw new Exception("Invalid value!");
        }
        // Values are only stored after validation, so a rejected value cannot leave the item half-changed.
        this.typeLongLat = type;
        this.orientation = orientation;
        coordinates[0] = c1;
        coordinates[1] = c2;
        coordinates[2] = c3;
    }

    /** 
     * Parses a string value and sets the orientation and coordinates. 
     * The string must be in the format "DD° MM' SS\" H", 
     * where DD is degrees, MM is minutes, SS is seconds and H is the hemisphere letter.
	 * 
	 * The hemisphere letter must match the type of this item (latitude or longitude).
	 */
    public void parseValue(String value) {
        try {
            value = value.trim().toUpperCase();
            TMJ tmj = EfaUtil.string2date(value, 0, 0, 0);
            int orientation = -1;
            for (int i=0; i<ORIENTATION.length; i++) {
                if (value.endsWith(ORIENTATION[i])) {
                    orientation = i;
                }
            }
            if (orientation % 2 != this.orientation % 2) {
                throw new Exception("Invalid value! typeLongLat changed!");
            }
            iniValue(orientation, tmj.tag, tmj.monat, tmj.jahr);
        } catch (Exception e) {
            if (dlg == null) {
                Logger.log(Logger.ERROR, Logger.MSG_CORE_UNSUPPORTEDDATATYPE,
                        "Invalid value for parameter " + name + ": " + value);
            } 
        }
    }

    
    public String toString() {
        return coordinates[0] + "° " + coordinates[1] + "' " + coordinates[2] + "\" " + ORIENTATION[orientation];
    }

    /**
     * Returns the orientation of this item, 
     * one of ORIENTATION_NORTH, ORIENTATION_WEST, ORIENTATION_SOUTH, ORIENTATION_EAST.
     * @return
     */
    public int getValueOrientation() {
        return orientation;
    }

    /**
	 * Returns a copy of the coordinates array, so the caller cannot change the internal state
	 * of this item. The coordinates are stored as degrees, minutes and seconds.
	 */
    public int[] getValueCoordinates() {
        int[] c = new int[coordinates.length];
        for (int i=0; i<c.length; i++) {
            c[i] = coordinates[i];
        }
        return c;
    }

    /**
	 * Sets the coordinates of this item. The coordinates are stored as degrees, minutes and seconds.
	 * @param c an array of three integers: degrees, minutes and seconds
	 */
    public void setValueOrientation(int orientation) {
        // A mismatch is reported, like in setOtherField(), so the caller notices the error.
        if (orientation % 2 != this.orientation % 2) {
            throw new IllegalArgumentException("Orientation " + orientation + " does not match type of " + name);
        }
        this.orientation = orientation;
    }

    /** 
     * Sets the coordinates of this item. The coordinates are stored as degrees, minutes and seconds.
     * @param coordinates
     */
    public void setValueCoordinates(int[] coordinates) {
        for (int i=0; i<this.coordinates.length; i++) {
            if (i < coordinates.length) {
                this.coordinates[i] = coordinates[i];
            }
        }
    }

    /**
	 * Returns the partner coordinate item, or null if this item is not paired with another.
	 * @return the partner coordinate item, or null
	 */
    public ItemTypeLongLat getOtherField() {
        return otherField;
    }

    /**
     * Sets the partner coordinate item. A latitude can only be paired with a longitude, 
     * and vice versa.
     * @param other
     */
    public void setOtherField(ItemTypeLongLat other) {
        // A latitude can only be paired with a longitude. Pairing two items of the same
        // type would silently produce wrong positions, so this fails early.
        if (other != null && other.typeLongLat == this.typeLongLat) {
            throw new IllegalArgumentException("Partner must be the other coordinate type: " + name);
        }
        this.otherField = other;
    }

    /**
     * Links a latitude and a longitude item in both directions. Setting only one direction
     * would let the place picker work from one field but not from the other.
     */
    public static void pair(ItemTypeLongLat latitude, ItemTypeLongLat longitude) {
        // The parameter order is checked so that a swapped call fails at the call site.
        if (!latitude.isLatitude() || longitude.isLatitude()) {
            throw new IllegalArgumentException("pair() needs a latitude and a longitude: "
                    + latitude.name + ", " + longitude.name);
        }
        latitude.setOtherField(longitude);
        longitude.setOtherField(latitude);
    }

    /** @return true if this item holds a latitude, false if it holds a longitude */
    public boolean isLatitude() {
        return typeLongLat == TYPE_LATITUDE;
    }

    /**
     * @return the value in signed decimal degrees (north and east positive), the format
     *         used by Google Maps and by the place picker
     */
    public double getValueDecimal() {
        double absolute = coordinates[0] + coordinates[1] / 60.0 + coordinates[2] / 3600.0;
        boolean negative = (orientation == ORIENTATION_SOUTH || orientation == ORIENTATION_WEST);
        return (negative ? -absolute : absolute);
    }

    /**
     * Sets the value from signed decimal degrees. The hemisphere is derived from the sign,
     * so a value from the south is stored with orientation S.
     */
    public void setValueDecimal(double value) {
        boolean positive = (value >= 0);
        int newOrientation;
        if (isLatitude()) {
            newOrientation = (positive ? ORIENTATION_NORTH : ORIENTATION_SOUTH);
        } else {
            newOrientation = (positive ? ORIENTATION_EAST : ORIENTATION_WEST);
        }
        setValueOrientation(newOrientation);
        setValueCoordinates(toDegreesMinutesSeconds(Math.abs(value)));
    }

    /**
     * Converts an absolute decimal degree value into degrees, minutes and seconds.
     * Rounding can produce 60 seconds or 60 minutes, so the overflow is carried
     * to keep the stored values valid.
     */
    static int[] toDegreesMinutesSeconds(double absolute) {
        int degrees = (int) Math.floor(absolute);
        double minutesExact = (absolute - degrees) * 60.0;
        int minutes = (int) Math.floor(minutesExact);
        int seconds = (int) Math.round((minutesExact - minutes) * 60.0);
        if (seconds == 60) {
            seconds = 0;
            minutes++;
        }
        if (minutes == 60) {
            minutes = 0;
            degrees++;
        }
        return new int[] { degrees, minutes, seconds };
    }

    /*
     * Adds the "..." button next to the text field. The base class adds the text field straight into
     * the GridBag layout, and its methods cast the field to JTextField. Wrapping the field in a
     * panel inside initializeField() would break those casts, so the field is moved into a wrapper
     * panel here, using the same grid cell.
     */
    @Override
    public int displayOnGui(Window dlg, JPanel panel, int x, int y) {
        int rows = super.displayOnGui(dlg, panel, x, y);
        GridBagConstraints gbc = ((GridBagLayout) panel.getLayout()).getConstraints(field);
        panel.remove(field);

        JPanel wrapper = new JPanel(new BorderLayout(2, 0));
        wrapper.add(field, BorderLayout.CENTER);

        pickerButton = new JButton("...");
        // A narrow margin keeps the button small, so the text field keeps most of the width.
        pickerButton.setMargin(new Insets(0, 4, 0, 4));
        pickerButton.setToolTipText(International.getString("Ort aus Liste wählen"));
        pickerButton.addActionListener(new ActionListener() {
            public void actionPerformed(ActionEvent e) {
                openLocationPicker();
            }
        });
        updatePickerButton();
        wrapper.add(pickerButton, BorderLayout.EAST);

        panel.add(wrapper, gbc);
        return rows;
    }

    @Override
    public void setEnabled(boolean enabled) {
        super.setEnabled(enabled);
        updatePickerButton();
    }

    @Override
    public void setEditable(boolean editable) {
        super.setEditable(editable);
        updatePickerButton();
    }

    private void updatePickerButton() {
        // The base class calls setEnabled() before the button exists, so the null check is required.
        if (pickerButton != null) {
            pickerButton.setEnabled(isEnabled && isEditable);
        }
    }

    /**
	 * Opens the place picker dialog. The current coordinates are passed to the dialog, and the
	 * selected place is applied to this item and its partner item.
	 */
    private void openLocationPicker() {
        ItemTypeLongLat latItem = (isLatitude() ? this : otherField);
        ItemTypeLongLat lonItem = (isLatitude() ? otherField : this);
        Double latitude = (latItem != null && latItem.isSet() ? latItem.getValueDecimal() : null);
        Double longitude = (lonItem != null && lonItem.isSet() ? lonItem.getValueDecimal() : null);

        // Without a partner only one coordinate can be applied. Logging this makes a missing
        // pairing visible instead of silently changing just one field.
        if (otherField == null) {
            Logger.log(Logger.ERROR, Logger.MSG_CORE_UNSUPPORTEDDATATYPE,
                    "No partner coordinate linked for " + name + ": only one coordinate will be set.");
        }

        // showDialog() prepares the GUI and loads the places before it blocks modally.
        GeoPlacePickerDialog picker = new GeoPlacePickerDialog(getOwnerDialog(), latitude, longitude);
        picker.showDialog();
        GeoPlace chosen = picker.getSelectedPlace();
        if (chosen != null) {
            applyPlace(chosen);
        }
    }

    /*
     * Returns the dialog this item is shown in, so the picker is modal to it. The item is taken
     * from field.getParent(), because the field is moved into a wrapper panel in displayOnGui().
     * Frames and null are returned as null, because the picker only accepts a JDialog.
     */
    private JDialog getOwnerDialog() {
        Window window = SwingUtilities.getWindowAncestor(field.getParent());
        return (window instanceof JDialog ? (JDialog) window : null);
    }

    /*
     * Takes over both coordinates of the place. A place always provides latitude and longitude,
     * so the partner item is updated as well, otherwise the two fields would describe different positions.
     */
    void applyPlace(GeoPlace place) {
        ItemTypeLongLat latItem = (isLatitude() ? this : otherField);
        ItemTypeLongLat lonItem = (isLatitude() ? otherField : this);
        // The value is set directly. Reading the text back would parse the displayed string again,
        // which can change or drop the value if the text does not round-trip.
        if (latItem != null) {
            latItem.setValueDecimal(place.getLatitude());
            latItem.showValue();
        }
        if (lonItem != null) {
            lonItem.setValueDecimal(place.getLongitude());
            lonItem.showValue();
        }
    }

    public boolean isSet() {
        return coordinates != null && coordinates[0] >= 0 && coordinates[1] >= 0 && coordinates[2] >= 0;
    }

    public boolean isValidInput() {
        if (isNotNullSet()) {
            return isSet();
        }
        return true;
    }

}