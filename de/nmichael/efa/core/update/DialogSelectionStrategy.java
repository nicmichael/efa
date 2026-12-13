package de.nmichael.efa.core.update;

import java.awt.Window;
import java.io.File;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.Vector;

import javax.swing.JDialog;

import org.xml.sax.XMLReader;

import de.nmichael.efa.Daten;
import de.nmichael.efa.gui.EfaGuiUtils;
import de.nmichael.efa.gui.onlineupdate.OnlineUpdateDialog;
import de.nmichael.efa.util.Dialog;
import de.nmichael.efa.util.EfaUtil;
import de.nmichael.efa.util.International;

/**
 * An implementation of UpdateSelectionStrategy that presents a dialog to the user 
 * for selecting an update candidate.
 */
public class DialogSelectionStrategy implements UpdateSelectionStrategy {

    public UpdateCandidate select(JDialog parent, UpdateProviderStrategy provider, 
    		List<UpdateCandidate> newerCandidates, String currentVersion) {
    	
        if (newerCandidates == null || newerCandidates.isEmpty()) {
            return null;
        }

        Vector<OnlineUpdateInfo> eouVersionInfo = null;
        List<OnlineUpdateChangeItem> changes = new ArrayList<OnlineUpdateChangeItem>();
        // HashSet gives O(1) duplicate checks; the List above keeps the display order
        Set<OnlineUpdateChangeItem> seenChanges = new HashSet<OnlineUpdateChangeItem>();
        // section key -> translated display name, in the order of the Sections block in eou.xml
        Map<String,String> sectionNames = new LinkedHashMap<String,String>();
        UpdateCandidate newestCandidate=null;
        try {
			
        	EfaGuiUtils.setWaitCursor(parent, true);
		    // The EOU file is needed to show the changes and the download size before the user decides.
	        // we always use the newest candidate to get the EOU file, because it contains all newer versions and their changes.
	        eouVersionInfo = getEOUVersionInfo(parent, provider, newerCandidates);

	        // Without parsed update information there is nothing to show, so stop early.
	        // The loop below dereferences eouVersionInfo, so this guard must come first.
	        if (eouVersionInfo == null) {
	            return null;
	        }

	        // The Sections block is global, so any version carries the complete list.
// Copying it once keeps the display order of the file.


	        if (!eouVersionInfo.isEmpty()) {
	            for (String section : eouVersionInfo.get(0).getSectionNames().keySet()) {
	                sectionNames.put(section, eouVersionInfo.get(0).getSectionName(section));
	            }
	        }


	        // eouVersionInfo contains all version info texts for all versions in the EOU file, 
	        // sorted by versionId descending (newest first).
	         
	        // the eouVersionInfo may contain infos for versions which are not in the newerCandidates list.
	        // so first we select the newest candidate and discard all eouVersionInfo which is newer than
	        // the candidate's versionId. 
	        
	        newestCandidate = newerCandidates.get(0); // the guard at the start of select() guarantees a non-empty list
	        
	        for (int i=0; i<eouVersionInfo.size(); i++) {
	            OnlineUpdateInfo version = eouVersionInfo.get(i);
	            // Read the version once; the list is scanned with it in both checks below
	            String versionId = version.getVersionId();
	            // Stop at the first entry that is not newer than the installed version; the list is sorted newest first.
	            // VersionIdComparator compares numerically, so "2.5.10" is correctly newer than "2.5.4".
	            if (!VersionIdComparator.isNewer(versionId, Daten.VERSIONID)) {
	                break;
	            }
	            // Skip entries that are newer than the candidate offered to the user
	            if (newestCandidate != null && VersionIdComparator.isNewer(versionId, newestCandidate.getVersionId())) {
	                continue;
	            }
	            List<OnlineUpdateChangeItem> moreChanges = version.getChangeItems();
	            for (OnlineUpdateChangeItem item : moreChanges) {
	                // Same entry may occur in several versions; show it only once.
	                // HashSet.add gives O(1) duplicate checks, while Vector.contains scanned the whole list.
	                if (seenChanges.add(item)) {
	                    changes.add(item);
	                }
	            }
	        }
	        
		} finally {
			EfaGuiUtils.setWaitCursor(parent, false);
		}
        
        if (newestCandidate != null) {
	        // Show the dialog only after the information is read, so the user can confirm the changes first
	        if (parent != null) {
	            OnlineUpdateDialog dlg = new OnlineUpdateDialog(parent,
	                    newestCandidate.getVersionId(), newestCandidate.getReleaseDate(),
	                    newestCandidate.getDownloadSize(), changes, sectionNames);
	            dlg.showDialog();
	            if (!dlg.getDialogResult()) {
	                return null;
	            } else {
	            	return newestCandidate;
	            }
	        } else {
	        	return newestCandidate;
	        }
        } 
        
        return null;
        
    }
    
    
    /**
	 * Fetches and parses the EOU version information from the specified provider.
	 * @param parent The parent dialog for displaying messages. Can be null if running in headless mode.
	 * @param provider The strategy for fetching available updates.
	 * @param newerCandidates The list of update candidates that are newer than the current version.
	 * 
	 * @return A vector of OnlineUpdateInfo objects containing the parsed version information, 
	 * or null if an error occurred.
	 */
	private static Vector<OnlineUpdateInfo> getEOUVersionInfo(JDialog parent, UpdateProviderStrategy provider, List<UpdateCandidate> newerCandidates) {
		
		Vector<OnlineUpdateInfo> eouVersionInfo=null;
		
		// Fetch the EOU file, not a plain version number: it contains the changes of all newer versions at once
        File versionFile = null;
        String lastError = "";
        try {
			versionFile = provider.fetchNewestEOUFile(parent, newerCandidates);
		} catch (Exception e) {
			lastError = International.getString("Fehler beim Abrufen der Update-Informationen!")
					+ "\n" + e.getMessage();
			if (parent != null) {
				Dialog.error(lastError);
			}
			return null;
		}

        try {
        	eouVersionInfo = parseEOUFile(versionFile, parent);
        } catch (Exception e) {
			lastError = International.getString("Fehler beim Einlesen der Update-Informationen!")
					+ "\n" + e.getMessage();
			if (parent != null) {
				Dialog.error(lastError);
			}
			return null;
        } finally {
        	// Null check: the provider may return null, and only temporary files may be deleted
        	if (versionFile != null && provider.isEOUFileTemporary()) {
        		EfaUtil.deleteFile(versionFile.getAbsolutePath());
        	}
		}
        
		return eouVersionInfo;
	}

    private static Vector<OnlineUpdateInfo> parseEOUFile(File eouFile, Window parent) throws Exception {
		if (eouFile == null || !eouFile.exists()) {
			throw new Exception(International.getString("Die Datei mit den Update-Informationen konnte nicht gefunden werden."));
		}

		Vector<OnlineUpdateInfo> eouVersionInfo = null;
		String lastError="";
		
        try {
            XMLReader parser = EfaUtil.getXMLReader();
            OnlineUpdateFileParser ou = new OnlineUpdateFileParser();
            parser.setContentHandler(ou);
            parser.parse(eouFile.getAbsolutePath());
            eouVersionInfo = ou.getVersions();
        } catch (Exception ee) {
            lastError = International.getString("Keine neue Version gefunden!")
                        + "\n" + ee.getMessage();
            if (parent != null) {
                Dialog.error(lastError);
            }
            // File deletion is left to the caller, which knows whether the file is temporary
            return null;
        }
        if (eouVersionInfo == null || eouVersionInfo.size() == 0) {
            lastError = International.getString("Keine neue Version gefunden!");
            if (parent != null) {
                Dialog.error(lastError);
            }
            // File deletion is left to the caller, which knows whether the file is temporary
            return null;
        }

		return eouVersionInfo;
	}
}
