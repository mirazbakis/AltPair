// Command-line parsing. Kept free of I/O so it can be tested directly.

use crate::catalog::Store;

#[derive(Debug, Default, PartialEq, Eq)]
pub struct Options {
    /// An IPA URL or a local path to install instead of AltLoad's latest release.
    pub ipa: Option<String>,
    /// Pair again even when a pairing file is saved.
    pub repair: bool,
    /// A pairing file made elsewhere, used instead of pairing.
    pub pairing_file: Option<String>,
    /// An anisette server to try first.
    pub anisette: Option<String>,
    /// A developer team ID to sign with, skipping the choice.
    pub team: Option<String>,
    /// Ask which team to use even when one was chosen before.
    pub choose_team: bool,
    /// Print debug detail.
    pub verbose: bool,
    /// Ask in the terminal even where the page can be shown.
    pub terminal: bool,
    /// Serve the page even where nothing can open it.
    pub page: bool,
    /// Play a made-up run, to look at the screens.
    pub demo: bool,
    /// Only check the iPhone and say what is wrong.
    pub doctor: bool,
    /// Another app to install instead of AltLoad.
    pub app: Option<Store>,
    /// Renew the apps altpair installed.
    pub refresh: bool,
    /// List the sideloaded apps on this iPhone.
    pub list: bool,
    /// A bundle ID to remove from this iPhone.
    pub remove: Option<String>,
    /// Show the Apple ID's certificates and teams.
    pub certs: bool,
    /// A certificate serial number to revoke.
    pub revoke: Option<String>,
    /// Where to save the signing certificate as a .p12.
    pub export_cert: Option<String>,
    /// What happens to app extensions; None keeps them.
    pub extensions: Option<Extensions>,
    /// Don't sign the installed app in with the same Apple ID.
    pub no_sign_in: bool,
    /// Stop where another VPN has to be on.
    pub pause_vpn: bool,
}

/// App extensions when signing. The numbers are the core's extensions_mode.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Extensions {
    /// Each extension gets its own App ID. A free Apple ID only has 10 a week.
    Keep = 0,
    /// Extensions are signed with the main app's profile, so one App ID is used.
    Main = 1,
    /// Extensions are taken out before signing.
    Remove = 2,
}

/// What a run does.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Action {
    /// No flag said, so the user is asked.
    Ask,
    /// Install AltLoad, another app (--app), or an IPA (--ipa).
    Install,
    Refresh,
    List,
    Remove(String),
    Certs,
    Revoke(String),
    ExportCert(String),
    Doctor,
}

impl Options {
    pub fn action(&self) -> Action {
        if self.doctor {
            Action::Doctor
        } else if self.refresh {
            Action::Refresh
        } else if self.list {
            Action::List
        } else if let Some(id) = &self.remove {
            Action::Remove(id.clone())
        } else if self.certs {
            Action::Certs
        } else if let Some(serial) = &self.revoke {
            Action::Revoke(serial.clone())
        } else if let Some(path) = &self.export_cert {
            Action::ExportCert(path.clone())
        } else if self.app.is_some() || self.ipa.is_some() {
            Action::Install
        } else {
            Action::Ask
        }
    }

