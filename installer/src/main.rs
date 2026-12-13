// altpair: installs AltLoad onto the iPhone it runs on, from a Linux shell on that
// iPhone (with the AltLoad tunnel on in WireGuard), signed with the user's own Apple ID.
//
//   1. Pairing file: ~/.altload/rp_pairing_file.plist, --pairing-file, or made
//      here by pairing the iPhone with itself. Developer Mode is checked through it,
//      and its switch shown in Settings when it's off.
//   2. Apple ID: email and password from the environment or prompts.
//   3. The IPA: AltLoad's latest release, or --ipa. Downloaded while 1 and 2 go on,
//      and kept for the next run.
//   4. Install: AltLoad's core signs in, opens the tunnel to this iPhone,
//      signs the app and installs it. AltLoad gets the pairing file.
//
// The same pieces also install the other apps AltLoad offers (--app), renew what
// altpair installed (--refresh), list and remove apps, and manage the Apple ID's
// certificates (actions.rs).

mod actions;
mod anisette;
mod args;
mod bigdigits;
mod catalog;
mod download;
#[cfg(all(target_os = "linux", target_arch = "x86", target_env = "musl"))]
mod ish;
mod net;
mod page;
mod pair;
mod phone;
mod plistfix;
mod prefetch;
mod prompts;
mod records;
mod session;
mod shell;
mod summary;
mod teams;
mod term;
mod ui;

use std::fs;
use std::io::Write;
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use actions::{Plan, Target};
use args::{Action, Command, Options};
use download::IpaSource;
use ui::Kind;

const PAIRING_FILE: &str = "rp_pairing_file.plist";
const SERVER_ID_FILE: &str = "server_id";
const TEAM_FILE: &str = "team";

fn main() -> ExitCode {
    let opts = match args::parse_args(std::env::args().skip(1)) {
        Ok(Command::Help) => {
            print!("{}", args::USAGE);
            return ExitCode::SUCCESS;
        }
        Ok(Command::Version) => {
            println!("altpair {}", env!("CARGO_PKG_VERSION"));
            return ExitCode::SUCCESS;
        }
        Ok(Command::Run(opts)) => opts,
        Err(e) => {
            eprintln!("altpair: {e}");
            eprint!("{}", args::USAGE);
            return ExitCode::from(2);
        }
    };

    ui::set_verbose(opts.verbose);
    term::install_signal_handlers();
    // reqwest is built without a default TLS provider; use ring, as the core does.
    let _ = rustls::crypto::ring::default_provider().install_default();

    if opts.demo {
        return demo(&opts);
    }
    match state_dir().and_then(|state| guide(opts, &state)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!();
            ui::eprint_wrapped(&e);
            ExitCode::from(1)
        }
    }
}

/// Runs, and when something goes wrong says what to do and offers to go on from there.
fn guide(opts: Options, state: &Path) -> Result<(), String> {
    ui::log(&format!("altpair {} ({})", env!("CARGO_PKG_VERSION"), std::env::consts::ARCH));
    open_page(&opts);
    let plan = match opts.action() {
        Action::Doctor => return doctor(state),
        Action::Ask => match actions::choose(state)? {
            Some(plan) => plan,
            None => {
                ui::end("ok");
                return Ok(());
            }
        },
        Action::Install => Plan::Install(match (&opts.app, &opts.ipa) {
            (Some(store), _) => Target::Store(*store),
            (None, Some(ipa)) => Target::Ipa(ipa.clone()),
            (None, None) => Target::AltLoad,
        }),
        Action::Refresh => Plan::Refresh,
        Action::List => Plan::List,
        Action::Remove(id) => Plan::Remove(id),
        Action::Certs => Plan::Certs,
        Action::Revoke(serial) => Plan::Revoke(serial),
        Action::ExportCert(path) => Plan::Export(path),
    };
    actions::set_heading(&plan);
    let mut login = Login::default();
    let mut repair = opts.repair;
    loop {
        ui::end("");
        ui::clear_card();
        let error = match actions::run(&plan, &opts, state, &mut login, &mut repair) {
            Ok(how) => {
                ui::end(how);
                save_log(state);
                // The page asks for the state twice a second; let it see the end.
                if ui::on_page() {
                    std::thread::sleep(std::time::Duration::from_secs(3));
                }
                login.wipe();
                return Ok(());
            }
            Err(e) => e,
        };
        ui::log(&format!("stopped: {error}"));
        save_log(state);
        if login.was_refused(&error) {
            login.wipe();
        }
        let (title, what) = plain(&error);
        ui::end("bad");
        ui::card(title, &[what.as_str()], &[]);
        if !ui::on_page() && !term::is_tty(libc::STDIN_FILENO) {
            return Err(error);
        }
        loop {
            let mut options = vec![("Try again", "t")];
            if shell::can_copy() {
                options.push(("Copy the log", "c"));
            }
            options.push(("Stop", "q"));
            let prompt = if shell::can_copy() {
                "Return: try again. c: copy log. q: stop. "
            } else {
                "Return: try again. q: stop. "
            };
            let answer = ui::ask(Kind::Choice, "What now?", prompt, &options).ok_or_else(|| error.clone())?;
            match answer.trim() {
                "" | "t" => break,
                "c" => ui::note(if shell::copy(&ui::log_text()) {
                    "Copied. Paste it where you ask for help."
                } else {
                    "Couldn't copy. The log is in ~/.altload/altpair.log"
                }),
                "q" => {
                    ui::note("The log is in ~/.altload/altpair.log");
                    login.wipe();
                    return Err("Stopped. Run altpair again to go on from here.".into());
                }
                _ => {}
            }
        }
    }
}

