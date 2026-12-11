// Early checks, so a problem is named before the slow steps start.

use std::io::ErrorKind;
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

use crate::ui;

/// The AltLoad tunnel's address for this iPhone, and remotepairingd's port.
/// Mirrors VPN_TARGET and REMOTE_PAIRING_PORT in session.rs.
const ADDR: ([u8; 4], u16) = ([10, 7, 0, 1], 49152);

/// Whether a connect error means the route to this iPhone is missing. A refusal
/// still means the route works (the tunnel answered), so it counts as reachable.
pub fn route_missing(kind: ErrorKind) -> bool {
    !matches!(kind, ErrorKind::ConnectionRefused | ErrorKind::ConnectionReset | ErrorKind::ConnectionAborted)
}

/// Whether the AltLoad tunnel routes back to this iPhone.
pub fn vpn_is_on() -> bool {
    match connect_within(SocketAddr::from(ADDR), Duration::from_secs(3)) {
        Ok(_) => true,
        Err(e) => {
            ui::debug(&format!("10.7.0.1: {e}"));
            !route_missing(e.kind())
        }
    }
}

/// Answers the tunnel's other end, as the app does. A taken port means the app
/// already answers it, which works too.
fn answer_tunnel() {
    if let Err(e) = altload_ffi::loopback::start() {
        ui::log(&format!("tunnel end: {e}"));
    }
}

/// Waits for the AltLoad tunnel, saying how to turn it on.
pub fn wait_for_vpn() {
    answer_tunnel();
    ui::busy("Checking the AltLoad tunnel…");
    if vpn_is_on() {
        return;
    }
    ui::card(
        "Turn on the AltLoad tunnel",
        &["Open WireGuard and switch on AltLoad, then come back here. This goes on by itself. Not in WireGuard yet? Add it from altload.org/how."],
        &["WireGuard", "AltLoad"],
    );
    ui::busy("Waiting for the AltLoad tunnel…");
    while !vpn_is_on() {
        // iOS can take the socket away while the shell app is in the background.
        answer_tunnel();
        std::thread::sleep(Duration::from_secs(2));
    }
    ui::clear_card();
}

/// A plain blocking connect on its own thread, given up after `limit`.
/// `TcpStream::connect_timeout` reads SO_ERROR, which some Linux shells on iOS
/// don't support; a failure there would look like a missing route.
fn connect_within(addr: SocketAddr, limit: Duration) -> std::io::Result<TcpStream> {
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(TcpStream::connect(addr));
    });
    rx.recv_timeout(limit)
        .unwrap_or_else(|_| Err(std::io::Error::new(ErrorKind::TimedOut, "timed out")))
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
}
