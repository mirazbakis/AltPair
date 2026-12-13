// What a run does, besides installing AltLoad: the first question when no flag says,
// installing another app, renewing what altpair installed, listing and removing apps,
// and the Apple ID's certificates.

use std::fs;
use std::path::Path;

use crate::args::Options;
use crate::catalog::Store;
use crate::records::{self, Record};
use crate::ui::{self, Kind};
use crate::{session, teams, Login};

/// The app to install.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Target {
    AltLoad,
    Store(Store),
    /// An IPA URL or path from --ipa.
    Ipa(String),
}

impl Target {
    pub fn name(&self) -> String {
        match self {
            Target::AltLoad => "AltLoad".into(),
            Target::Store(s) => s.name().into(),
            Target::Ipa(_) => "the app".into(),
        }
    }

    /// What the record of installed apps calls it.
    pub fn store_name(&self) -> &'static str {
        match self {
            Target::AltLoad => records::ALTLOAD,
            Target::Store(s) => s.arg(),
            Target::Ipa(_) => records::IPA,
        }
    }

    /// The app a record came from, to install it again. None for an IPA that is gone.
    fn of(record: &Record) -> Option<Target> {
        match record.store.as_str() {
            records::ALTLOAD => Some(Target::AltLoad),
            records::IPA => {
                let gone = !record.source.contains("://") && !Path::new(&record.source).is_file();
                (!record.source.is_empty() && !gone).then(|| Target::Ipa(record.source.clone()))
            }
            other => Store::from_arg(other).map(Target::Store),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Plan {
    Install(Target),
    Refresh,
    List,
    Remove(String),
    Certs,
    Revoke(String),
    Export(String),
}

/// The page's steps and heading for `plan`.
pub fn set_heading(plan: &Plan) {
    let sub = "Do what the box says. altpair does the rest.";
    match plan {
        Plan::Install(Target::AltLoad) => {}
        Plan::Install(target) => {
            let name = match target {
                Target::Ipa(_) => "The app".to_string(),
                other => other.name(),
            };
            let title = match target {
                Target::Ipa(_) => "App Installation".to_string(),
                other => format!("{} Installation", other.name()),
            };
            ui::set_heading(&title, sub, &format!("{name} is on your iPhone."));
        }
        Plan::Refresh => {
            ui::set_steps(&["Pair", "Sign in", "Refresh"]);
            ui::set_heading("Refresh my apps", sub, "Your apps are renewed.");
        }
        Plan::List => {
            ui::set_steps(&["Pair", "Apps"]);
            ui::set_heading("My apps", "Apps you installed yourself, with the days they have left.", "Your sideloaded apps are below.");
        }
        Plan::Remove(_) => {
            ui::set_steps(&["Pair", "Remove"]);
            ui::set_heading("Remove an app", sub, "The app is removed.");
        }
        Plan::Certs | Plan::Revoke(_) | Plan::Export(_) => {
            ui::set_steps(&["Sign in", "Certificates"]);
            ui::set_heading("My certificates", sub, "Your certificates are below.");
        }
    }
}

pub fn run(plan: &Plan, opts: &Options, state: &Path, login: &mut Login, repair: &mut bool) -> Result<&'static str, String> {
    match plan {
        Plan::Install(target) => crate::install(target, opts, state, login, repair),
        Plan::Refresh => refresh(opts, state, login, repair),
        Plan::List => list(opts, state, repair),
        Plan::Remove(id) => remove(id, opts, state, repair),
        Plan::Certs | Plan::Revoke(_) | Plan::Export(_) => account(plan, opts, state, login),
    }
}

// MARK: - The first question

/// Asks what to do when no flag said. None when the user stopped.
pub fn choose(state: &Path) -> Result<Option<Plan>, String> {
    // Nobody to ask: do what altpair always did.
    if !ui::on_page() && !crate::term::is_tty(libc::STDIN_FILENO) {
        return Ok(Some(Plan::Install(Target::AltLoad)));
    }
    let options = [
        ("Install AltLoad", "1"),
        ("Install AltStore", "2"),
        ("Install SideStore", "3"),
        ("Install another app", "4"),
        ("Refresh my apps", "5"),
    ];
    let install = |store| Ok(Some(Plan::Install(Target::Store(store))));
    loop {
        if !ui::on_page() {
            println!();
            ui::note("What would you like to do?");
            for (label, n) in options {
                println!("      {n}. {label}");
            }
        }
        let Some(answer) = ui::ask(Kind::Choice, "What would you like to do?", "      Choose [1]: ", &options) else {
            return Ok(Some(Plan::Install(Target::AltLoad)));
        };
        // The card about having nothing to refresh, if it was shown.
        ui::clear_card();
        match answer.trim() {
            "" | "1" => return Ok(Some(Plan::Install(Target::AltLoad))),
            "2" => return install(Store::AltStore),
            "3" => return install(Store::SideStore),
            "4" => {
                if let Some(store) = choose_app()? {
                    return install(store);
                }
            }
            "5" if !records::load(state).is_empty() => return Ok(Some(Plan::Refresh)),
            "5" => nothing_to_refresh(),
            "q" => return Ok(None),
            _ => ui::note("Type a number from 1 to 5."),
        }
    }
}

/// The other apps, numbered. None goes back to the first question.
fn choose_app() -> Result<Option<Store>, String> {
    let labels: Vec<String> = Store::ALL.iter().map(|s| format!("{}: {}", s.name(), s.about())).collect();
    let numbers: Vec<String> = (1..=Store::ALL.len()).map(|n| n.to_string()).collect();
    // Buttons on the page carry the name only, so the list stays short.
    let mut options: Vec<(&str, &str)> = Store::ALL.iter().zip(&numbers).map(|(s, n)| (s.name(), n.as_str())).collect();
    options.push(("Back", ""));
    if !ui::on_page() {
        println!();
        for (i, (store, label)) in Store::ALL.iter().zip(&labels).enumerate() {
            // The short line when it fits, else only the name.
            let full = format!("  {:>2}. {label}", i + 1);
            let line = if full.chars().count() <= ui::WIDTH { full } else { format!("  {:>2}. {}", i + 1, store.name()) };
            println!("{line}");
        }
        ui::note("Return goes back.");
    }
    loop {
        let answer = ui::ask(Kind::Choice, "Which app?", "      App: ", &options).ok_or("No input.")?;
        let answer = answer.trim();
        if answer.is_empty() {
            return Ok(None);
        }
        match answer.parse::<usize>().ok().and_then(|n| n.checked_sub(1)).and_then(|i| Store::ALL.get(i)) {
            Some(store) => return Ok(Some(*store)),
            None => match Store::from_arg(answer) {
                Some(store) => return Ok(Some(store)),
                None => ui::note(&format!("Type a number from 1 to {}.", Store::ALL.len())),
            },
        }
    }
}

fn nothing_to_refresh() {
    ui::card(
        "Nothing to refresh yet",
        &[
            "altpair renews the apps it installed, and it hasn't installed any on this iPhone yet.",
            "Install AltLoad or another app with altpair first. After that, altpair --refresh renews them before they run out.",
        ],
        &[],
    );
}

// MARK: - Refresh

fn refresh(opts: &Options, state: &Path, login: &mut Login, repair: &mut bool) -> Result<&'static str, String> {
    let all = records::load(state);
    if all.is_empty() {
        nothing_to_refresh();
        return Ok("wait");
    }
    crate::net::wait_for_vpn();
    let prefetch = crate::prefetch::start(opts.anisette.clone(), None)?;

    ui::step(1, "Pair your iPhone");
    let Some(mut linked) = crate::pair_step(opts, state, repair)? else { return Ok("wait") };

    ui::step(2, "Sign in");
    // The Apple ID that installed them, unless another one is given.
    let given = std::env::var("ALTPAIR_APPLE_ID").unwrap_or_default();
    if login.apple_id.is_empty() && given.trim().is_empty() {
        if let Some(r) = all.iter().find(|r| !r.apple_id.is_empty()) {
            login.apple_id = r.apple_id.clone();
            ui::note(&format!("Signing in as {}, which installed them.", r.apple_id));
        }
    }
    login.ask()?;
    ui::result("Thanks");
    let anisette = prefetch.anisette()?;

    ui::step(3, "Refresh");
    if !crate::ready(&mut linked, opts, repair)? {
        return Ok("wait");
    }
    let mine: Vec<Record> =
        all.iter().filter(|r| r.apple_id.is_empty() || r.apple_id.eq_ignore_ascii_case(&login.apple_id)).cloned().collect();
    let others = all.len() - mine.len();
    if others > 0 {
        let apps = if others == 1 { "1 app" } else { "some apps" };
        ui::note(&format!("{apps} installed with another Apple ID stay as they are. Run altpair --refresh with that Apple ID for them."));
    }
    if mine.is_empty() {
        return Err("None of the apps altpair installed were signed with this Apple ID.".into());
    }
    let team = opts.team.clone().unwrap_or_else(|| mine[0].team_id.clone());
    let ids: Vec<String> = mine.iter().map(|r| r.bundle_id.clone()).collect();
    let answer = session::renew(request(login, &anisette, &linked.pairing, state, &team, 0)?, ids)
        .map_err(|e| crate::failure_text(&e))?;

    let now = crate::unix_now();
    let mut renewed = 0;
    let mut again: Vec<(Record, String)> = Vec::new();
    let mut failed: Vec<String> = Vec::new();
    for row in answer["results"].as_array().into_iter().flatten() {
        let id = row["bundleId"].as_str().unwrap_or_default();
        let Some(record) = mine.iter().find(|r| r.bundle_id.eq_ignore_ascii_case(id)) else { continue };
        let reason = row["reason"].as_str().unwrap_or_default().to_string();
        match row["status"].as_str() {
            Some("renewed") => {
                let mut record = record.clone();
                let expires = row["expires"].as_i64().unwrap_or(0);
                if expires > 0 {
                    record.expires = expires;
                }
                record.updated = now;
                let left = records::left_text(record.expires, now).map(|l| format!(", {l}")).unwrap_or_default();
                ui::result(&format!("{}: renewed{left}", record.title()));
                records::remember(state, record);
                renewed += 1;
            }
            Some("reinstall") => again.push((record.clone(), reason)),
            _ => {
                ui::note(&format!("{}: {}", record.title(), if reason.is_empty() { "didn't renew" } else { &reason }));
                failed.push(reason);
            }
        }
    }

    // A profile can only be renewed while the app's certificate is still good. The
    // rest are signed and installed again.
    let mut reinstalled = 0;
    for (record, reason) in again {
        ui::log(&format!("{}: reinstall ({reason})", record.bundle_id));
        let Some(target) = Target::of(&record) else {
            ui::note(&format!("{} needs to be installed again, and its IPA is gone. Run altpair --ipa with it.", record.title()));
            failed.push(reason);
            continue;
        };
        ui::note(&format!("{} has to be signed again, so it's installed again. Its data stays.", record.title()));
        match reinstall(&target, &record, opts, state, login, &linked.pairing, &anisette) {
            Ok(app) => {
                let left = records::left_text(app.expiration_unix, now).map(|l| format!(", {l}")).unwrap_or_default();
                ui::result(&format!("{}: signed again{left}", record.title()));
                reinstalled += 1;
            }
            Err(e) => {
                ui::note(&format!("{}: {}", record.title(), e.lines().next().unwrap_or_default()));
                failed.push(e);
            }
        }
    }
    if renewed + reinstalled == 0 {
        return Err(failed.into_iter().find(|f| !f.is_empty()).unwrap_or_else(|| "Nothing could be renewed.".into()));
    }
    if !failed.is_empty() {
        ui::note("Some apps didn't renew. Run altpair --refresh again, or install them again.");
    }
    Ok("ok")
}

