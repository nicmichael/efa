package de.nmichael.efa.core.update;

import java.awt.Window;
import java.io.File;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Vector;

import org.xml.sax.XMLReader;

import de.nmichael.efa.Daten;
import de.nmichael.efa.util.DownloadThread;
import de.nmichael.efa.util.EfaUtil;
import de.nmichael.efa.util.International;
import de.nmichael.efa.util.Logger;

/**
 * An implementation of UpdateProviderStrategy that fetches update information
 * from the efa.nmichael.de server. It downloads an XML file from the specified
 * URL and parses it to extract update information.
 * 
 * efa.nmichael.de only provides a single EOU file for the newest version, and
 * does not natively distinguish between production and beta releases.
 * 
 * Beta releases can only be determined by the version ID, which contains a "#"
 * character for beta versions.
 * 
 * efa.nmichael.de is only used as a fallback update source if the GitHub update
 * source is not available, OR for the DRV version of efa, which is not hosted
 * on GitHub.
 * 
 */
public class EfaNMichaelDeUpdateProviderStrategy implements UpdateProviderStrategy {

	// NEW: extracted as a named constant (was a plain String literal returned by
	// getName() before), so that the registry key and getName() can never diverge.
	public static final String EFA_NMICHAEL_DE = "efa.nmichael.de";

	// Raw (untranslated) texts, extracted as constants so that they are defined
	// exactly once and can be reused both by getDisplayName()/getUserHint() and
	// by the UpdateProviderStrategyRegistry self-registration below.
	private static final String DISPLAY_NAME = "efa.nmichael.de (Historisch)";
	private static final String USER_HINT = 
			"Diese Update-Quelle ist aus historischen Gründen vorhanden"
			+ " und bildet die bisherige Online-Update Funktionalität nach."
			+ "\n\nSie dient Testzwecken oder dafür, wenn GitHub nicht verfügbar sein sollte."
			+ "\n\nDiese Update-Quelle lädt ausschließlich die neueste efa-Version von efa.nmichael.de "
			+ " (egal, ob Beta oder Produktions-Release).";

	// Self-registration: makes this strategy's metadata available via
	// UpdateProviderStrategyRegistry without requiring an instance to be created
	// (which would not even be possible here without a valid eouUrl).
	static {
		UpdateProviderStrategyRegistry.register(new UpdateProviderStrategyDescriptor(
				EFA_NMICHAEL_DE,
				EfaNMichaelDeUpdateProviderStrategy.class,
				() -> International.getString(DISPLAY_NAME),
				() -> International.getString(USER_HINT),
				// config is the eou.xml download URL; fall back to the default
				// efa.nmichael.de URL if the caller does not provide one
				config -> new EfaNMichaelDeUpdateProviderStrategy(
						config != null ? config : Daten.ONLINEUPDATE_INFO)));
	}

	private final String eouUrl;

	public EfaNMichaelDeUpdateProviderStrategy(String eouUrl) {
		this.eouUrl = eouUrl;
	}

	public String getSource() {
		return eouUrl;
	}

	public String getName() {
		return EFA_NMICHAEL_DE;
	}
	
	public String getDisplayName() {
		return International.getString(DISPLAY_NAME);
    }

	public String getUserHint() {
		return International.getString(USER_HINT);
	}

	/**
	 * Fetches available updates from the provider. Here, it downloads an XML file
	 * from the specified URL and parses it to extract update information.
	 * 
	 * @return List of available updates, sorted by newest first.
	 * @throws Exception if an error occurs while fetching updates.
	 */
	public List<UpdateCandidate> fetchAvailableUpdates() throws Exception {
		String versionFile = Daten.efaTmpDirectory + "eou.xml";
		if (!DownloadThread.getFile(null, eouUrl, versionFile, true)) {
			return new ArrayList<UpdateCandidate>();
		}

		try {
			XMLReader parser = EfaUtil.getXMLReader();
			OnlineUpdateFileParser ou = new OnlineUpdateFileParser();
			parser.setContentHandler(ou);
			parser.parse(versionFile);

			Vector<OnlineUpdateInfo> versions = ou.getVersions();
			List<UpdateCandidate> result = new ArrayList<UpdateCandidate>();
			for (OnlineUpdateInfo v : versions) {
				// Getters are used instead of direct field access, because OnlineUpdateInfo
				// keeps its fields private and the getters are the supported access path.
				result.add(new UpdateCandidate(v.getVersionId(), v.getReleaseDate(), v.getDownloadUrl(), v.getDownloadSize(),
						new ArrayList<String>(v.getChanges()), getName(), false, // efa.nmichael.de does not provide
																					// draft releases
						v.getVersionId().contains("#"), // but it provides beta releases, which can be determined by the
													// version ID containing a "#" character
						eouUrl, v.getVersionId()));
			}
			// Ensure newest first even if API order changes.
			Collections.sort(result, new Comparator<UpdateCandidate>() {
				@Override
				public int compare(UpdateCandidate a, UpdateCandidate b) {
					// descending (newest first)
					return VersionIdComparator.compare(a.getVersionId(), b.getVersionId());
				}
			});

			return result;
		} finally {
			EfaUtil.deleteFile(versionFile);
		}
	}

	/**
	 * Downloads the EOU file from the configured eouUrl. This provider only offers the
	 * newest version, so newerCandidates is not needed to choose the file.
	 * 
	 * @param parent          The parent window for any dialogs that may be
	 *                        displayed during the download process.
	 * @param newerCandidates Sorted list (newest first) of newer update candidates.
	 *                        Not used by this provider, but required by the interface.
	 * @return The downloaded EOU file, or null if the download fails.
	 * @throws Exception if the EOU file cannot be fetched.
	 */
	public File fetchNewestEOUFile(Window parent, List<UpdateCandidate> newerCandidates) throws Exception {

		String versionFile = Daten.efaTmpDirectory + "eou.xml";
		if (!DownloadThread.getFile(parent, this.eouUrl, versionFile, true)) {
			// There is no other candidate to fall back to, because the EOU URL is the only source.
			Logger.log(Logger.INFO, Logger.MSG_STAT_IGNOREDENTRIES, "Failed to download EOU file from: " + this.eouUrl);
			return null;
		} else {
			Logger.log(Logger.INFO, Logger.MSG_STAT_IGNOREDENTRIES, "Downloaded EOU file from: " + this.eouUrl);
			return new File(versionFile);
		}
	}

	@Override
	public boolean isEOUFileTemporary() {
		return true; // the EOU file is always a temporary file that is deleted after parsing
	};

}
