// The other apps altpair can install, and where to find the newest build of each.
// The list, the feeds and their order are the ones the AltLoad app's Install tab uses
// (ios/App/Core/Install/StoreCatalog.swift), so both install the same builds.

use std::time::Duration;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Store {
    AltStore,
    AltStoreBeta,
    SideStore,
    SideStoreNightly,
    LiveContainer,
    LiveContainerNightly,
    Husk,
    Utm,
    MeloNx,
    Madeira,
}

/// Somewhere a store's newest build can be found.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Feed {
    /// An AltStore-format source (apps.json).
    Source(&'static str),
    /// The latest GitHub release of a repository, using the asset with this name.
    GitHub { repo: &'static str, asset: &'static str },
    /// A GitHub release by tag (the nightlies). Its version is the date the asset was rebuilt.
    GitHubTag { repo: &'static str, tag: &'static str, asset: &'static str },
    /// The latest release from a GitHub-style API (GitHub, or a Forgejo host), using
    /// the .ipa whose name starts with `prefix`.
    Releases { api: &'static str, prefix: &'static str },
    /// A fixed build, the last resort when everything else is offline.
    Pinned { version: &'static str, url: &'static str },
}

/// Where an installed app keeps the pairing file it reads.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PairingHome {
    /// AltStore reads a Remote Pairing record from Documents/ALTPairingFile.plist.
    AltStore,
    /// SideStore, in the container root or in the folder LiveContainer gives it.
    SideStore(&'static str),
    /// Apps with their own JIT helper read Documents/StikJIT/pairingFile.plist.
    StikJit,
}

impl Store {
    pub const ALL: [Store; 10] = [
        Store::AltStore,
        Store::AltStoreBeta,
        Store::SideStore,
        Store::SideStoreNightly,
        Store::LiveContainer,
        Store::LiveContainerNightly,
        Store::Husk,
        Store::Utm,
        Store::MeloNx,
        Store::Madeira,
    ];

    /// The name used with --app and in the record of installed apps.
    pub fn arg(self) -> &'static str {
        match self {
            Store::AltStore => "altstore",
            Store::AltStoreBeta => "altstore-beta",
            Store::SideStore => "sidestore",
            Store::SideStoreNightly => "sidestore-nightly",
            Store::LiveContainer => "livecontainer",
            Store::LiveContainerNightly => "livecontainer-nightly",
            Store::Husk => "husk",
            Store::Utm => "utm",
            Store::MeloNx => "melonx",
            Store::Madeira => "madeira",
        }
    }

    pub fn from_arg(s: &str) -> Option<Store> {
        let s = s.trim().to_ascii_lowercase();
        Store::ALL.into_iter().find(|st| st.arg() == s)
    }

    pub fn name(self) -> &'static str {
        match self {
            Store::AltStore => "AltStore",
            Store::AltStoreBeta => "AltStore Beta",
            Store::SideStore => "SideStore",
            Store::SideStoreNightly => "SideStore Nightly",
            Store::LiveContainer => "LiveContainer + SideStore",
            Store::LiveContainerNightly => "LiveContainer + SideStore Nightly",
            Store::Husk => "Husk",
            Store::Utm => "UTM",
            Store::MeloNx => "MeloNX",
            Store::Madeira => "Madeira",
        }
    }

    /// One short line about it, for the list to choose from.
    pub fn about(self) -> &'static str {
        match self {
            Store::AltStore => "The original alternative app store",
            Store::AltStoreBeta => "Early builds of AltStore's next version",
            Store::SideStore => "Refreshes apps itself, no computer needed",
            Store::SideStoreNightly => "Newest SideStore build",
            Store::LiveContainer => "Run apps without installing them",
            Store::LiveContainerNightly => "Newest LiveContainer + SideStore build",
            Store::Husk => "Android apps and games",
            Store::Utm => "Virtual machines",
            Store::MeloNx => "Nintendo Switch emulator",
            Store::Madeira => "Windows PC games",
        }
    }

    /// The bundle ID before signing adds the team ID to it.
    pub fn bundle_id(self) -> &'static str {
        match self {
            Store::AltStore => "com.rileytestut.AltStore",
            Store::AltStoreBeta => "com.rileytestut.AltStore.Beta",
            Store::SideStore | Store::SideStoreNightly => "com.SideStore.SideStore",
            Store::LiveContainer | Store::LiveContainerNightly => "com.kdt.livecontainer",
            Store::Husk => "com.husk.app",
            Store::Utm => "com.utmapp.UTM",
            Store::MeloNx => "com.stossy11.MeloNX",
            Store::Madeira => "com.madeira.emulator",
        }
    }

    /// Nightlies install over the regular build, under the same bundle ID.
    pub fn nightly(self) -> bool {
        matches!(self, Store::SideStoreNightly | Store::LiveContainerNightly)
    }

    /// Husk and Madeira have their own JIT helper, which reads a pairing file.
    fn has_jit_helper(self) -> bool {
        matches!(self, Store::Husk | Store::Madeira)
    }

    /// The name its IPA is kept under in ~/.altload/downloads.
    pub fn file_name(self) -> String {
        format!("{}.ipa", self.arg())
    }

    /// Where to look, in order. SideStore's own source goes offline now and then,
    /// so it has a mirror, its GitHub releases and a known-good build behind it.
    pub fn feeds(self) -> Vec<Feed> {
        use Feed::*;
        match self {
            Store::AltStore => vec![
                Source("https://apps.altstore.io"),
                // Where that address leads.
                Source("https://cdn.altstore.io/file/altstore/apps.json"),
                Pinned { version: "2.3.4", url: "https://cdn.altstore.io/file/altstore/apps/altstore/2_3_4.ipa" },
            ],
            Store::AltStoreBeta => vec![
                Source("https://apps.altstore.io"),
                Source("https://cdn.altstore.io/file/altstore/apps.json"),
                Pinned { version: "2.3.4b", url: "https://cdn.altstore.io/file/altstore/apps/altstore/2_3_4_b.ipa" },
            ],
            Store::SideStore => vec![
                Source("https://apps.sidestore.io"),
                Source("https://sidestore.io/apps.json"),
                GitHub { repo: "SideStore/SideStore", asset: "SideStore.ipa" },
                Pinned { version: "0.6.2", url: "https://github.com/SideStore/SideStore/releases/download/0.6.2/SideStore.ipa" },
            ],
            Store::SideStoreNightly => vec![
                GitHubTag { repo: "SideStore/SideStore", tag: "nightly", asset: "SideStore.ipa" },
                Pinned { version: "Nightly", url: "https://github.com/SideStore/SideStore/releases/download/nightly/SideStore.ipa" },
            ],
            Store::LiveContainer => vec![
                GitHub { repo: "LiveContainer/LiveContainer", asset: "LiveContainer+SideStore.ipa" },
                Pinned {
                    version: "3.8.0",
                    url: "https://github.com/LiveContainer/LiveContainer/releases/download/3.8.0/LiveContainer%2BSideStore.ipa",
                },
            ],
            Store::LiveContainerNightly => vec![
                GitHubTag { repo: "LiveContainer/LiveContainer", tag: "nightly", asset: "LiveContainer+SideStore.ipa" },
                Pinned {
                    version: "Nightly",
                    url: "https://github.com/LiveContainer/LiveContainer/releases/download/nightly/LiveContainer%2BSideStore.ipa",
                },
            ],
            Store::Husk => vec![
                Source("https://raw.githubusercontent.com/Leviidev/Husk/main/altsource.json"),
                GitHub { repo: "Leviidev/Husk", asset: "Husk.ipa" },
                Pinned { version: "3.3", url: "https://github.com/Leviidev/Husk/releases/download/3.3/Husk.ipa" },
            ],
            Store::Utm => vec![
                GitHub { repo: "utmapp/UTM", asset: "UTM.ipa" },
                Pinned { version: "5.0.8", url: "https://github.com/utmapp/UTM/releases/download/v5.0.8/UTM.ipa" },
            ],
            Store::MeloNx => vec![
                Releases { api: "https://starforgejo.dev/api/v1/repos/projects/MeloNX/releases/latest", prefix: "MeloNX" },
                Pinned { version: "2.7", url: "https://starforgejo.dev/projects/MeloNX/releases/download/2.7/MeloNX.ipa" },
            ],
            // Its IPA carries the version in its name.
            Store::Madeira => vec![
                Releases { api: "https://api.github.com/repos/willfaust/Madeira/releases/latest", prefix: "Madeira" },
                Pinned { version: "0.2.0", url: "https://github.com/willfaust/Madeira/releases/download/v0.2.0/Madeira-0.2.0.ipa" },
            ],
        }
    }
}