/// Downloads `target` again and installs it the way `record` was.
fn reinstall(
    target: &Target,
    record: &Record,
    opts: &Options,
    state: &Path,
    login: &Login,
    pairing: &Path,
    anisette: &str,
) -> Result<session::Installed, String> {
    let ipa = match crate::ipa_for(target, state)? {
        Err(path) => path,
        Ok(wanted) => {
            let mut prefetch = crate::prefetch::start(opts.anisette.clone(), Some(wanted.clone()))?;
            crate::collect_ipa(&mut prefetch, opts, wanted)?
        }
    };
    let team = opts.team.clone().unwrap_or_else(|| record.team_id.clone());
    let job = crate::Job { target, ipa: &ipa, team: &team, extensions: record.extensions, anisette, pairing, give_sign_in: false, pause_for_vpn: None };
    crate::sign_and_install(&job, login, state)
}

fn request(login: &Login, anisette: &str, pairing: &Path, state: &Path, team: &str, extensions: i32) -> Result<session::Request, String> {
    Ok(session::Request {
        apple_id: login.apple_id.clone(),
        password: login.password.clone(),
        anisette: anisette.to_string(),
        pairing_file: pairing.to_string_lossy().into_owned(),
        ipa: String::new(),
        server_id: crate::server_id(state)?,
        team: team.to_string(),
        extensions,
        give_sign_in: false,
        pause_for_vpn: None,
    })
}

