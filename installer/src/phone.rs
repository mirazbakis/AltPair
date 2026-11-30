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
    /// Every port refuses: mobile data, or LocalDevVPN needs a restart.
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
    fn altload_can_read_what_it_is_given() {
        let v: serde_json::Value = serde_json::from_str(&saved_pairings("iPhone-000081", "00008150-1", 978_307_210)).unwrap();
        assert_eq!(v[0]["date"], 10);
        assert_eq!(v[0]["folder"], "iPhone-000081");
        assert_eq!(hex(b"[{"), "5b7b");
    }
}