/// Where an installed app wants this iPhone's pairing file, if it reads one. Signing adds
/// the team ID to the bundle ID, so it goes by prefix. `store` is the app that was picked,
/// which tells apps with their own JIT helper apart whatever their build calls itself.
pub fn pairing_home(bundle_id: &str, store: Option<Store>) -> Option<PairingHome> {
    let id = bundle_id.to_ascii_lowercase();
    let is = |base: &str| id == base || id.starts_with(&format!("{base}."));
    if id.starts_with("com.kdt.livecontainer") {
        Some(PairingHome::SideStore("Documents/SideStore/"))
    } else if id.starts_with("com.sidestore.sidestore") || id.starts_with("com.mirazbakis.catalyst") {
        Some(PairingHome::SideStore(""))
    } else if is("com.rileytestut.altstore") {
        Some(PairingHome::AltStore)
    } else if is("com.husk.app") || store.is_some_and(Store::has_jit_helper) {
        Some(PairingHome::StikJit)
    } else {
        None
    }
}

/// A build to install.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Release {
    pub version: String,
    pub url: String,
}

/// The newest build of `store`: its first feed that answers, then the next.
pub async fn latest(client: &reqwest::Client, store: Store) -> Result<Release, String> {
    let mut first_error = None;
    for feed in store.feeds() {
        match release(client, store, &feed).await {
            Ok(r) => return Ok(r),
            Err(e) => {
                crate::ui::log(&format!("{}: {e}", store.arg()));
                first_error.get_or_insert(e);
            }
        }
    }
    Err(format!(
        "Couldn't find {}'s newest build ({}). Its site may be down. Try again later.",
        store.name(),
        first_error.unwrap_or_else(|| "nothing listed".into())
    ))
}