// MARK: - List and remove

fn list(opts: &Options, state: &Path, repair: &mut bool) -> Result<&'static str, String> {
    crate::net::wait_for_vpn();
    ui::step(1, "Pair your iPhone");
    let Some(mut linked) = crate::pair_step(opts, state, repair)? else { return Ok("wait") };
    if !crate::ready(&mut linked, opts, repair)? {
        return Ok("wait");
    }
    ui::step(2, "Your apps");
    ui::busy("Reading your apps…");
    let apps = crate::phone::list_apps(&linked.pairing)?;
    let lines = list_lines(&apps, &records::load(state), crate::unix_now());
    if lines.is_empty() {
        ui::card("No sideloaded apps", &["Apps you install with altpair or AltLoad show up here."], &[]);
    } else {
        let lines: Vec<&str> = lines.iter().map(String::as_str).collect();
        ui::card("Sideloaded apps", &lines, &[]);
        ui::note("altpair --refresh renews the ones altpair installed. altpair --remove <bundle ID> removes one.");
    }
    Ok("ok")
}

/// One line per sideloaded app: name, version, days left and bundle ID. An app is
/// sideloaded when a profile of its own is on the iPhone, it is signed for
/// development, or altpair installed it.
fn list_lines(apps: &[crate::phone::App], recorded: &[Record], now: i64) -> Vec<String> {
    apps.iter()
        .filter_map(|app| {
            let record = recorded.iter().find(|r| r.bundle_id.eq_ignore_ascii_case(&app.bundle_id));
            if app.expires == 0 && !app.debuggable && record.is_none() {
                return None;
            }
            let expires = if app.expires > 0 { app.expires } else { record.map_or(0, |r| r.expires) };
            let name = if app.name.is_empty() { app.bundle_id.as_str() } else { app.name.as_str() };
            let mut line = if app.version.is_empty() { name.to_string() } else { format!("{name} {}", app.version) };
            if let Some(left) = records::left_text(expires, now) {
                line.push_str(&format!(", {left}"));
            }
            if record.is_some() {
                line.push_str(", by altpair");
            }
            line.push_str(&format!(" ({})", app.bundle_id));
            Some(line)
        })
        .collect()
}

