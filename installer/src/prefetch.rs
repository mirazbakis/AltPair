// What doesn't need the user: the IPA and the anisette check, done in the background
// while they pair and type. Prints nothing until it is collected.

use std::path::PathBuf;
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError};
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;
use std::time::Duration;

use crate::download;
use crate::ui::Progress;

pub struct Prefetch {
    anisette: Receiver<String>,
    ipa: Option<Receiver<Result<(), String>>>,
    /// Of the download, in percent.
    percent: Arc<AtomicU32>,
}

fn runtime() -> Result<tokio::runtime::Runtime, String> {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|e| format!("Couldn't start: {e}"))
}

/// `ipa` is where to download from and to, or None when it's a local file.
pub fn start(pinned: Option<String>, ipa: Option<(String, PathBuf)>) -> Result<Prefetch, String> {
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
        Some((url, dest)) => {
            let (tx, rx) = channel();
            let percent = percent.clone();
            spawn(Box::new(move || {
                let result = runtime().and_then(|rt| {
                    rt.block_on(download::fetch(
                        &client,
                        &url,
                        &dest,
                        |f| percent.store((f * 100.0) as u32, Ordering::Relaxed),
                        |_, _| {},
                    ))
                });
                // A copy from an earlier run still installs when GitHub can't be reached.
                let result = match result {
                    Err(e) if download::has_whole_copy(&dest, &url) => {
                        crate::ui::note(&format!("{e}. Using the copy from last time."));
                        Ok(())
                    }
                    Err(e) if url == download::LATEST_IPA => {
                        crate::ui::log(&format!("{e}; trying the mirror"));
                        runtime().and_then(|rt| {
                            rt.block_on(download::fetch(
                                &client,
                                download::MIRROR_IPA,
                                &dest,
                                |f| percent.store((f * 100.0) as u32, Ordering::Relaxed),
                                |_, _| {},
                            ))
                        })
                    }
                    other => other,
                };
                let _ = tx.send(result);
            }))?;
            Some(rx)
        }
    };
    Ok(Prefetch { anisette, ipa, percent })
}

impl Prefetch {
    /// Waits for the download, showing how far it is.
    pub fn ipa(&mut self, progress: &mut Progress) -> Result<(), String> {
        let Some(rx) = self.ipa.take() else { return Ok(()) };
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
