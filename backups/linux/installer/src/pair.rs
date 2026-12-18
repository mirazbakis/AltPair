// Pairs the iPhone with itself, from the same shell that installs: the core's pairing
// host listens here and announces itself to the iPhone's own Bonjour responder, so
// Settings shows "Pair with AltLoad". Nothing else has to run.

use std::ffi::{c_char, c_void, CStr, CString};
use std::io::Write;
use std::path::Path;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};

use altload_ffi::{
    altload_result_free, altload_run_host, altload_set_loopback_announce, altload_set_pairing_identity, AltLoadResult,
};

use crate::{plistfix, shell, ui};

/// Shown in Settings as "Pair with AltLoad", and the model reported to iOS.
const HOST_NAME: &str = "AltLoad";
const HOST_MODEL: &str = "Mac17,7";

/// Tries before giving up when the iPhone keeps dropping the link before asking for a code.
const ATTEMPTS: u32 = 6;

/// Set once the code has been shown: after that a failure is the user's to retry.
static CODE_SHOWN: AtomicBool = AtomicBool::new(false);
/// Which try this is, so the card after the first can say to tap again.
static ATTEMPT: AtomicU32 = AtomicU32::new(0);

extern "C" fn ready(
    _ctx: *mut c_void,
    _id: *const c_char,
    port: u16,
    _keys: *const *const c_char,
    _vals: *const *const c_char,
    _count: usize,
) {
    ui::debug(&format!("listening on port {port}, announcing over loopback"));
    if ATTEMPT.load(Ordering::SeqCst) == 0 {
        ui::card(
            "Pair your iPhone",
            &["Open the Settings app and tap these, in order. The last one is at the very bottom."],
            &["Settings", "Privacy & Security", "Developer Mode", "Pair with AltLoad"],
        );
    } else {
        ui::card(
            "Tap Pair with AltLoad again",
            &["Your iPhone stopped before asking for a code, so altpair started over. Leave Developer Mode, open it again and tap Pair with AltLoad. Keep this app open in the background."],
            &["Developer Mode", "Pair with AltLoad"],
        );
    }
    ui::busy("Waiting for your iPhone…");
    let _ = std::io::stdout().flush();
}

extern "C" fn show_pin(pin: *const c_char, _ctx: *mut c_void) {
    if pin.is_null() {
        return;
    }
    let pin = unsafe { CStr::from_ptr(pin) }.to_string_lossy();
    CODE_SHOWN.store(true, Ordering::SeqCst);
    shell::notify("Your AltLoad code", &format!("Type {pin} in Settings"));
    ui::code_card("Type this code in Settings", &["Go back to Settings and type these 6 numbers."], &pin);
    let _ = std::io::stdout().flush();
}

unsafe fn text(p: *const c_char) -> String {
    if p.is_null() {
        return String::new();
    }
    CStr::from_ptr(p).to_string_lossy().into_owned()
}

/// Waits for the iPhone to pair and returns the pairing file, with the UDID in it.
/// `work` is a path only this user can read; the file there is removed again.
///
/// If the iPhone drops the link before it asks for a code, Settings goes back to
/// "Pair with AltLoad" and tries again by itself, which would loop for good. Most often
/// it already knows this host from an earlier pairing and asks to verify that one, which
/// the pairing host can't do. So altpair starts over as a new host, which iOS pairs
/// from the start.
pub fn run(work: &Path) -> Result<Vec<u8>, String> {
    CODE_SHOWN.store(false, Ordering::SeqCst);
    ATTEMPT.store(0, Ordering::SeqCst);
    let mut last = String::new();
    for attempt in 0..ATTEMPTS {
        ATTEMPT.store(attempt, Ordering::SeqCst);
        if attempt > 0 {
            let fresh = CString::new(new_identifier()).map_err(|_| "Bad identifier".to_string())?;
            unsafe { altload_set_pairing_identity(fresh.as_ptr()) };
        }
        match host(work) {
            Ok(bytes) => return Ok(bytes),
            Err(e) if CODE_SHOWN.load(Ordering::SeqCst) || !retryable(&e) => {
                return Err(format!("{e}\n\nTry again, and type the code exactly as shown."));
            }
            Err(e) => {
                ui::log(&format!("pairing try {}: {e}", attempt + 1));
                last = e;
            }
        }
    }
    Err(format!(
        "Your iPhone kept stopping before it asked for a code ({last}).\n\n\
         Keep this app running while you're in Settings: in iSH, allow location when it asks. \
         Then turn Developer Mode off and on, restart the iPhone and run altpair --repair."
    ))
}

/// Errors that come before the code and are worth another try as a new host.
fn retryable(e: &str) -> bool {
    !(e.starts_with("failed to bind") || e.starts_with("failed to start runtime") || e == "Cancelled.")
}

/// A random UUID-shaped identifier, the form iOS shows for paired hosts.
fn new_identifier() -> String {
    let mut b = [0u8; 16];
    let read = std::fs::File::open("/dev/urandom").and_then(|mut f| std::io::Read::read_exact(&mut f, &mut b));
    if read.is_err() {
        let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos();
        b = (t ^ (u128::from(std::process::id()) << 64)).to_le_bytes();
    }
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h: String = b.iter().map(|x| format!("{x:02x}")).collect();
    format!("{}-{}-{}-{}-{}", &h[..8], &h[8..12], &h[12..16], &h[16..20], &h[20..])
}

/// One run of the pairing host.
fn host(work: &Path) -> Result<Vec<u8>, String> {
    let c = |s: &str| CString::new(s).map_err(|_| "Bad path".to_string());
    let (bind, name, model) = (c("0.0.0.0")?, c(HOST_NAME)?, c(HOST_MODEL)?);
    let out_path = c(&work.to_string_lossy())?;
    let mut result = AltLoadResult {
        error: std::ptr::null_mut(),
        device_name: std::ptr::null_mut(),
        device_model: std::ptr::null_mut(),
        device_udid: std::ptr::null_mut(),
        pairing_file_path: std::ptr::null_mut(),
        host_alt_irk_hex: std::ptr::null_mut(),
    };
    altload_set_loopback_announce(true);
    let code = unsafe {
        altload_run_host(
            bind.as_ptr(),
            0,
            name.as_ptr(),
            model.as_ptr(),
            out_path.as_ptr(),
            Some(ready),
            Some(show_pin),
            std::ptr::null_mut(),
            &mut result,
        )
    };
    let (error, device, udid) = unsafe { (text(result.error), text(result.device_name), text(result.device_udid)) };
    unsafe { altload_result_free(&mut result) };
    if code != 0 {
        return Err(error);
    }
    let bytes = std::fs::read(work).map_err(|e| format!("Couldn't read the pairing file: {e}"));
    let _ = std::fs::remove_file(work);
    ui::debug(&format!("paired with {device}"));
    plistfix::with_udid(&bytes?, &udid)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn identifiers_look_like_uuids() {
        let id = new_identifier();
        assert_eq!(id.len(), 36);
        assert_eq!(id.as_bytes()[14], b'4');
        assert_ne!(id, new_identifier());
    }

    #[test]
    fn what_is_retried() {
        assert!(retryable("pairing failed: device requested pair-verify"));
        assert!(retryable("The device connected but didn't ask for a code. Try again."));
        assert!(!retryable("failed to bind 0.0.0.0:0: denied"));
        assert!(!retryable("Cancelled."));
    }
}