fn remove(id: &str, opts: &Options, state: &Path, repair: &mut bool) -> Result<&'static str, String> {
    crate::net::wait_for_vpn();
    ui::step(1, "Pair your iPhone");
    let Some(mut linked) = crate::pair_step(opts, state, repair)? else { return Ok("wait") };
    if !crate::ready(&mut linked, opts, repair)? {
        return Ok("wait");
    }
    ui::step(2, "Remove");
    ui::busy("Reading your apps…");
    let apps = crate::phone::list_apps(&linked.pairing)?;
    let app = pick_app(&apps, id)?;
    let name = if app.name.is_empty() { app.bundle_id.clone() } else { app.name.clone() };
    ui::card(&format!("Remove {name}?"), &["Its data goes with it. This can't be undone."], &[]);
    let answer = ui::ask(Kind::Choice, &format!("Remove {name}?"), "      Remove it? y/n: ", &[("Remove", "y"), ("Keep it", "n")]);
    ui::clear_card();
    if !answer.is_some_and(|a| a.trim().eq_ignore_ascii_case("y") || a.trim().eq_ignore_ascii_case("yes")) {
        ui::note("Nothing was changed.");
        ui::set_heading("Remove an app", "", "Nothing was changed.");
        return Ok("ok");
    }
    ui::busy(&format!("Removing {name}…"));
    crate::phone::remove_app(&linked.pairing, &app.bundle_id)?;
    records::forget(state, &app.bundle_id);
    ui::result(&format!("Removed {name}"));
    ui::set_heading("Remove an app", "", &format!("{name} is removed."));
    Ok("ok")
}