/// Where the shell app has a browser of its own, the run is shown there.
fn open_page(opts: &Options) {
    if opts.terminal || !(opts.page || shell::can_open()) {
        return;
    }
    match page::start() {
        Ok(url) if opts.page || shell::open(&url) => {
            if !shell::can_open() {
                println!("{url}");
            }
            ui::use_page();
            if shell::can_open() {
                // Swiped away? Return brings it back.
                println!("Closed the page? Press return here.");
                std::thread::spawn(move || {
                    while let Ok(Some(_)) = term::read_line("") {
                        shell::open(&url);
                    }
                });
            }
        }
        Ok(_) => {}
        Err(e) => ui::log(&format!("page: {e}")),
    }
}

fn save_log(state: &Path) {
    let _ = save_private(&state.join("altpair.log"), ui::log_text().as_bytes());
}

/// Who signs in. Kept in memory between tries, never on disk.
#[derive(Default)]
struct Login {
    apple_id: String,
    password: String,
}

impl Login {
    fn ask(&mut self) -> Result<(), String> {
        let from = |name: &str| std::env::var(name).unwrap_or_default();
        if self.apple_id.is_empty() {
            self.apple_id = match from("ALTPAIR_APPLE_ID").trim() {
                "" => ask_nonempty(Kind::Text, "What's your Apple ID email?", "      Email: ")?.trim().to_string(),
                given => given.to_string(),
            };
        }
        if self.password.is_empty() {
            self.password = match from("ALTPAIR_PASSWORD") {
                p if !p.is_empty() => p,
                _ => ask_nonempty(Kind::Secret, "What's your Apple ID password?", "      Password: ")?,
            };
        }
        Ok(())
    }

    /// Whether the error means these shouldn't be tried again as they are.
    fn was_refused(&self, error: &str) -> bool {
        let e = error.to_lowercase();
        ["password", "apple id is locked", "sign-in failed", "cancelled"].iter().any(|s| e.contains(s))
    }

    fn wipe(&mut self) {
        term::wipe(&mut self.password);
        self.apple_id.clear();
    }
}

/// Makes sure the iPhone can be reached and Developer Mode is on.
fn doctor(state: &Path) -> Result<(), String> {
    net::wait_for_vpn();
    ui::result("The AltLoad tunnel is on");
    ui::busy("Checking the internet…");
    if !phone::online() {
        return Err("Can't reach Apple. Check Wi-Fi or mobile data.".into());
    }
    ui::result("Apple answers");
    let pairing = state.join(PAIRING_FILE);
    if !pairing.is_file() {
        ui::note("Not paired yet. Run altpair to pair.");
        ui::end("wait");
        return Ok(());
    }
    ui::busy("Checking your iPhone…");
    match phone::check(&pairing) {
        phone::Status::Ready => ui::result("Your iPhone answers, and Developer Mode is on"),
        phone::Status::DeveloperModeOff { shown } => developer_mode_card(shown),
        phone::Status::PairAgain => ui::note("This pairing no longer works. Run altpair --repair."),
        phone::Status::Refused => ui::note("Your iPhone refuses the connection. Turn the AltLoad tunnel in WireGuard off and on. On mobile data, run altpair and follow its steps."),
        phone::Status::Failed(e) => return Err(e),
    }
    ui::end("wait");
    Ok(())
}

