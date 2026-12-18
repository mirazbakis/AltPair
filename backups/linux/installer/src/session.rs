// Runs the core's install session (core/src/install/mod.rs) on a worker thread
// while this thread shows progress and answers its prompts.

use std::ffi::{c_char, c_void, CStr, CString};
use std::ptr;
use std::sync::mpsc::{channel, Sender};

use altload_ffi::{
    altload_account_session_run, altload_install_result_free, altload_install_session_cancel,
    altload_install_session_free, altload_install_session_new, altload_install_session_respond,
    altload_install_session_run, altload_renew_profiles_run, AltLoadEndpoint, AltLoadInstallConfig,
    AltLoadInstallResult, AltLoadInstallSession,
};

use crate::prompts::{self, Cert};
use crate::teams;
use crate::term;
use crate::ui::{self, Kind, Progress};

/// Everything the core needs for one install. Mirrors what
/// ios/App/Core/Install/InstallController.swift (`runSession`) passes.
pub struct Request {
    pub apple_id: String,
    pub password: String,
    /// Newline-separated anisette servers, best first.
    pub anisette: String,
    pub pairing_file: String,
    pub ipa: String,
    pub server_id: String,
    /// The developer team to sign with, or empty for the account's first.
    pub team: String,
    /// What happens to app extensions: 0 keep, 1 sign with the main profile, 2 remove.
    pub extensions: i32,
    /// Sign the app in with the same Apple ID, if it's one that has a sign-in.
    pub give_sign_in: bool,
    /// Stop for a VPN switch before the app goes onto the iPhone: its UDID, or "".
    pub pause_for_vpn: Option<String>,
}

pub struct Installed {
    pub bundle_id: String,
    pub udid: String,
    pub app_name: String,
    pub app_version: String,
    pub team_id: String,
    /// When the signing expires, as a Unix time, or 0 if unknown.
    pub expiration_unix: i64,
    /// The core's JSON about the install (team name and kind), or empty.
    pub details: String,
}

enum Event {
    Progress(String, f64),
    Prompt(i32, String),
    /// The work is over; its result is on the result channel.
    Done,
}

// The core's team and account calls are C symbols in its library. Its Rust
// re-exports don't list them yet, so they are declared here.
// The session is only ever passed by pointer.
#[allow(improper_ctypes)]
extern "C" {
    fn altload_install_session_set_team(session: *mut AltLoadInstallSession, team_id: *const c_char);
    fn altload_install_session_details(session: *mut AltLoadInstallSession) -> *mut c_char;
    fn altload_string_free(s: *mut c_char);
    fn altload_install_session_ask_team(session: *mut AltLoadInstallSession, ask: bool);
    fn altload_install_session_give_sign_in(session: *mut AltLoadInstallSession, give: bool);
    fn altload_install_session_pause_for_vpn(session: *mut AltLoadInstallSession, udid: *const c_char);
}

/// The callbacks' context: where to send what the core reports.
struct Ctx {
    tx: Sender<Event>,
}

extern "C" fn on_progress(ctx: *mut c_void, stage: *const c_char, fraction: f64) {
    let ctx = unsafe { &*(ctx as *const Ctx) };
    let stage = unsafe { text(stage) };
    let _ = ctx.tx.send(Event::Progress(stage, fraction));
}

extern "C" fn on_prompt(ctx: *mut c_void, kind: i32, json: *const c_char) {
    let ctx = unsafe { &*(ctx as *const Ctx) };
    let json = unsafe { text(json) };
    let _ = ctx.tx.send(Event::Prompt(kind, json));
}

unsafe fn text(p: *const c_char) -> String {
    if p.is_null() {
        String::new()
    } else {
        CStr::from_ptr(p).to_string_lossy().into_owned()
    }
}

/// The session pointer, shared with the worker thread. The core allows
/// `respond` and `cancel` from another thread while `run` is blocked.
#[derive(Clone, Copy)]
struct SessionPtr(*mut AltLoadInstallSession);
unsafe impl Send for SessionPtr {}