/// The same app from its other feeds, for when the file `latest` named doesn't arrive.
pub async fn other_copies(client: &reqwest::Client, store: Store, not: &str) -> Vec<Release> {
    let mut found: Vec<Release> = Vec::new();
    for feed in store.feeds() {
        if let Ok(r) = release(client, store, &feed).await {
            if r.url != not && found.iter().all(|f| f.url != r.url) {
                found.push(r);
            }
        }
    }
    found
}

async fn release(client: &reqwest::Client, store: Store, feed: &Feed) -> Result<Release, String> {
    let none = || format!("{} isn't listed there", store.name());
    match feed {
        Feed::Source(url) => from_source(&get_json(client, url).await?, store.bundle_id()).ok_or_else(none),
        Feed::GitHub { repo, asset } => {
            let url = format!("https://api.github.com/repos/{repo}/releases/latest");
            from_release(&get_json(client, &url).await?, |name| name == *asset).ok_or_else(none)
        }
        Feed::Releases { api, prefix } => {
            let matches = |name: &str| name.starts_with(prefix) && name.ends_with(".ipa");
            from_release(&get_json(client, api).await?, matches).ok_or_else(none)
        }
        Feed::GitHubTag { repo, tag, asset } => {
            let url = format!("https://api.github.com/repos/{repo}/releases/tags/{tag}");
            from_nightly(&get_json(client, &url).await?, asset).ok_or_else(none)
        }
        Feed::Pinned { version, url } => {
            // Only offered when the file is actually there.
            let resp = client
                .head(*url)
                .timeout(Duration::from_secs(10))
                .send()
                .await
                .map_err(|e| crate::download::net_error(&e))?;
            let code = resp.status().as_u16();
            if !(200..400).contains(&code) {
                return Err(format!("HTTP {code}"));
            }
            Ok(Release { version: version.to_string(), url: url.to_string() })
        }
    }
}

async fn get_json(client: &reqwest::Client, url: &str) -> Result<serde_json::Value, String> {
    let resp = client
        .get(url)
        .header(reqwest::header::ACCEPT, "application/json")
        .timeout(Duration::from_secs(15))
        .send()
        .await
        .map_err(|e| crate::download::net_error(&e))?;
    let code = resp.status().as_u16();
    if !(200..300).contains(&code) {
        return Err(format!("HTTP {code}"));
    }
    let body = resp.bytes().await.map_err(|e| crate::download::net_error(&e))?;
    serde_json::from_slice(&body).map_err(|e| format!("not a list of releases ({e})"))
}

/// The newest version of `bundle_id` in an AltStore-format source. Older sources put
/// the newest version on the app itself instead of in "versions".
fn from_source(source: &serde_json::Value, bundle_id: &str) -> Option<Release> {
    let app = source["apps"].as_array()?.iter().find(|a| a["bundleIdentifier"].as_str() == Some(bundle_id))?;
    let pick = |v: &serde_json::Value| {
        let version = v["version"].as_str()?;
        let url = v["downloadURL"].as_str().filter(|u| !u.is_empty())?;
        Some(Release { version: version.to_string(), url: url.to_string() })
    };
    app["versions"].as_array().and_then(|vs| vs.first()).and_then(pick).or_else(|| pick(app))
}

/// A GitHub-style release with an asset that `matches`.
fn from_release(release: &serde_json::Value, matches: impl Fn(&str) -> bool) -> Option<Release> {
    let asset = asset(release, matches)?;
    let tag = release["tag_name"].as_str().unwrap_or_default();
    Some(Release { version: tag.trim_matches('v').to_string(), url: asset["browser_download_url"].as_str()?.to_string() })
}

