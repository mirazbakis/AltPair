# altpair

**Install AltLoad on your iPhone with your own Apple ID. No computer, just a-Shell.**

altpair runs in [a-Shell mini](https://apps.apple.com/app/id1543537943) or [a-Shell](https://apps.apple.com/app/id1473805438), opens its own page right inside it, pairs the iPhone with itself, and signs and installs apps with your Apple ID. It's made to install [AltLoad](https://github.com/mirazbakis/AltLoad), and it installs SideStore, AltStore and more just as well.

Step-by-step with pictures: **[altload.org/altpair](https://altload.org/altpair/)**

> **3.0 is in beta.** It's the new a-Shell version, rebuilt from scratch, and the install line below gets it. It hasn't been tested on many iPhones yet: if something goes wrong, [open an issue](https://github.com/mirazbakis/AltPair/issues) with what `altpair --doctor` says.

## What it does

- **AltLoad first, others too.** AltLoad, AltStore (Classic or Beta), SideStore (stable or Nightly), LiveContainer + SideStore, Husk, UTM, MeloNX, Madeira, or any IPA from a link.
- **Signs them in for you.** AltStore and SideStore get the Apple ID you installed them with, so you don't type it again. Turn it off in Settings.
- **Hands over the pairing file.** SideStore, AltStore, LiveContainer and the others get this iPhone's pairing file where each one looks for it, so they can refresh on their own.
- **My Apps.** Every app altpair installed, with the days it has left. Refresh all in one go: when it can, altpair only fetches new profiles instead of signing and sending the whole app again.
- **Downloads that carry on.** A download that breaks off goes on from where it stopped.
- **Your certificate.** It's reused, not revoked. See, export or revoke it in Settings.
- **The same look as AltLoad.** Install, My Apps and Settings, in the page inside a-Shell.

## What you need

- An iPhone or iPad on iOS 27 or later, with Developer Mode on
- a-Shell mini or a-Shell, free on the App Store
- [WireGuard](https://apps.apple.com/app/wireguard/id1441195209) with the [AltLoad tunnel](https://altload.org/AltLoad.conf) switched on. It's the same tunnel as SideStore's, so one is enough
- An Apple ID. A free one works; its apps last 7 days

## Install

Paste this into a-Shell and press Return:

```sh
curl -fsSL https://raw.githubusercontent.com/mirazbakis/AltPair/main/install.sh | sh
```

It checks the download against the checksum inside the script before running anything, and opens altpair. Next time, just type `altpair`.

## First run

1. altpair opens with AltLoad picked. Tap **Install AltLoad**.
2. **Pair:** tap **Pair**, then **Open Settings**. In **Privacy & Security › Developer Mode**, scroll down, tap **Pair with AltLoad** and type the code. A small window keeps altpair running while you're in Settings.
3. **Sign in** with your Apple ID. Apple may send you a code.
4. When it's installed, trust your Apple ID in **Settings › General › VPN & Device Management**, then open the app.

## Refreshing

Free Apple IDs' apps last 7 days. Tap **Refresh all** in My Apps, or let a Shortcut do it: add a-Shell's **Execute Command** action with `altpair --refresh`, then run that shortcut from a personal automation every few days.

## If something doesn't work

| What happens | What to do |
| --- | --- |
| "The loopback VPN is not connected" | Switch on the AltLoad tunnel in WireGuard, then try again. |
| **Pair with AltLoad** doesn't show up | Leave the Developer Mode screen and open it again while altpair waits. |
| Pairing stopped when you went to Settings | Go back to a-Shell, keep it open, and pair again. |
| "Developer Mode is off" | Settings › Privacy & Security › Developer Mode, turn it on and restart. |
| "Apple is busy" | Apple is limiting sign-ins. Wait 10 minutes. |
| No App IDs left | A free Apple ID gets 10 a week. Remove an app you don't use, or wait. |
| The app won't open | Trust your Apple ID in Settings › General › VPN & Device Management. |
| Something else | Run `altpair --doctor` and open an issue with what it says. |

## Commands

| Command | What it does |
| --- | --- |
| `altpair` | Opens altpair's page in a-Shell |
| `altpair --app altload` | Installs an app without the page: `altload`, `altstore`, `altstore-beta`, `sidestore`, `sidestore-nightly`, `livecontainer`, `livecontainer-nightly`, `husk`, `utm`, `melonx`, `madeira`, an `https://` link, or an `.ipa` file |
| `altpair --refresh` | Refreshes every app altpair installed |
| `--no-sign-in` | Doesn't sign the installed app in with your Apple ID |
| `--team ID`, `--choose-team` | Picks the developer team, or asks again |
| `altpair --doctor` | Checks the tunnel and this iPhone |
| `altpair --terminal` | Pairs without the page |
| `altpair update` | Gets the newest altpair, checked against its checksum |
| `altpair --version`, `--help` | Version and help |

## Privacy

Your Apple ID password goes only to Apple. altpair keeps it in memory while it's open, to sign AltStore or SideStore in, and never writes it to disk or to its log. The pairing file, the Apple session and settings stay in `~/Documents/.altpair` on your iPhone. Nothing is sent anywhere else.

## How it works

altpair answers the AltLoad tunnel's other end on 127.0.0.1, so WireGuard gives the iPhone a route back to itself and nothing leaves the phone. It announces a pairing host the iPhone can pair with in Settings, then uses that pairing to install apps, the same way a computer would. Signing is done in Python on the iPhone. The page is served on 127.0.0.1 with a random key for each run, so other apps can't use it.

## Tests

```sh
python3 -m unittest discover -s tests -p "test_*.py"
```

They need the `cryptography` package, which a-Shell already has. `altpair --mock` opens the page with a pretend iPhone and Apple ID, for trying the screens on a computer.

## Licence

altpair is free software under the [GNU AGPL v3](LICENSE) or later. The name altpair and its icon aren't covered by the licence: changed versions need their own. It includes code from BariStore (MIT); see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The old Linux version is in `backups/linux/`.

AltLoad, the app altpair installs, has its own licence.