fn developer_mode_card(shown: bool) {
    let first = if shown {
        "It's off, so I just made its switch appear in Settings. Open Settings again and turn it on."
    } else {
        "It's off. Open Settings and turn it on."
    };
    ui::card(
        "Turn on Developer Mode",
        &[
            first,
            "Your iPhone restarts. After it does, tap Turn On, switch on the AltLoad tunnel in WireGuard and run altpair again. Your pairing is saved.",
        ],
        &["Settings", "Privacy & Security", "Developer Mode", "Turn the switch on"],
    );
}

/// On mobile data iOS only takes the link in Airplane Mode, but one opened then stays.
fn mobile_data(pairing: &Path) -> Result<(), String> {
    ui::card("Is this iPhone on Wi-Fi?", &["It refuses the link it needs. That's normal on mobile data."], &[]);
    let answer = ui::ask(
        Kind::Choice,
        "Pick one",
        "      w for Wi-Fi, m for mobile data: ",
        &[("Mobile data", "m"), ("Wi-Fi", "w")],
    );
    if !answer.ok_or("No input.")?.trim().eq_ignore_ascii_case("m") {
        return Err("refused: turn the AltLoad tunnel in WireGuard off and on".into());
    }
    ui::card(
        "Turn on Airplane Mode",
        &["Swipe down from the top right corner and tap the airplane. Leave WireGuard connected. This goes on by itself."],
        &["Control Center", "Airplane Mode on"],
    );
    ui::busy("Waiting for Airplane Mode…");
    let limit = std::time::Duration::from_secs(300);
    if !phone::wait_for(limit, || !phone::online() && phone::check(pairing) == phone::Status::Ready) {
        return Err("The link didn't open in Airplane Mode. Turn the AltLoad tunnel in WireGuard off and on, or use Wi-Fi.".into());
    }
    ui::card(
        "Turn Airplane Mode off",
        &["Linked. Now tap the airplane again, so your iPhone is back online."],
        &["Control Center", "Airplane Mode off"],
    );
    ui::busy("Waiting for the internet…");
    if !phone::wait_for(limit, phone::online) {
        return Err("Still no internet. Turn Airplane Mode off and try again.".into());
    }
    ui::clear_card();
    ui::result("Linked on mobile data");
    Ok(())
}

/// The link to this iPhone, made in step 1 and checked before it's used.
struct Linked {
    pairing: PathBuf,
    checking: std::sync::mpsc::Receiver<phone::Status>,
    status: Option<phone::Status>,
}

/// Step 1: a pairing file, and a first look at the iPhone through it. None when
/// Developer Mode is off and the rest has to wait for a restart (its card is shown).
fn pair_step(opts: &Options, state: &Path, repair: &mut bool) -> Result<Option<Linked>, String> {
    let pairing = state.join(PAIRING_FILE);
    if let Some(path) = &opts.pairing_file {
        let bytes = fs::read(path).map_err(|e| format!("Couldn't read {path}: {e}"))?;
        if !is_plist_dictionary(&bytes) {
            return Err(format!("{path} isn't a pairing file."));
        }
        save_private(&pairing, &bytes)?;
        ui::result("Imported");
    } else if pairing.is_file() && !*repair {
        ui::result("Already paired");
    } else {
        pair_now(state, &pairing)?;
        *repair = false;
    }
    // Usually quick. The user goes on meanwhile if it isn't.
    ui::busy("Checking your iPhone…");
    let checking = phone::check_in_background(&pairing);
    let mut status = checking.recv_timeout(std::time::Duration::from_secs(8)).ok();
    if status == Some(phone::Status::PairAgain) && opts.pairing_file.is_none() {
        ui::note("This iPhone forgot the pairing, so let's pair again.");
        pair_now(state, &pairing)?;
        status = Some(phone::check(&pairing));
    }
    if let Some(phone::Status::DeveloperModeOff { shown }) = status {
        developer_mode_card(shown);
        return Ok(None);
    }
    Ok(Some(Linked { pairing, checking, status }))
}

/// Waits for the check from step 1 and deals with what it found. False when Developer
/// Mode is off (its card is shown).
fn ready(linked: &mut Linked, opts: &Options, repair: &mut bool) -> Result<bool, String> {
    if linked.status.is_none() {
        ui::busy("Checking your iPhone…");
        linked.status = linked.checking.recv().ok();
    }
    match linked.status {
        Some(phone::Status::DeveloperModeOff { shown }) => {
            developer_mode_card(shown);
            return Ok(false);
        }
        Some(phone::Status::Refused) if phone::online() => mobile_data(&linked.pairing)?,
        Some(phone::Status::PairAgain) => {
            *repair = opts.pairing_file.is_none();
            return Err("This iPhone no longer accepts the pairing file.".into());
        }
        _ => {}
    }
    Ok(true)
}

