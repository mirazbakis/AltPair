Old Linux version, no longer updated or built. AGPL v3 or later like the rest of the repo.

# altpair

**AltLoad on your iPhone with one command. No computer, no shared certificate, no DNS profile.** It is signed on the iPhone with your own Apple ID, and altpair walks you through it one box at a time.

- **No waiting around.** The download, the server check and the iPhone check run while you pair and type. The link to the iPhone and the Apple sign-in happen together
- **Nothing to figure out.** In Open Minis it's a page with big buttons that shows exactly where to tap. Anywhere else, the same steps in the terminal
- **One sign-in.** Your password goes to Apple only and is never saved
- **The code comes to you.** In Open Minis the pairing code is sent as a notification, so you can read it without leaving Settings
- **Stays awake.** altpair keeps the shell app running while you're in Settings
- **Developer Mode by itself.** If it's off, altpair makes its switch appear in Settings and shows you where it is
- **Fixes itself.** Tunnel off? It waits for you. Pairing forgotten? It pairs again. Port moved? It finds it and remembers. Download failed? It uses the last copy or the mirror
- **Errors in plain words.** What happened, what to do, and a Try again button that keeps what you already did
- **A clean log.** Emails and device IDs are cut, passwords and codes never get in, and Open Minis can copy it in one tap
- **Wi-Fi or mobile data (beta).** On mobile data it guides you through Airplane Mode and carries on by itself
- **AltLoad opens ready.** altpair hands it the pairing, so you don't pair twice
- **Faster every time.** The program, the IPA, the pairing, the team and the port are kept, and only what changed is downloaded
- **Other apps too.** AltStore, SideStore, LiveContainer + SideStore, Husk, UTM, MeloNX and Madeira, the same newest builds the AltLoad app installs. SideStore and the apps like it get your pairing file, so they're ready when they open
- **Refresh without reinstalling.** `--refresh` renews what altpair installed in place, and only signs an app again when it has to
- **Your apps and your certificates.** See what's sideloaded and how many days each has left, remove an app, and look at, revoke or export your certificates

