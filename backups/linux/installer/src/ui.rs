// Everything the user sees. Each event goes to the terminal (lines of at most 45
// columns), to the log, and to the page when there is one.

use std::io::Write;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::Instant;

use crate::term;

pub const WIDTH: usize = 45;

static VERBOSE: AtomicBool = AtomicBool::new(false);

pub fn set_verbose(on: bool) {
    VERBOSE.store(on, Ordering::Relaxed);
}

pub fn is_verbose() -> bool {
    VERBOSE.load(Ordering::Relaxed)
}

/// Debug detail, shown with --verbose.
pub fn debug(text: &str) {
    log(text);
    if is_verbose() {
        for line in wrap(text, WIDTH - 15) {
            println!("      [debug] {line}");
        }
    }
}

/// Cuts a line to `width` characters, ending it with "…" when cut.
pub fn fit(s: &str, width: usize) -> String {
    if s.chars().count() <= width {
        return s.to_string();
    }
    let mut out: String = s.chars().take(width.saturating_sub(1)).collect();
    out.push('…');
    out
}

/// Word-wraps text to `width` columns, keeping existing line breaks. Words longer
/// than a line are split.
pub fn wrap(text: &str, width: usize) -> Vec<String> {
    let mut lines = Vec::new();
    for para in text.lines() {
        let mut line = String::new();
        for word in para.split_whitespace() {
            let mut word: Vec<char> = word.chars().collect();
            while word.len() > width {
                if !line.is_empty() {
                    lines.push(std::mem::take(&mut line));
                }
                lines.push(word.drain(..width).collect());
            }
            let word: String = word.into_iter().collect();
            if word.is_empty() {
                continue;
            }
            let needed = line.chars().count() + usize::from(!line.is_empty()) + word.chars().count();
            if needed > width && !line.is_empty() {
                lines.push(std::mem::take(&mut line));
            }
            if !line.is_empty() {
                line.push(' ');
            }
            line.push_str(&word);
        }
        lines.push(line);
    }
    lines
}

/// Wrapped text indented under a step.
pub fn note(text: &str) {
    log(text);
    with(|p| {
        p.notes.push(text.to_string());
        let extra = p.notes.len().saturating_sub(4);
        p.notes.drain(..extra);
    });
    for line in wrap(text, WIDTH - 6) {
        println!("      {line}");
    }
}

pub fn eprint_wrapped(text: &str) {
    for line in wrap(text, WIDTH) {
        eprintln!("{line}");
    }
}

pub const STEPS: [&str; 4] = ["Pair", "Sign in", "Download", "Install"];

/// The steps of this run, shown as a bar on the page. An install has `STEPS`.
pub fn set_steps(steps: &[&str]) {
    with(|p| p.steps = steps.iter().map(|s| s.to_string()).collect());
}

/// The page's heading while it runs, and the line under "All done" at the end.
pub fn set_heading(title: &str, sub: &str, done: &str) {
    with(|p| p.heading = Some((title.into(), sub.into(), done.into())));
}

/// "[n/4] what" at the start of a step.
pub fn step(n: u32, what: &str) {
    log(&format!("[{n}] {what}"));
    let count = with(|p| {
        p.step = n;
        p.notes.clear();
        p.card = None;
        p.stage = format!("{what}…");
        p.percent = -1;
        if p.steps.is_empty() { STEPS.len() } else { p.steps.len() }
    });
    println!();
    println!("{}", fit(&format!("[{n}/{count}] {what}"), WIDTH));
}

/// The indented result line that ends a step.
pub fn result(what: &str) {
    log(what);
    println!("{}", fit(&format!("    \u{2713} {what}"), WIDTH));
}

/// Something the user has to do: a title, plain sentences, and where to tap, in order.
pub fn card(title: &str, lines: &[&str], path: &[&str]) {
    show(title, lines, path, "");
}

/// A card with a code to type somewhere else.
pub fn code_card(title: &str, lines: &[&str], code: &str) {
    show(title, lines, &[], code);
}

fn show(title: &str, lines: &[&str], path: &[&str], code: &str) {
    log(&format!("card: {title}"));
    with(|p| {
        p.card = Some(Card {
            title: title.into(),
            lines: lines.iter().map(|l| l.to_string()).collect(),
            path: path.iter().map(|l| l.to_string()).collect(),
            code: code.into(),
        })
    });
    println!();
    println!("  \u{2500}\u{2500} {}", fit(title, WIDTH - 5));
    for line in lines {
        for line in wrap(line, WIDTH - 5) {
            println!("     {line}");
        }
    }
    for (i, tap) in path.iter().enumerate() {
        println!("     {}. {}", i + 1, fit(tap, WIDTH - 8));
    }
    if !code.is_empty() {
        println!();
        for row in crate::bigdigits::render(code) {
            println!("     {row}");
        }
        println!();
        println!("     Code: {code}");
    }
    println!();
    let _ = std::io::stdout().flush();
}