/// The app `id` names: its exact bundle ID, or the one before signing added a team ID.
fn pick_app(apps: &[crate::phone::App], id: &str) -> Result<crate::phone::App, String> {
    if let Some(app) = apps.iter().find(|a| a.bundle_id.eq_ignore_ascii_case(id)) {
        return Ok(app.clone());
    }
    let prefix = format!("{}.", id.to_ascii_lowercase());
    let found: Vec<&crate::phone::App> = apps.iter().filter(|a| a.bundle_id.to_ascii_lowercase().starts_with(&prefix)).collect();
    match found.as_slice() {
        [one] => Ok((*one).clone()),
        [] => Err(format!("No app with the bundle ID {id} is on this iPhone. altpair --list shows them.")),
        many => {
            let ids: Vec<&str> = many.iter().map(|a| a.bundle_id.as_str()).collect();
            Err(format!("{id} could be any of these: {}. Use the whole bundle ID.", ids.join(", ")))
        }
    }
}

// MARK: - Certificates

fn account(plan: &Plan, opts: &Options, state: &Path, login: &mut Login) -> Result<&'static str, String> {
    let prefetch = crate::prefetch::start(opts.anisette.clone(), None)?;
    let mut export_password = String::new();
    let request = match plan {
        Plan::Revoke(serial) => {
            let which = format!("Serial number {serial}.");
            ui::card(
                "Revoke this certificate?",
                &[
                    which.as_str(),
                    "Apps signed with it stop opening until they're signed again. altpair --refresh signs the ones altpair installed again.",
                ],
                &[],
            );
            let answer = ui::ask(Kind::Choice, "Revoke it?", "      Revoke it? y/n: ", &[("Revoke", "y"), ("Stop", "n")]);
            ui::clear_card();
            if !answer.is_some_and(|a| a.trim().eq_ignore_ascii_case("y") || a.trim().eq_ignore_ascii_case("yes")) {
                ui::note("Nothing was changed.");
                ui::set_heading("My certificates", "", "Nothing was changed.");
                return Ok("ok");
            }
            serde_json::json!({ "op": "revoke", "serials": [serial] })
        }
        Plan::Export(path) => {
            let path = export_path(path)?;
            export_password = ask_export_password()?;
            serde_json::json!({ "op": "export", "path": path, "exportPassword": export_password })
        }
        _ => serde_json::json!({ "op": "overview" }),
    };
    crate::term::wipe(&mut export_password);

    ui::step(1, "Sign in");
    login.ask()?;
    ui::result("Thanks");
    let anisette = prefetch.anisette()?;

    ui::step(2, "Your certificates");
    let team = match &opts.team {
        Some(id) => id.clone(),
        None => fs::read_to_string(state.join(crate::TEAM_FILE))
            .ok()
            .and_then(|t| teams::parse_saved(&t, &login.apple_id))
            .unwrap_or_default(),
    };
    let req = session::Request {
        apple_id: login.apple_id.clone(),
        password: login.password.clone(),
        anisette,
        pairing_file: String::new(),
        ipa: String::new(),
        server_id: String::new(),
        team,
        extensions: 0,
        give_sign_in: false,
        pause_for_vpn: None,
    };
    let path = request["path"].as_str().map(str::to_string);
    let overview = session::account(req, request).map_err(|e| crate::failure_text(&e))?;
    match plan {
        Plan::Revoke(_) => ui::result("Revoked"),
        Plan::Export(_) => {
            if let Some(path) = &path {
                use std::os::unix::fs::PermissionsExt;
                let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
                ui::result(&format!("Saved {path}"));
                ui::note("Keep it private: with its password it signs apps as you.");
            }
        }
        _ => {}
    }
    if let Some(note) = overview["teamNote"].as_str().filter(|n| !n.is_empty()) {
        ui::note(note);
    }
    let lines = overview_lines(&overview, crate::unix_now());
    let lines: Vec<&str> = lines.iter().map(String::as_str).collect();
    ui::card("Your certificates", &lines, &[]);
    Ok("ok")
}