/// The host the AltLoad tunnel loops back into this iPhone and remotepairingd's port.
/// Mirrors ios/App/Core/Device/LoopbackVPN.swift (defaultTargetIP, remotePairingPort).
pub const VPN_TARGET: &str = "10.7.0.1";
pub const REMOTE_PAIRING_PORT: u16 = 49152;
/// The pairing host's name and the certificate's machine name.
/// Mirrors InstallController.swift (host_name and machine_name "AltLoad").
pub const HOST_NAME: &str = "AltLoad";
const MACHINE_NAME: &str = "AltLoad";
/// The name this device is registered under on the team. The app uses
/// UIDevice.current.name, which a Linux shell can't read; the core's default is "iPhone".
const DEVICE_NAME: &str = "iPhone";

pub fn run(req: Request) -> Result<Installed, String> {
    drive(move |session, tx| run_blocking(session, tx, req))
}

/// Renews installed apps in place with new profiles. Nothing is downloaded or
/// reinstalled. The IPA in `req` is ignored. Returns the core's
/// {"results":[{"bundleId","status","reason","expires"}]}.
pub fn renew(mut req: Request, bundle_ids: Vec<String>) -> Result<serde_json::Value, String> {
    drive(move |session, tx| {
        let strings = Strings::new(&mut req)?;
        strings.use_team(session);
        let endpoint = strings.endpoint();
        let config = strings.config(&endpoint);
        let request = CString::new(serde_json::json!({ "bundleIds": bundle_ids }).to_string())
            .map_err(|_| "A bundle ID contains a NUL byte.".to_string())?;
        call(tx, |ctx, out| unsafe {
            altload_renew_profiles_run(session.0, &config, request.as_ptr(), Some(on_progress), Some(on_prompt), ctx, out)
        })
    })
}

/// One request to the Apple ID's developer account: {"op":"overview"},
/// {"op":"revoke","serials":[…]} or {"op":"export","path":…,"exportPassword":…}.
/// Returns the account overview the core sends back.
pub fn account(mut req: Request, request: serde_json::Value) -> Result<serde_json::Value, String> {
    drive(move |session, tx| {
        let strings = Strings::new(&mut req)?;
        let mut request = request;
        if !strings.team.as_bytes().is_empty() {
            request["teamId"] = serde_json::Value::String(strings.team.to_string_lossy().into_owned());
        }
        let mut text = request.to_string();
        // The export password is in the request; it is zeroed with its copies below.
        if let Some(serde_json::Value::String(p)) = request.get_mut("exportPassword") {
            term::wipe(p);
        }
        let request = CString::new(text.as_str()).map_err(|_| "A setting contains a NUL byte.".to_string());
        term::wipe(&mut text);
        let request = request?;
        let result = call(tx, |ctx, out| unsafe {
            altload_account_session_run(
                session.0,
                strings.apple_id.as_ptr(),
                strings.password.as_ptr(),
                strings.anisette.as_ptr(),
                request.as_ptr(),
                Some(on_progress),
                Some(on_prompt),
                ctx,
                out,
            )
        });
        let mut secret = request.into_bytes();
        secret.fill(0);
        result
    })
}

/// Runs a core call that answers with JSON (0) or an error message (anything else).
fn call(
    tx: &Sender<Event>,
    run: impl FnOnce(*mut c_void, *mut *mut c_char) -> i32,
) -> Result<serde_json::Value, String> {
    let ctx = Box::new(Ctx { tx: tx.clone() });
    let mut out: *mut c_char = ptr::null_mut();
    let rc = run(&*ctx as *const Ctx as *mut c_void, &mut out);
    let text = unsafe {
        let t = text(out);
        if !out.is_null() {
            altload_string_free(out);
        }
        t
    };
    drop(ctx);
    if rc == 0 {
        serde_json::from_str(&text).map_err(|e| format!("The answer couldn't be read ({e})."))
    } else if text.is_empty() {
        Err(format!("It didn't work (code {rc})."))
    } else {
        Err(text)
    }
}