pub fn clear_card() {
    with(|p| p.card = None);
}

/// What is going on, without a step of its own.
pub fn busy(text: &str) {
    log(text);
    with(|p| {
        p.stage = text.to_string();
        p.percent = -1;
    });
    println!("      {}", fit(text, WIDTH - 6));
}

/// How the run ended: "ok", "bad", or "" for going on again.
pub fn end(how: &str) {
    with(|p| p.end = how.to_string());
}

// MARK: - Questions

#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    Text,
    Secret,
    Code,
    /// Only the options.
    Choice,
}

/// Asks, on the page when there is one, else in the terminal. Options are buttons
/// there: (label, the answer it gives). None when there is nobody to answer.
pub fn ask(kind: Kind, label: &str, prompt: &str, options: &[(&str, &str)]) -> Option<String> {
    log(&format!("asked: {label}"));
    if !ON_PAGE.load(Ordering::SeqCst) {
        let line = if kind == Kind::Secret { term::read_secret(prompt) } else { term::read_line(prompt) };
        return line.ok().flatten();
    }
    let (tx, rx) = std::sync::mpsc::channel();
    with(|p| {
        p.asked += 1;
        let options: Vec<_> = options.iter().map(|(l, v)| serde_json::json!({ "label": l, "value": v })).collect();
        let kind = match kind {
            Kind::Text => "text",
            Kind::Secret => "secret",
            Kind::Code => "code",
            Kind::Choice => "choice",
        };
        p.ask = Some((
            serde_json::json!({ "id": p.asked, "kind": kind, "label": label, "options": options }),
            tx,
        ));
    });
    println!("      {}", fit("Answer on the page.", WIDTH - 6));
    let answer = rx.recv().ok();
    with(|p| p.ask = None);
    answer
}

static ON_PAGE: AtomicBool = AtomicBool::new(false);

/// From now on questions are asked on the page.
pub fn use_page() {
    ON_PAGE.store(true, Ordering::SeqCst);
}

pub fn on_page() -> bool {
    ON_PAGE.load(Ordering::SeqCst)
}

struct Card {
    title: String,
    lines: Vec<String>,
    path: Vec<String>,
    code: String,
}

#[derive(Default)]
struct State {
    steps: Vec<String>,
    /// Title, the line under it, and the line under "All done".
    heading: Option<(String, String, String)>,
    step: u32,
    notes: Vec<String>,
    card: Option<Card>,
    stage: String,
    percent: i32,
    end: String,
    asked: u64,
    ask: Option<(serde_json::Value, std::sync::mpsc::Sender<String>)>,
    log: Vec<String>,
}

static STATE: Mutex<Option<State>> = Mutex::new(None);

fn with<T>(f: impl FnOnce(&mut State) -> T) -> T {
    let mut state = STATE.lock().unwrap_or_else(|e| e.into_inner());
    f(state.get_or_insert_with(State::default))
}

pub fn page_state() -> String {
    with(|p| {
        let steps: Vec<String> =
            if p.steps.is_empty() { STEPS.iter().map(|s| s.to_string()).collect() } else { p.steps.clone() };
        let (title, sub, done) = p.heading.clone().unwrap_or_default();
        serde_json::json!({
            "steps": steps,
            "title": title,
            "sub": sub,
            "done": done,
            "step": p.step,
            "notes": p.notes,
            "card": p.card.as_ref().map(|c| serde_json::json!({
                "title": c.title, "lines": c.lines, "path": c.path, "code": c.code,
            })),
            "stage": p.stage,
            "percent": p.percent,
            "end": p.end,
            "ask": p.ask.as_ref().map(|(a, _)| a.clone()),
            "log": p.log,
        })
        .to_string()
    })
}

/// An answer from the page. It only counts for the question it was asked for.
pub fn page_answer(id: u64, value: &str) {
    with(|p| {
        if p.ask.as_ref().is_some_and(|(a, _)| a["id"].as_u64() == Some(id)) {
            if let Some((_, tx)) = p.ask.take() {
                let _ = tx.send(value.to_string());
            }
        }
    });
}

// MARK: - Log

static STARTED: OnceLock<Instant> = OnceLock::new();

/// Adds to the log. Emails and long IDs are cut, and answers never get here.
pub fn log(text: &str) {
    let at = STARTED.get_or_init(Instant::now).elapsed().as_secs();
    let text = redact(text);
    with(|p| p.log.push(format!("{:02}:{:02}  {text}", at / 60, at % 60)));
}

pub fn log_text() -> String {
    with(|p| p.log.join("\n")) + "\n"
}

