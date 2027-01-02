<div align="center">

<img src="altpair/assets/altload.png" width="120" height="120" alt="AltLoad">

# altpair

**Install AltLoad, AltStore, SideStore and more from your iPhone, signed with your own Apple ID. No computer, just a-Shell.**

[![Latest release](https://img.shields.io/github/v/release/mirazbakis/AltPair?label=release)](https://github.com/mirazbakis/AltPair/releases/latest)
[![iOS](https://img.shields.io/badge/iOS-17.4%2B-blue)](#requirements)
[![Licence](https://img.shields.io/badge/licence-AGPL%20v3-green)](LICENSE)
[![Stars](https://img.shields.io/github/stars/mirazbakis/AltPair)](https://github.com/mirazbakis/AltPair/stargazers)

[Install](#install) · [Step by step with pictures](https://altload.org/altpair/) · [AltLoad](https://github.com/mirazbakis/AltLoad) · [Releases](https://github.com/mirazbakis/AltPair/releases)

</div>

> [!CAUTION]
> **altload.org** and this repository are the only official sources. altpair is free and handles your Apple ID password and pairing data, so a copy from anywhere else could be modified to steal them. Already used one? Delete it and change your Apple ID password at [account.apple.com](https://account.apple.com).

## Why altpair

**One line in a-Shell does it all.** altpair opens its own page right inside a-Shell, pairs the iPhone with itself, and signs and installs apps with your own certificate.

- **Nothing to download.** Paste the install line, and altpair opens
- **AltLoad first, others too.** AltStore, SideStore, LiveContainer, UTM and more, or any IPA from a link
- **Signs them in for you.** AltStore and SideStore get the Apple ID you installed them with, so you don't type it again
- **Hands over the pairing file.** Apps that refresh themselves get it where each one looks for it
- **Nobody else's certificate.** Yours is reused, not revoked
- **Quick refreshes.** When it can, altpair only fetches new profiles instead of sending the whole app again
- **Looks like Settings.** The page is laid out like the iPhone's own Settings app
- **In your language.** 45 languages, picked from your iPhone's or by you
- **Free software**, with no ads

## Requirements

- An iPhone or iPad on **iOS 27 or later**, which can pair with itself. On **iOS 17.4 to 26**, you need a pairing file made once with a computer
- [a-Shell mini](https://apps.apple.com/app/id1543537943) or [a-Shell](https://apps.apple.com/app/id1473805438), free on the App Store
- [Developer Mode](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device) turned on
- [WireGuard](https://apps.apple.com/app/wireguard/id1441195209) with the [AltLoad tunnel](https://altload.org/AltLoad.conf), or LocalDevVPN. The AltLoad tunnel is the same as SideStore's, so one is enough
- Wi-Fi, for pairing
- An Apple ID. With a free one, apps last 7 days

## Install

**This is the beta.** It has the newest features and can have bugs. The [normal version](https://github.com/mirazbakis/AltPair#install) has its own install line.

**1. Open altpair.** Paste this into a-Shell and press Return:

```sh
curl -fsSL https://raw.githubusercontent.com/mirazbakis/AltPair/beta/install.sh | sh
```

The script checks the package against its checksum before running anything. Next time, just type `altpair`.

**2. Pair your iPhone.** Tap **Pair** and start pairing, then open Settings. In **Privacy & Security › Developer Mode**, scroll down, tap **Pair with AltLoad** and type the code. A small window shows it and keeps altpair running while you're in Settings.

**3. Install an app.** Switch the VPN on, sign in with your Apple ID and tap **Install AltLoad**, or pick another app first. Apple may send you a code.

**4. Trust it.** In **Settings › General › VPN & Device Management**, tap your Apple ID and trust it. Then open the app.

## Features

**Installing and signing**
- **Apps:** AltLoad, AltStore Classic and Beta, SideStore and SideStore + LiveContainer, stable or nightly. Also Husk, UTM, MeloNX and Madeira
- **Your own apps:** an IPA from Files or an https link
- **Sources:** add sources in AltStore's format, search their apps, pick a version and get their updates
- **Customize:** change an app's name, icon, App ID, version, features and Info.plist, take parts out, and add `.dylib`, `.deb` and `.zip` tweaks. Share the settings, or make an unsigned IPA
- **Extensions and memory:** leave extensions out, give each its own App ID, or ask for Increased Memory Limit
- **More LiveContainers:** a second and third one that share the first one's apps
- **Your own certificate:** sign an app with a `.p12` and its profile. altpair deletes both afterwards
- **Signed in already:** AltStore and SideStore get your Apple ID as they're installed. Turn it off in Settings
- **Downloads that carry on:** one that breaks off goes on from where it was
- **Developer team:** pick which team signs, if your Apple ID belongs to more than one
- **Apple IDs:** stay signed in with more than one. The checked Apple ID is used by default, and each app is refreshed by the one that signed it
- **Anisette:** leave the server on Automatic, pick one or type your own, and see which ones answer in **Server Status**. **Client Config** reads and writes the same file as SideStore
- **One certificate on two devices:** export it on one, then **Import Certificate or Key** on the other
- **Entitlements:** switch on what your Apple ID can give an app, such as Increased Memory Limit or HealthKit
- **Check Apps from Sources:** see what an app may use, and whether it's the file its source describes, before it's installed
- **Another iPhone:** install an app on someone else's iPhone on the same Wi-Fi. Nothing of theirs is kept
- **Developer Portal:** add, change and delete App IDs, devices and app groups, and save or delete profiles

**Pairing and refresh**
- **On-device pairing:** enter a code in Settings, with no computer
- **Pairing files:** SideStore, AltStore, LiveContainer and others get this iPhone's pairing file. You can export it too
- **Import Pairing File:** use a file made with a computer, with a RemotePairing record, a lockdown record or both. With a lockdown record, altpair connects with no VPN over Wi-Fi or Personal Hotspot, and uses the VPN as the backup
- **Mobile data (beta):** altpair walks you through turning Airplane Mode on while it connects
- **VPN check:** altpair sees LocalDevVPN and the AltLoad tunnel in WireGuard, and tells you when a different VPN is on
- **My Apps:** every app altpair installed and when it expires, with **Refresh all** and how far each one is

**JIT, data and help**
- **JIT:** open an app with JIT, also one inside LiveContainer, and pick its script
- **Location:** set this iPhone's location on a map, play route files, or plan a route on foot or by car
- **Deactivate:** take an app off to free one of a free Apple ID's three slots, and bring it back with its data
- **App data:** back an app up to Files and put it back
- **This iPhone and Live Logs:** battery, storage, restarting, and what apps write while they run
- **Fix My Connection:** checks everything an install needs, in order
- **Crash Reports:** which apps crashed, and why in plain words
- **History:** what altpair did lately, and what helps when something failed
- **Backup & Restore:** your settings, sources and places in one file, without passwords or keys
- **Report a Problem:** opens a filled-in GitHub issue with names and IDs taken out
- **Appearance:** pick a color, and turn sounds on

**Location's map** comes from [OpenStreetMap](https://www.openstreetmap.org/copyright), its search from [Photon](https://photon.komoot.io) and its routes from [FOSSGIS](https://routing.openstreetmap.de). They see your internet address and what you look at, search for or plan.

**Automatic refresh:** add a-Shell's **Execute Command** action with `altpair --refresh` to a Shortcut, then run it from a personal automation every few days.

## Commands

| Command | What it does |
| :-- | :-- |
| `altpair` | Opens altpair's page in a-Shell |
| `altpair update` | Gets the newest altpair, checked against its checksum |
| `altpair --app altload` | Installs an app without the page: `altload`, `altstore`, `altstore-beta`, `sidestore`, `sidestore-nightly`, `livecontainer`, `livecontainer-nightly`, `husk`, `utm`, `melonx`, `madeira`, an `https://` link, or an `.ipa` file |
| `altpair --refresh` | Refreshes every app altpair installed |
| `altpair --refresh-app ID` | Refreshes one app |
| `altpair --apps` | Lists your apps and the days they have left |
| `altpair --jit ID` | Opens an app with JIT |
| `altpair --location PLACE` | Sets the location: a saved place, an address, or `45.46,9.19`. `--reset-location` uses the real one again, `--current-location` says where it is |
| `altpair --route FILE` | Plays a route file. `--travel PLACE` goes along the roads, with `--on-foot` and `--speed KMH`. `--stop-route` stops it |
| `altpair --save-place NAME PLACE` | Saves a place. Also `--places` and `--remove-place NAME` |
| `altpair --pairing-file` | Saves this iPhone's pairing file. `--import-pairing FILE` imports one |
| `altpair --add-source LINK` | Adds a source |
| `altpair --anisette-servers`, `--developer-mode`, `--log` | Checks the servers, Developer Mode, or prints the log |
| `--pause-vpn` | With `--app`: waits while you switch to a VPN that reaches Apple, and back |
| `--no-sign-in` | Doesn't sign the installed app in with your Apple ID |
| `--team ID`, `--choose-team` | Picks the developer team, or asks again |
| `altpair --terminal` | Pairs without the page |
| `altpair --doctor` | Checks that altpair is set up right |
| `altpair --version`, `--help` | Version and help |

## Troubleshooting

When something fails, run `altpair --doctor` and paste what it says into an [issue](https://github.com/mirazbakis/AltPair/issues). The most common problems are below.

<details>
<summary><b>"Pair with AltLoad" doesn't show up</b></summary>
<br>

Join Wi-Fi and start pairing in altpair first. Then leave the Developer Mode screen and open it again while altpair waits. Check that a-Shell is on in **Settings › Privacy & Security › Local Network**.
</details>

<details>
<summary><b>Pairing stopped when you went to Settings</b></summary>
<br>

Go back to a-Shell and pair again. Keep the small window open while you're in Settings: it keeps a-Shell running.
</details>

<details>
<summary><b>"The loopback VPN is not connected"</b></summary>
<br>

Switch on LocalDevVPN, or the AltLoad tunnel in WireGuard, then try again. Turn off any other VPN or proxy app.
</details>

<details>
<summary><b>"Developer Mode is off"</b></summary>
<br>

Turn it on in **Settings › Privacy & Security › Developer Mode** and restart the iPhone.
</details>

<details>
<summary><b>"Apple is busy"</b></summary>
<br>

Apple is limiting sign-ins. Wait about 10 minutes and try again.
</details>

<details>
<summary><b>No App IDs left</b></summary>
<br>

A free Apple ID can create 10 App IDs a week. Wait until older ones expire, then try again.
</details>

<details>
<summary><b>The app won't open</b></summary>
<br>

Trust your Apple ID in **Settings › General › VPN & Device Management**.
</details>

## Privacy

Your Apple ID password goes only to Apple. altpair keeps it in memory while it's open, to sign AltStore or SideStore in, and never writes it to disk or to its log. The pairing file, the Apple session and settings stay in `~/Documents/.altpair` on your iPhone.

## How it works

altpair announces a pairing host the iPhone can pair with in Settings, then uses that pairing to install apps, the same way a computer would. The VPN gives the iPhone a route back to itself, and with the AltLoad tunnel altpair answers its other end on 127.0.0.1. Signing is done in Python on the iPhone. The page is served on 127.0.0.1 with a random key for each run, so other apps can't use it.

## Building

altpair is plain Python, so there's nothing to compile. `altpair --mock` opens the page with a pretend iPhone and Apple ID, for trying the screens on a computer.

```sh
python3 -m altpair --mock
python3 -m unittest discover -s tests   # needs cryptography and Pillow
```

| Path | Contents |
| :-- | :-- |
| `altpair/` | The tool: its page, pairing, sign-in, signing and installing |
| `tests/` | Tests |
| `scripts/` | The release script |
| `backups/linux/` | The old Linux version |

## Licence

altpair is free software under the [GNU AGPL v3](LICENSE) or later. The name altpair and its icon aren't covered by the licence: changed versions need their own. It includes code from BariStore (MIT); see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). AltLoad, the app altpair installs, has its own licence. altpair isn't affiliated with Apple or with any app it installs.