/// What to download for `target` and where to keep it, or the local file to use.
fn ipa_for(target: &Target, state: &Path) -> Result<Result<(prefetch::Wanted, PathBuf), PathBuf>, String> {
    let downloads = state.join("downloads");
    Ok(match target {
        Target::AltLoad => Ok((prefetch::Wanted::Url(download::LATEST_IPA.into()), downloads.join("AltLoad.ipa"))),
        Target::Store(store) => Ok((prefetch::Wanted::Store(*store), downloads.join(store.file_name()))),
        Target::Ipa(given) => match download::ipa_source(given) {
            IpaSource::Url(url) => Ok((prefetch::Wanted::Url(url), downloads.join("custom.ipa"))),
            IpaSource::Path(path) => {
                download::looks_like_zip(&path)?;
                Err(path)
            }
        },
    })
}

/// Waits for the prefetched IPA (trying once more if it failed) and returns where it is.
fn collect_ipa(prefetch: &mut prefetch::Prefetch, opts: &Options, wanted: (prefetch::Wanted, PathBuf)) -> Result<PathBuf, String> {
    let (wanted, dest) = wanted;
    let mut progress = ui::Progress::new(term::is_tty(libc::STDOUT_FILENO));
    let mut fetched = prefetch.ipa(&mut progress);
    progress.close();
    if let Err(why) = &fetched {
        // iOS may have suspended this app while the user was in Settings.
        ui::note(why);
        ui::note("Trying again…");
        *prefetch = prefetch::start(opts.anisette.clone(), Some((wanted, dest.clone())))?;
        let mut progress = ui::Progress::new(term::is_tty(libc::STDOUT_FILENO));
        fetched = prefetch.ipa(&mut progress);
        progress.close();
    }
    let version = fetched?;
    download::looks_like_zip(&dest)?;
    let size = fs::metadata(&dest).map(|m| m.len()).unwrap_or(0);
    let mb = format!("{:.1} MB", size as f64 / 1_000_000.0);
    ui::result(&if version.is_empty() { format!("Ready ({mb})") } else { format!("Ready: {version} ({mb})") });
    Ok(dest)
}

/// Installs `target`. Returns how it ended: "ok" when it was installed, "wait" when the
/// iPhone has to restart first.
fn install(target: &Target, opts: &Options, state: &Path, login: &mut Login, repair: &mut bool) -> Result<&'static str, String> {
    ui::debug(&format!("altpair {}, state in {}", env!("CARGO_PKG_VERSION"), state.display()));
    net::wait_for_vpn();

    // The download and the anisette check don't need the user, so they run meanwhile.
    let source = ipa_for(target, state)?;
    let wanted = source.as_ref().ok().map(|(w, d)| (w.clone(), d.clone()));
    let mut prefetch = prefetch::start(opts.anisette.clone(), wanted.clone())?;

    // 1. Pairing, and what it can tell about the iPhone.
    ui::step(1, "Pair your iPhone");
    let Some(mut linked) = pair_step(opts, state, repair)? else { return Ok("wait") };

    // With --pause-vpn the tunnel's part of the checks comes first. What was fetched
    // without the other VPN may have failed, so it starts again.
    let mut pause_for_vpn = None;
    if opts.pause_vpn {
        if !ready(&mut linked, opts, repair)? {
            return Ok("wait");
        }
        pause_for_vpn = Some(phone::udid(&linked.pairing).unwrap_or_default());
        if !session::switch_vpn(false) {
            return Err("Cancelled.".into());
        }
        prefetch = prefetch::start(opts.anisette.clone(), wanted)?;
    }

    // 2. Apple ID.
    ui::step(2, "Sign in");
    login.ask()?;
    ui::result("Thanks");

    // 3. The IPA, usually here by now.
    ui::step(3, &format!("Download {}", target.name()));
    let ipa = match source {
        Err(path) => {
            ui::result("Using the local file");
            fs::canonicalize(&path).unwrap_or(path)
        }
        Ok(wanted) => collect_ipa(&mut prefetch, opts, wanted)?,
    };
    let anisette = prefetch.anisette()?;

    // 4. Install. Asks for the team when there are several and none is saved.
    ui::step(4, "Install");
    if pause_for_vpn.is_none() && !ready(&mut linked, opts, repair)? {
        return Ok("wait");
    }
    let saved_team = state.join(TEAM_FILE);
    let team = match &opts.team {
        Some(id) => id.clone(),
        None if opts.choose_team => String::new(),
        None => fs::read_to_string(&saved_team)
            .ok()
            .and_then(|t| teams::parse_saved(&t, &login.apple_id))
            .unwrap_or_default(),
    };
    let job = Job { target, ipa: &ipa, team: &team, extensions: opts.extensions_mode(), anisette: &anisette, pairing: &linked.pairing, give_sign_in: !opts.no_sign_in, pause_for_vpn };
    let app = sign_and_install(&job, login, state)?;
    finish(&app, target, &team, opts, &saved_team, &login.apple_id);
    Ok("ok")
}