/// "jo@example.com" becomes "j***@example.com", and runs of 16 or more hex digits or
/// dashes (UDIDs, keys) keep their ends only.
pub fn redact(text: &str) -> String {
    text.split_inclusive(char::is_whitespace)
        .map(|word| {
            let body = word.trim_end();
            let tail = &word[body.len()..];
            let cut = match body.split_once('@') {
                Some((name, domain)) if !name.is_empty() && domain.contains('.') => {
                    let first: String = name.chars().skip_while(|c| !c.is_alphanumeric()).take(1).collect();
                    format!("{first}***@{domain}")
                }
                _ => {
                    let mut out = String::new();
                    let mut run = String::new();
                    for c in body.chars().chain(['\0']) {
                        if c.is_ascii_hexdigit() || c == '-' {
                            run.push(c);
                            continue;
                        }
                        if run.len() >= 16 {
                            run = format!("{}…{}", &run[..3], &run[run.len() - 3..]);
                        }
                        out.push_str(&run);
                        run.clear();
                        if c != '\0' {
                            out.push(c);
                        }
                    }
                    out
                }
            };
            cut + tail
        })
        .collect()
}

/// Shows stages from the core. Each stage is printed once. On a terminal a
/// known fraction is shown as a percent on the same line, rewritten in place;
/// otherwise only the stage names are printed.
pub struct Progress {
    tty: bool,
    stage: Option<String>,
    percent: Option<u32>,
    line_open: bool,
}

impl Progress {
    pub fn new(tty: bool) -> Self {
        Self { tty, stage: None, percent: None, line_open: false }
    }

    /// Returns what to write for this update (often nothing).
    pub fn update(&mut self, stage: &str, fraction: f64) -> String {
        let mut out = String::new();
        let label = fit(&format!("      {}", stage.trim()), WIDTH - 5);
        if self.stage.as_deref() != Some(stage) {
            out.push_str(&self.finish());
            self.stage = Some(stage.to_string());
            self.percent = None;
            if !self.tty {
                out.push_str(&label);
                out.push('\n');
                return out;
            }
            out.push_str(&label);
            self.line_open = true;
        }
        if self.tty && fraction >= 0.0 {
            let pct = (fraction.clamp(0.0, 1.0) * 100.0).floor() as u32;
            if self.percent != Some(pct) {
                self.percent = Some(pct);
                out.push_str(&format!("\r\x1b[K{label} {pct:>3}%"));
                self.line_open = true;
            }
        }
        out
    }

    /// Ends an open progress line.
    pub fn finish(&mut self) -> String {
        if self.line_open {
            self.line_open = false;
            "\n".into()
        } else {
            String::new()
        }
    }

    pub fn write(&mut self, stage: &str, fraction: f64) {
        if self.stage.as_deref() != Some(stage) {
            log(stage);
        }
        with(|p| {
            p.card = None;
            p.stage = stage.to_string();
            p.percent = if fraction < 0.0 { -1 } else { (fraction.clamp(0.0, 1.0) * 100.0) as i32 };
        });
        let s = self.update(stage, fraction);
        if !s.is_empty() {
            print!("{s}");
            let _ = std::io::stdout().flush();
        }
    }

    pub fn close(&mut self) {
        let s = self.finish();
        if !s.is_empty() {
            print!("{s}");
            let _ = std::io::stdout().flush();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fit_and_wrap() {
        assert_eq!(fit("short", 10), "short");
        assert_eq!(fit("0123456789abc", 10), "012345678…");
        let text = "Trust your Apple ID in Settings › General › VPN & Device Management, then open AltLoad.";
        let lines = wrap(text, WIDTH);
        assert!(lines.len() >= 2);
        assert!(lines.iter().all(|l| l.chars().count() <= WIDTH));
        assert_eq!(lines.join(" "), text);
        assert_eq!(wrap("a\n\nb", 10), vec!["a", "", "b"]);
        assert_eq!(wrap("abcdefghij", 4), vec!["abcd", "efgh", "ij"]);
    }

    #[test]
    fn the_log_hides_who_you_are() {
        assert_eq!(redact("Using jo@example.com now"), "Using j***@example.com now");
        assert_eq!(redact("UDID 00008150-0011223344556677 ok"), "UDID 000…677 ok");
        assert_eq!(redact("10.7.0.1:49152 refused"), "10.7.0.1:49152 refused");
        assert_eq!(redact("a  b\n"), "a  b\n");
    }

    #[test]
    fn plain_output_prints_each_stage_once() {
        let mut p = Progress::new(false);
        assert_eq!(p.update("Signing…", 0.0), "      Signing…\n");
        assert_eq!(p.update("Signing…", 0.5), "");
        assert_eq!(p.update("Installing…", -1.0), "      Installing…\n");
        assert_eq!(p.finish(), "");
    }

    #[test]
    fn terminal_output_rewrites_the_percent() {
        let mut p = Progress::new(true);
        let first = p.update("Signing…", 0.0);
        assert!(first.starts_with("      Signing…"));
        assert!(first.ends_with("  0%"));
        assert_eq!(p.update("Signing…", 0.001), "");
        assert!(p.update("Signing…", 0.5).ends_with(" 50%"));
        let next = p.update("Installing…", -1.0);
        assert!(next.starts_with('\n'));
        assert_eq!(p.finish(), "\n");
    }
}
