# Third-party notices

## idevice

The protocols in `altpair/device/lockdown.py`, `altpair/device/mounter.py`,
`altpair/device/dvt.py` and `altpair/device/about.py` (lockdown sessions,
CoreDeviceProxy, the heartbeat, mounting the personalized developer disk image
and its signing request, simulating the location, diagnostics, Developer Mode
and the live logs) were read from
[idevice](https://github.com/jkcoxson/idevice) and written again in Python.
idevice is Copyright 2026 Jackson Coxson, under the MIT License, whose terms
are the ones printed below for BariStore.

## ldprobe

Reaching this iPhone's lockdownd with no VPN, over an IPv6 socket bound to
`lo0`, is [zhosix/ldprobe](https://github.com/zhosix/ldprobe)'s finding.
altpair has none of its code.

## Map, search and routes

Tools › Location uses map data © OpenStreetMap contributors, under the Open
Database License, through the servers of the OpenStreetMap Foundation, Photon
(komoot) and FOSSGIS. None of their code is in altpair.

## ElleKit

`altpair/assets/ellekit.zip`, the hooking library added to an app when one of
its tweaks needs it, is [ElleKit](https://github.com/tealbathingsuit/ellekit) by
Évelyne Bélanger, under the BSD 3-Clause license in
`altpair/assets/ElleKit-LICENSE.txt`.

## BariStore

The following implementation files and portions were copied from BariStore at commit
`73a2bd8b55d35faa3068302e237e9905948b765f`, then integrated into altpair.
The source was moved into the `altpair` package; references and user-facing
names were changed to altpair, and the pairing flow was adapted to import an
existing AltLoad RemotePairing file. These copies are covered by this
repository's GNU AGPL v3 or later; the original MIT attribution and license
text are retained below.

Files: `altpair/ashell.py`, `altpair/awake.py`, `altpair/crypto.py`,
`altpair/der.py`, `altpair/http.py`, `altpair/icons.py`,
`altpair/install_ops.py` (adapted from `baristore/install.py`),
`altpair/page.py` (Picture-in-Picture mechanism only), `altpair/png.py`,
`altpair/srp.py`, `altpair/apple/__init__.py`, `altpair/apple/anisette.py`,
`altpair/apple/gsa.py`, `altpair/apple/portal.py`, `altpair/sign/__init__.py`,
`altpair/sign/bundle.py`, `altpair/sign/codesign.py`, `altpair/sign/p12.py`,
`altpair/sign/zipwriter.py`, `altpair/device/__init__.py`,
`altpair/device/jit.py`, `altpair/device/jsjit.py`,
`altpair/device/rppairing.py`, `altpair/device/services.py`,
`altpair/device/session.py`, `altpair/device/tcp.py`,
`altpair/device/tls_psk.py`, `altpair/device/xpc.py`,
`altpair/pairing/__init__.py`, `altpair/pairing/announcer.py`,
`altpair/pairing/flow.py`, `altpair/pairing/host.py`,
`altpair/pairing/identity.py`, `altpair/pairing/mdns.py`,
`altpair/pairing/netinfo.py`, `altpair/pairing/opack.py`,
`altpair/pairing/siphash.py`, `altpair/pairing/tlv8.py`,
`altpair/pairing/ways.py`, and the Apple CA certificate files in
`altpair/certs/`; the tests in `tests/engine/` (with `tests/engine/peers/` and the mock pairing device); `altpair/jobs.py` follows BariStore's `app.py`. The source was moved into the `altpair` package, references
and user-facing names were changed, and the pairing flow was adapted to import
an existing AltLoad RemotePairing file. The page layout, wording, and visual
design are new.

Copyright (c) 2026 BariStore contributors

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