/// One app to sign and install, with everything it needs.
struct Job<'a> {
    target: &'a Target,
    ipa: &'a Path,
    team: &'a str,
    extensions: i32,
    anisette: &'a str,
    pairing: &'a Path,
    give_sign_in: bool,
    /// With --pause-vpn, this iPhone's UDID ("" when it wouldn't say).
    pause_for_vpn: Option<String>,
}

/// Signs and installs, gives the app this iPhone's pairing when it reads one, and
/// remembers it for --refresh.
fn sign_and_install(job: &Job, login: &Login, state: &Path) -> Result<session::Installed, String> {
    let app = session::run(session::Request {
        apple_id: login.apple_id.clone(),
        password: login.password.clone(),
        anisette: job.anisette.to_string(),
        pairing_file: job.pairing.to_string_lossy().into_owned(),
        ipa: job.ipa.to_string_lossy().into_owned(),
        server_id: server_id(state)?,
        team: job.team.to_string(),
        extensions: job.extensions,
        give_sign_in: job.give_sign_in,
        pause_for_vpn: job.pause_for_vpn.clone(),
    })
    .map_err(|e| failure_text(&e))?;

    let store = match job.target {
        Target::Store(s) => Some(*s),
        _ => None,
    };
    // AltLoad itself starts out paired.
    if app.bundle_id.starts_with("com.mirazbakis.altload") {
        ui::busy("Setting up AltLoad…");
        match phone::hand_over(job.pairing, &app.bundle_id, &app.udid) {
            Ok(()) => ui::log("pairing handed over"),
            Err(e) => ui::log(&format!("hand over: {e}")),
        }
    } else if let Some(home) = catalog::pairing_home(&app.bundle_id, store) {
        // SideStore and the apps like it read this iPhone's pairing file from their Documents.
        let name = if app.app_name.is_empty() { job.target.name() } else { app.app_name.clone() };
        ui::busy(&format!("Giving {name} your pairing…"));
        let anisette = match home {
            catalog::PairingHome::SideStore(_) => sidestore_anisette(),
            _ => String::new(),
        };
        match phone::give_pairing(job.pairing, &app.bundle_id, home, state, &anisette) {
            Ok(()) => ui::note(&format!("{name} has this iPhone's pairing file. If it still asks for one, restart your iPhone.")),
            Err(e) => {
                ui::log(&format!("pairing: {e}"));
                ui::note(&format!("Couldn't give {name} the pairing file. Import ~/.altload/{PAIRING_FILE} in the app instead."));
            }
        }
    }

    let now = unix_now();
    let source = match job.target {
        Target::Ipa(given) => match download::ipa_source(given) {
            IpaSource::Url(url) => url,
            IpaSource::Path(_) => job.ipa.to_string_lossy().into_owned(),
        },
        _ => String::new(),
    };
    records::remember(
        state,
        records::Record {
            bundle_id: app.bundle_id.clone(),
            name: if app.app_name.is_empty() { job.target.name() } else { app.app_name.clone() },
            store: job.target.store_name().to_string(),
            channel: if store.is_some_and(catalog::Store::nightly) { "nightly" } else { "stable" }.to_string(),
            version: app.app_version.clone(),
            expires: app.expiration_unix,
            apple_id: login.apple_id.clone(),
            team_id: app.team_id.clone(),
            extensions: job.extensions,
            source,
            updated: now,
        },
    );
    Ok(app)
}

/// The anisette server SideStore should sign in with. Checked only when needed.
fn sidestore_anisette() -> String {
    let check = || -> Option<String> {
        let client = download::client().ok()?;
        let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().ok()?;
        Some(rt.block_on(anisette::for_sidestore(&client)))
    };
    check().unwrap_or_else(|| "https://mac-ani.jkcoxson.com".into())
}

