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

import java.util.Locale;

/*
 * A named geographic position, either taken from the GeoNames base file or entered by the user.
 * Immutable, so that lists of places can be read by background threads (searches) and by the GUI
 * without additional synchronization.
 */
public final class GeoPlace {

    private final String name;
    // Lower-cased once at construction, because every search compares names and would otherwise recompute this.
    private final String lowerName;
    private final String country;   // ISO 3166-1 alpha-2 code, e.g. "DE"
    private final double latitude;  // decimal degrees, north positive
    private final double longitude; // decimal degrees, east positive
    private final boolean ownPlace;

    public GeoPlace(String name, String country, double latitude, double longitude, boolean ownPlace) {
        this.name = name;
        // Locale.ROOT avoids locale-specific case mapping, e.g. the Turkish dotless i, so searches behave the same on every system.
        this.lowerName = name.toLowerCase(Locale.ROOT);
        this.country = country;
        this.latitude = latitude;
        this.longitude = longitude;
        this.ownPlace = ownPlace;
    }

    public String getName() {
        return name;
    }

    public String getLowerName() {
        return lowerName;
    }

    public String getCountry() {
        return country;
    }

    public double getLatitude() {
        return latitude;
    }

    public double getLongitude() {
        return longitude;
    }

    public boolean isOwnPlace() {
        return ownPlace;
    }
}