/// Where to save the .p12: a new file in a folder that exists.
fn export_path(given: &str) -> Result<String, String> {
    let path = Path::new(given);
    let path = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir().map_err(|e| format!("Couldn't tell where {given} is: {e}"))?.join(path)
    };
    if path.exists() {
        return Err(format!("{} already exists. Choose another name, so nothing is overwritten.", path.display()));
    }
    if !path.parent().is_some_and(Path::is_dir) {
        return Err(format!("The folder for {} doesn't exist.", path.display()));
    }
    Ok(path.to_string_lossy().into_owned())
}

/// The password that protects the .p12, typed twice so a typo doesn't lock it.
fn ask_export_password() -> Result<String, String> {
    loop {
        let mut first = ask_secret("Choose a password for the .p12 file", "      .p12 password: ")?;
        let mut second = ask_secret("Type that password again", "      Again: ")?;
        if first == second {
            crate::term::wipe(&mut second);
            return Ok(first);
        }
        crate::term::wipe(&mut first);
        crate::term::wipe(&mut second);
        ui::note("Those weren't the same. Try again.");
    }
}

fn ask_secret(label: &str, prompt: &str) -> Result<String, String> {
    loop {
        let value = ui::ask(Kind::Secret, label, prompt, &[]).ok_or("No input. Run altpair in a terminal.")?;
        if !value.is_empty() {
            return Ok(value);
        }
    }
}