pub fn unix_now() -> i64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

fn pair_now(state: &Path, pairing: &Path) -> Result<(), String> {
    let awake = shell::Awake::start(state);
    if awake.plays() {
        ui::note("A silent player keeps this app running. Leave it open.");
    }
    let bytes = pair::run(&state.join("pairing.new"))?;
    save_private(pairing, &bytes)?;
    ui::clear_card();
    ui::result("Paired");
    Ok(())
}

fn finish(app: &session::Installed, target: &Target, team: &str, opts: &Options, saved_team: &Path, apple_id: &str) {
    let fallback = target.name();
    let name = if app.app_name.is_empty() { fallback.as_str() } else { app.app_name.as_str() };
    let shown = if app.app_version.is_empty() { name.to_string() } else { format!("{name} {}", app.app_version) };
    ui::result("Done");
    let now = unix_now();
    let used = teams::from_details(&app.details);
    if let (None, Some((t, _))) = (&opts.team, &used) {
        // Not fatal: the choice is only a shortcut for next time.
        let _ = save_private(saved_team, teams::saved_text(&t.id, apple_id).as_bytes());
    }
    let (label, free) = match &used {
        Some((t, _)) => (t.label(), Some(t.kind == "free").filter(|_| t.kind != "unknown")),
        None => (app.team_id.clone(), None),
    };
    if let Some((_, Some(note))) = &used {
        ui::note(note);
    } else if let Some((t, _)) = &used {
        if !team.is_empty() && !t.id.eq_ignore_ascii_case(team) {
            ui::note(&format!("Team {team} wasn't found, so {} was used.", t.id));
        }
    }
    for line in summary::lines(&shown, &label, free, app.expiration_unix, now) {
        ui::note(&line);
    }
    match sign_in_result(&app.details).as_deref() {
        Some("given") => ui::note(&format!(
            "{name} gets your Apple ID when you first open it, so you don't have to type it there. Apple may still ask for a code once."
        )),
        Some(why) => {
            ui::log(&format!("sign-in: {why}"));
            ui::note(&format!("Your Apple ID couldn't be given to {name}, so sign in there yourself."));
        }
        None => {}
    }
    finished_card(name);
}

/// What the core says about signing the app in: "given", why not, or None when the app
/// has no sign-in or --no-sign-in was used.
fn sign_in_result(details: &str) -> Option<String> {
    serde_json::from_str::<serde_json::Value>(details).ok()?["signIn"].as_str().map(str::to_string)
}

fn finished_card(name: &str) {
    let then = format!("Tap your email there, then Trust. Then open {name} from your Home Screen.");
    ui::card(
        "Last thing: trust your Apple ID",
        &[then.as_str()],
        &["Settings", "General", "VPN & Device Management", "Your Apple ID", "Trust"],
    );
}

/// A title and one plain instruction for an error.
fn plain(error: &str) -> (&'static str, String) {
    let e = error.to_lowercase();
    let say = |s: &str| s.to_string();
    if e.contains("is locked") {
        ("Your Apple ID is locked", say("Unlock it at iforgot.apple.com, then try again."))
    } else if e.contains("paused sign-ins") || e.contains("too many requests") {
        ("Wait a little", error.lines().next().unwrap_or_default().to_string())
    } else if e.contains("password") {
        ("Apple didn't accept that", say("Check your email and password and try again. If they're right, wait a few minutes first."))
    } else if e.contains("anisette") || e.contains("sign-in failed") {
        ("Sign-in didn't work", say("Wait a few minutes and try again."))
    } else if e.contains("no longer accepts") || e.contains("pairing file") {
        ("Let's pair again", say("Try again, and pair your iPhone when asked."))
    } else if e.contains("certificate limit") || e.contains("too many certificates") {
        ("No certificates left", say("Try again and choose one to replace."))
    } else if e.contains("app id") && (e.contains("limit") || e.contains("available")) {
        ("Apple's weekly limit", say("A free Apple ID can only make 10 App IDs a week. Try again in a few days, or use another Apple ID."))
    } else if e.contains("no internet") || e.contains("dns") || e.contains("download") || e.contains("unreachable") {
        ("No internet", say("Check Wi-Fi or mobile data, then try again."))
    } else if e.contains("refused") || e.contains("tunnel") || e.contains("rsd ") || e.contains("link didn't open") {
        ("Can't reach your iPhone", say("In WireGuard, turn AltLoad off and on, then try again. Turn off other VPNs."))
    } else if e.contains("cancelled") || e.contains("no input") {
        ("Stopped", say("Nothing was changed. Try again when you're ready."))
    } else {
        ("Something went wrong", error.lines().next().unwrap_or_default().to_string())
    }
}

