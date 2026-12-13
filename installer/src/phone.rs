// The link to the iPhone, opened ahead of the install and used by it: whether the
// pairing still works, Developer Mode, mobile data, and handing AltLoad the pairing.

use std::ffi::{c_char, c_void, CStr, CString};
use std::path::Path;
use std::ptr;
use std::sync::mpsc::{channel, Receiver};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use altload_ffi::{altload_keep_tunnel, altload_string_free, AltLoadEndpoint, AltLoadInstallConfig, AltLoadProgressCb};

use crate::session::{HOST_NAME, REMOTE_PAIRING_PORT, VPN_TARGET};

extern "C" {
    fn altload_device_run(
        config: *const AltLoadInstallConfig,
        request_json: *const c_char,
        progress_cb: AltLoadProgressCb,
        ctx: *mut c_void,
        out_json: *mut *mut c_char,
    ) -> i32;
}

#[derive(Debug, PartialEq)]
pub enum Status {
    Ready,
    /// Developer Mode is off. Its switch was just shown in Settings, if `shown`.
    DeveloperModeOff { shown: bool },
    /// The iPhone doesn't know this pairing file any more.
    PairAgain,
    /// Every port refuses: mobile data, or the tunnel needs a restart.
    Refused,
    Failed(String),
}

/// Calls `f` with a config for `pairing`.
fn with_config<T>(pairing: &Path, f: impl FnOnce(&AltLoadInstallConfig) -> T) -> Result<T, String> {
    let c = |s: &str| CString::new(s).map_err(|_| "Bad path".to_string());
    let (pairing, host, name) = (c(&pairing.to_string_lossy())?, c(VPN_TARGET)?, c(HOST_NAME)?);
    let endpoint = AltLoadEndpoint {
        host: host.as_ptr(),
        port: REMOTE_PAIRING_PORT,
        identifier: ptr::null(),
        auth_tag: ptr::null(),
    };
    Ok(f(&AltLoadInstallConfig {
        apple_id: ptr::null(),
        password: ptr::null(),
        anisette_url: ptr::null(),
        pairing_file_path: pairing.as_ptr(),
        host_name: name.as_ptr(),
        endpoints: &endpoint,
        endpoint_count: 1,
        ipa_path: ptr::null(),
        device_name: ptr::null(),
        machine_name: ptr::null(),
        server_id: ptr::null(),
        capabilities: ptr::null(),
        extensions_mode: 0,
    }))
}

unsafe fn take(p: *mut c_char) -> String {
    if p.is_null() {
        return String::new();
    }
    let text = CStr::from_ptr(p).to_string_lossy().into_owned();
    altload_string_free(p);
    text
}

fn keep_tunnel(pairing: &Path) -> Result<(), String> {
    with_config(pairing, |config| unsafe {
        let mut error = ptr::null_mut();
        let code = altload_keep_tunnel(config, &mut error);
        let error = take(error);
        if code == 0 { Ok(()) } else { Err(error) }
    })?
}

fn device_op(pairing: &Path, request: &serde_json::Value) -> Result<serde_json::Value, String> {
    let request = CString::new(request.to_string()).map_err(|_| "Bad request".to_string())?;
    with_config(pairing, |config| unsafe {
        let mut out = ptr::null_mut();
        let code = altload_device_run(config, request.as_ptr(), None, ptr::null_mut(), &mut out);
        let text = take(out);
        if code == 0 { Ok(serde_json::from_str(&text).unwrap_or_default()) } else { Err(text) }
    })?
}

fn classify(error: &str) -> Status {
    if error.contains("no longer accepts the pairing file") {
        Status::PairAgain
    } else if error.contains("refused") || error.contains("nothing answered") {
        Status::Refused
    } else {
        Status::Failed(error.lines().next().unwrap_or_default().to_string())
    }
}