/// Runs `work` on a worker thread with a fresh core session, while this thread
/// shows progress and answers the core's prompts.
fn drive<T: Send + 'static>(
    work: impl FnOnce(SessionPtr, &Sender<Event>) -> Result<T, String> + Send + 'static,
) -> Result<T, String> {
    let session = altload_install_session_new();
    if session.is_null() {
        return Err("Couldn't start an install session.".into());
    }
    let session = SessionPtr(session);
    let (tx, rx) = channel::<Event>();
    let (done_tx, done_rx) = channel::<Result<T, String>>();

    let worker = {
        let tx = tx.clone();
        std::thread::Builder::new()
            .name("install".into())
            .spawn(move || {
                let session = session;
                let outcome = work(session, &tx);
                let _ = done_tx.send(outcome);
                let _ = tx.send(Event::Done);
            })
            .map_err(|e| format!("Couldn't start the install thread: {e}"))?
    };
    drop(tx);

    let tty = term::is_tty(libc::STDOUT_FILENO);
    let mut progress = Progress::new(tty);
    for event in rx {
        match event {
            Event::Progress(stage, fraction) => progress.write(&stage, fraction),
            Event::Prompt(kind, json) => {
                progress.close();
                let mut reply = answer(kind, &json);
                let c = CString::new(reply.as_str()).unwrap_or_default();
                let rc = unsafe { altload_install_session_respond(session.0, c.as_ptr()) };
                term::wipe(&mut reply);
                if rc != 0 {
                    unsafe { altload_install_session_cancel(session.0) };
                }
            }
            Event::Done => break,
        }
    }
    progress.close();
    let _ = worker.join();
    let outcome = done_rx.try_recv().unwrap_or_else(|_| Err("The install stopped unexpectedly.".to_string()));
    unsafe { altload_install_session_free(session.0) };
    outcome
}

/// The C strings behind one config. The password is zeroed when this is dropped.
struct Strings {
    apple_id: CString,
    password: CString,
    anisette: CString,
    pairing: CString,
    ipa: CString,
    server_id: CString,
    host: CString,
    host_name: CString,
    machine: CString,
    device: CString,
    team: CString,
    extensions: i32,
}

impl Strings {
    fn new(req: &mut Request) -> Result<Self, String> {
        let c = |s: &str| CString::new(s).map_err(|_| "A setting contains a NUL byte.".to_string());
        let mut password = std::mem::take(&mut req.password);
        let password_c = c(&password);
        term::wipe(&mut password);
        Ok(Strings {
            password: password_c?,
            apple_id: c(&std::mem::take(&mut req.apple_id))?,
            anisette: c(&std::mem::take(&mut req.anisette))?,
            pairing: c(&std::mem::take(&mut req.pairing_file))?,
            ipa: c(&std::mem::take(&mut req.ipa))?,
            server_id: c(&std::mem::take(&mut req.server_id))?,
            host: c(VPN_TARGET)?,
            host_name: c(HOST_NAME)?,
            machine: c(MACHINE_NAME)?,
            device: c(DEVICE_NAME)?,
            team: c(&std::mem::take(&mut req.team))?,
            extensions: req.extensions.clamp(0, 2),
        })
    }

    fn endpoint(&self) -> AltLoadEndpoint {
        AltLoadEndpoint { host: self.host.as_ptr(), port: REMOTE_PAIRING_PORT, identifier: ptr::null(), auth_tag: ptr::null() }
    }

    fn config(&self, endpoint: &AltLoadEndpoint) -> AltLoadInstallConfig {
        AltLoadInstallConfig {
            apple_id: self.apple_id.as_ptr(),
            password: self.password.as_ptr(),
            anisette_url: self.anisette.as_ptr(),
            pairing_file_path: self.pairing.as_ptr(),
            host_name: self.host_name.as_ptr(),
            endpoints: endpoint,
            endpoint_count: 1,
            ipa_path: self.ipa.as_ptr(),
            device_name: self.device.as_ptr(),
            machine_name: self.machine.as_ptr(),
            server_id: self.server_id.as_ptr(),
            // No extra capabilities.
            capabilities: ptr::null(),
            extensions_mode: self.extensions,
        }
    }

    /// Sets the team on the session, and asks for one when there are several.
    fn use_team(&self, session: SessionPtr) {
        unsafe {
            altload_install_session_set_team(session.0, self.team.as_ptr());
            altload_install_session_ask_team(session.0, true);
        }
    }
}

