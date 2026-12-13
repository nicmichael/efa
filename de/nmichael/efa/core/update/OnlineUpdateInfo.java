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

import de.nmichael.efa.util.International;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * This class holds information about an online update, including version ID, release date, 
 * download URL, download size, and change items.
 */
public class OnlineUpdateInfo {

    // Section used for ChangeItems without a section attribute (e.g. older eoudrv.xml files).
    // Such items still need a section so that grouping and lookups work uniformly.
    public static final String DEFAULT_SECTION = "Other";
    private static final String LANG_EN = "en";
    private static final String LANG_DE = "de";

    private String versionId;
    private String releaseDate;
    private String downloadUrl;
    private long downloadSize;
    // lang_id -> change items
    // HashMap is used instead of the synchronized Hashtable, because the data is only
    // filled while parsing; HashMap also tolerates a null language key without throwing.
    private Map<String,List<OnlineUpdateChangeItem>> changeItems = new HashMap<String,List<OnlineUpdateChangeItem>>();
    // section key -> (lang_id -> translated section name)
    // Kept per update info object; LinkedHashMap keeps the file order of the Section elements.
    private Map<String,Map<String,String>> sectionNames = new LinkedHashMap<String,Map<String,String>>();

    /**
     * Returns the change items in the current UI language, with fallback to en and de.
     * A copy is returned so that callers cannot modify the stored change items.
     */
    public List<OnlineUpdateChangeItem> getChangeItems() {
        List<OnlineUpdateChangeItem> items = getByLanguage(changeItems);
        return (items != null ? new ArrayList<OnlineUpdateChangeItem>(items) : new ArrayList<OnlineUpdateChangeItem>());
    }

    /**
     * Returns only the texts of the change items in the current UI language.
     * Kept for existing callers that do not need the section.
     */
    public List<String> getChanges() {
        List<OnlineUpdateChangeItem> items = getByLanguage(changeItems);
        List<String> texts = new ArrayList<String>();
        if (items != null) {
            for (OnlineUpdateChangeItem item : items) {
                texts.add(item.getText());
            }
        }
        return texts;
    }

    public String getVersionId() { return versionId; }
    public void setVersionId(String versionId) { this.versionId = versionId; }

    public String getReleaseDate() { return releaseDate; }
    public void setReleaseDate(String releaseDate) { this.releaseDate = releaseDate; }

    public String getDownloadUrl() { return downloadUrl; }
    public void setDownloadUrl(String downloadUrl) { this.downloadUrl = downloadUrl; }

    public long getDownloadSize() { return downloadSize; }
    public void setDownloadSize(long downloadSize) { this.downloadSize = downloadSize; }

    /**
     * Returns the change items per language as a read-only view, so that language
     * entries can only be changed through setChangeItems().
     */
    public Map<String,List<OnlineUpdateChangeItem>> getChangeItemsByLanguage() {
        return Collections.unmodifiableMap(changeItems);
    }

    /**
     * Stores the change items for one language. A copy is taken so that later changes
     * to the caller's list do not silently alter the stored data.
     */
    public void setChangeItems(String lang, List<OnlineUpdateChangeItem> items) {
        changeItems.put(lang, (items != null ? new ArrayList<OnlineUpdateChangeItem>(items) : new ArrayList<OnlineUpdateChangeItem>()));
    }

    /**
     * Appends one change item for one language. Adding a single item avoids copying the
     * whole list for every element while parsing.
     */
    public void addChangeItem(String lang, OnlineUpdateChangeItem item) {
        List<OnlineUpdateChangeItem> items = changeItems.get(lang);
        if (items == null) {
            items = new ArrayList<OnlineUpdateChangeItem>();
            changeItems.put(lang, items);
        }
        items.add(item);
    }

    /**
     * Returns the section names as a read-only view of the outer map.
     */
    public Map<String,Map<String,String>> getSectionNames() {
        return Collections.unmodifiableMap(sectionNames);
    }

    /**
     * Takes over the section name map of the parser. The reference is shared on purpose,
     * because the Sections block is global for all versions of one update file.
     */
    public void setSectionNames(Map<String,Map<String,String>> sectionNames) {
        this.sectionNames = (sectionNames != null ? sectionNames : new LinkedHashMap<String,Map<String,String>>());
    }

    /**
     * Stores the translated name of one section for one language.
     */
    public void setSectionName(String section, String lang, String name) {
        Map<String,String> names = sectionNames.get(section);
        if (names == null) {
            names = new HashMap<String,String>();
            sectionNames.put(section, names);
        }
        names.put(lang, name);
    }

    /**
     * Returns the translated section name for the current UI language.
     */
    public String getSectionName(String section) {
        return getSectionName(section, International.getLanguageID());
    }

    /**
     * Returns the translated section name for the given language. Falls back to en, de
     * and finally to the raw section key, so that an untranslated key is still displayable.
     */
    public String getSectionName(String section, String lang) {
        Map<String,String> names = (section != null ? sectionNames.get(section) : null);
        if (names == null) {
            // Items without a section use DEFAULT_SECTION, which has no entry in the update file.
            // A translated label is returned here instead of the raw English key.
            if (DEFAULT_SECTION.equals(section)) {
                return International.getString("Sonstiges");
            }
            return section;
        }
        String name = names.get(lang);
        if (name == null) {
            name = names.get(LANG_EN);
        }
        if (name == null) {
            name = names.get(LANG_DE);
        }
        return (name != null ? name : section);
    }

    // Shared language fallback: current language -> en -> de
    private <T> T getByLanguage(Map<String,T> map) {
        T value = map.get(International.getLanguageID());
        if (value == null) {
            value = map.get(LANG_EN);
        }
        if (value == null) {
            value = map.get(LANG_DE);
        }
        return value;
    }

}
