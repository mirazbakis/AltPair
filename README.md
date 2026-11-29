# altpair

altpair installs AltLoad on an iPhone with no computer, no shared certificate and no DNS profile. It is signed on the iPhone with your own Apple ID.

It is one program, `altpair` (in `installer/`), that runs in a Linux shell app on the iPhone. It pairs the iPhone with itself, signs AltLoad and installs it. I wrote it from scratch for AltLoad.

> [!WARNING]
> **Open Minis has been removed from the App Store and TestFlight.** If you have it, keep it. See [Where it runs](#where-it-runs) for what else works.

## What you need

- An iPhone on iOS 27 or later with Developer Mode on. Wi-Fi or mobile data.
- An Apple ID. A free one works. The app is then valid for 7 days per signing.
- [LocalDevVPN](https://apps.apple.com/app/id6755608044), free on the App Store.
- A Linux shell app, below.

## Where it runs

| App | CPU | Notes |
| --- | --- | --- |
| Open Minis | ARM64 | Removed from the App Store. [Open source](https://github.com/OpenMinis/OpenMinis). |
| [iSH Shell](https://apps.apple.com/app/id1436902243) | x86 (emulated) | Free. Slower. Run `cat /dev/location > /dev/null &` first so it keeps running while you are in Settings. Not tested on a device yet. |
| [ViSH](https://apps.apple.com/app/id6769461838) | ARM64 | Subscription after a trial. Made for iPad. Not tested on a device yet. |

## Use it

1. Open LocalDevVPN and connect.
2. In the shell app, run:

   ```sh
   wget -qO- https://altload.org/install.sh | sh
   ```

3. When it says it's waiting, open Settings › Privacy & Security › Developer Mode. Tap **Pair with AltLoad** at the bottom.
4. Go back to the shell app for the 6-digit code, and type it in Settings.
5. Back in the shell app, enter your Apple ID and password. If your Apple ID has more than one developer team, pick one by number. Return takes the first (a paid one, if you have it).
6. When it finishes, trust your Apple ID in Settings › General › VPN & Device Management and open AltLoad.

Add `--verbose` (`-v`) to see what it is doing. `--version` and `--help` work too.

## If something doesn't work

Try the fixes for your problem in order, and stop at the first one that works.

### Pair with AltLoad doesn't show up in Settings

1. Leave the Developer Mode screen and open it again while `altpair` is waiting.
2. Turn Developer Mode off and on again, restart the iPhone, and run `altpair --repair`.
3. If the shell app closed in the background, keep it awake (see [Where it runs](#where-it-runs)), or use Split View on iPad.
4. Have a pairing file from a computer? Run `altpair --pairing-file <path>`.

### The installer can't connect to the iPhone

1. Turn LocalDevVPN off and on again, then run `install.sh` again.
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

Open an issue on [AltLoad](https://github.com/mirazbakis/AltLoad/issues) with the output of the failing command run with `--verbose`. Leave out your Apple ID, password and codes.

## How it works

### 1. Pair the iPhone with itself

`altpair` listens on a TCP port and announces a `_remotepairing-pairable-host._tcp` host named "AltLoad". On iOS 27 this makes **Pair with AltLoad** appear in Settings. Multicast needs an entitlement that shell apps don't have, and a network to send on, so the announcement goes straight to the iPhone's own Bonjour responder at `127.0.0.1:5353`. It works without Wi-Fi.

The pairing protocol is the pairing host from the [idevice](https://github.com/jkcoxson/idevice) crate, the same one AltLoad's app uses. The result is saved as `~/.altload/rp_pairing_file.plist`.

### 2. Sign and install

LocalDevVPN gives the iPhone a route back to itself. `altpair` checks that route, then downloads AltLoad's latest release IPA, signs in, signs it and installs it. A combined pairing file from a computer also gives it the lockdown route, which helps on mobile data.

The team step signs in once to list your teams, so the first run may ask for a two-factor code twice. The choice is saved in `~/.altload/team` for that Apple ID. `--team <ID>` skips it, and `--choose-team` asks again.

All of it is AltLoad's own Rust core ([`core/`](https://github.com/mirazbakis/AltLoad/tree/main/core)), the same pipeline the app uses, driven from a terminal.

### 3. Trust and open

Trust your Apple ID in Settings › General › VPN & Device Management. Then open AltLoad.

## Security

What leaves the phone:

- Your Apple ID sign-in, sent to Apple. The password goes to Apple only.
- A request to an anisette server. Sign-in needs anisette data. The installer checks a built-in list of community servers (`/v3/client_info`, 5 s) and uses the ones that answer. You can pick one first with `--anisette`.
- The IPA download from GitHub (`github.com/mirazbakis/AltLoad/releases`), unless you pass `--ipa`.

What does not:

- Your password is not written to disk by the installer.
- The pairing file stays on the device, readable only by the shell app.
- `install.sh` checks the SHA-256 of the `altpair` binary against the `.sha256` file from the same release before it runs it. It stops early with a plain message when there is no network, the CPU isn't supported, or a download fails, and it leaves no partial file behind. If the download fails but `altpair` is already installed, it runs that one.

`altpair` listens on a network port while it waits to be paired. It stops listening once the iPhone has connected. Anyone on the network could try to pair in that window, but they would need the PIN shown on your screen.

## Flags and files

| Flag | Meaning |
| --- | --- |
| `--ipa <url\|path>` | Install this IPA instead of AltLoad's latest release |
| `--repair` | Pair again even when a pairing file is saved |
| `--pairing-file <path>` | Use a pairing file you already have |
| `--anisette <url>` | Anisette server to try first. Must be `https://` |
| `--team <ID>` | Sign with this developer team and skip the choice |
| `--choose-team` | Ask which team to use, even if one was saved |
| `-v`, `--verbose` | Print debug detail |
| `-h`, `--help` | Show help |
| `-V`, `--version` | Show the version |

| Variable | Meaning |
| --- | --- |
| `ALTPAIR_APPLE_ID` | Apple ID email. Skips that question |
| `ALTPAIR_PASSWORD` | Apple ID password. Skips that question |

The state directory is `~/.altload`. It keeps the saved pairing file, the chosen team and the signing state from AltLoad's core (certificate key and anisette state).

Exit codes: 0 ok, 1 failure, 2 usage.

## Build it yourself

```sh
cd installer
rustup target add aarch64-unknown-linux-musl
cargo build --release --target aarch64-unknown-linux-musl
# output: target/aarch64-unknown-linux-musl/release/altpair
```

For iSH, build for `i686-unknown-linux-musl` instead.

It depends on AltLoad's `core`, pinned to an AltLoad commit in `installer/Cargo.toml`. It pins the same idevice revision as the core.

AltLoad includes this repository as its `altpair` submodule, pinned to a commit of this repository. To move the installer to a newer core, change the `rev` in `installer/Cargo.toml`, run `cargo update -p altload_ffi`, and then update the submodule in AltLoad.

The only builds I publish are on AltLoad's releases. They are built by AltLoad's `.github/workflows/altpair.yml` from this submodule, which attaches `altpair-aarch64`, `altpair-i686` and their `.sha256` files to each AltLoad release.

## Status

altpair is new, and people are using it on iOS 27, but it hasn't had wide testing. If something doesn't work, see [If something doesn't work](#if-something-doesnt-work), then open an issue.

## Credits

- [idevice](https://github.com/jkcoxson/idevice) by Jackson Coxson, for the pairing host and the device protocols.
- [isideload](https://github.com/nab138/isideload), used by AltLoad's core for Apple ID sign-in and signing.
- Open Minis, for the Linux shell.
- [LocalDevVPN](https://github.com/jkcoxson/LocalDevVPN), for the route back to the iPhone.

altpair contains no code from Open Minis, iSH or ViSH. I wrote it myself.

## License

The [AltLoad License](LICENSE.md), the same as AltLoad's.
