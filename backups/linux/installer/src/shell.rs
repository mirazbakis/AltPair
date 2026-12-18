// What the shell app around altpair can do. Each is optional: without it altpair only
// does less. Open Minis has commands for these; iSH has /dev/location.

use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

fn has(tool: &str) -> bool {
    let path = std::env::var_os("PATH").unwrap_or_default();
    std::env::split_paths(&path).any(|dir| dir.join(tool).is_file())
}

/// Opens an address over the terminal, in the shell app's own browser. Safari wouldn't
/// do: iOS pauses the shell app behind it.
pub fn can_open() -> bool {
    has("minis-open")
}

pub fn open(url: &str) -> bool {
    // The app reads the marker this prints from the terminal, so stdout stays.
    Command::new("minis-open").arg(url).stdin(Stdio::null()).status().is_ok_and(|s| s.success())
}

pub fn can_copy() -> bool {
    has("apple-clipboard")
}

pub fn copy(text: &str) -> bool {
    let spawned = Command::new("apple-clipboard")
        .arg("set")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();
    let Ok(mut child) = spawned else { return false };
    if let Some(mut stdin) = child.stdin.take() {
        if stdin.write_all(text.as_bytes()).is_err() {
            let _ = child.kill();
        }
    }
    child.wait().is_ok_and(|s| s.success())
}

/// Shows a notification, so the pairing code can be read without leaving Settings.
/// Doesn't wait: the permission question may be on screen.
pub fn notify(title: &str, body: &str) {
    if !has("apple-notification") {
        return;
    }
    let child = Command::new("apple-notification")
        .args(["schedule", "--title", title, "--body", body, "--after", "1"])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();
    if let Ok(mut child) = child {
        std::thread::spawn(move || child.wait());
    }
}

/// Keeps the shell app running while the user is in Settings, until it is dropped.
pub struct Awake {
    player: Option<String>,
    location: Option<Child>,
}

impl Awake {
    pub fn start(work: &Path) -> Self {
        // iSH (and what is based on it) runs in the background while this is read.
        let location = Path::new("/dev/location")
            .exists()
            .then(|| {
                Command::new("cat")
                    .arg("/dev/location")
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .spawn()
                    .ok()
            })
            .flatten();
        // An app that plays sound isn't paused. This one is silence.
        let player = has("apple-player").then(|| play(&work.join("silence.wav"))).flatten();
        crate::ui::log(&format!("staying awake: location {}, player {}", location.is_some(), player.is_some()));
        Self { player, location }
    }

    pub fn plays(&self) -> bool {
        self.player.is_some()
    }
}

impl Drop for Awake {
    fn drop(&mut self) {
        if let Some(mut child) = self.location.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
        if let Some(id) = self.player.take() {
            let _ = quiet("apple-player", &["stop", &id]);
        }
    }
}

fn play(file: &PathBuf) -> Option<String> {
    std::fs::write(file, silence(600)).ok()?;
    let out = quiet("apple-player", &["play", file.to_str()?, "--compact"])?;
    session_id(&out)
}

fn quiet(tool: &str, args: &[&str]) -> Option<String> {
    let mut child = Command::new(tool)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    let mut out = String::new();
    child.stdout.take()?.read_to_string(&mut out).ok()?;
    child.wait().ok()?.success().then_some(out)
}

/// The player's answer holds its session ID, at the top or in "data".
fn session_id(json: &str) -> Option<String> {
    let v: serde_json::Value = serde_json::from_str(json.trim()).ok()?;
    ["session_id", "sessionId", "id"]
        .iter()
        .find_map(|k| v["data"][k].as_str().or(v[k].as_str()))
        .map(str::to_string)
}

/// A WAV file of silence: 8-bit mono at 4 kHz.
fn silence(seconds: u32) -> Vec<u8> {
    const RATE: u32 = 4000;
    let len = RATE * seconds;
    let mut wav = Vec::with_capacity(44 + len as usize);
    wav.extend(b"RIFF");
    wav.extend((36 + len).to_le_bytes());
    wav.extend(b"WAVEfmt ");
    wav.extend(16u32.to_le_bytes());
    wav.extend(1u16.to_le_bytes());
    wav.extend(1u16.to_le_bytes());
    wav.extend(RATE.to_le_bytes());
    wav.extend(RATE.to_le_bytes());
    wav.extend(1u16.to_le_bytes());
    wav.extend(8u16.to_le_bytes());
    wav.extend(b"data");
    wav.extend(len.to_le_bytes());
    wav.resize(44 + len as usize, 128);
    wav
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn silence_is_a_wav() {
        let wav = silence(2);
        assert_eq!(wav.len(), 44 + 8000);
        assert_eq!(&wav[..4], b"RIFF");
        assert_eq!(u32::from_le_bytes(wav[40..44].try_into().unwrap()), 8000);
    }

    #[test]
    fn finds_the_session() {
        assert_eq!(session_id(r#"{"data":{"session_id":"a1"}}"#).as_deref(), Some("a1"));
        assert_eq!(session_id(r#"{"id":"b2"}"#).as_deref(), Some("b2"));
        assert_eq!(session_id("playing"), None);
    }
}