/// A nightly release: the same tag is rebuilt, so its version is the build date.
fn from_nightly(release: &serde_json::Value, name: &str) -> Option<Release> {
    let asset = asset(release, |n| n == name)?;
    let built = asset["updated_at"].as_str().or(release["published_at"].as_str()).unwrap_or_default();
    let date: String = built.chars().take(10).collect();
    Some(Release { version: format!("Nightly {date}").trim().to_string(), url: asset["browser_download_url"].as_str()?.to_string() })
}

fn asset(release: &serde_json::Value, matches: impl Fn(&str) -> bool) -> Option<&serde_json::Value> {
    release["assets"].as_array()?.iter().find(|a| a["name"].as_str().is_some_and(&matches))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn every_name_round_trips() {
        for s in Store::ALL {
            assert_eq!(Store::from_arg(s.arg()), Some(s));
            assert!(!s.feeds().is_empty());
            // The last feed is a fixed build, so there is always something to try.
            assert!(matches!(s.feeds().last(), Some(Feed::Pinned { .. })) || s == Store::AltStoreBeta);
        }
        assert_eq!(Store::from_arg(" SideStore "), Some(Store::SideStore));
        assert_eq!(Store::from_arg("altload"), None);
        assert!(Store::SideStoreNightly.nightly() && !Store::SideStore.nightly());
    }

    #[test]
    fn reads_an_altstore_source() {
        let source = json!({ "apps": [
            { "bundleIdentifier": "com.other", "versions": [{ "version": "9", "downloadURL": "https://x/o.ipa" }] },
            { "bundleIdentifier": "com.rileytestut.AltStore", "versions": [
                { "version": "2.3", "downloadURL": "https://x/new.ipa" },
                { "version": "2.2", "downloadURL": "https://x/old.ipa" } ] },
            { "bundleIdentifier": "com.husk.app", "version": "3.3", "downloadURL": "https://x/husk.ipa" },
        ]});
        assert_eq!(
            from_source(&source, "com.rileytestut.AltStore"),
            Some(Release { version: "2.3".into(), url: "https://x/new.ipa".into() })
        );
        assert_eq!(from_source(&source, "com.husk.app").map(|r| r.version), Some("3.3".into()));
        assert_eq!(from_source(&source, "com.rileytestut.AltStore.Beta"), None);
        assert_eq!(from_source(&json!({}), "com.x"), None);
    }

    #[test]
    fn reads_github_releases() {
        let release = json!({
            "tag_name": "v5.0.8", "published_at": "2026-10-01T00:00:00Z",
            "assets": [
                { "name": "UTM.dmg", "browser_download_url": "https://x/UTM.dmg" },
                { "name": "UTM.ipa", "browser_download_url": "https://x/UTM.ipa", "updated_at": "2026-11-02T10:00:00Z" },
            ]
        });
        assert_eq!(
            from_release(&release, |n| n == "UTM.ipa"),
            Some(Release { version: "5.0.8".into(), url: "https://x/UTM.ipa".into() })
        );
        assert_eq!(from_release(&release, |n| n == "SideStore.ipa"), None);
        assert_eq!(
            from_nightly(&release, "UTM.ipa"),
            Some(Release { version: "Nightly 2026-11-02".into(), url: "https://x/UTM.ipa".into() })
        );
        let madeira = json!({ "tag_name": "v0.3.0", "assets": [{ "name": "Madeira-0.3.0.ipa", "browser_download_url": "https://x/m.ipa" }] });
        assert_eq!(from_release(&madeira, |n| n.starts_with("Madeira") && n.ends_with(".ipa")).map(|r| r.version), Some("0.3.0".into()));
    }

    #[test]
    fn pairing_goes_where_each_app_reads_it() {
        assert_eq!(pairing_home("com.SideStore.SideStore.ABCDE12345", None), Some(PairingHome::SideStore("")));
        assert_eq!(pairing_home("com.kdt.livecontainer.ABCDE12345", None), Some(PairingHome::SideStore("Documents/SideStore/")));
        assert_eq!(pairing_home("com.rileytestut.AltStore.Beta.ABCDE12345", None), Some(PairingHome::AltStore));
        assert_eq!(pairing_home("com.husk.app.ABCDE12345", None), Some(PairingHome::StikJit));
        assert_eq!(pairing_home("com.whatever.ABCDE12345", Some(Store::Madeira)), Some(PairingHome::StikJit));
        assert_eq!(pairing_home("com.utmapp.UTM.ABCDE12345", Some(Store::Utm)), None);
        assert_eq!(pairing_home("com.rileytestut.AltStoreX", None), None);
    }

    /// Asks every feed over the network. Run with: cargo test -- --ignored
    #[test]
    #[ignore]
    fn every_store_resolves() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let client = crate::download::client().unwrap();
        let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
        for store in Store::ALL {
            let found = rt.block_on(latest(&client, store));
            println!("{}: {found:?}", store.arg());
            assert!(found.is_ok());
        }
    }
}
