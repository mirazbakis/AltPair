// The run as a page, for shell apps with a browser of their own (Open Minis): big
// steps to tap instead of text to read. It is served on this iPhone's loopback only,
// under an address nothing else can guess, and it loads nothing from anywhere else.

use std::io::{Read, Write};
use std::net::{Ipv4Addr, TcpListener, TcpStream};
use std::time::Duration;

use crate::ui;

const PAGE: &str = include_str!("page.html");
const MAX_REQUEST: usize = 16 * 1024;

/// Starts the server and returns the page's address.
pub fn start() -> std::io::Result<String> {
    let mut key = [0u8; 16];
    std::fs::File::open("/dev/urandom")?.read_exact(&mut key)?;
    let key: String = key.iter().map(|b| format!("{b:02x}")).collect();
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0))?;
    let port = listener.local_addr()?.port();
    let url = format!("http://127.0.0.1:{port}/{key}/");
    std::thread::Builder::new().name("page".into()).spawn(move || {
        for stream in listener.incoming().flatten() {
            let key = key.clone();
            let _ = std::thread::Builder::new().spawn(move || {
                let _ = serve(stream, &key, port);
            });
        }
    })?;
    Ok(url)
}

#[derive(Debug, PartialEq)]
enum Reply {
    Page,
    State,
    Answer(String),
    Refused(&'static str),
}

/// What a request gets. `head` is everything before the blank line.
fn route(head: &str, body: &str, key: &str, port: u16) -> Reply {
    let mut lines = head.lines();
    let mut first = lines.next().unwrap_or_default().split(' ');
    let (method, path) = (first.next().unwrap_or_default(), first.next().unwrap_or_default());
    let header = |name: &str| {
        head.lines().skip(1).find_map(|l| {
            let (n, v) = l.split_once(':')?;
            n.eq_ignore_ascii_case(name).then(|| v.trim())
        })
    };
    // A site that points its own name at 127.0.0.1 is turned away here.
    let host = format!("127.0.0.1:{port}");
    if header("host") != Some(host.as_str()) {
        return Reply::Refused("403 Forbidden");
    }
    let Some(rest) = path.strip_prefix('/').and_then(|p| p.strip_prefix(key)) else {
        return Reply::Refused("404 Not Found");
    };
    match (method, rest) {
        ("GET", "/") => Reply::Page,
        ("GET", "/state") => Reply::State,
        ("POST", "/answer") => {
            let own = header("origin").is_none_or(|o| o == format!("http://{host}"));
            let json = header("content-type").is_some_and(|t| t.starts_with("application/json"));
            if own && json { Reply::Answer(body.to_string()) } else { Reply::Refused("403 Forbidden") }
        }
        _ => Reply::Refused("404 Not Found"),
    }
}

fn serve(mut stream: TcpStream, key: &str, port: u16) -> std::io::Result<()> {
    // Not every shell app has this option; without it a stuck request only keeps a thread.
    let _ = stream.set_read_timeout(Some(Duration::from_secs(10)));
    let mut data = Vec::new();
    let mut chunk = [0u8; 2048];
    let (head, body) = loop {
        let n = stream.read(&mut chunk)?;
        if n == 0 || data.len() + n > MAX_REQUEST {
            return Ok(());
        }
        data.extend_from_slice(&chunk[..n]);
        let text = String::from_utf8_lossy(&data).into_owned();
        let Some((head, body)) = text.split_once("\r\n\r\n") else { continue };
        let length = head
            .lines()
            .filter_map(|l| l.split_once(':'))
            .find(|(n, _)| n.eq_ignore_ascii_case("content-length"))
            .and_then(|(_, v)| v.trim().parse::<usize>().ok())
            .unwrap_or(0);
        if body.len() >= length {
            break (head.to_string(), body.to_string());
        }
    };
    data.fill(0);
    let (status, kind, body) = match route(&head, &body, key, port) {
        Reply::Page => ("200 OK", "text/html; charset=utf-8", PAGE.to_string()),
        Reply::State => ("200 OK", "application/json", ui::page_state()),
        Reply::Answer(json) => {
            let v: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
            if let (Some(id), Some(value)) = (v["id"].as_u64(), v["value"].as_str()) {
                ui::page_answer(id, value);
            }
            ("200 OK", "application/json", "{}".to_string())
        }
        Reply::Refused(status) => (status, "text/plain", String::new()),
    };
    write!(
        stream,
        "HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\n\
         Referrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n\
         Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'\r\n\r\n{body}",
        body.len()
    )?;
    stream.flush()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn r(head: &str) -> Reply {
        route(head, "{}", "abc", 80)
    }

    #[test]
    fn only_the_page_itself_gets_in() {
        assert_eq!(r("GET /abc/ HTTP/1.1\r\nHost: 127.0.0.1:80"), Reply::Page);
        assert_eq!(r("GET /abc/state HTTP/1.1\r\nhost: 127.0.0.1:80"), Reply::State);
        assert_eq!(r("GET /abd/ HTTP/1.1\r\nHost: 127.0.0.1:80"), Reply::Refused("404 Not Found"));
        assert_eq!(r("GET / HTTP/1.1\r\nHost: 127.0.0.1:80"), Reply::Refused("404 Not Found"));
        assert_eq!(r("GET /abc/ HTTP/1.1\r\nHost: evil.example:80"), Reply::Refused("403 Forbidden"));
        assert_eq!(r("GET /abc/ HTTP/1.1"), Reply::Refused("403 Forbidden"));
        let post = "POST /abc/answer HTTP/1.1\r\nHost: 127.0.0.1:80\r\n";
        assert_eq!(r(&format!("{post}Content-Type: application/json")), Reply::Answer("{}".into()));
        assert_eq!(r(&format!("{post}Content-Type: text/plain")), Reply::Refused("403 Forbidden"));
        assert_eq!(
            r(&format!("{post}Content-Type: application/json\r\nOrigin: https://evil.example")),
            Reply::Refused("403 Forbidden")
        );
    }
}
