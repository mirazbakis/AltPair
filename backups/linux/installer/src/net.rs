// Early checks, so a problem is named before the slow steps start.

use std::io::ErrorKind;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::sync::mpsc::{channel, Receiver};
use std::sync::Once;
use std::time::{Duration, Instant};

use crate::ui;

/// The AltLoad tunnel's address for this iPhone, and remotepairingd's port.
/// Mirrors VPN_TARGET and REMOTE_PAIRING_PORT in session.rs.
const ADDR: ([u8; 4], u16) = ([10, 7, 0, 1], 49152);

/// Whether a connect error means the route to this iPhone is missing. A refusal
/// still means the route works (the tunnel answered), so it counts as reachable.
pub fn route_missing(kind: ErrorKind) -> bool {
    !matches!(kind, ErrorKind::ConnectionRefused | ErrorKind::ConnectionReset | ErrorKind::ConnectionAborted)
}

/// How long one check waits. WireGuard tries its handshake again every 5 seconds, so a
/// shorter one misses a tunnel whose first try came before altpair was there to answer.
const CHECK: Duration = Duration::from_secs(6);

/// Whether a tunnel routes 10.7.0.1 back to this iPhone: AltLoad's in WireGuard, or
/// LocalDevVPN where it's still installed.
pub fn vpn_is_on() -> bool {
    let (tx, rx) = channel();
    // A port of our own, reached through the tunnel. This works whatever port the
    // pairing service is on, and when it isn't running.
    match TcpListener::bind(("0.0.0.0", 0)).and_then(|l| Ok((l.local_addr()?.port(), l))) {
        Ok((port, listener)) => {
            let tx = tx.clone();
            std::thread::spawn(move || {
                // Connecting is enough; nothing has to accept it.
                let found = TcpStream::connect(SocketAddr::from((ADDR.0, port)));
                drop(listener);
                let _ = tx.send(found.map(drop));
            });
        }
        Err(e) => ui::debug(&format!("own port: {e}")),
    }
    std::thread::spawn(move || {
        let _ = tx.send(TcpStream::connect(SocketAddr::from(ADDR)).map(drop));
    });
    any_route(&rx, CHECK)
}

/// Whether one of the connections shows there's a route, before `limit`.
fn any_route(results: &Receiver<std::io::Result<()>>, limit: Duration) -> bool {
    let end = Instant::now() + limit;
    loop {
        match results.recv_timeout(end.saturating_duration_since(Instant::now())) {
            Ok(Ok(())) => return true,
            Ok(Err(e)) if !route_missing(e.kind()) => return true,
            Ok(Err(e)) => ui::debug(&format!("10.7.0.1: {e}")),
            Err(_) => return false,
        }
    }
}

/// Answers the tunnel's other end for as long as altpair runs. iOS can take the socket
/// away while the shell app is in the background (in WireGuard or Settings), so it's
/// opened again when that happens.
fn keep_answering() {
    static STARTED: Once = Once::new();
    STARTED.call_once(|| {
        let mut last = start_answering();
        std::thread::spawn(move || loop {
            std::thread::sleep(Duration::from_secs(1));
            let now = start_answering();
            if now != last {
                ui::log(&format!("tunnel end: {}", now.as_deref().unwrap_or("open")));
                last = now;
            }
        });
    });
}

/// None when altpair answers the tunnel, or why it can't.
fn start_answering() -> Option<String> {
    altload_ffi::loopback::start().err()
}

/// Waits for the AltLoad tunnel, saying how to turn it on.
pub fn wait_for_vpn() {
    keep_answering();
    ui::busy("Checking the AltLoad tunnel…");
    if vpn_is_on() {
        return;
    }
    let mut shown = None;
    loop {
        // The port is held but nobody answers: AltLoad or SideStore is in the background, asleep.
        let taken = start_answering().is_some_and(|why| why.contains("in use"));
        if shown != Some(taken) {
            shown = Some(taken);
            if taken {
                ui::card(
                    "Close the other app",
                    &["Another app holds the tunnel but doesn't answer. Swipe AltLoad and SideStore away in the app switcher, and any other app that installs apps. Then check that the tunnel is on in WireGuard. This goes on by itself."],
                    &["App switcher", "Swipe the app away"],
                );
            } else {
                ui::card(
                    "Turn on the AltLoad tunnel",
                    &[
                        "Open WireGuard and switch on AltLoad, then come back here. This goes on by itself, and can take 20 seconds. Not in WireGuard yet? Add it from altload.org/how.",
                        "LocalDevVPN works too if you still have it. Only one of them can be on.",
                    ],
                    &["WireGuard", "AltLoad"],
                );
            }
            ui::busy("Waiting for the AltLoad tunnel…");
        }
        if vpn_is_on() {
            break;
        }
        std::thread::sleep(Duration::from_secs(1));
    }
    ui::clear_card();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn refusals_count_as_a_route() {
        assert!(!route_missing(ErrorKind::ConnectionRefused));
        assert!(route_missing(ErrorKind::TimedOut));
        assert!(route_missing(ErrorKind::NetworkUnreachable));
        assert!(route_missing(ErrorKind::HostUnreachable));
    }

    #[test]
    fn one_route_is_enough() {
        let limit = Duration::from_millis(50);
        let err = |k: ErrorKind| Err(std::io::Error::from(k));
        let (tx, rx) = channel();
        tx.send(err(ErrorKind::HostUnreachable)).unwrap();
        tx.send(Ok(())).unwrap();
        assert!(any_route(&rx, limit));
        tx.send(err(ErrorKind::ConnectionRefused)).unwrap();
        assert!(any_route(&rx, limit));
        tx.send(err(ErrorKind::NetworkUnreachable)).unwrap();
        assert!(!any_route(&rx, limit));
        drop(tx);
        assert!(!any_route(&rx, limit));
    }
}