/// Opens the link and looks at Developer Mode, showing its switch when it's off.
pub fn check(pairing: &Path) -> Status {
    if let Err(e) = keep_tunnel(pairing) {
        crate::ui::log(&format!("link: {e}"));
        return classify(&e);
    }
    let on = |action: &str| {
        device_op(pairing, &serde_json::json!({ "op": "developer_mode", "action": action }))
            .map(|v| v["on"].as_bool().unwrap_or(false))
    };
    match on("status") {
        Ok(true) => Status::Ready,
        Ok(false) => {
            let shown = on("reveal");
            if let Err(e) = &shown {
                crate::ui::log(&format!("Developer Mode: {e}"));
            }
            Status::DeveloperModeOff { shown: shown.is_ok() }
        }
        Err(e) => {
            // The install can still work, and says so itself when it can't.
            crate::ui::log(&format!("Developer Mode: {e}"));
            Status::Ready
        }
    }
}

/// `check`, while the user goes on.
pub fn check_in_background(pairing: &Path) -> Receiver<Status> {
    let (tx, rx) = channel();
    let pairing = pairing.to_path_buf();
    std::thread::spawn(move || tx.send(check(&pairing)));
    rx
}

/// Whether Apple answers. A plain connect on its own thread, like net.rs.
pub fn online() -> bool {
    let (tx, rx) = channel();
    std::thread::spawn(move || tx.send(std::net::TcpStream::connect(("gsa.apple.com", 443)).is_ok()));
    rx.recv_timeout(Duration::from_secs(4)).unwrap_or(false)
}

/// Waits until `done`, at most `limit`.
pub fn wait_for(limit: Duration, done: impl Fn() -> bool) -> bool {
    let start = std::time::Instant::now();
    while start.elapsed() < limit {
        if done() {
            return true;
        }
        std::thread::sleep(Duration::from_secs(2));
    }
    false
}

/// This iPhone's UDID, as it reports it.
pub fn udid(pairing: &Path) -> Option<String> {
    let found = device_op(pairing, &serde_json::json!({ "op": "device_udid" })).ok()?;
    found["udid"].as_str().map(str::to_string)
}

/// Puts this iPhone's pairing file into the AltLoad just installed, so it doesn't ask to
/// pair again. One that already has a pairing keeps it.
pub fn hand_over(pairing: &Path, bundle_id: &str, udid: &str) -> Result<(), String> {
    let folder = format!("iPhone-{}", udid.chars().filter(|c| c.is_alphanumeric()).take(6).collect::<String>());
    device_op(
        pairing,
        &serde_json::json!({
            "op": "place_file",
            "bundleId": bundle_id,
            "source": pairing.to_string_lossy(),
            "name": format!("Documents/Pairings/{folder}/rp_pairing_file.plist"),
        }),
    )?;
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    device_op(
        pairing,
        &serde_json::json!({
            "op": "merge_plist",
            "bundleId": bundle_id,
            "name": format!("Library/Preferences/{bundle_id}.plist"),
            "values": {
                "savedPairings.v1": { "hex": hex(saved_pairings(&folder, udid, now).as_bytes()) },
                "selfPairingID": folder,
            },
            "unless": "savedPairings.v1",
        }),
    )
    .map(drop)
}

/// An app on this iPhone, as the core lists it.
#[derive(Debug, Clone, PartialEq)]
pub struct App {
    pub bundle_id: String,
    pub name: String,
    pub version: String,
    /// When its newest profile runs out, as a Unix time, or 0 when it has none.
    pub expires: i64,
    /// Signed for development, as sideloaded apps are.
    pub debuggable: bool,
}

/// The apps the user installed (not the ones that come with iOS).
pub fn list_apps(pairing: &Path) -> Result<Vec<App>, String> {
    let list = device_op(pairing, &serde_json::json!({ "op": "list_apps" }))?;
    Ok(apps_from_json(&list))
}