/// A made-up run through every screen, without an iPhone.
fn demo(opts: &Options) -> ExitCode {
    let pause = |s| std::thread::sleep(std::time::Duration::from_millis(s));
    open_page(opts);
    ui::card("Turn on the AltLoad tunnel", &["Open WireGuard and switch on AltLoad, then come back here. This goes on by itself."], &["WireGuard", "AltLoad"]);
    ui::busy("Waiting for the AltLoad tunnel…");
    pause(4000);
    ui::step(1, "Pair your iPhone");
    ui::card(
        "Pair your iPhone",
        &["Open the Settings app and tap these, in order. The last one is at the very bottom."],
        &["Settings", "Privacy & Security", "Developer Mode", "Pair with AltLoad"],
    );
    ui::busy("Waiting for your iPhone…");
    pause(5000);
    ui::code_card("Type this code in Settings", &["Go back to Settings and type these 6 numbers."], "482913");
    pause(5000);
    ui::step(2, "Sign in");
    let mut login = Login::default();
    let _ = login.ask();
    login.wipe();
    ui::step(3, "Download AltLoad");
    let mut p = ui::Progress::new(term::is_tty(libc::STDOUT_FILENO));
    for i in 0..=20 {
        p.write("Downloading", f64::from(i) / 20.0);
        pause(100);
    }
    p.close();
    ui::step(4, "Install");
    let _ = ui::ask(Kind::Code, "Type the 6-digit code from Apple", "      Two-factor code: ", &[("Send a new code", "r"), ("Text it to ••• 12", "s1")]);
    ui::end("bad");
    let (title, what) = plain("Couldn't open a tunnel to this device");
    ui::card(title, &[what.as_str()], &[]);
    let _ = ui::ask(Kind::Choice, "What now?", "Return: try again. ", &[("Try again", "t"), ("Copy the log", "c"), ("Stop", "q")]);
    ui::end("");
    ui::clear_card();
    ui::busy("Installing…");
    pause(2500);
    ui::note("App: AltLoad 2.0.0");
    ui::note("Free Apple IDs last 7 days.");
    finished_card("AltLoad");
    ui::end("ok");
    pause(60_000);
    ExitCode::SUCCESS
}

/// Adds a hint to failures the user can act on from here. The core's messages
/// are written for the app, so its Settings paths are swapped for altpair's options.
fn failure_text(e: &str) -> String {
    let e = e
        .replace("pick a different server in Settings › Anisette", "pick a different server with --anisette <url>")
        .replace("Settings › Anisette", "--anisette <url>");
    let lower = e.to_lowercase();
    if lower.contains("pairing file") {
        format!("{e}\n\nRun altpair --repair to pair again.")
    } else if e.contains("--anisette") {
        e
    } else if lower.contains("anisette") || e.contains("-80045") || e.contains("-45061") {
        format!("{e}\n\nTry again in a few minutes, or pick a server with --anisette <url>.")
    } else if lower.contains("couldn't open a tunnel") || lower.contains("rsd ") {
        format!("{e}\n\nIs the AltLoad tunnel on? Open WireGuard, switch on AltLoad, then run altpair again.")
    } else if lower.contains("developer mode") {
        format!("{e}\n\nTurn on Developer Mode in Settings › Privacy & Security, then run altpair again.")
    } else if lower.contains("unreachable") || lower.contains("dns error") || lower.contains("timed out") {
        format!("{e}\n\nCheck your connection and run altpair again. A saved pairing file is kept.")
    } else if lower.contains("cannot submit code without knowing") || lower.contains("cannot resend code without knowing") {
        format!("{e}\n\nRun altpair again and choose d or s when asked where to get a code.")
    } else {
        e
    }
}

/// ~/.altload, readable only by this user.
fn state_dir() -> Result<PathBuf, String> {
    let home = std::env::var_os("HOME")
        .filter(|h| !h.is_empty())
        .ok_or("HOME is not set.")?;
    let dir = PathBuf::from(home).join(".altload");
    fs::create_dir_all(dir.join("downloads")).map_err(|e| format!("Couldn't create {}: {e}", dir.display()))?;
    fs::set_permissions(&dir, fs::Permissions::from_mode(0o700))
        .map_err(|e| format!("Couldn't set permissions on {}: {e}", dir.display()))?;
    Ok(dir)
}