/// The account overview as plain lines: team, certificates, App IDs left, devices.
fn overview_lines(o: &serde_json::Value, now: i64) -> Vec<String> {
    let s = |v: &serde_json::Value, k: &str| v[k].as_str().unwrap_or_default().to_string();
    let mut out = Vec::new();
    let team = &o["team"];
    if !s(team, "id").is_empty() {
        let name = s(team, "name");
        out.push(format!("Team: {} ({})", if name.is_empty() { "Team".into() } else { name }, s(team, "id")));
    }
    let all = teams::from_list(&o.to_string());
    if all.len() > 1 {
        let others: Vec<String> = all.iter().filter(|t| t.id != s(team, "id")).map(teams::Team::label).collect();
        out.push(format!("Other teams: {}. Use --team <ID> for one of them.", others.join(", ")));
    }
    let certs = o["certificates"].as_array().cloned().unwrap_or_default();
    if certs.is_empty() {
        out.push("No certificates yet.".into());
    }
    for c in &certs {
        let name = s(c, "name");
        let machine = s(c, "machineName");
        let mut line = if name.is_empty() { "Certificate".to_string() } else { name };
        if !machine.is_empty() {
            line.push_str(&format!(" ({machine})"));
        }
        line.push_str(&format!(", serial {}", s(c, "serial")));
        let expires = c["expires"].as_i64().unwrap_or(0);
        if expires > 0 {
            line.push_str(&format!(", expires {}", crate::summary::expiry(expires, now)));
        }
        out.push(line);
    }
    let ids = &o["appIds"];
    if let (Some(left), Some(max)) = (ids["available"].as_i64(), ids["max"].as_i64()) {
        out.push(format!("App IDs: {left} of {max} left"));
    }
    if let Some(devices) = o["devices"].as_array().filter(|d| !d.is_empty()) {
        out.push(format!("Devices: {}", devices.len()));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::phone::App;

    fn app(id: &str, expires: i64, debuggable: bool) -> App {
        App { bundle_id: id.into(), name: "SideStore".into(), version: "0.6.2".into(), expires, debuggable }
    }

    #[test]
    fn lists_only_sideloaded_apps() {
        let now = 1_000_000;
        let apps = [
            app("com.SideStore.SideStore.ABCDE12345", now + 5 * 86_400 + 9, true),
            app("com.store.bought", 0, false),
            app("com.dev.only", 0, true),
            app("com.recorded", 0, false),
        ];
        let recorded = [Record { bundle_id: "com.recorded".into(), expires: now + 2 * 86_400 + 9, ..Record::default() }];
        let lines = list_lines(&apps, &recorded, now);
        assert_eq!(lines.len(), 3);
        assert_eq!(lines[0], "SideStore 0.6.2, 5 days left (com.SideStore.SideStore.ABCDE12345)");
        assert_eq!(lines[1], "SideStore 0.6.2 (com.dev.only)");
        assert_eq!(lines[2], "SideStore 0.6.2, 2 days left, by altpair (com.recorded)");
    }

    #[test]
    fn finds_the_app_to_remove() {
        let apps = [app("com.SideStore.SideStore.ABCDE12345", 0, true), app("com.a.b.T1", 0, true), app("com.a.b.T2", 0, true)];
        assert_eq!(pick_app(&apps, "com.sidestore.sidestore").unwrap().bundle_id, "com.SideStore.SideStore.ABCDE12345");
        assert_eq!(pick_app(&apps, "com.a.b.T2").unwrap().bundle_id, "com.a.b.T2");
        assert!(pick_app(&apps, "com.a.b").unwrap_err().contains("com.a.b.T1"));
        assert!(pick_app(&apps, "com.none").unwrap_err().contains("--list"));
        // A prefix that isn't a whole part of the ID doesn't count.
        assert!(pick_app(&apps, "com.SideStore.Side").is_err());
    }

    #[test]
    fn records_know_what_to_install_again() {
        let rec = |store: &str, source: &str| Record { store: store.into(), source: source.into(), ..Record::default() };
        assert_eq!(Target::of(&rec("altload", "")), Some(Target::AltLoad));
        assert_eq!(Target::of(&rec("sidestore-nightly", "")), Some(Target::Store(Store::SideStoreNightly)));
        assert_eq!(Target::of(&rec("ipa", "https://x/a.ipa")), Some(Target::Ipa("https://x/a.ipa".into())));
        assert_eq!(Target::of(&rec("ipa", "/no/such/file.ipa")), None);
        assert_eq!(Target::of(&rec("ipa", "")), None);
        assert_eq!(Target::of(&rec("unknown", "")), None);
        assert_eq!(Target::Store(Store::Husk).store_name(), "husk");
    }

    #[test]
    fn overview_in_plain_lines() {
        let o = serde_json::json!({
            "team": { "id": "ABCDE12345", "name": "Jo" },
            "teams": [ { "id": "ABCDE12345", "name": "Jo", "kind": "free" }, { "id": "ZZZZZ00000", "name": "Work", "kind": "organization" } ],
            "certificates": [ { "serial": "1A2B", "name": "iOS Development", "machineName": "AltLoad", "expires": 0 } ],
            "appIds": { "items": [], "max": 10, "available": 7 },
            "devices": [ { "name": "iPhone" } ],
        });
        let lines = overview_lines(&o, 0);
        assert_eq!(lines[0], "Team: Jo (ABCDE12345)");
        assert!(lines[1].contains("Work (ZZZZZ00000, organization)"));
        assert_eq!(lines[2], "iOS Development (AltLoad), serial 1A2B");
        assert_eq!(lines[3], "App IDs: 7 of 10 left");
        assert_eq!(lines[4], "Devices: 1");
        assert_eq!(overview_lines(&serde_json::json!({}), 0), vec!["No certificates yet.".to_string()]);
    }

    #[test]
    fn export_never_overwrites() {
        let dir = std::env::temp_dir().join(format!("altpair-export-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let taken = dir.join("taken.p12");
        fs::write(&taken, b"x").unwrap();
        assert!(export_path(&taken.to_string_lossy()).unwrap_err().contains("already exists"));
        assert!(export_path(&dir.join("new.p12").to_string_lossy()).is_ok());
        assert!(export_path(&dir.join("missing/new.p12").to_string_lossy()).is_err());
        let _ = fs::remove_dir_all(&dir);
    }
}