fn apps_from_json(list: &serde_json::Value) -> Vec<App> {
    let s = |v: &serde_json::Value, k: &str| v[k].as_str().unwrap_or_default().to_string();
    list.as_array()
        .map(|a| {
            a.iter()
                .map(|v| App {
                    bundle_id: s(v, "bundleId"),
                    name: s(v, "name"),
                    version: s(v, "version"),
                    expires: v["expires"].as_i64().unwrap_or(0),
                    debuggable: v["debuggable"].as_bool().unwrap_or(false),
                })
                .filter(|a| !a.bundle_id.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

pub fn remove_app(pairing: &Path, bundle_id: &str) -> Result<(), String> {
    device_op(pairing, &serde_json::json!({ "op": "remove_app", "bundleId": bundle_id })).map(drop)
}

/// Keys of a Remote Pairing record; everything else in a combined file is lockdown's.
const REMOTE_KEYS: [&str; 4] = ["private_key", "public_key", "identifier", "alt_irk"];
const LOCKDOWN_KEYS: [&str; 10] = [
    "WiFiMACAddress", "SystemBUID", "RootPrivateKey", "HostPrivateKey", "HostID",
    "RootCertificate", "UDID", "EscrowBag", "HostCertificate", "DeviceCertificate",
];

/// SideStore's own client info is turned away by Apple, so it is given one that gets
/// through, the same the AltLoad app gives it.
const SIDESTORE_CLIENT_INFO: &str = "<MacBookPro13,3> <Mac OS X;26.6;25F84> <com.apple.AuthKit/1 (com.apple.akd/1.0)>";
const SIDESTORE_USER_AGENT: &str = "akd/1.0 CFNetwork/811.5.4 Darwin/16.7.0";

/// Gives an installed app this iPhone's pairing file, where it looks for it, so it
/// doesn't ask on first launch. `scratch` is a private folder for the files on their way.
/// `anisette` is the server SideStore should sign in with.
pub fn give_pairing(
    pairing: &Path,
    bundle_id: &str,
    home: crate::catalog::PairingHome,
    scratch: &Path,
    anisette: &str,
) -> Result<(), String> {
    use crate::catalog::PairingHome;
    let mut record = plist::Value::from_file(pairing)
        .ok()
        .and_then(plist::Value::into_dictionary)
        .ok_or("The pairing file couldn't be read.")?;
    if record.get("UDID").and_then(plist::Value::as_string).is_none_or(str::is_empty) {
        if let Ok(v) = device_op(pairing, &serde_json::json!({ "op": "device_udid" })) {
            if let Some(udid) = v["udid"].as_str().filter(|u| !u.is_empty()) {
                record.insert("UDID".into(), plist::Value::String(udid.into()));
            }
        }
    }
    let remote: plist::Dictionary =
        record.iter().filter(|(k, _)| REMOTE_KEYS.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect();
    let put = |dict: &plist::Dictionary, name: &str| -> Result<(), String> {
        // XML, because SideStore reads the file as text.
        let file = scratch.join(format!("place-{}.plist", std::process::id()));
        let mut bytes = Vec::new();
        plist::Value::Dictionary(dict.clone()).to_writer_xml(&mut bytes).map_err(|e| e.to_string())?;
        crate::save_private(&file, &bytes)?;
        let placed = device_op(
            pairing,
            &serde_json::json!({ "op": "place_file", "bundleId": bundle_id, "source": file.to_string_lossy(), "name": name }),
        );
        let _ = std::fs::remove_file(&file);
        placed.map(drop)
    };

    let home = match home {
        // AltStore treats a file that also has lockdown keys differently, so it gets only the remote part.
        PairingHome::AltStore => {
            let only = if remote.contains_key("private_key") { &remote } else { &record };
            return put(only, "Documents/ALTPairingFile.plist");
        }
        PairingHome::StikJit => return put(&record, "Documents/StikJIT/pairingFile.plist"),
        PairingHome::SideStore(home) => home,
    };

    // Stable builds read this one file, whatever it holds.
    put(&record, &format!("{home}Documents/ALTPairingFile.mobiledevicepairing"))?;

    // Newer builds keep one file per protocol and refuse a file with both, and only
    // look at them once these two settings are saved. Older builds don't need any of
    // this, so it doesn't fail the placement.
    let lockdown: plist::Dictionary =
        record.iter().filter(|(k, _)| !REMOTE_KEYS.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect();
    let mut remote = remote;
    if let Some(udid) = record.get("UDID") {
        remote.insert("UDID".into(), udid.clone());
    }
    let has_lockdown = LOCKDOWN_KEYS.iter().all(|k| lockdown.contains_key(*k));
    let has_remote = ["private_key", "public_key", "identifier"].iter().all(|k| remote.contains_key(*k));
    if !has_lockdown && !has_remote {
        return Ok(());
    }
    let settings = || -> Result<(), String> {
        if has_lockdown {
            put(&lockdown, &format!("{home}Documents/PairingFile_Lockdown.plist"))?;
        }
        if has_remote {
            put(&remote, &format!("{home}Documents/PairingFile_RemoteRP.plist"))?;
        }
        // Inside LiveContainer its settings keep SideStore's own name.
        let prefs = if home.is_empty() { format!("{bundle_id}.plist") } else { "com.SideStore.SideStore.plist".into() };
        let merged = device_op(
            pairing,
            &serde_json::json!({
                "op": "merge_plist",
                "bundleId": bundle_id,
                "name": format!("{home}Library/Preferences/{prefs}"),
                "values": { "isPairingReset": false, "activePairingProtocol": if has_lockdown { "lockdown" } else { "rppairing" } },
                "fix": {
                    "customAnisetteClientInfo": SIDESTORE_CLIENT_INFO,
                    "customAnisetteUserAgent": SIDESTORE_USER_AGENT,
                    "useOnDeviceAnisette": false,
                    "menuAnisetteURL": anisette,
                },
            }),
        )?;
        if merged["fixed"].as_bool() == Some(true) {
            // SideStore reads this when its settings have no client info, and iOS keeps no cached copy of it.
            let file = scratch.join(format!("anisette-{}.json", std::process::id()));
            let config = serde_json::json!({ "clientInfo": SIDESTORE_CLIENT_INFO, "userAgent": SIDESTORE_USER_AGENT });
            crate::save_private(&file, config.to_string().as_bytes())?;
            let placed = device_op(
                pairing,
                &serde_json::json!({
                    "op": "place_file", "bundleId": bundle_id, "source": file.to_string_lossy(),
                    "name": format!("{home}Library/anisette-config.json"),
                }),
            );
            let _ = std::fs::remove_file(&file);
            placed?;
        }
        Ok(())
    };
    if let Err(e) = settings() {
        crate::ui::log(&format!("SideStore settings: {e}"));
    }
    Ok(())
}

/// What PairingStore.swift keeps: a list of SavedPairing, with the date as Swift
/// encodes it, in seconds since 2001.
fn saved_pairings(folder: &str, udid: &str, now_unix: u64) -> String {
    serde_json::json!([{
        "name": "iPhone",
        "model": "",
        "udid": udid,
        "folder": folder,
        "date": now_unix.saturating_sub(978_307_200),
    }])
    .to_string()
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn errors_say_what_to_do() {
        assert_eq!(classify("Couldn't open (this iPhone no longer accepts the pairing file)"), Status::PairAgain);
        assert_eq!(classify("x: Connection refused (os error 111)"), Status::Refused);
        assert_eq!(classify("10.7.0.1: nothing answered as the pairing service"), Status::Refused);
        assert_eq!(classify("stalled\n\nTry these"), Status::Failed("stalled".into()));
    }

    #[test]
    fn reads_the_app_list() {
        let list = serde_json::json!([
            { "bundleId": "com.SideStore.SideStore.ABCDE12345", "name": "SideStore", "version": "0.6.2", "expires": 99, "debuggable": true },
            { "bundleId": "", "name": "broken" },
            { "bundleId": "com.apple.store", "name": "Store", "version": "1" },
        ]);
        let apps = apps_from_json(&list);
        assert_eq!(apps.len(), 2);
        assert_eq!(apps[0].expires, 99);
        assert!(apps[0].debuggable && !apps[1].debuggable);
        assert!(apps_from_json(&serde_json::json!({})).is_empty());
    }

    #[test]
    fn altload_can_read_what_it_is_given() {
        let v: serde_json::Value = serde_json::from_str(&saved_pairings("iPhone-000081", "00008150-1", 978_307_210)).unwrap();
        assert_eq!(v[0]["date"], 10);
        assert_eq!(v[0]["folder"], "iPhone-000081");
        assert_eq!(hex(b"[{"), "5b7b");
    }
}