impl Drop for Strings {
    fn drop(&mut self) {
        let mut secret = std::mem::take(&mut self.password).into_bytes();
        secret.fill(0);
    }
}

fn run_blocking(session: SessionPtr, tx: &Sender<Event>, mut req: Request) -> Result<Installed, String> {
    unsafe { altload_install_session_give_sign_in(session.0, req.give_sign_in) };
    if let Some(udid) = req.pause_for_vpn.take() {
        let udid = CString::new(udid).unwrap_or_default();
        unsafe { altload_install_session_pause_for_vpn(session.0, udid.as_ptr()) };
    }
    let strings = Strings::new(&mut req)?;
    strings.use_team(session);
    let endpoint = strings.endpoint();
    let config = strings.config(&endpoint);

    let ctx = Box::new(Ctx { tx: tx.clone() });
    let mut out = AltLoadInstallResult {
        error: ptr::null_mut(),
        bundle_id: ptr::null_mut(),
        app_name: ptr::null_mut(),
        app_version: ptr::null_mut(),
        udid: ptr::null_mut(),
        team_id: ptr::null_mut(),
        expiration_unix: 0,
        certificates: ptr::null_mut(),
    };
    let rc = unsafe {
        altload_install_session_run(
            session.0,
            &config,
            Some(on_progress),
            Some(on_prompt),
            &*ctx as *const Ctx as *mut c_void,
            &mut out,
        )
    };

    drop(strings);

    let result = if rc == 0 {
        let details = unsafe {
            let p = altload_install_session_details(session.0);
            let t = text(p);
            altload_string_free(p);
            t
        };
        Ok(Installed {
            details,
            bundle_id: unsafe { text(out.bundle_id) },
            udid: unsafe { text(out.udid) },
            app_name: unsafe { text(out.app_name) },
            app_version: unsafe { text(out.app_version) },
            team_id: unsafe { text(out.team_id) },
            expiration_unix: out.expiration_unix,
        })
    } else {
        let message = unsafe { text(out.error) };
        Err(if message.is_empty() { format!("Install failed (code {rc}).") } else { message })
    };
    unsafe { altload_install_result_free(&mut out) };
    drop(ctx);
    result
}

/// Asks the user and returns the reply for `altload_install_session_respond`.
fn answer(kind: i32, json: &str) -> String {
    match kind {
        prompts::TWO_FACTOR => ask_two_factor(json),
        prompts::TEAM => ask_team(json),
        prompts::VPN => ask_switch(json),
        prompts::REVOKE_CERTS => ask_revoke(&prompts::certs_from_json(json)),
        _ => "abort".into(),
    }
}

/// Waits until the user has switched VPNs.
fn ask_switch(json: &str) -> String {
    let tunnel = serde_json::from_str::<serde_json::Value>(json).is_ok_and(|v| v["need"] == "tunnel");
    if switch_vpn(tunnel) { "go" } else { "abort" }.into()
}

/// Asks for the AltLoad tunnel, or for the VPN that reaches Apple. False to stop.
pub fn switch_vpn(tunnel: bool) -> bool {
    let (title, line) = if tunnel {
        ("Switch to the AltLoad tunnel", "Turn your own VPN off and the AltLoad tunnel in WireGuard on.")
    } else {
        ("Switch to your own VPN", "Turn the AltLoad tunnel off and the VPN you need for Apple on.")
    };
    ui::card(title, &[line, "Then come back here."], &[]);
    let options = [("It's on, continue", "y"), ("Stop", "n")];
    loop {
        match ui::ask(Kind::Choice, title, "      Return when it's on, n to stop: ", &options).as_deref().map(str::trim) {
            None | Some("n" | "N") => return false,
            Some(_) if tunnel && !crate::net::vpn_is_on() => ui::note("The AltLoad tunnel isn't on yet."),
            Some(_) => return true,
        }
    }
}

