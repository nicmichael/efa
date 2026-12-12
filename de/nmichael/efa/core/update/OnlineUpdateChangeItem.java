/**
 * Title:        efa - elektronisches Fahrtenbuch für Ruderer
 * Copyright:    Copyright (c) 2001-2011 by Nicolas Michael
 * Website:      http://efa.nmichael.de/
 * License:      GNU General Public License v2
 *
 * @author Nicolas Michael
 * @version 2
 */

package de.nmichael.efa.core.update;

/**
 * A single change entry of an online update together with the section it belongs to.
 * Keeping the section next to the text allows callers to group or filter changes
 * without having to parse the text again.
 */
public class OnlineUpdateChangeItem {

    // Section key as defined in the Sections block of eou.xml (e.g. "GUI/Usability")
    private final String section;
    // Change description in the language of the enclosing Changes block
    private final String text;

    public OnlineUpdateChangeItem(String section, String text) {
        this.section = section;
        this.text = text;
    }

    public String getSection() {
        return section;
    }

    public String getText() {
        return text;
    }

    // Two items are equal if they have the same section and text. This is needed to
    // merge the same entry coming from several versions of the update file.
    @Override
    public boolean equals(Object o) {
        if (this == o) {
            return true;
        }
        if (!(o instanceof OnlineUpdateChangeItem)) {
            return false;
        }
        OnlineUpdateChangeItem other = (OnlineUpdateChangeItem) o;
        return (section == null ? other.section == null : section.equals(other.section))
                && (text == null ? other.text == null : text.equals(other.text));
    }

    @Override
    public int hashCode() {
        return (section == null ? 0 : section.hashCode()) * 31 + (text == null ? 0 : text.hashCode());
    }
}
