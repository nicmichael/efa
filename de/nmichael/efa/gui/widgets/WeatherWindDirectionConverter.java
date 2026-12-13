package de.nmichael.efa.gui.widgets;

import de.nmichael.efa.util.International;

public class WeatherWindDirectionConverter {
    /**
     * Wandelt eine Gradzahl (0–360) in eine Himmelsrichtung um.
     *
     * @param degrees Windrichtung in Grad
     * @return Himmelsrichtung als String
     */
    public static String toCompassDirection(double degrees) {
        if (degrees < 0 || degrees >= 360) {
            // Normalisieren auf 0–360
            degrees = ((degrees % 360) + 360) % 360;
        }
        // Jede Richtung deckt 45° ab, mit +/- 22.5° Toleranz
        int index = (int) Math.round(degrees / 45.0) % 8;
        // Each direction is looked up with a literal key so the i18n key scanner can find it.
        // The lookup happens per call, so the language is read at call time.
        switch (index) {
            case 0:  return International.getString("Nord");
            case 1:  return International.getString("Nordost");
            case 2:  return International.getString("Ost");
            case 3:  return International.getString("Südost");
            case 4:  return International.getString("Süd");
            case 5:  return International.getString("Südwest");
            case 6:  return International.getString("West");
            default: return International.getString("Nordwest");
        }
    }
   
}