fn ask_nonempty(kind: Kind, label: &str, prompt: &str) -> Result<String, String> {
    loop {
        let value = ui::ask(kind, label, prompt, &[]).ok_or("No input. Run altpair in a terminal.")?;
        if !value.trim().is_empty() {
            return Ok(value);
        }
    }
}

/// True when the bytes are a plist (XML or binary) whose root is a dictionary.
fn is_plist_dictionary(bytes: &[u8]) -> bool {
    plist::Value::from_reader(std::io::Cursor::new(bytes))
        .map(|v| v.as_dictionary().is_some())
        .unwrap_or(false)
}

/// Writes a file only this user can read, replacing any old one in one step.
fn save_private(dest: &Path, bytes: &[u8]) -> Result<(), String> {
    let tmp = dest.with_extension("tmp");
    let _ = fs::remove_file(&tmp);
    let write = || -> std::io::Result<()> {
        let mut f = fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&tmp)?;
        f.write_all(bytes)?;
        f.sync_all()?;
        fs::rename(&tmp, dest)
    };
    write().map_err(|e| {
        let _ = fs::remove_file(&tmp);
        format!("Couldn't save {}: {e}", dest.display())
    })
}

/// A stable ID written into the app as ALTServerID. Mirrors InstallController.serverID in
/// ios/App/Core/Install/InstallController.swift: a random UUID string, made once and kept.
fn server_id(state: &Path) -> Result<String, String> {
    let path = state.join(SERVER_ID_FILE);
    if let Ok(saved) = fs::read_to_string(&path) {
        let saved = saved.trim();
        if !saved.is_empty() {
            return Ok(saved.to_string());
        }
    }
    let mut bytes = [0u8; 16];
    fs::File::open("/dev/urandom")
        .and_then(|mut f| std::io::Read::read_exact(&mut f, &mut bytes))
        .map_err(|e| format!("Couldn't read random bytes: {e}"))?;
    let id = uuid_v4(bytes);
    save_private(&path, id.as_bytes())?;
    Ok(id)
}

/// Formats random bytes as an uppercase version-4 UUID, like Foundation's UUID().uuidString.
fn uuid_v4(mut b: [u8; 16]) -> String {
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let hex: String = b.iter().map(|x| format!("{x:02X}")).collect();
    format!("{}-{}-{}-{}-{}", &hex[0..8], &hex[8..12], &hex[12..16], &hex[16..20], &hex[20..32])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uuid_format() {
        let id = uuid_v4([0xff; 16]);
        assert_eq!(id, "FFFFFFFF-FFFF-4FFF-BFFF-FFFFFFFFFFFF");
        let id = uuid_v4([0; 16]);
        assert_eq!(id, "00000000-0000-4000-8000-000000000000");
    }

    #[test]
    fn plist_check() {
        let plist = |body: &str| format!(r#"<?xml version="1.0" encoding="UTF-8"?><plist version="1.0">{body}</plist>"#);
        assert!(is_plist_dictionary(plist("<dict><key>a</key><string>b</string></dict>").as_bytes()));
        assert!(!is_plist_dictionary(plist("<array/>").as_bytes()));
        assert!(!is_plist_dictionary(b"not a plist"));
    }

    #[test]
    fn errors_are_told_plainly() {
        assert_eq!(plain("Apple ID sign-in failed: Apple turned down … check your Apple ID and password").0, "Apple didn't accept that");
        assert_eq!(plain("Apple says this Apple ID is locked. …password").0, "Your Apple ID is locked");
        assert_eq!(plain("Couldn't open a tunnel to this device").0, "Can't reach your iPhone");
        assert_eq!(plain("This iPhone no longer accepts the pairing file.").0, "Let's pair again");
        assert_eq!(plain("odd\nmore"), ("Something went wrong", "odd".to_string()));
    }

    #[test]
    fn hints() {
        assert!(failure_text("Couldn't open a tunnel to this device (x)").contains("WireGuard"));
        assert!(failure_text("Couldn't read the pairing file: x").contains("--repair"));
        assert!(failure_text("Apple ID sign-in failed: anisette").contains("--anisette"));
        assert_eq!(failure_text("Install failed: x"), "Install failed: x");
        // The core's wording points at the app's Settings; altpair has --anisette instead.
        let refused = failure_text("Apple ID sign-in failed: … then pick a different server in Settings › Anisette. Too many …");
        assert!(refused.contains("with --anisette <url>"));
        assert!(!refused.contains("Settings"));
        assert_eq!(refused.matches("--anisette").count(), 1);
    }
}