fn ask_two_factor(json: &str) -> String {
    let tf = prompts::two_factor_from_json(json);
    if ui::on_page() {
        if let Some(e) = &tf.last_error {
            ui::note(e);
        }
    } else {
        for note in prompts::two_factor_notes(&tf) {
            ui::note(&note);
        }
    }
    let mut options: Vec<(String, String)> = Vec::new();
    if !tf.unknown {
        options.push(("Send a new code".into(), "r".into()));
    }
    for (i, (_, number)) in tf.numbers.iter().enumerate() {
        options.push((format!("Text it to {number}"), format!("s{}", i + 1)));
    }
    if tf.unknown || tf.sms {
        options.push(("Show it on my devices".into(), "d".into()));
    }
    let options: Vec<(&str, &str)> = options.iter().map(|(l, v)| (l.as_str(), v.as_str())).collect();
    let (kind, label, question) = if tf.unknown {
        (Kind::Choice, "Where should Apple send your code?", "      Choose: ")
    } else {
        (Kind::Code, "Type the 6-digit code from Apple", "      Two-factor code: ")
    };
    loop {
        let Some(line) = ui::ask(kind, label, question, &options) else {
            return "abort".into();
        };
        match prompts::two_factor_reply(&line, &tf) {
            Ok(reply) => return reply,
            Err(e) => ui::note(&e),
        }
    }
}

/// The team to use, by ID. Return takes the first.
fn ask_team(json: &str) -> String {
    let found = teams::from_list(json);
    if !ui::on_page() {
        ui::note(&format!("This Apple ID has {} teams:", found.len()));
        for (i, t) in found.iter().enumerate() {
            println!("{}", ui::fit(&format!("      {}. {}", i + 1, t.label()), ui::WIDTH));
        }
        ui::note("Number or team ID. Return for 1.");
    }
    let labels: Vec<String> = found.iter().map(teams::Team::label).collect();
    let options: Vec<(&str, &str)> = labels.iter().zip(&found).map(|(l, t)| (l.as_str(), t.id.as_str())).collect();
    loop {
        let label = "Which team should sign? If you're not sure, take the first.";
        let Some(line) = ui::ask(Kind::Choice, label, "      Team [1]: ", &options) else {
            return "abort".into();
        };
        match teams::parse_choice(&line, &found) {
            Ok(i) => return found.get(i).map(|t| t.id.clone()).unwrap_or_default(),
            Err(e) => ui::note(&e),
        }
    }
}

fn ask_revoke(certs: &[Cert]) -> String {
    if certs.is_empty() {
        return "abort".into();
    }
    let labels: Vec<String> = certs
        .iter()
        .map(|c| {
            let name = if c.name.is_empty() { "Certificate" } else { &c.name };
            if c.machine.is_empty() { name.to_string() } else { format!("{name} ({})", c.machine) }
        })
        .collect();
    if ui::on_page() {
        let numbers: Vec<String> = (1..=certs.len()).map(|n| n.to_string()).collect();
        let replace: Vec<String> = labels.iter().map(|l| format!("Replace {l}")).collect();
        let mut options: Vec<(&str, &str)> =
            replace.iter().zip(&numbers).map(|(l, n)| (l.as_str(), n.as_str())).collect();
        options.push(("Stop", ""));
        let label = "Apple allows no more certificates. Which one can be replaced? Apps signed with it stop opening until they're signed again.";
        let picked = ui::ask(Kind::Choice, label, "", &options).unwrap_or_default();
        return match prompts::parse_cert_choice(&picked, certs.len()) {
            Ok(Some(chosen)) => prompts::revoke_reply(certs, &chosen),
            _ => "abort".into(),
        };
    }
    ui::note("Your team has too many certificates. Choose ones to revoke:");
    for (i, label) in labels.iter().enumerate() {
        println!("{}", ui::fit(&format!("      {}. {label}", i + 1), ui::WIDTH));
    }
    ui::note("Numbers separated by spaces, or return to cancel.");
    loop {
        let Some(line) = ui::ask(Kind::Choice, "Which certificate?", "      Revoke: ", &[]) else {
            return "abort".into();
        };
        match prompts::parse_cert_choice(&line, certs.len()) {
            Ok(Some(chosen)) => return prompts::revoke_reply(certs, &chosen),
            Ok(None) => return "abort".into(),
            Err(e) => println!("      {}", ui::fit(&e, ui::WIDTH - 6)),
        }
    }
}