    /// The core's extensions_mode.
    pub fn extensions_mode(&self) -> i32 {
        self.extensions.map_or(0, |e| e as i32)
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Command {
    Run(Options),
    Help,
    Version,
}

pub const USAGE: &str = "\
Usage: altpair [options]

Installs AltLoad on this iPhone, signed
with your Apple ID. It needs:
  - the AltLoad tunnel on in WireGuard
  - Developer Mode on (iOS 27), to pair
    the iPhone with itself

Steps: pair, sign in, download and
install. The pairing file, team and
IPA are kept, so a second run is
quicker.

Without options it asks what to do:
install AltLoad, install another app,
or refresh your apps.

Install:
  --app <name>      Install another app
                    instead of AltLoad:
                    altstore,
                    altstore-beta,
                    sidestore,
                    sidestore-nightly,
                    livecontainer,
                    livecontainer-nightly,
                    husk, utm, melonx,
                    madeira
  --ipa <url|path>  Install this IPA
                    instead of AltLoad's
                    latest release
  --extensions keep|main|remove
                    App extensions: own
                    App IDs (keep), the
                    app's profile (main)
                    or left out (remove)
  --no-sign-in      Don't sign AltLoad,
                    AltStore or SideStore
                    in with the Apple ID
                    you install them with
  --pause-vpn       For when you need
                    another VPN to reach
                    Apple: says when to
                    switch, and waits

Your apps:
  --refresh         Renew the apps altpair
                    installed, in place
  --list            Sideloaded apps on
                    this iPhone, with the
                    days they have left
  --remove <bundle ID>
                    Remove an app

Your Apple ID:
  --certs           Certificates and teams
  --revoke <serial> Revoke a certificate
  --export-cert <path>
                    Save the signing
                    certificate as a .p12

Other options:
  --repair          Pair again
  --pairing-file <path>
                    Use a pairing file
                    you already have
  --anisette <url>  Anisette server to
                    try first (https)
  --team <ID>       Developer team to
                    sign with. Without
                    it you pick from the
                    list when you have
                    more than one team
  --choose-team     Ask again which team
  --doctor          Check that everything
                    is ready, and stop
  --terminal        Ask in the terminal
                    instead of the page
  -v, --verbose     Print debug detail
  -h, --help        Show this help
  -V, --version     Show the version

Environment:
  ALTPAIR_APPLE_ID    Apple ID email
  ALTPAIR_PASSWORD    Apple ID password

Two-factor code: type r to resend,
s for a text message, d for devices.

Files are kept in ~/.altload. What
altpair installed is in apps.json.
Exit codes: 0 ok, 1 failed, 2 usage.
";

/// Parses the arguments after the program name. `--help` and `--version` win as
/// soon as they are seen; anything unknown is an error.
pub fn parse_args<I, S>(args: I) -> Result<Command, String>
where
    I: IntoIterator<Item = S>,
    S: Into<String>,
{
    let mut opts = Options::default();
    let mut it = args.into_iter().map(Into::into);
    while let Some(arg) = it.next() {
        let (name, inline) = match arg.split_once('=') {
            Some((n, v)) if n.starts_with("--") => (n.to_string(), Some(v.to_string())),
            _ => (arg.clone(), None),
        };
        match name.as_str() {
            "-h" | "--help" => return Ok(Command::Help),
            "-V" | "--version" => return Ok(Command::Version),
            "--repair" if inline.is_none() => opts.repair = true,
            "--choose-team" if inline.is_none() => opts.choose_team = true,
            "--terminal" if inline.is_none() => opts.terminal = true,
            "--page" if inline.is_none() => opts.page = true,
            "--demo" if inline.is_none() => opts.demo = true,
            "--doctor" if inline.is_none() => opts.doctor = true,
            "--refresh" if inline.is_none() => opts.refresh = true,
            "--no-sign-in" if inline.is_none() => opts.no_sign_in = true,
            "--pause-vpn" if inline.is_none() => opts.pause_vpn = true,
            "--list" if inline.is_none() => opts.list = true,
            "--certs" if inline.is_none() => opts.certs = true,
            "-v" | "--verbose" if inline.is_none() => opts.verbose = true,
            "--ipa" | "--anisette" | "--team" | "--pairing-file" | "--app" | "--remove" | "--revoke"
            | "--export-cert" | "--extensions" => {
                let value = match inline {
                    Some(v) => v,
                    None => it.next().ok_or_else(|| format!("{name} needs a value"))?,
                };
                if value.trim().is_empty() || (value.starts_with("--") && value.len() > 2) {
                    return Err(format!("{name} needs a value"));
                }
                let value = value.trim().to_string();
                let twice = || Err(format!("{name} given twice"));
                match name.as_str() {
                    "--app" => {
                        if opts.app.is_some() {
                            return twice();
                        }
                        opts.app = Some(Store::from_arg(&value).ok_or_else(|| {
                            let names: Vec<&str> = Store::ALL.iter().map(|s| s.arg()).collect();
                            format!("--app takes one of: {}", names.join(", "))
                        })?);
                        continue;
                    }
                    "--extensions" => {
                        if opts.extensions.is_some() {
                            return twice();
                        }
                        opts.extensions = Some(match value.to_ascii_lowercase().as_str() {
                            "keep" => Extensions::Keep,
                            "main" => Extensions::Main,
                            "remove" => Extensions::Remove,
                            _ => return Err("--extensions takes keep, main or remove".into()),
                        });
                        continue;
                    }
                    _ => {}
                }
                let slot = match name.as_str() {
                    "--ipa" => &mut opts.ipa,
                    "--team" => &mut opts.team,
                    "--pairing-file" => &mut opts.pairing_file,
                    "--remove" => &mut opts.remove,
                    "--revoke" => &mut opts.revoke,
                    "--export-cert" => &mut opts.export_cert,
                    _ => &mut opts.anisette,
                };
                if slot.is_some() {
                    return twice();
                }
                *slot = Some(value);
            }
            _ => return Err(format!("unknown option: {arg}")),
        }
    }
    if let Some(team) = &opts.team {
        if !team.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return Err("--team takes a team ID such as ABCDE12345".into());
        }
    }
    if let Some(id) = &opts.remove {
        if !id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-' || b == b'_') {
            return Err("--remove takes a bundle ID such as com.example.app".into());
        }
    }
    if let Some(serial) = &opts.revoke {
        if !serial.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return Err("--revoke takes a serial number from --certs".into());
        }
    }
    // One thing per run, so it's always clear what a run did.
    let picked: Vec<&str> = [
        ("--doctor", opts.doctor),
        ("--refresh", opts.refresh),
        ("--list", opts.list),
        ("--remove", opts.remove.is_some()),
        ("--certs", opts.certs),
        ("--revoke", opts.revoke.is_some()),
        ("--export-cert", opts.export_cert.is_some()),
        ("--app", opts.app.is_some()),
        ("--ipa", opts.ipa.is_some()),
    ]
    .into_iter()
    .filter_map(|(n, on)| on.then_some(n))
    .collect();
    if picked.len() > 1 {
        return Err(format!("{} and {} can't be used together", picked[0], picked[1]));
    }
    if let Some(url) = &opts.anisette {
        if !url.to_ascii_lowercase().starts_with("https://") {
            return Err("--anisette must be an https:// URL".into());
        }
    }
    Ok(Command::Run(opts))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(args: &[&str]) -> Result<Command, String> {
        parse_args(args.iter().copied())
    }

    #[test]
    fn sign_in_and_vpn_switches() {
        let Ok(Command::Run(o)) = run(&["--app", "sidestore", "--no-sign-in", "--pause-vpn"]) else { panic!() };
        assert!(o.no_sign_in && o.pause_vpn && o.action() == Action::Install);
        assert!(run(&["--pause-vpn=yes"]).is_err());
    }

    #[test]
    fn no_arguments_runs_with_defaults() {
        assert_eq!(run(&[]), Ok(Command::Run(Options::default())));
    }

    #[test]
    fn help_and_version() {
        assert_eq!(run(&["--help"]), Ok(Command::Help));
        assert_eq!(run(&["-h"]), Ok(Command::Help));
        assert_eq!(run(&["--version"]), Ok(Command::Version));
        assert_eq!(run(&["-V"]), Ok(Command::Version));
        assert_eq!(run(&["--repair", "--help"]), Ok(Command::Help));
    }

    #[test]
    fn values_in_both_forms() {
        let want = Options {
            ipa: Some("/tmp/a.ipa".into()),
            repair: true,
            pairing_file: None,
            anisette: Some("https://ani.example".into()),
            team: None,
            choose_team: false,
            ..Options::default()
        };
        assert_eq!(
            run(&["--ipa", "/tmp/a.ipa", "--repair", "--anisette", "https://ani.example"]),
            Ok(Command::Run(want))
        );
        let Ok(Command::Run(o)) = run(&["--ipa=https://x/y.ipa"]) else { panic!() };
        assert_eq!(o.ipa.as_deref(), Some("https://x/y.ipa"));
    }

    #[test]
    fn team_flags() {
        let Ok(Command::Run(o)) = run(&["--team", "ABCDE12345", "--choose-team"]) else { panic!() };
        assert_eq!(o.team.as_deref(), Some("ABCDE12345"));
        assert!(o.choose_team);
        let Ok(Command::Run(o)) = run(&["--team=abc123"]) else { panic!() };
        assert_eq!(o.team.as_deref(), Some("abc123"));
        assert!(run(&["--team"]).is_err());
        assert!(run(&["--team", "a b"]).is_err());
        assert!(run(&["--team", "a", "--team", "b"]).is_err());
    }

    #[test]
    fn verbose_flag() {
        let Ok(Command::Run(o)) = run(&["-v"]) else { panic!() };
        assert!(o.verbose);
        let Ok(Command::Run(o)) = run(&["--verbose", "--repair"]) else { panic!() };
        assert!(o.verbose && o.repair);
        assert!(run(&["--verbose=1"]).is_err());
    }

    #[test]
    fn usage_fits_the_phone_width() {
        assert!(USAGE.lines().all(|l| l.chars().count() <= crate::ui::WIDTH));
    }

    #[test]
    fn actions() {
        assert_eq!(run(&[]).map(|c| matches!(c, Command::Run(o) if o.action() == Action::Ask)), Ok(true));
        let action = |args: &[&str]| match run(args) {
            Ok(Command::Run(o)) => o.action(),
            other => panic!("{other:?}"),
        };
        assert_eq!(action(&["--refresh"]), Action::Refresh);
        assert_eq!(action(&["--list"]), Action::List);
        assert_eq!(action(&["--certs", "--team", "ABCDE12345"]), Action::Certs);
        assert_eq!(action(&["--remove", "com.SideStore.SideStore.ABCDE12345"]), Action::Remove("com.SideStore.SideStore.ABCDE12345".into()));
        assert_eq!(action(&["--revoke=1A2B3C"]), Action::Revoke("1A2B3C".into()));
        assert_eq!(action(&["--export-cert", "/root/me.p12"]), Action::ExportCert("/root/me.p12".into()));
        assert_eq!(action(&["--ipa", "a.ipa"]), Action::Install);
        assert_eq!(action(&["--doctor"]), Action::Doctor);
        assert!(run(&["--refresh=yes"]).is_err());
        assert!(run(&["--remove", "com.x; rm"]).is_err());
        assert!(run(&["--revoke", "a-b"]).is_err());
    }

    #[test]
    fn app_flag() {
        let Ok(Command::Run(o)) = run(&["--app", "sidestore-nightly"]) else { panic!() };
        assert_eq!(o.app, Some(Store::SideStoreNightly));
        assert_eq!(o.action(), Action::Install);
        let Ok(Command::Run(o)) = run(&["--app=LiveContainer"]) else { panic!() };
        assert_eq!(o.app, Some(Store::LiveContainer));
        assert!(run(&["--app", "nope"]).unwrap_err().contains("altstore"));
        assert!(run(&["--app"]).is_err());
        assert!(run(&["--app", "utm", "--app", "husk"]).is_err());
    }

    #[test]
    fn extensions_flag() {
        let mode = |v: &str| match run(&["--extensions", v]) {
            Ok(Command::Run(o)) => Ok(o.extensions_mode()),
            Err(e) => Err(e),
            other => panic!("{other:?}"),
        };
        assert_eq!(mode("keep"), Ok(0));
        assert_eq!(mode("main"), Ok(1));
        assert_eq!(mode("REMOVE"), Ok(2));
        assert!(mode("all").is_err());
        assert_eq!(run(&[]).map(|c| matches!(c, Command::Run(o) if o.extensions_mode() == 0)), Ok(true));
    }

    #[test]
    fn one_thing_per_run() {
        assert!(run(&["--refresh", "--list"]).is_err());
        assert!(run(&["--app", "utm", "--ipa", "a.ipa"]).is_err());
        assert!(run(&["--certs", "--revoke", "ABC"]).is_err());
        assert!(run(&["--doctor", "--refresh"]).is_err());
        // Options that change how it's done still go with any of them.
        assert!(run(&["--refresh", "--team", "ABCDE12345", "--anisette", "https://a.example", "-v"]).is_ok());
        assert!(run(&["--app", "sidestore", "--extensions", "remove", "--terminal"]).is_ok());
    }

    #[test]
    fn bad_input_is_an_error() {
        assert!(run(&["--bogus"]).is_err());
        assert!(run(&["extra"]).is_err());
        assert!(run(&["--ipa"]).is_err());
        assert!(run(&["--ipa", "--repair"]).is_err());
        assert!(run(&["--ipa="]).is_err());
        assert!(run(&["--ipa", "a", "--ipa", "b"]).is_err());
        assert!(run(&["--repair=yes"]).is_err());
        assert!(run(&["--anisette", "http://plain.example"]).is_err());
    }
}
