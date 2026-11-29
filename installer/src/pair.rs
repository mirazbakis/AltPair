// Pairs the iPhone with itself, from the same shell that installs: the core's pairing
// host listens here and announces itself to the iPhone's own Bonjour responder, so
// Settings shows "Pair with AltLoad". Nothing else has to run.

use std::ffi::{c_char, c_void, CStr, CString};
use std::io::Write;
use std::path::Path;

use altload_ffi::{altload_result_free, altload_run_host, altload_set_loopback_announce, AltLoadResult};

use crate::{bigdigits, plistfix, ui};

/// Shown in Settings as "Pair with AltLoad", and the model reported to iOS.
const HOST_NAME: &str = "AltLoad";
const HOST_MODEL: &str = "Mac17,7";

extern "C" fn ready(
    _ctx: *mut c_void,
    _id: *const c_char,
    port: u16,
    _keys: *const *const c_char,
    _vals: *const *const c_char,
    _count: usize,
) {
    ui::debug(&format!("listening on port {port}, announcing over loopback"));
    println!();
    for line in [
        "Open Settings > Privacy & Security >",
        "Developer Mode, scroll to the bottom",
        "and tap \"Pair with AltLoad\".",
        "Then come back here for the code.",
    ] {
        println!("      {line}");
    }
    println!();
    ui::note("Waiting for the iPhone. Ctrl-C ends.");
    let _ = std::io::stdout().flush();
}

extern "C" fn show_pin(pin: *const c_char, _ctx: *mut c_void) {
    if pin.is_null() {
        return;
    }
    let pin = unsafe { CStr::from_ptr(pin) }.to_string_lossy();
    println!();
    println!("Enter this code in Settings:");
    println!();
    for row in bigdigits::render(&pin) {
        println!("  {row}");
    }
    println!();
    println!("Code: {pin}");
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
pub fn run(work: &Path) -> Result<Vec<u8>, String> {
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
        return Err(format!("{error}\n\nType the code exactly as shown, then run altpair --repair to try again."));
    }
    let bytes = std::fs::read(work).map_err(|e| format!("Couldn't read the pairing file: {e}"));
    let _ = std::fs::remove_file(work);
    ui::debug(&format!("paired with {device}"));
    plistfix::with_udid(&bytes?, &udid)
}
