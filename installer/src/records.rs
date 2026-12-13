// What altpair installed on this iPhone, kept in ~/.altload/apps.json so --refresh
// knows what to renew and --list can say what each app is.

use std::path::Path;

const FILE: &str = "apps.json";

/// The store name for AltLoad itself, and for an IPA given with --ipa.
pub const ALTLOAD: &str = "altload";
pub const IPA: &str = "ipa";

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Record {
    /// As installed, with the team ID that signing added.
    pub bundle_id: String,
    pub name: String,
    /// "altload", "ipa", or a --app name such as "sidestore-nightly".
    pub store: String,
    /// "stable" or "nightly".
    pub channel: String,
    pub version: String,
    /// When the signing runs out, as a Unix time, or 0 if unknown.
    pub expires: i64,
    pub apple_id: String,
    pub team_id: String,
    /// 0 keep, 1 main profile, 2 remove: the same again when it is reinstalled.
    pub extensions: i32,
    /// For --ipa: the URL or path it came from, to sign it again.
    pub source: String,
    /// When altpair last installed or renewed it, as a Unix time.
    pub updated: i64,
}

impl Record {
    fn to_json(&self) -> serde_json::Value {
        serde_json::json!({
            "bundleId": self.bundle_id,
            "name": self.name,
            "store": self.store,
            "channel": self.channel,
            "version": self.version,
            "expires": self.expires,
            "appleId": self.apple_id,
            "teamId": self.team_id,
            "extensions": self.extensions,
            "source": self.source,
            "updated": self.updated,
        })
    }

    fn from_json(v: &serde_json::Value) -> Option<Record> {
        let s = |k: &str| v[k].as_str().unwrap_or_default().to_string();
        let bundle_id = s("bundleId");
        if bundle_id.is_empty() {
            return None;
        }
        Some(Record {
            bundle_id,
            name: s("name"),
            store: s("store"),
            channel: s("channel"),
            version: s("version"),
            expires: v["expires"].as_i64().unwrap_or(0),
            apple_id: s("appleId"),
            team_id: s("teamId"),
            extensions: v["extensions"].as_i64().unwrap_or(0).clamp(0, 2) as i32,
            source: s("source"),
            updated: v["updated"].as_i64().unwrap_or(0),
        })
    }

    /// "SideStore 0.6.2", or the bundle ID when the name is unknown.
    pub fn title(&self) -> String {
        let name = if self.name.is_empty() { &self.bundle_id } else { &self.name };
        if self.version.is_empty() { name.to_string() } else { format!("{name} {}", self.version) }
    }
}

pub fn parse(text: &str) -> Vec<Record> {
    let v: serde_json::Value = serde_json::from_str(text).unwrap_or_default();
    v["apps"].as_array().map(|a| a.iter().filter_map(Record::from_json).collect()).unwrap_or_default()
}

pub fn render(records: &[Record]) -> String {
    let apps: Vec<_> = records.iter().map(Record::to_json).collect();
    serde_json::to_string_pretty(&serde_json::json!({ "apps": apps })).unwrap_or_default() + "\n"
}

pub fn load(state: &Path) -> Vec<Record> {
    std::fs::read_to_string(state.join(FILE)).map(|t| parse(&t)).unwrap_or_default()
}

pub fn save(state: &Path, records: &[Record]) -> Result<(), String> {
    crate::save_private(&state.join(FILE), render(records).as_bytes())
}

/// Adds `record`, replacing an older one for the same app. Newest first.
pub fn put(records: &mut Vec<Record>, record: Record) {
    records.retain(|r| !r.bundle_id.eq_ignore_ascii_case(&record.bundle_id));
    records.insert(0, record);
}

/// Saves one install or renewal. Not fatal: the record only helps later runs.
pub fn remember(state: &Path, record: Record) {
    let mut records = load(state);
    put(&mut records, record);
    if let Err(e) = save(state, &records) {
        crate::ui::log(&format!("records: {e}"));
    }
}

pub fn forget(state: &Path, bundle_id: &str) {
    let mut records = load(state);
    let before = records.len();
    records.retain(|r| !r.bundle_id.eq_ignore_ascii_case(bundle_id));
    if records.len() != before {
        if let Err(e) = save(state, &records) {
            crate::ui::log(&format!("records: {e}"));
        }
    }
}

/// Whole days left until `expires`, or None when it isn't known.
pub fn days_left(expires: i64, now: i64) -> Option<i64> {
    (expires > 0).then(|| (expires - now).max(0) / 86_400)
}

/// "5 days left", "under a day left" or "expired".
pub fn left_text(expires: i64, now: i64) -> Option<String> {
    let days = days_left(expires, now)?;
    Some(if expires <= now {
        "expired".to_string()
    } else if days == 0 {
        "under a day left".to_string()
    } else if days == 1 {
        "1 day left".to_string()
    } else {
        format!("{days} days left")
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rec(id: &str) -> Record {
        Record { bundle_id: id.into(), name: "SideStore".into(), store: "sidestore-nightly".into(), channel: "nightly".into(), version: "0.6.2".into(), expires: 99, apple_id: "jo@example.com".into(), team_id: "ABCDE12345".into(), extensions: 2, source: String::new(), updated: 5 }
    }

    #[test]
    fn round_trips() {
        let list = vec![rec("com.SideStore.SideStore.ABCDE12345"), rec("com.b")];
        assert_eq!(parse(&render(&list)), list);
        assert!(parse("not json").is_empty());
        assert!(parse(r#"{"apps":[{"name":"no id"}]}"#).is_empty());
    }

    #[test]
    fn one_record_per_app() {
        let mut list = vec![rec("com.a"), rec("com.b")];
        let mut newer = rec("COM.B");
        newer.version = "0.7".into();
        put(&mut list, newer);
        assert_eq!(list.len(), 2);
        assert_eq!(list[0].version, "0.7");
        assert_eq!(list[0].title(), "SideStore 0.7");
    }

    #[test]
    fn days() {
        let now = 1_000_000;
        assert_eq!(left_text(0, now), None);
        assert_eq!(left_text(now - 1, now).as_deref(), Some("expired"));
        assert_eq!(left_text(now + 3600, now).as_deref(), Some("under a day left"));
        assert_eq!(left_text(now + 86_400 + 5, now).as_deref(), Some("1 day left"));
        assert_eq!(left_text(now + 6 * 86_400 + 5, now).as_deref(), Some("6 days left"));
    }
}