> [!WARNING]
> **Open Minis has been removed from the App Store and TestFlight.** If you have it, keep it. See [Where it runs](#where-it-runs) for what else works.

## What you need

- An iPhone on iOS 27 or later. Wi-Fi, or mobile data (beta).
- An Apple ID. A free one works. The app is then valid for 7 days per signing.
- [WireGuard](https://apps.apple.com/app/wireguard/id1441195209), free on the App Store, with the [AltLoad tunnel](https://altload.org/AltLoad.conf) added to it. It's the same tunnel as SideStore's, so one of them is enough.
- A Linux shell app, below.

## Where it runs

| App | CPU | Notes |
| --- | --- | --- |
| Open Minis | ARM64 | Removed from the App Store. [Open source](https://github.com/OpenMinis/OpenMinis). |
| [iSH Shell](https://apps.apple.com/app/id1436902243) | x86 (emulated) | Free. Slower. Allow location when it asks, so it keeps running while you are in Settings. Not tested much yet. |
| [ViSH](https://apps.apple.com/app/id6769461838) | ARM64 | Subscription after a trial. Made for iPad. Not tested on a device yet. |

## Use it

1. Open WireGuard and switch on **AltLoad**.
2. In the shell app, run:

   ```sh
   wget -qO- https://altload.org/install.sh | sh
   ```

3. Choose what to do: install AltLoad, AltStore, SideStore or another app, or refresh your apps. Then do what the box says. It shows where to tap for pairing, asks for your Apple ID, and tells you when it's done.

That's all. Not sure your iPhone is ready? `altpair --doctor` checks it.

To skip the question, say it with a flag: `altpair --app sidestore` installs SideStore, and `altpair --refresh` renews your apps. Free Apple IDs last 7 days, so I run `--refresh` every few days.

`--terminal` asks in the terminal instead of the page. `--verbose` (`-v`), `--version` and `--help` work too.

## If something doesn't work

Try the fixes for your problem in order, and stop at the first one that works.

### Pair with AltLoad doesn't show up in Settings

1. Leave the Developer Mode screen and open it again while `altpair` is waiting.
2. Turn Developer Mode off and on again, restart the iPhone, and run `altpair --repair`.
3. If the shell app closed in the background, leave the silent player open, or use Split View on iPad.
4. Have a pairing file from a computer? Run `altpair --pairing-file <path>`.

### Settings keeps going from "Processing" back to "Pairing"

1. Wait a moment. altpair starts over as a new host by itself and tells you when to tap **Pair with AltLoad** again.
2. Keep the shell app running while you're in Settings. In iSH, allow location when it asks.
3. Turn Developer Mode off and on again, restart the iPhone, and run `altpair --repair`.

### The installer can't connect to the iPhone

1. In WireGuard, turn AltLoad off and on again, then run `install.sh` again.
2. Turn off any other VPN, proxy or DNS-filter app.
3. Check that Developer Mode is on.
4. Pair again: `altpair --repair`.
5. Try it once on Wi-Fi.

### The installer stops with `Protocol not available (os error 92)`

1. Run `install.sh` again. That was an older copy that used socket options Open Minis doesn't support.

### Sign-in fails

1. If the two-factor code doesn't arrive, type `r` at the code question to send it again, `s` to get it by text message, or `d` to send it to your devices.
2. If Apple turns the sign-in down, try another anisette server with `--anisette <url>`.
3. Wait a few minutes and try again. Apple sometimes refuses sign-ins for a while.

### Still stuck

Choose **Copy the log** where altpair stopped, or open `~/.altload/altpair.log`, and paste it in an issue on [AltLoad](https://github.com/mirazbakis/AltLoad/issues).

## How it works

### 1. Pair the iPhone with itself

`altpair` listens on a TCP port and announces a `_remotepairing-pairable-host._tcp` host named "AltLoad". On iOS 27 this makes **Pair with AltLoad** appear in Settings. Multicast needs an entitlement that shell apps don't have, and a network to send on, so the announcement goes straight to the iPhone's own Bonjour responder at `127.0.0.1:5353`. It needs no Wi-Fi. The code shows on the page and as a notification.

The pairing protocol is the pairing host from the [idevice](https://github.com/jkcoxson/idevice) crate, the same one AltLoad's app uses. The result is saved as `~/.altload/rp_pairing_file.plist`.

### 2. Sign and install

The AltLoad tunnel in WireGuard gives the iPhone a route back to itself. `altpair` answers the tunnel's other end on 127.0.0.1, so nothing leaves the phone. It checks that route, opens the link to the iPhone and looks at Developer Mode. It downloads AltLoad's latest release IPA, signs in, signs it and installs it. A combined pairing file from a computer also gives it the lockdown route, which helps on mobile data.

The download and the anisette check run while you pair and type. The IPA is kept in `~/.altload/downloads`, and a later run only downloads it again when there is a newer one.

You sign in once. If your Apple ID has more than one team, altpair asks which one during that sign-in. The choice is saved in `~/.altload/team` for that Apple ID. `--team <ID>` skips it, and `--choose-team` asks again.

All of it is AltLoad's own Rust core ([`core/`](https://github.com/mirazbakis/AltLoad/tree/main/core)), the same pipeline the app uses, driven from a terminal.

### 3. Trust and open

altpair puts this iPhone's pairing file into the AltLoad it installed, unless that one already has a pairing. SideStore, LiveContainer + SideStore, AltStore, Husk and Madeira get it too, where each of them looks for it. Trust your Apple ID in Settings › General › VPN & Device Management. Then open AltLoad.

## Security

What leaves the phone:

- Your Apple ID sign-in, sent to Apple. The password goes to Apple only.
- A request to an anisette server. Sign-in needs anisette data. The installer checks a built-in list of community servers (`/v3/client_info`, 5 s) and stops as soon as it knows the two it will use. You can pick one first with `--anisette`.
- The IPA download from GitHub (`github.com/mirazbakis/AltLoad/releases`), or from altload.org when GitHub doesn't answer, unless you pass `--ipa`. With `--app`, the app's own source or its GitHub releases are asked for the newest build, and the IPA comes from there.

What does not:

- Your password is not written to disk by the installer. It is kept in memory until the run ends, so Try again doesn't ask twice.
- The page is served on 127.0.0.1 only, at an address with 128 random bits that changes every run. It turns away other sites and loads nothing from anywhere else.
- The pairing file stays on the device, readable only by the shell app.
- `install.sh` downloads `altpair` only when the published SHA-256 differs from the copy you have. It checks the SHA-256 of the `altpair` binary against the `.sha256` file from the same release before it runs it. It stops early with a plain message when there is no network, the CPU isn't supported, or a download fails, and it leaves no partial file behind. If the download fails but `altpair` is already installed, it runs that one.

`altpair` listens on a network port while it waits to be paired. It stops listening once the iPhone has connected. Anyone on the network could try to pair in that window, but they would need the PIN shown on your screen.

## Flags and files

| Flag | Meaning |
| --- | --- |
| `--app <name>` | Install another app instead of AltLoad: `altstore`, `altstore-beta`, `sidestore`, `sidestore-nightly`, `livecontainer`, `livecontainer-nightly`, `husk`, `utm`, `melonx` or `madeira` |
| `--ipa <url\|path>` | Install this IPA instead of AltLoad's latest release |
| `--extensions keep\|main\|remove` | App extensions: their own App IDs (`keep`, the default), the app's profile (`main`), or left out (`remove`). The last two save App IDs on a free Apple ID |
| `--no-sign-in` | Don't sign AltLoad, AltStore or SideStore in with the Apple ID you install them with. Without it, the app gets your Apple ID and password on first open, so you don't type them again. No other app ever gets them |
| `--pause-vpn` | For when you need another VPN to reach Apple: altpair says when to switch, and waits |
| `--refresh` | Renew the apps altpair installed, in place. An app is installed again only when it has to be signed again |
| `--list` | The sideloaded apps on this iPhone, with the days they have left |
| `--remove <bundle ID>` | Remove an app. It asks first. The bundle ID before the team ID is enough |
| `--certs` | Your Apple ID's certificates, teams and App IDs left |
| `--revoke <serial>` | Revoke a certificate (serial from `--certs`). It asks first |
| `--export-cert <path>` | Save altpair's signing certificate and its key as a `.p12`, with a password you choose |
| `--repair` | Pair again even when a pairing file is saved |
| `--pairing-file <path>` | Use a pairing file you already have |
| `--anisette <url>` | Anisette server to try first. Must be `https://` |
| `--team <ID>` | Sign with this developer team and skip the choice |
| `--choose-team` | Ask which team to use, even if one was saved |
| `--doctor` | Check the tunnel, the internet, the pairing and Developer Mode, then stop |
| `--terminal` | Ask in the terminal instead of the page |
| `-v`, `--verbose` | Print debug detail |
| `-h`, `--help` | Show help |
| `-V`, `--version` | Show the version |

| Variable | Meaning |
| --- | --- |
| `ALTPAIR_APPLE_ID` | Apple ID email. Skips that question |
| `ALTPAIR_PASSWORD` | Apple ID password. Skips that question |

The state directory is `~/.altload`. It keeps the saved pairing file, the chosen team, the last IPAs, the pairing service's port, the signing state from AltLoad's core (certificate key and anisette state), and `apps.json`: what altpair installed (bundle ID, name, store and channel, version, expiry and Apple ID), which `--refresh` and `--list` read.

Exit codes: 0 ok, 1 failure, 2 usage.

## Build it yourself

```sh
cd installer
rustup target add aarch64-unknown-linux-musl
cargo build --release --target aarch64-unknown-linux-musl
# output: target/aarch64-unknown-linux-musl/release/altpair
```

For iSH, build for `i586-unknown-linux-musl` instead, and add `-C target-feature=+sse,+sse2 -C no-vectorize-slp -C no-vectorize-loops` to `RUSTFLAGS`. iSH gets one SSE instruction wrong, and this keeps it out.

It depends on AltLoad's `core`, pinned to an AltLoad commit in `installer/Cargo.toml`. It pins the same idevice revision as the core.

AltLoad includes this repository as its `altpair` submodule, pinned to a commit of this repository. To move the installer to a newer core, change the `rev` in `installer/Cargo.toml`, run `cargo update -p altload_ffi`, and then update the submodule in AltLoad.

The only builds I publish are on AltLoad's releases. They are built by AltLoad's `.github/workflows/altpair.yml` from this submodule, which attaches `altpair-aarch64`, `altpair-i686` and their `.gz` and `.sha256` files to each AltLoad release.

## Status

altpair is new, and people are using it on iOS 27, but it hasn't had wide testing. If something doesn't work, see [If something doesn't work](#if-something-doesnt-work), then open an issue.

## Credits

- [idevice](https://github.com/jkcoxson/idevice) by Jackson Coxson, for the pairing host and the device protocols.
- [isideload](https://github.com/nab138/isideload), used by AltLoad's core for Apple ID sign-in and signing.
- Open Minis, for the Linux shell.
- [WireGuard](https://www.wireguard.com), for the tunnel that gives the iPhone a route back to itself.

altpair contains no code from Open Minis, iSH or ViSH. I wrote it myself.

## License

This legacy code is covered by the repository's [GNU Affero General Public License v3 or later](../../LICENSE).
