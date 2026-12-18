// What doesn't need the user: the IPA and the anisette check, done in the background
// while they pair and type. Prints nothing until it is collected.

use std::path::PathBuf;
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError};
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;
use std::time::Duration;

use crate::download;
use crate::ui::Progress;

/// What to download.
#[derive(Clone)]
pub enum Wanted {
    Url(String),
    /// The newest build of one of the other apps, found first.
    Store(crate::catalog::Store),
}

pub struct Prefetch {
    anisette: Receiver<String>,
    /// The version found, or "" when it isn't known.
    ipa: Option<Receiver<Result<String, String>>>,
    /// Of the download, in percent.
    percent: Arc<AtomicU32>,
}

fn runtime() -> Result<tokio::runtime::Runtime, String> {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|e| format!("Couldn't start: {e}"))
}

/// `ipa` is what to download and where to, or None when it's a local file.
pub fn start(pinned: Option<String>, ipa: Option<(Wanted, PathBuf)>) -> Result<Prefetch, String> {
    let client = download::client()?;
    let percent = Arc::new(AtomicU32::new(0));
    let spawn = |work: Box<dyn FnOnce() + Send>| {
        std::thread::Builder::new().spawn(work).map(drop).map_err(|e| format!("Couldn't start: {e}"))
    };

    let (tx, anisette) = channel();
    {
        let client = client.clone();
        spawn(Box::new(move || {
            if let Ok(rt) = runtime() {
                let _ = tx.send(rt.block_on(crate::anisette::sign_in_list(&client, pinned.as_deref())));
            }
        }))?;
    }

    let ipa = match ipa {
        None => None,
        Some((wanted, dest)) => {
            let (tx, rx) = channel();
            let percent = percent.clone();
            spawn(Box::new(move || {
                let fetch = |url: &str| {
                    runtime().and_then(|rt| {
                        rt.block_on(download::fetch(
                            &client,
                            url,
                            &dest,
                            |f| percent.store((f * 100.0) as u32, Ordering::Relaxed),
                            |_, _| {},
                        ))
                    })
                };
                let store = if let Wanted::Store(store) = &wanted { Some(*store) } else { None };
                let (url, mut version) = match wanted {
                    Wanted::Url(url) => (url, String::new()),
                    Wanted::Store(store) => {
                        match runtime().and_then(|rt| rt.block_on(crate::catalog::latest(&client, store))) {
                            Ok(release) => (release.url, release.version),
                            // A copy from an earlier run still installs when the feeds can't be reached.
                            Err(e) if download::looks_like_zip(&dest).is_ok() => {
                                crate::ui::log(&e);
                                crate::ui::note(&format!("Couldn't check for a newer {}. Using the copy from last time.", store.name()));
                                let _ = tx.send(Ok(String::new()));
                                return;
                            }
                            Err(e) => {
                                let _ = tx.send(Err(e));
                                return;
                            }
                        }
                    }
                };
                let result = match fetch(&url) {
                    Err(e) if download::has_whole_copy(&dest, &url) => {
                        crate::ui::note(&format!("{e}. Using the copy from last time."));
                        Ok(())
                    }
                    Err(e) if url == download::LATEST_IPA => {
                        crate::ui::log(&format!("{e}; trying the mirror"));
                        fetch(download::MIRROR_IPA)
                    }
                    Err(e) => {
                        let others = store.map_or_else(Vec::new, |store| {
                            runtime().map(|rt| rt.block_on(crate::catalog::other_copies(&client, store, &url))).unwrap_or_default()
                        });
                        let mut result = Err(e);
                        for other in others {
                            crate::ui::log(&format!("the download failed; trying {}", other.url));
                            if fetch(&other.url).is_ok() {
                                version = other.version;
                                result = Ok(());
                                break;
                            }
                        }
                        result
                    }
                    ok => ok,
                };
                let _ = tx.send(result.map(|()| version));
            }))?;
            Some(rx)
        }
    };
    Ok(Prefetch { anisette, ipa, percent })
}

impl Prefetch {
    /// Waits for the download, showing how far it is. Returns the version found, or "".
    pub fn ipa(&mut self, progress: &mut Progress) -> Result<String, String> {
        let Some(rx) = self.ipa.take() else { return Ok(String::new()) };
        loop {
            match rx.recv_timeout(Duration::from_millis(200)) {
                Ok(result) => return result,
                Err(RecvTimeoutError::Timeout) => {
                    progress.write("Downloading", f64::from(self.percent.load(Ordering::Relaxed)) / 100.0)
                }
                Err(RecvTimeoutError::Disconnected) => return Err("The download stopped unexpectedly.".into()),
            }
        }
    }

    pub fn anisette(&self) -> Result<String, String> {
        self.anisette.recv().map_err(|_| "Couldn't check the anisette servers.".into())
    }
}
