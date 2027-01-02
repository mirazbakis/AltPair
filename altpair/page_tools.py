# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The page's screens beyond installing and signing in: Customize, Sources,
Crash Reports, the developer portal and history. page.py puts them in."""

import json

from . import customize, more, page_more

_NAV = ('<div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/>'
        '</svg><span class="bt"></span></button><span class="navtitle"%s>%s</span><span></span></div>')


def _screen(name, title, body, large=True):
    return ('\n<section class="screen" id="%s" data-title="%s">\n  %s\n  <div class="col">\n%s%s\n  </div>\n</section>\n' % (
        name, title, _NAV % (' id="%s-navtitle"' % name, title),
        '    <h1 class="large" id="%s-title">%s</h1>\n' % (name, title) if large else "", body))


def _switch(name, text):
    return ('<div class="row"><span class="grow name wrap">%s</span><button class="switch" role="switch" id="%s" '
            'aria-checked="false" aria-label="%s"></button></div>' % (text, name, text))


def _change(key, text):
    """A switch of Customize."""
    return ('<div class="row"><span class="grow name wrap">%s</span><button class="switch" role="switch" data-ch="%s" '
            'aria-checked="false" aria-label="%s"></button></div>' % (text, key, text))


def _pick(key, text, options):
    return ('<div class="row"><span class="grow name">%s</span><select class="lang" data-chs="%s" aria-label="%s">'
            '<option value="">Don\'t Change</option>%s</select></div>' % (text, key, text, "".join(
                '<option value="%s">%s</option>' % o for o in options)))


_CHEV = '<svg class="chev"><use href="#chev"/></svg>'

SCREENS = "".join((
    _screen("customize", "Customize", """
    <p class="intro">For the next app you install. A refresh keeps it.</p>
    <p class="head">Name and App ID</p>
    <div class="group">
      <div class="row"><input class="field" id="cu-name" maxlength="60" placeholder="The app's own name" autocorrect="off" aria-label="Name"></div>
      <div class="row"><input class="field" id="cu-id" maxlength="120" placeholder="com.example.app" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="App ID"></div>
    </div>
    <p class="foot">Another App ID installs a second copy next to the first. It uses one of your 10 App IDs a week.</p>
    <div class="group">
      <div class="row"><span class="name">Version</span><input class="field" style="text-align:end" data-cht="version" maxlength="40" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Version"></div>
      <div class="row"><span class="name">Build</span><input class="field" style="text-align:end" data-cht="build" maxlength="40" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Build"></div>
    </div>
    <p class="foot">Empty fields stay as they are.</p>
    <p class="head">Icon</p>
    <div class="group"><button class="row link" data-file="icon"><span class="grow name" id="cu-icon">Choose a Picture</span></button><button class="row danger" id="cu-icon-clear" hidden>Use the App's Own Icon</button></div>
    <p class="head">Tweaks</p>
    <div class="group"><div id="cu-tweaks"></div><button class="row link" data-file="tweak"><span class="grow name" id="cu-tweak">Add a Tweak</span></button><div id="cu-tweak-how" hidden>""" + "".join(_change(*c) for c in (
                ("in_root", "Put In the App Folder"), ("use_rpath", "Load From @rpath"), ("into_extensions", "Add to Extensions Too"),
                ("required", "Don't Open Without Them"))) + """</div>""" + _change("replace_substrate", "Replace Substrate with ElleKit") + """</div>
    <p class="foot">.dylib, .deb or .zip. Extensions (.appex) inside them are added too. Only add tweaks you trust.</p>
    <p class="head">Extensions and memory</p>
    <div class="group">""" + _switch("cu-noext", "Remove extensions") + _switch("cu-ownids", "Own App ID for each extension")
            + _switch("cu-memory", "Increased Memory Limit") + """</div>
    <p class="foot">Increased Memory Limit helps emulators and big apps.</p>
    <p class="head">Features</p>
    <div class="group">""" + "".join(_change(*c) for c in (
                ("file_sharing", "File Sharing"), ("document_browser", "Document Browser"), ("pro_motion", "ProMotion"),
                ("game_mode", "Game Mode"), ("full_screen", "Full Screen on iPad"),
                ("rotation", "Allow Landscape and Portrait"), ("http", "Allow HTTP Connections"),
                ("hide_status_bar", "Hide the Status Bar")))
            + _pick("appearance", "Appearance", (("Light", "Light"), ("Dark", "Dark"), ("Automatic", "Follow iOS")))
            + _pick("minimum_os", "Minimum iOS", [(v, v) for v in customize.PICKS["minimum_os"]]) + """</div>
    <p class="foot">File Sharing shows the app's documents in Files. A lower minimum lets the app install on older iOS, but it can still close if it needs something newer.</p>
    <p class="head">Remove</p>
    <div class="group">""" + "".join(_change(*c) for c in (
                ("remove_device_limits", "Device Restrictions"), ("remove_url_schemes", "URL Schemes"),
                ("remove_watch", "Watch App"), ("remove_background", "Background Modes"),
                ("remove_hardware", "Required Hardware"))) + """</div>
    <div class="group"><button class="row link" data-file="cu-ipa"><span class="grow name" id="cu-ipa">Choose an IPA File</span></button>
      <button class="row" data-go="pick-files" id="cu-files" hidden><span class="grow name">Files and Folders</span><span class="value" id="cu-files-n"></span>""" + _CHEV + """</button>
      <button class="row" data-go="pick-libraries" id="cu-libraries" hidden><span class="grow name">Loaded Libraries</span><span class="value" id="cu-libraries-n"></span>""" + _CHEV + """</button>
      <button class="row center link" id="cu-install" hidden>Install</button></div>
    <p class="err" id="cu-encrypted"></p>
    <p class="foot">Choose an IPA to see what can be taken out of it.</p>
    <p class="head">Add URL Schemes</p>
    <div class="group"><div class="row"><input class="field" id="cu-schemes" maxlength="600" placeholder="myapp" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Add URL Schemes"></div></div>
    <p class="foot">myapp makes myapp:// open this app. Separate several with a space.</p>
    <p class="head">Advanced</p>
    <div class="group"><button class="row link" data-file="entitlements"><span class="grow name" id="cu-entitlements">Entitlements</span></button><button class="row danger" id="cu-entitlements-clear" hidden>Remove Entitlements</button></div>
    <p class="foot">A file with entitlements to add to the app's signature. iOS refuses the install if the profile doesn't allow one.</p>
""" + page_more.CUSTOMIZE + """
    <p class="head">Risky</p>
    <div class="group">""" + _pick("liquid_glass", "Liquid Glass", (("on", "Force On"), ("off", "Force Off"))) + _change("hide_profile", "Remove Provisioning Profile") + """</div>
    <p class="foot">These can stop an app from opening. Liquid Glass changes which iOS SDK the app says it was made with. Without the profile inside, altpair gives it to iOS separately, so the app can't find it.</p>""" + page_more.OUTPUT + """
    <div class="group"><button class="row center danger" id="cu-reset">Reset</button></div>"""),
    _screen("pick-files", "Files and Folders", """
    <div class="group" id="pf-list"></div>
    <p class="foot">What you pick is deleted from the app. Extensions are in PlugIns. Without a framework it needs, the app won't open.</p>"""),
    _screen("pick-libraries", "Loaded Libraries", """
    <div class="group" id="pl-list"></div>
    <p class="foot">The app stops loading what you pick, such as a tweak someone else added. If the app itself needs it, it won't open.</p>"""),
    _screen("jit", "JIT", """
    <p class="intro">Opens the app with altpair's debugger attached. altpair stays with it while it asks for JIT memory, which emulators need on newer iPhones, then lets go.</p>
    <div id="jit-active"></div>
    <div id="jit-quick"></div>
    <p class="head">Development-signed apps</p>
    <div class="group" id="jit-apps"></div>
    <div id="jit-inside" hidden><p class="head">In LiveContainer</p><div class="group" id="jit-contained"></div></div>
    <p class="foot">Script decides how altpair answers an app. Automatic picks the one that fits it.</p>
    <p class="head">Scripts</p>
    <div class="group"><div id="jit-scripts"></div><button class="row link" data-file="script"><span class="grow name" id="jit-import">Import</span></button></div>
    <p class="foot">Import a .js file made for StikDebug to give an app its own.</p>
    <div class="group"><button class="row center link" data-action="jit.list">Reload</button></div>"""),
    _screen("other", "Another iPhone", """
    <p class="intro">Install an app on someone else's iPhone on the same Wi-Fi. It needs iOS 27 with Developer Mode on.</p>
    <p class="head">iPhone</p>
    <div class="group"><div id="ot-list"></div><button class="row link" id="ot-pair">Pair Another iPhone</button></div>
    <p class="foot">On the other iPhone, open Settings › Privacy &amp; Security › Developer Mode, scroll down and tap Pair with AltLoad.</p>
    <div class="group"><div class="row"><input class="field" id="ot-address" maxlength="15" inputmode="decimal" placeholder="IP address (automatic)" autocomplete="off" aria-label="IP address (automatic)"></div>
      <div class="row"><input class="field" id="ot-port" maxlength="5" inputmode="numeric" placeholder="Port (automatic)" autocomplete="off" aria-label="Port (automatic)"></div></div>
    <p class="foot">If Pair with AltLoad doesn't show there, type its address first: Settings › Wi-Fi › ⓘ.</p>
    <p class="head">Sign in</p>
    <div class="group"><div class="row"><input class="field" id="ot-email" type="email" inputmode="email" placeholder="Apple ID" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Apple ID"></div>
      <div class="row"><input class="field" id="ot-password" type="password" placeholder="Password" autocomplete="new-password" aria-label="Password"></div></div>
    <p class="foot">Use the owner's Apple ID: the app needs it again every 7 days. altpair uses it for this install and doesn't save it.</p>
    <p class="head">App</p>
    <div class="group"><div class="row"><span class="grow name">App</span><select class="lang" id="ot-app" aria-label="App"></select></div>
      <button class="row link" data-file="ot-ipa"><span class="grow name" id="ot-ipa">IPA from Files…</span></button>
      <button class="row" data-go="customize"><span class="grow name">Customize</span><span class="value" data-custom></span>""" + _CHEV + """</button></div>
    <div style="height:20px"></div>
    <button class="btn primary" id="ot-go">Install</button>"""),
    _screen("location", "Location", """
    <div class="map" id="lo-map" aria-label="Map"><div id="lo-tiles"></div><svg id="lo-line"></svg><div id="lo-pins"></div>
      <div class="zoom"><button id="lo-in" aria-label="Zoom In">+</button><button id="lo-out" aria-label="Zoom Out">−</button></div><span class="credit" data-keep>© OpenStreetMap</span></div>
    <div class="group"><div class="row"><span class="state" id="lo-dot"></span><span class="grow name wrap" id="lo-status"></span></div>
      <div class="row" id="lo-pin-row"><span class="grow name">Pin</span><span class="value" id="lo-pin" data-keep></span></div>
      <div class="row" id="lo-ends-row" hidden><span class="grow name">Stops</span><span class="value" id="lo-ends" data-keep></span></div></div>
    <div style="height:12px"></div>
    <button class="btn primary" id="lo-go">Simulate</button><button class="btn" id="lo-stop" hidden>Stop</button>
    <div class="group"><div class="row"><input class="field" id="lo-words" type="search" maxlength="200" placeholder="Search for a place" autocorrect="off" aria-label="Search for a place"><button class="link" style="min-height:44px" id="lo-search">Search</button></div><div id="lo-found"></div></div>
    <p class="head">Coordinates</p>
    <div class="group"><div class="row"><input class="field" id="lo-coords" inputmode="text" placeholder="45.4642, 9.1900" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Coordinates"><button class="link" style="min-height:44px" id="lo-coords-go">Show</button></div></div>
    <p class="head">Saved Places</p>
    <div class="group"><div id="lo-places"></div><div class="row"><input class="field" id="lo-name" maxlength="60" placeholder="Name this place" aria-label="Name this place"><button class="link" style="min-height:44px" id="lo-save">Save This Pin</button></div></div>
    <p class="head">Route</p>
    <div class="group"><button class="row link" data-file="route"><span class="grow name" id="lo-route">Open Route File…</span></button>
      <button class="row link" id="lo-add">Add Pin as a Stop</button>
      <div id="lo-stops" hidden><div class="row"><span class="grow name" id="lo-stops-n"></span><button class="link" style="min-height:44px;padding-right:12px" id="lo-less">Remove the Last Stop</button></div>
      <button class="row link" id="lo-walk">Plan on Foot</button><button class="row link" id="lo-car">Plan by Car</button></div></div>
    <p class="err" id="lo-error"></p>
    <div id="lo-drive" hidden><div class="group"><div class="row"><span class="name" id="lo-length" data-keep></span><input type="range" class="grow" id="lo-speed" min="3" max="120" value="5" aria-label="Speed"><span class="value" id="lo-kmh" data-keep></span></div>
      <div class="row"><span class="grow name">At the end</span><select class="lang" id="lo-end" aria-label="At the end"><option value="stay">Stay There</option><option value="again">Start Again</option><option value="back">Go Back and Forth</option><option value="stop">Use the Real Location</option></select></div>
      <div id="lo-progress" class="bar" hidden><span></span></div>
      <button class="row center link" id="lo-play">Drive Route</button><button class="row center link" id="lo-pause" hidden>Pause</button></div></div>
    <div class="group">""" + _switch("lo-drift", "Move a Little, Like a Real Phone") + """
      <div class="row"><span class="grow name">Stop by Itself</span><select class="lang" id="lo-after" aria-label="Stop by Itself"><option value="0">Don't Stop</option><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">1 hour</option><option value="180">3 hours</option><option value="480">8 hours</option></select></div></div>
    <p class="foot">Every app sees the pin until you stop. Closing a-Shell brings the real location back.</p>
    <p class="foot">The map is OpenStreetMap's, the search Photon's and the routes FOSSGIS's. They see your internet address and what you look at, search for or plan. Coordinates and saved places ask nobody, apart from the map picture.</p>"""),
    _screen("certsign", "Sign with a Certificate", """
    <p class="intro">Signs an app with a certificate you have, instead of your Apple ID. altpair deletes the certificate and its password afterwards.</p>
    <div class="group">
      <button class="row link" data-file="cs-ipa"><span class="grow name" id="cs-ipa">Choose the App (.ipa)</span></button>
      <button class="row link" data-file="p12"><span class="grow name" id="cs-p12">Choose the Certificate (.p12)</span></button>
      <button class="row link" data-file="profile"><span class="grow name" id="cs-profile">Choose the Profile (.mobileprovision)</span></button>
      <div class="row"><input class="field" id="cs-password" type="password" placeholder="The certificate's password" autocomplete="off" aria-label="The certificate's password"></div>
    </div>
    <div style="height:20px"></div>
    <button class="btn primary" id="cs-go">Sign and Install</button>
    <div class="group"><button class="row" data-go="customize"><span class="grow name">Customize</span><span class="value" data-custom></span>""" + _CHEV + """</button></div>"""),
    _screen("sources", "Sources", """
    <div class="group" id="so-list"></div>
    <div class="group"><button class="row" data-go="news"><span class="grow name">News</span>""" + _CHEV + """</button></div>
    <div class="group"><div class="row"><input class="field" id="so-link" type="url" inputmode="url" placeholder="https://example.com/apps.json" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Source link"></div>
      <button class="row center link" id="so-add">Add Source</button><button class="row center link" data-file="source"><span id="so-file">Add .json File</span></button></div>
    <div id="so-suggest"></div>
    <p class="err" id="so-error"></p>
    <p class="foot">Sources in AltStore's format work. Only add ones you trust.</p>"""),
    _screen("source", "Apps", """
    <div class="group"><div class="row"><input class="field" id="sr-words" type="search" placeholder="Search" autocapitalize="none" autocorrect="off" aria-label="Search"></div></div>
    <div class="group"><button class="row center link" id="so-select">Select</button><button class="row center link" id="so-many" hidden>Install</button></div>
    <div class="group" id="sr-list"></div>
    <p class="foot" id="sr-more" hidden>There are more. Search to find them.</p>
    <div class="group" id="sr-remove-box"><button class="row center danger" id="sr-remove">Remove This Source</button></div>"""),
    _screen("crashes", "Crash Reports", """
    <p class="intro">Which apps crashed, and why.</p>
    <div class="group" id="cr-list"></div>
    <p class="err" id="cr-error"></p>
    <div class="group"><button class="row center link" data-action="crash.list">Look Again</button><button class="row center danger" data-run="crash.delete" data-with='{"file": ""}' data-ask="Delete these reports?">Delete All</button></div>"""),
    _screen("crash", "Crash", """
    <div class="group"><div class="row tall"><div class="grow"><span class="name wrap" id="ci-title"></span><span class="sub wrap" id="ci-advice"></span></div></div>
      <div class="row"><span class="grow name">Error</span><span class="value" id="ci-error"></span></div></div>
    <div class="group"><button class="row center link" id="ci-copy">Copy Report</button><button class="row center danger" id="ci-delete">Delete</button></div>
    <p class="head">Report</p>
    <div class="group"><pre class="report" id="ci-text" data-keep></pre></div>"""),
    _screen("portal", "Developer Portal", """
    <p class="head">App IDs</p><div class="group" id="po-ids"></div>
    <div class="group"><button class="row link" data-edit="appid.add">Register an App ID</button></div>
    <p class="foot">A free Apple ID can make 10 a week. Each ends after 7 days.</p>
    <p class="head">Devices</p><div class="group" id="po-devices"></div>
    <div class="group"><button class="row link" data-edit="device.add">Register a device</button></div>
    <p class="foot">Apps signed with this team only open on these devices.</p>
    <p class="head">App groups</p><div class="group" id="po-groups"></div>
    <div class="group"><button class="row link" data-edit="group.add">Add an app group</button></div>
    <p class="foot">Apps and their extensions share data through these. altpair makes them when an app needs one.</p>
    <div class="group"><button class="row" data-go="profiles"><span class="grow name">Profiles on This iPhone</span>""" + _CHEV + """</button>
      <button class="row" data-go="certs"><span class="grow name">Certificates</span>""" + _CHEV + """</button></div>"""),
    _screen("portal-item", "Developer Portal", """
    <div class="group"><div class="row tall"><div class="grow"><span class="name wrap" id="pi-name" data-keep></span><span class="sub wrap" id="pi-detail" data-keep></span></div></div></div>
    <div id="pi-appid"><div class="group"><button class="row link" id="pi-profile">Download Profile</button></div>
      <p class="head">App groups</p><div class="group" id="pi-groups"></div>
      <div class="group"><button class="row center link" id="pi-save">Save</button></div></div>
    <div class="group" id="pi-change"><button class="row link" id="pi-rename">Rename</button></div>
    <div class="group"><button class="row center danger" id="pi-delete">Delete</button></div>
    <p class="foot" id="pi-note"></p>"""),
    _screen("portal-edit", "Add", """
    <div class="group"><div class="row"><input class="field" id="pe-name" maxlength="60" placeholder="Name" autocorrect="off" aria-label="Name"></div>
      <div class="row" id="pe-id-row"><input class="field" id="pe-id" maxlength="155" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Identifier"></div></div>
    <p class="foot" id="pe-note"></p>
    <button class="btn primary" id="pe-go">Save</button>"""),
    _screen("profiles", "Profiles on This iPhone", """
    <div class="group" id="pr-list"></div>
    <p class="foot">Every app altpair signs has one here. An app without its profile doesn't open.</p>
    <div class="group"><button class="row center link" data-action="profile.list">Reload</button></div>"""),
    _screen("source-app", "App", """
    <div class="hero"><h2 id="sa-name" data-keep></h2><p id="sa-developer" data-keep></p></div>
    <button class="btn primary" id="sa-install"></button>
    <p class="foot" id="sa-needs" style="text-align:center"></p>
    <div id="sa-shots" class="shots" data-keep></div>
    <div id="sa-new-box"><p class="head">What's New</p><div class="group"><div class="row tall"><span class="name wrap text" id="sa-new" data-keep></span></div></div></div>
    <div id="sa-about-box"><p class="head">About</p><div class="group"><div class="row tall"><span class="name wrap text" id="sa-about" data-keep></span></div></div></div>
    <p class="head">Versions</p><div class="group" id="sa-versions"></div>""", large=False),
    _screen("anisette", "Anisette", """
    <div class="group"><div class="row"><span class="grow name">Server</span><select class="lang" id="an-server" aria-label="Server"></select></div>
      <div class="row" id="an-custom" hidden><input class="field" id="an-url" type="url" inputmode="url" placeholder="https://…" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Server"></div>
      <div class="row" id="an-address"><span class="grow name">Address</span><span class="value" id="an-address-value" data-keep></span></div></div>
    <div class="group"><button class="row" data-go="anisette-status"><span class="grow name">Server Status</span>""" + _CHEV + """</button>
      <button class="row" data-go="client-config"><span class="grow name">Client Config</span>""" + _CHEV + """</button></div>
    <div class="group"><button class="row center danger" id="an-reset">Reset Anisette Data</button></div>
    <p class="foot">Apple needs this to sign in. The server never sees your password. Reset if sign-in keeps failing. That signs you out, so Apple asks for a code again.</p>"""),
    _screen("anisette-status", "Server Status", """
    <div class="group" id="as-servers"></div>
    <p class="foot">Tap a server and altpair only signs in through that one. A server that answers can still be refused by Apple. Automatic starts with the one that worked last and goes on to the others.</p>
    <div class="group"><button class="row center link" id="an-auto">Use Automatic</button><button class="row center link" data-action="anisette.check">Refresh</button></div>"""),
    _screen("client-config", "Client Config", """
    <div class="group"><button class="row link" id="cc-ask">Use the Server's</button><button class="row link" data-file="config"><span class="grow name" id="cc-import">Import</span></button><button class="row link" id="cc-export">Export</button></div>
    <p class="foot">What altpair tells Apple about the device it signs in from. Leave a field empty for altpair's own value. Apple may refuse the sign-in with other values. SideStore can read the same file.</p>
    <div class="group">""" + "".join(
        '<div class="row tall"><div class="grow"><span class="name">%s</span><input class="field" id="cc-%s" '
        'data-config="%s" maxlength="400" placeholder="%s" autocapitalize="none" autocorrect="off" spellcheck="false" '
        'aria-label="%s" style="width:100%%;height:28px;font:13px ui-monospace,Menlo,monospace"></div></div>'
        % (title, key, key, header, title) for title, key, header in (
            ("Client info", "clientInfo", "X-Mme-Client-Info"), ("User agent", "userAgent", "User-Agent"),
            ("Device ID", "customDeviceID", "X-Mme-Device-Id"), ("Local user ID", "customLocalUserID", "X-Apple-I-MD-LU"),
            ("Serial number", "customSerialNumber", "X-Apple-I-SRL-NO"),
            ("Routing info", "customRoutingInfo", "X-Apple-I-MD-RINFO"), ("Locale", "customLocale", "X-Apple-Locale"),
            ("Time zone", "customTimeZone", "X-Apple-I-TimeZone"),
            ("Xcode version", "customXcodeVersion", "X-Xcode-Version"))) + """</div>
    <div class="group"><button class="row center link" id="cc-save">Save</button><button class="row center danger" id="cc-reset">Reset</button></div>"""),
    page_more.screens(_screen),
    _screen("history", "History", """
    <div class="group" id="hi-list"></div>
    <div class="group"><button class="row center danger" data-action="history.clear">Clear History</button></div>"""),
))

SCRIPT = page_more.SCRIPT + r"""
  // Customize, files, and the lists altpair gets when a screen asks for them.
  const NOTHING = () => ({name:"", identifier:"", icon:"", tweaks:[], remove_extensions:false, main_profile:true, increased_memory:false, changes:{}});
  let customIpa = null;
  function resetCustom() {
    custom = NOTHING(); customIpa = null; iconName = "";
    $("cu-name").value = $("cu-id").value = $("cu-schemes").value = "";
    document.querySelectorAll("[data-cht], [data-chs]").forEach(e => { e.value = ""; });
  }
  function change(key, value) { if (value && (!Array.isArray(value) || value.length)) custom.changes[key] = value; else delete custom.changes[key]; renderCustom(); }
  function flip(key, item) { const l = custom.changes[key] || []; change(key, l.includes(item) ? l.filter(x => x !== item) : l.concat([item])); }
  let custom = NOTHING(), iconName = "", lists = {}, listTimes = "", certFiles = {}, openSource = "", foundTimer = null;
  const LOADS = {"anisette-status":["anisette.check"], certs:["cert.list"], sources:["source.list"], jit:["jit.list"], "device-apps":["apps.device"], "pairing-apps":["apps.device"], "this-iphone":["device.info"], news:["news.list"], health:["health.check"], connection:["connection.details"], help:["help.show"], ipas:["ipa.list"], logs:["log.show"], location:["location.show"], other:["other.list"], crashes:["crash.list"], portal:["appid.list","device.list","group.list"], profiles:["profile.list"], history:["history.list"], apps:["source.list"]};
  // Client Config: nothing is used until Save.
  let draft = {}, wantServer = false;
  const trimmed = c => JSON.stringify(Object.keys(c).filter(k => c[k].trim()).sort().map(k => [k, c[k].trim()]));
  const changed = () => trimmed(draft) !== trimmed(state.client_config || {});
  function fillConfig(values) {
    draft = Object.assign({}, values);
    document.querySelectorAll("[data-config]").forEach(e => { e.value = draft[e.dataset.config] || ""; });
  }
  function renderAnisette() {
    const a = state.anisette, known = a.servers.find(s => s.address === a.server);
    const custom = a.server !== "auto" && !known;
    setText("set-anisette", a.server === "auto" ? "Automatic" : known ? known.name : "Custom");
    setHTML("an-server", '<option value="auto">Automatic</option>' + a.servers.map(s => '<option data-keep value="' + esc(s.address) + '">' + esc(s.name) + '</option>').join("") + '<option value="custom">Custom…</option>');
    const select = $("an-server"), url = $("an-url");
    if (document.activeElement !== select && !select.dataset.own) select.value = custom ? "custom" : a.server;
    $("an-custom").hidden = select.value !== "custom";
    if (custom && document.activeElement !== url) url.value = a.server;
    $("an-address").hidden = select.value === "custom" || !known;
    setText("an-address-value", known ? known.address.replace("https://", "") : "");
    $("cc-save").disabled = !changed(); $("cc-export").disabled = changed();
    $("cc-reset").disabled = !changed() && trimmed(state.client_config || {}) === "[]";
    const l = lists["anisette-status"] || {loading:true};
    setHTML("as-servers", l.items ? l.items.map(s => '<button class="row tall" data-server="' + esc(s.address) + '"><div class="grow"><span class="name" data-keep>' + esc(s.name) + '</span><span class="sub" data-keep>' + esc(s.address.replace("https://", "")) + '</span></div><span class="value" style="color:var(--' + (l.loading ? "dim" : s.ms == null ? "bad" : "ok") + ')">' + (s.ms == null ? "No answer" : s.ms + " ms") + '</span>' + (a.server === s.address ? CHECK : "") + '</button>').join("") : note(l.error || "Loading"));
    $("an-auto").disabled = a.server === "auto";
    const got = lists["server-config"];
    if (wantServer && got && !got.loading) {
      wantServer = false;
      if (got.error || !got.items) toast(got.error || "No anisette server answered.");
      else { fillConfig(Object.assign({}, draft, {clientInfo:got.items.clientInfo, userAgent:got.items.userAgent})); toast("From " + got.items.host + ". Tap Save to use it."); renderAnisette(); }
    }
  }
  document.querySelectorAll("[data-config]").forEach(e => e.addEventListener("input", () => { draft[e.dataset.config] = e.value; renderAnisette(); }));
  const useServer = server => post({action:"anisette.server", server}).then(refresh, e => toast(e.message));
  $("an-server").addEventListener("change", e => {
    const v = e.target.value;
    e.target.dataset.own = v === "custom" ? "1" : "";
    if (v !== "custom") { e.target.blur(); useServer(v); }
    else { renderAnisette(); $("an-url").focus(); }
  });
  $("an-url").addEventListener("change", e => { const v = e.target.value.trim(); if (v) { $("an-server").dataset.own = ""; useServer(v); } });
  const changes = () => [custom.name, custom.identifier, custom.icon, custom.tweaks.length, custom.remove_extensions, !custom.main_profile, custom.increased_memory].filter(Boolean).length + Object.keys(custom.changes).length;
  const note = (text, cls) => '<div class="row tall"><div class="grow"><span class="name wrap dim ' + (cls || "") + '">' + esc(text) + '</span></div></div>';
  function rows(id, name, draw, empty) {
    const l = lists[name] || {loading:true};
    if (l.items && l.items.length) setHTML(id, l.items.map(draw).join(""));
    else setHTML(id, note(l.error ? l.error : l.loading || !l.items ? "Loading" : empty));
  }
  function renderCustom() {
    $("cu-noext").setAttribute("aria-checked", String(custom.remove_extensions));
    $("cu-ownids").setAttribute("aria-checked", String(!custom.main_profile));
    $("cu-memory").setAttribute("aria-checked", String(custom.increased_memory));
    setText("cu-icon", custom.icon ? iconName : "Choose a Picture"); $("cu-icon-clear").hidden = !custom.icon;
    setHTML("cu-tweaks", custom.tweaks.map((t, i) => '<div class="row"><span class="grow name" data-keep>' + esc(t[1]) + '</span><button class="danger" style="min-height:44px" data-untweak="' + i + '">Remove</button></div>').join(""));
    const ch = custom.changes;
    document.querySelectorAll("[data-ch]").forEach(e => e.setAttribute("aria-checked", String(!!ch[e.dataset.ch])));
    const l = lists.contents || {}, inside = customIpa && l.items && l.items.file === customIpa.file ? l.items : null;
    setText("cu-ipa", customIpa ? customIpa.name : "Choose an IPA File");
    $("cu-files").hidden = $("cu-libraries").hidden = !inside; $("cu-install").hidden = !customIpa;
    setText("cu-files-n", ch.remove_files ? String(ch.remove_files.length) : ""); setText("cu-libraries-n", ch.drop_libraries ? String(ch.drop_libraries.length) : "");
    setText("cu-encrypted", inside && inside.encrypted ? "This IPA is still encrypted by the App Store, so the app won't open after signing. Use a decrypted one." : customIpa && l.error || "");
    const was = (e, text) => { if (e.placeholder !== text) e.placeholder = text; };
    $("cu-tweak-how").hidden = !custom.tweaks.length; $("cu-export").hidden = !customIpa;
    setHTML("cu-info", Object.entries(ch.info_set || {}).map(([k, v]) => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(k) + '</span><span class="sub" data-keep>' + esc(typeof v === "string" ? v : JSON.stringify(v)) + '</span></div><button class="danger" style="min-height:44px" data-uninfo="' + esc(k) + '">Undo</button></div>').concat((ch.info_remove || []).map(k => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(k) + '</span><span class="sub">Removed</span></div><button class="danger" style="min-height:44px" data-uninfo="' + esc(k) + '">Undo</button></div>')).join(""));
    was($("cu-name"), inside ? inside.name : tr("The app's own name")); was($("cu-id"), inside ? inside.bundle_id : "com.example.app");
    document.querySelectorAll("[data-cht]").forEach(e => was(e, inside ? inside[e.dataset.cht] : ""));
    const picks = (id, key, items) => setHTML(id, items.length ? items.map(x => '<button class="row" data-flip="' + key + '" data-item="' + esc(x) + '"><span class="grow name wrap" data-keep>' + esc(x) + '</span>' + ((ch[key] || []).includes(x) ? CHECK : "") + '</button>').join("") : note("Nothing found"));
    picks("pf-list", "remove_files", inside ? inside.files : []); picks("pl-list", "drop_libraries", inside ? inside.libraries : []);
    const given = ch.entitlements ? Object.keys(ch.entitlements).length : 0;
    setText("cu-entitlements", given ? given + " entitlements" : "Import Entitlements"); $("cu-entitlements-clear").hidden = !given;
    const n = changes(), text = n ? tr(n === 1 ? "1 change" : n + " changes") : "";
    document.querySelectorAll("[data-custom]").forEach(e => { if (e.textContent !== text) e.textContent = text; });
  }
  const SUGGESTED = __SUGGESTED__;
  const SCRIPTS = [["", "Automatic"], ["universal", "Universal"], ["legacy", "Legacy"], ["geode", "Geode"], ["macios", "maciOS"], ["detach", "Attach Only"]];
  function renderJit() {
    const on = state && state.jit || [], l = lists.jit || {loading:true}, got = l.items || {apps:[], contained:[]};
    setHTML("jit-active", on.map(a => '<div class="group"><div class="row tall"><span class="state wait"></span><div class="grow"><span class="name">' + esc("JIT for " + a.name) + '</span><span class="sub">' + esc("Script: " + a.script) + '</span></div><button class="danger" style="min-height:44px" data-jitstop="' + esc(a.bundle_id) + '">Stop</button></div></div>').join(""));
    const apps = got.apps.filter(a => a.debuggable);
    if (!document.activeElement || !document.activeElement.dataset.script) setHTML("jit-apps", apps.length ? apps.map(a => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub" data-keep>' + esc(a.bundle_id) + '</span></div><select class="lang" data-script="' + esc(a.bundle_id) + '" aria-label="Script">' + SCRIPTS.concat((got.scripts || []).map(s => [s.id, s.name])).map(([k, n]) => '<option value="' + k + '"' + (k === a.script ? " selected" : "") + '>' + n + '</option>').join("") + '</select><button class="link" style="min-height:44px;padding-left:8px" data-jit="' + esc(a.bundle_id) + '" data-folder="">JIT</button></div>').join("")
      : note(l.error || (l.items ? "No apps that can use JIT. Apps altpair installs can." : "Reading installed apps…")));
    const named = i => (got.apps.find(a => a.bundle_id === i) || (state && state.apps || []).find(a => a.bundle_id === i) || {name:i}).name;
    const pinned = state ? state.options.jit_pinned : [], recent = state ? state.options.jit_recent.filter(i => !pinned.includes(i)).slice(0, 4) : [];
    const quick = (i, on) => '<div class="row"><span class="grow name" data-keep>' + esc(named(i)) + '</span>' + runs("jit.pin", {bundle_id:i, on:!on}, on ? "Unpin" : "Pin") + '<button class="link" style="min-height:44px;padding-left:8px" data-jit="' + esc(i) + '" data-folder="">JIT</button></div>';
    setHTML("jit-quick", (pinned.length ? '<p class="head">Pinned</p><div class="group">' + pinned.map(i => quick(i, true)).join("") + '</div>' : "") + (recent.length ? '<p class="head">Recent</p><div class="group">' + recent.map(i => quick(i, false)).join("") + '<button class="row center" data-run="jit.forget">Clear Recent</button></div>' : ""));
    setHTML("jit-scripts", (got.scripts || []).map(s => '<div class="row"><span class="grow name" data-keep>' + esc(s.name) + '</span>' + runs("jit.remove-script", {script:s.id}, "Delete", "danger") + '</div>').join(""));
    $("jit-inside").hidden = !got.contained.length && !got.failed;
    setHTML("jit-contained", (got.failed ? note("altpair couldn't read the apps in LiveContainer.") : "") + got.contained.map(a => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub">Opens in LiveContainer with JIT.</span></div><button class="link" style="min-height:44px" data-jit="' + esc(a.host) + '" data-folder="' + esc(a.folder) + '">JIT</button></div>').join(""));
  }
  // Developer Portal: one App ID, device or app group, and the form that adds or renames one.
  let portalItem = null, portalEdit = null, groupPicks = null;
  const EDITS = {
    "appid.add": ["Register an App ID", "com.example.app", "identifier", "altpair registers the ones it needs by itself. With a free Apple ID, this uses one of 10 for a week."],
    "device.add": ["Register a device", "UDID", "udid", "It takes up one of the team's places for the year."],
    "group.add": ["Add an app group", "group.com.example.app", "identifier", ""],
    "device.rename": ["Rename", "", "", ""], "group.rename": ["Rename", "", "", ""]};
  function openEdit(action, name) {
    const e = EDITS[action]; portalEdit = action;
    setText("portal-edit-title", e[0]); setText("portal-edit-navtitle", e[0]);
    $("pe-name").value = name || ""; $("pe-id").value = ""; $("pe-id").placeholder = e[1]; $("pe-id-row").hidden = !e[2];
    setText("pe-note", e[3]); go("portal-edit");
  }
  function renderPortalItem() {
    if (!portalItem) return;
    const [kind, id] = portalItem, x = ((lists[{appid:"app-ids", device:"devices", group:"groups"}[kind]] || {}).items || []).find(i => i.id === id);
    if (!x) return;
    $("pi-name").textContent = x.name; $("pi-detail").textContent = x.identifier || x.udid;
    $("pi-appid").hidden = kind !== "appid"; $("pi-change").hidden = kind === "appid";
    $("pi-delete").disabled = !!x.used;
    setText("pi-delete", kind === "device" ? "Remove" : "Delete");
    setText("pi-note", kind === "appid" ? (x.used ? "An app altpair installed uses this App ID." : "") : kind === "group" ? "Apps that use it can't be refreshed until they're signed and installed again." : "Apple may refuse this, or keep the place taken until the team's year is over.");
    if (kind !== "appid") return;
    const l = lists["appid-groups"] || {loading:true}, got = l.items && l.items.id === id ? l.items.groups : null;
    if (got && !groupPicks && !l.loading) groupPicks = got.filter(g => g.on).map(g => g.id);
    setHTML("pi-groups", got && got.length ? got.map(g => '<button class="row tall" data-pickgroup="' + esc(g.id) + '"><div class="grow"><span class="name" data-keep>' + esc(g.name) + '</span><span class="sub" data-keep>' + esc(g.identifier) + '</span></div>' + ((groupPicks || []).includes(g.id) ? CHECK : "") + '</button>').join("") : note(l.error || (got ? "No app groups yet." : "Loading")));
    $("pi-save").disabled = !got || !groupPicks || got.every(g => g.on === groupPicks.includes(g.id));
  }
  let sourceApp = null;
  function renderSourceApp() {
    const l = lists["source-app"] || {}, a = sourceApp && l.items && l.items.bundle_id === sourceApp.id && l.items.link === sourceApp.link ? l.items : null;
    $("sa-name").textContent = a ? a.name : tr(l.error || "Loading"); $("sa-developer").textContent = a ? a.developer : "";
    $("sa-install").hidden = !a; if (!a) { ["sa-shots", "sa-versions"].forEach(i => setHTML(i, "")); $("sa-new-box").hidden = $("sa-about-box").hidden = true; setText("sa-needs", ""); return; }
    const top = a.versions.find(v => v.version === a.version);
    setText("sa-install", "Install " + a.version); $("sa-install").disabled = !top.runs;
    setText("sa-needs", top.runs ? "" : top.min_ios ? "Needs iOS " + top.min_ios + " or later." : "It doesn't run on this iOS.");
    $("sa-new-box").hidden = !a.notes; $("sa-new").textContent = a.notes; $("sa-about-box").hidden = !a.about; $("sa-about").textContent = a.about;
    setHTML("sa-shots", Array.from({length:a.shots}, (_, n) => '<img alt="" loading="lazy" src="' + esc(base + "/shot?link=" + encodeURIComponent(a.link) + "&app=" + encodeURIComponent(a.bundle_id) + "&n=" + n) + '">').join(""));
    setHTML("sa-versions", a.versions.map(v => '<div class="row tall" style="' + (v.runs ? "" : "opacity:.45") + '"><div class="grow"><span class="name" data-keep>' + esc(v.version) + '</span><span class="sub">' + esc(v.runs ? v.date : v.min_ios ? "Needs iOS " + v.min_ios + " or later." : "Up to iOS " + v.max_ios) + '</span></div>' + (v.runs ? '<button class="link" style="min-height:44px" data-version="' + esc(v.version) + '">Install</button>' : "") + '</div>').join(""));
  }
  // Another iPhone.
  let otherId = "", otherIpa = null;
  function renderOther() {
    const l = (lists.others || {}).items || [];
    if (!l.some(d => d.id === otherId)) otherId = l.length ? l[l.length - 1].id : "";
    setHTML("ot-list", l.map(d => '<div class="row tall"><button class="grow" style="min-height:44px" data-other="' + esc(d.id) + '" aria-pressed="' + (d.id === otherId) + '"><span class="name" data-keep>' + esc(d.name) + '</span><span class="sub" data-keep>' + esc(d.address) + '</span></button>' + (d.id === otherId ? CHECK : "") + '<button class="danger" style="min-height:44px;padding-left:12px" data-forgetother="' + esc(d.id) + '">Forget</button></div>').join(""));
    if (state && !$("ot-app").options.length) setHTML("ot-app", (state.catalog || []).map(a => '<option data-keep value="' + esc(a.key) + '">' + esc(a.name) + '</option>').join(""));
    setText("ot-ipa", otherIpa ? otherIpa.name : "IPA from Files…"); $("ot-app").disabled = !!otherIpa;
    $("ot-go").disabled = !otherId || !$("ot-email").value.trim() || !$("ot-password").value;
  }
  ["ot-email", "ot-password"].forEach(i => $(i).addEventListener("input", renderOther));
  // Location: a small map of 256-point squares, as OpenStreetMap cuts them.
  const map = {lat:30, lon:10, z:1, pin:null, stops:[], touches:new Map(), moved:0, shown:false};
  const px = (lat, lon, z) => { const n = 256 * 2 ** z, s = Math.sin(Math.max(-85.05, Math.min(85.05, lat)) * Math.PI / 180); return [(lon + 180) / 360 * n, (.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n]; };
  const geo = (x, y, z) => { const n = 256 * 2 ** z; return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, ((x / n * 360 - 180 + 540) % 360 + 360) % 360 - 180]; };
  const onScreen = (lat, lon) => { const b = $("lo-map"), c = px(map.lat, map.lon, map.z), p = px(lat, lon, map.z); return [p[0] - c[0] + b.clientWidth / 2, p[1] - c[1] + b.clientHeight / 2]; };
  function look(lat, lon, z) { map.lat = lat; map.lon = lon; if (z !== undefined) map.z = Math.max(1, Math.min(18, z)); drawMap(); }
  function pinAt(lat, lon, z) { map.pin = [lat, lon]; look(lat, lon, z === undefined ? Math.max(map.z, 14) : z); renderLocation(); }
  function drawMap() {
    const b = $("lo-map"), w = b.clientWidth, h = b.clientHeight; if (!w) return;
    const c = px(map.lat, map.lon, map.z), left = c[0] - w / 2, top = c[1] - h / 2, most = 2 ** map.z, want = new Map();
    for (let y = Math.max(0, Math.floor(top / 256)); y <= Math.min(most - 1, Math.floor((top + h) / 256)); y++)
      for (let x = Math.floor(left / 256); x <= Math.floor((left + w) / 256); x++) want.set(map.z + "/" + x + "/" + y, [x, y]);
    const box = $("lo-tiles");
    [...box.children].forEach(e => { if (!want.has(e.dataset.t)) e.remove(); });
    const have = new Map([...box.children].map(e => [e.dataset.t, e]));
    want.forEach(([x, y], key) => {
      let e = have.get(key);
      if (!e) { e = new Image(); e.alt = ""; e.draggable = false; e.dataset.t = key; e.src = base + "/tile?z=" + map.z + "&x=" + ((x % most) + most) % most + "&y=" + y; box.appendChild(e); }
      e.style.transform = "translate(" + Math.round(x * 256 - left) + "px," + Math.round(y * 256 - top) + "px)";
    });
    const r = (lists.route || {}).items;
    $("lo-line").innerHTML = r ? '<polyline points="' + r.points.map(p => onScreen(p[0], p[1]).map(v => v.toFixed(1)).join(",")).join(" ") + '"/>' : "";
    const now = state && state.location && state.location.on ? state.location : null, mark = (p, cls, text) => { const s = onScreen(p[0], p[1]); return '<i class="' + cls + '" style="left:' + s[0].toFixed(1) + 'px;top:' + s[1].toFixed(1) + 'px">' + (text || "") + '</i>'; };
    $("lo-pins").innerHTML = map.stops.map((p, i) => mark(p, "stop", i + 1)).join("") + (map.pin ? mark(map.pin, "pin") : "") + (now ? mark([now.lat, now.lon], "me") : "");
  }
  function fitRoute(r) {
    const a = r.points.map(p => p[0]), o = r.points.map(p => p[1]), b = $("lo-map");
    const box = [Math.min(...a), Math.max(...a), Math.min(...o), Math.max(...o)];
    let z = 17;
    for (; z > 1; z--) { const p = px(box[1], box[2], z), q = px(box[0], box[3], z); if (q[0] - p[0] < b.clientWidth * .85 && q[1] - p[1] < b.clientHeight * .85) break; }
    look((box[0] + box[1]) / 2, (box[2] + box[3]) / 2, z);
  }
  let routeShown = null;
  function renderLocation() {
    const l = state && state.location || {on:false}, r = lists.route || {}, route = r.items;
    dot("lo-dot", l.error ? "bad" : l.on ? "ok" : "");
    setText("lo-status", l.on ? "Simulating. Every app sees the pin." : l.error || "Using the real location");
    $("lo-pin").textContent = map.pin ? map.pin.map(v => v.toFixed(5)).join(", ") : ""; $("lo-pin-row").hidden = !map.pin;
    $("lo-ends-row").hidden = !l.stops_at; $("lo-ends").textContent = l.stops_at ? new Date(l.stops_at * 1000).toLocaleTimeString(language, {timeStyle:"short"}) : "";
    setText("lo-go", l.on ? "Move Here" : "Simulate"); $("lo-go").disabled = !map.pin || !state || !state.ready.pairing; $("lo-stop").hidden = !l.on;
    $("lo-save").disabled = $("lo-add").disabled = !map.pin;
    const f = lists["places-found"] || {};
    setHTML("lo-found", f.loading ? note("Loading") : f.error ? note(f.error) : f.items && !map.chosen ? (f.items.places.length ? f.items.places.map(p => '<button class="row tall" data-place="' + p.lat + "," + p.lon + '"><div class="grow"><span class="name" data-keep>' + esc(p.name) + '</span><span class="sub" data-keep>' + esc(p.detail) + '</span></div></button>').join("") : note("Nothing found")) : "");
    setHTML("lo-places", ((lists.places || {}).items || []).map(p => '<div class="row"><button class="grow name" style="min-height:44px" data-place="' + p.lat + "," + p.lon + '" data-keep>' + esc(p.name) + '</button><button class="link" style="min-height:44px;padding:0 10px" data-rename="' + esc(p.id) + '">Rename</button><button class="danger" style="min-height:44px" data-unplace="' + esc(p.id) + '">Remove</button></div>').join(""));
    const stops = (l.on ? 1 : 0) + map.stops.length;
    $("lo-stops").hidden = !map.stops.length; setText("lo-stops-n", "Stops: " + map.stops.length); $("lo-walk").disabled = $("lo-car").disabled = stops < 2 || r.loading;
    setText("lo-error", r.error || ""); $("lo-drive").hidden = !route;
    if (route) {
      $("lo-length").textContent = (route.length / 1000).toLocaleString(language, {maximumFractionDigits:1}) + " km"; $("lo-kmh").textContent = $("lo-speed").value + " km/h";
      $("lo-progress").hidden = !l.driving; $("lo-progress").firstElementChild.style.width = Math.round((l.progress || 0) * 100) + "%";
      $("lo-pause").hidden = !l.driving; setText("lo-pause", l.paused ? "Go On" : "Pause");
      if (routeShown !== r.at && $("lo-map").clientWidth) { routeShown = r.at; map.pin = route.points[0]; $("lo-speed").value = route.on_foot === false ? 50 : 5; fitRoute(route); }
    }
    $("lo-drift").setAttribute("aria-checked", String(!!l.drift));
    if (currentScreen() === "location") { if (l.on && !map.shown) { map.shown = true; look(l.lat, l.lon, 14); } else drawMap(); }
  }
  (() => {
    const box = $("lo-map"), t = map.touches;
    let start = 0;
    const apart = () => { const [a, b] = [...t.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
    box.addEventListener("pointerdown", e => { if (e.target.closest("button")) return; box.setPointerCapture(e.pointerId); t.set(e.pointerId, [e.clientX, e.clientY]); if (t.size === 1) map.moved = 0; else { map.moved = 99; start = apart(); } });
    box.addEventListener("pointermove", e => {
      const was = t.get(e.pointerId); if (!was) return;
      const dx = e.clientX - was[0], dy = e.clientY - was[1]; t.set(e.pointerId, [e.clientX, e.clientY]);
      if (t.size === 2) { const now = apart(), by = Math.round(Math.log2(now / start) * 1.5); if (by) { start = now; look(map.lat, map.lon, map.z + by); } return; }
      map.moved += Math.abs(dx) + Math.abs(dy); if (map.moved < 8) return;
      const c = px(map.lat, map.lon, map.z); look(...geo(c[0] - dx, c[1] - dy, map.z));
    });
    const up = e => {
      if (!t.delete(e.pointerId) || e.type === "pointercancel" || map.moved >= 8 || t.size) return;
      const r = box.getBoundingClientRect(), c = px(map.lat, map.lon, map.z);
      map.pin = geo(c[0] + e.clientX - r.left - r.width / 2, c[1] + e.clientY - r.top - r.height / 2, map.z); drawMap(); renderLocation();
    };
    box.addEventListener("pointerup", up); box.addEventListener("pointercancel", up);
    box.addEventListener("wheel", e => { e.preventDefault(); if (Math.abs(e.deltaY) > 20) look(map.lat, map.lon, map.z + (e.deltaY < 0 ? 1 : -1)); }, {passive:false});
    window.addEventListener("resize", drawMap);
  })();
  $("lo-speed").addEventListener("input", renderLocation);
  $("lo-after").addEventListener("change", e => post({action:"location.stop-after", minutes:+e.target.value}).then(refresh, x => toast(x.message)));
  $("lo-words").addEventListener("keydown", e => { if (e.key === "Enter") { e.target.blur(); $("lo-search").click(); } });
  async function locationClick(el) {
    const d = el.dataset, send = (action, more) => post(Object.assign({action}, more));
    if (d.place) { map.chosen = true; const [a, b] = d.place.split(",").map(Number); pinAt(a, b); $("location").scrollTop = 0; return true; }
    if (d.unplace) { await send("place.remove", {id:d.unplace}); return true; }
    if (d.rename) { const name = $("lo-name").value.trim(); if (!name) { toast("Type the new name in the field below, then tap Rename."); return true; } await send("place.rename", {id:d.rename, name}); $("lo-name").value = ""; return true; }
    switch (el.id) {
      case "lo-in": look(map.lat, map.lon, map.z + 1); return true;
      case "lo-out": look(map.lat, map.lon, map.z - 1); return true;
      case "lo-go": map.shown = true; await send("location.simulate", {lat:map.pin[0], lon:map.pin[1]}); return true;
      case "lo-stop": map.shown = false; $("lo-after").value = "0"; await send("location.stop"); return true;
      case "lo-search": { const words = $("lo-words").value.trim(); if (words) { map.chosen = false; await send("location.search", {words}); } return true; }
      case "lo-coords-go": {
        const n = $("lo-coords").value.trim().split(/[\s,;]+/).map(Number);
        if (n.length !== 2 || n.some(isNaN) || Math.abs(n[0]) > 90 || Math.abs(n[1]) > 180) toast("Type a latitude and a longitude, like 45.4642, 9.1900."); else pinAt(n[0], n[1]);
        return true;
      }
      case "lo-save": await send("place.save", {name:$("lo-name").value.trim(), lat:map.pin[0], lon:map.pin[1]}); $("lo-name").value = ""; return true;
      case "lo-add": if (map.stops.length < 20) map.stops.push(map.pin); renderLocation(); return true;
      case "lo-less": map.stops.pop(); renderLocation(); return true;
      case "lo-walk": case "lo-car": await send("location.plan", {stops:(state.location.on ? [[state.location.lat, state.location.lon]] : []).concat(map.stops), on_foot:el.id === "lo-walk"}); return true;
      case "lo-play": map.shown = true; await send("location.drive", {speed:+$("lo-speed").value, end:$("lo-end").value}); return true;
      case "lo-pause": await send("location.pause", {on:!state.location.paused}); return true;
      case "lo-drift": await send("location.drift", {on:!state.location.drift}); return true;
    }
    return false;
  }
  function renderLists() {
    const so = lists.sources || {}, found = so.items || {sources:[], updates:{}};
    setHTML("so-list", found.sources.length ? '<button class="row" data-source=""><span class="grow name">All Apps</span>' + CHEV + '</button>' + found.sources.map(x =>
      '<button class="row tall" data-source="' + esc(x.link) + '"><div class="grow"><span class="name" data-keep>' + esc(x.name) + '</span><span class="sub"' + (x.error ? ' style="color:var(--bad)"' : "") + '>' + esc(x.error || x.count + " apps") + '</span></div>' + CHEV + '</button>').join("")
      : note(so.loading ? "Loading" : "No sources yet"));
    setText("so-error", so.error || "");
    const have = new Set(found.sources.map(x => x.link.replace(/\/$/, "").toLowerCase())), more = SUGGESTED.filter(s => !have.has(s[1].toLowerCase()));
    setHTML("so-suggest", more.length ? '<div class="group" style="margin-top:12px">' + more.map(s => '<button class="row link" data-suggest="' + esc(s[1]) + '"><span data-keep>+ ' + esc(s[0]) + '</span></button>').join("") + '</div>' : "");
    setText("so-select", selecting ? "Cancel" : "Select"); $("so-many").hidden = !selecting || !selecting.length; if (selecting) setText("so-many", selecting.length === 1 ? "Install 1 App" : "Install " + selecting.length + " Apps");
    const sr = lists.found || {}, apps = sr.items && sr.items.link === openSource ? sr.items : null;
    setHTML("sr-list", apps && apps.apps.length ? apps.apps.map(a => selecting ? '<button class="row tall" data-pickapp="' + esc(a.bundle_id) + '" data-link="' + esc(a.link) + '"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub" data-keep>' + esc([a.developer, a.version].filter(Boolean).join(" · ")) + '</span></div>' + (selecting.some(x => x[0] === a.link && x[1] === a.bundle_id) ? CHECK : "") + '</button>' :
      '<div class="row tall"><button class="grow" data-openapp="' + esc(a.bundle_id) + '" data-link="' + esc(a.link) + '" style="min-height:44px"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub" data-keep>' + esc([a.developer, a.version].filter(Boolean).join(" · ")) + '</span></button><button class="link" style="min-height:44px;padding-left:10px" data-srcapp="' + esc(a.bundle_id) + '" data-link="' + esc(a.link) + '" data-name="' + esc(a.name) + '">Install</button></div>').join("")
      : note(apps ? "Nothing found" : "Loading"));
    $("sr-more").hidden = !(apps && apps.more); $("sr-remove-box").hidden = !openSource;
    const cr = lists.crashes || {};
    rows("cr-list", "crashes", c => { const d = c.date.match(/(\d+)-(\d+)-(\d+)-(\d\d)(\d\d)/); const when = d ? new Date(+d[1], d[2] - 1, +d[3], +d[4], +d[5]).toLocaleString(language, {dateStyle:"medium", timeStyle:"short"}) : c.date;
      return '<button class="row tall" data-crash="' + esc(c.file) + '"><div class="grow"><span class="name" data-keep>' + esc(c.app) + '</span><span class="sub" data-keep>' + esc(when) + '</span></div>' + CHEV + '</button>'; }, "No crashes. iOS deletes old reports by itself.");
    setText("cr-error", cr.items ? cr.error || "" : "");
    const ci = lists.crash || {}, c = ci.loading ? null : ci.items;
    setText("ci-title", c ? c.title : ci.error || "Loading"); setText("ci-advice", c ? c.advice : ""); setText("ci-error", c ? c.error : "");
    if ($("ci-text").textContent !== (c ? c.text : "")) $("ci-text").textContent = c ? c.text : "";
    renderPortalItem(); renderSourceApp();
    rows("pr-list", "profiles", p => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(p.bundle_id || p.name) + '</span><span class="sub">' + esc(daysLeft(p.expires)) + '</span></div><button class="link" style="min-height:44px;padding:0 10px" data-profile="' + esc(p.uuid) + '" data-do="save">Save</button><button class="danger" style="min-height:44px" data-profile="' + esc(p.uuid) + '" data-do="remove">Delete</button></div>', "There are no profiles on this iPhone.");
    const item = (kind, x, sub) => '<button class="grow" style="min-height:44px" data-portal="' + kind + '" data-id="' + esc(x.id) + '"><span class="name" data-keep>' + esc(x.name || x.identifier || x.udid) + '</span>' + sub + '</button>';
    rows("po-ids", "app-ids", a => '<div class="row tall">' + item("appid", a, '<span class="sub">' + esc(daysLeft(a.expires) || a.identifier) + '</span>') + (a.used ? '<span class="dim">In use</span>' : '<button class="danger" style="min-height:44px" data-appid="' + esc(a.id) + '">Delete</button>') + '</div>', "No App IDs yet.");
    rows("po-devices", "devices", d => '<div class="row tall">' + item("device", d, '<span class="sub" data-keep>' + esc(d.udid) + '</span>') + CHEV + '</div>', "No devices yet.");
    rows("po-groups", "groups", g => '<div class="row tall">' + item("group", g, '<span class="sub" data-keep>' + esc(g.identifier) + '</span>') + CHEV + '</div>', "No app groups yet.");
    rows("hi-list", "history", h => '<div class="row tall"><span class="state ' + (h.ok ? "ok" : "bad") + '"></span><div class="grow"><span class="name" data-keep>' + esc(h.name) + '</span><span class="sub wrap">' + esc(h.text) + '</span><span class="sub" data-keep>' + esc(new Date(h.at * 1000).toLocaleString(language, {dateStyle:"medium", timeStyle:"short"})) + '</span></div>' + (h.again && h.again.length ? runs("history.again", {at:h.at}, "Install Again") : "") + '</div>', "Nothing yet.");
    renderMore();
  }
  const updateOf = id => { const so = lists.sources && lists.sources.items; return so && so.updates[id] || ""; };
  async function loadLists() {
    const now = JSON.stringify(state.lists || {});
    if (now === listTimes) return;
    try {
      const r = await fetch(base + "/lists", {headers:headers(), cache:"no-store"});
      if (r.ok) { lists = await r.json(); listTimes = now; renderLists(); renderApps(); renderAnisette(); renderJit(); renderCustom(); renderLocation(); renderOther(); renderMore(); }
    } catch (_) {}
  }
  const search = () => post({action:"source.search", link:openSource, words:$("sr-words").value.trim().slice(0, 100)});
  // No list of endings: iOS greys out files it has no type for, such as .ipa.
  const UPLOADS = {source:"source", script:"script", preset:"preset", settings:"settings", "ot-ipa":"ipa", route:"route", ipa:"ipa", "cu-ipa":"ipa", entitlements:"entitlements", tweak:"tweak", icon:"icon", "cs-ipa":"ipa", p12:"p12", profile:"profile", restore:"backup", config:"config", "cert-import":"p12", pairing:"pairing"};
  const LABELS = {source:"so-file", script:"jit-import", preset:"cu-preset", settings:"sb-restore", "ot-ipa":"ot-ipa", route:"lo-route", ipa:"file-ipa", "cu-ipa":"cu-ipa", entitlements:"cu-entitlements", tweak:"cu-tweak", icon:"cu-icon", "cs-ipa":"cs-ipa", p12:"cs-p12", profile:"cs-profile", restore:"as-restore", config:"cc-import", "cert-import":"cert-import", pairing:"pair-import"};
  function pickFile(what) {
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = () => { if (input.files[0]) send(what, input.files[0]); };
    input.click();
  }
  function send(what, file) {
    const label = $(LABELS[what]), before = label.textContent, r = new XMLHttpRequest();
    r.open("POST", base + "/upload/" + UPLOADS[what] + "/" + encodeURIComponent(file.name));
    r.setRequestHeader("X-AltPair-Token", token);
    r.upload.onprogress = e => { if (e.lengthComputable) label.textContent = Math.floor(e.loaded * 100 / e.total) + "%"; };
    r.onerror = () => { label.textContent = before; toast("That file couldn't be read."); };
    r.onload = () => {
      label.textContent = before;
      if (r.status !== 200) { toast(r.responseText || "That file can't be used."); return; }
      arrived(what, JSON.parse(r.responseText), file.name).catch(e => toast(e.message));
    };
    r.send(file);
  }
  let certUpload = "";
  function certChosen(file, name) {
    certUpload = file; $("cert-password").value = "";
    $("cert-password-row").hidden = $("cert-import-go").hidden = !file;
    setText("cert-import", name || "Import Certificate or Key");
  }
  async function arrived(what, got, name) {
    const file = got.file;
    if (what === "route") refresh();
    else if (what === "source") { await post({action:"source.list"}); refresh(); }
    else if (what === "script") { await post({action:"jit.list"}); refresh(); }
    else if (what === "preset") { custom.changes = Object.assign({}, custom.changes, got.changes); document.querySelectorAll("[data-chs]").forEach(e => { e.value = custom.changes[e.dataset.chs] || ""; }); $("cu-schemes").value = (custom.changes.add_url_schemes || []).join(" "); }
    else if (what === "settings") { if (confirm(tr("Restore this backup?"))) { await post({action:"backup.restore", file}); refresh(); } }
    else if (what === "ot-ipa") { otherIpa = {file, name:name.slice(0, 200)}; renderOther(); }
    else if (what === "config") { fillConfig(got.config); renderAnisette(); toast("Tap Save to use it."); }
    else if (what === "cert-import") certChosen(file, name);
    else if (what === "pairing") {
      if (state.ready.pairing && !confirm(tr("Use this pairing file?"))) return;
      await post({action:"pairing.import", file}); refresh();
    }
    else if (what === "ipa") { await post({action:"app.install-upload", file, name:name.slice(0, 200), options:chosen()}); refresh(); }
    else if (what === "cu-ipa") { customIpa = {file, name:name.slice(0, 200)}; change("remove_files"); change("drop_libraries"); await post({action:"ipa.inspect", file}); refresh(); }
    else if (what === "entitlements") change("entitlements", got.entitlements);
    else if (what === "tweak") custom.tweaks.push([file, name.slice(0, 200)]);
    else if (what === "icon") { custom.icon = file; iconName = name; }
    else if (what === "restore") { if (confirm(tr("Put this backup into " + sheetApp.name + "? It replaces the files it has."))) { await post({action:"app.restore", bundle_id:sheetApp.bundle_id, file}); refresh(); } }
    else { certFiles[what] = [file, name]; $(LABELS[what]).textContent = name; }
    renderCustom();
  }
  const chosen = () => Object.assign({}, custom);
  async function toolClick(el) {
    const d = el.dataset;
    if (d.file) { pickFile(d.file); return true; }
    if (await moreClick(el)) return true;
    if (el.closest("#location") && await locationClick(el)) return true;
    if (d.ch) { change(d.ch, !custom.changes[d.ch]); return true; }
    if (d.flip) { flip(d.flip, d.item); return true; }
    if (d.jit) { await post({action:"jit.open", bundle_id:d.jit, folder:d.folder}); return true; }
    if (d.jitstop) { await post({action:"jit.stop", bundle_id:d.jitstop}); return true; }
    if (d.other) { otherId = d.other; renderOther(); return true; }
    if (d.forgetother) { await post({action:"other.forget", id:d.forgetother}); return true; }
    if (d.untweak) { custom.tweaks.splice(+d.untweak, 1); renderCustom(); return true; }
    if (d.source !== undefined) {
      openSource = d.source; $("sr-words").value = "";
      const x = ((lists.sources || {}).items || {sources:[]}).sources.find(s => s.link === openSource), title = x ? x.name : tr("All Apps");
      $("source-title").textContent = $("source-navtitle").textContent = title; go("source"); await search(); return true;
    }
    if (d.srcapp) { if (confirm(tr("Install " + d.name + "?"))) await post({action:"app.install-source", link:d.link, bundle_id:d.srcapp, version:"", options:chosen()}); return true; }
    if (d.openapp) { sourceApp = {id:d.openapp, link:d.link}; renderSourceApp(); go("source-app"); await post({action:"source.app", link:d.link, bundle_id:d.openapp}); return true; }
    if (d.version || el.id === "sa-install") {
      const a = lists["source-app"].items, version = d.version || a.version;
      if (version !== a.version && !confirm(tr("Install an older version?") + " " + tr("An older version may not open your data from a newer one."))) return true;
      await post({action:"app.install-source", link:a.link, bundle_id:a.bundle_id, version, options:chosen()}); return true;
    }
    if (d.edit) { openEdit(d.edit); return true; }
    if (d.portal) {
      portalItem = [d.portal, d.id]; groupPicks = null; renderPortalItem(); go("portal-item");
      if (d.portal === "appid") await post({action:"appid.groups", id:d.id});
      return true;
    }
    if (d.pickgroup) { if (groupPicks) { groupPicks = groupPicks.includes(d.pickgroup) ? groupPicks.filter(g => g !== d.pickgroup) : groupPicks.concat([d.pickgroup]); renderPortalItem(); } return true; }
    if (d.profile) {
      if (d.do === "remove" && !confirm(tr("Delete this profile?") + " " + tr("Its app stops opening until it's refreshed. Its data stays."))) return true;
      await post({action:"profile." + d.do, uuid:d.profile}); return true;
    }
    if (d.crash) { await post({action:"crash.open", file:d.crash}); go("crash"); return true; }
    if (d.appid) { if (confirm(tr("Delete this App ID? An app that uses it can't be refreshed any more."))) await post({action:"appid.delete", id:d.appid}); return true; }
    if (d.server) { $("an-server").dataset.own = ""; await post({action:"anisette.server", server:d.server}); return true; }
    if (el.getAttribute("data-go") === "client-config") fillConfig(state.client_config || {});
    switch (el.id) {
      case "ot-pair": await post({action:"other.pair", address:$("ot-address").value.trim()}); return true;
      case "ot-go": {
        const password = $("ot-password").value; $("ot-password").value = ""; renderOther();
        await post({action:"other.install", id:otherId, address:$("ot-address").value.trim(), port:$("ot-port").value.trim(), email:$("ot-email").value.trim(), password, key:otherIpa ? "" : $("ot-app").value, file:otherIpa ? otherIpa.file : "", name:otherIpa ? otherIpa.name : "", options:chosen()});
        return true;
      }
      case "job-code-go": { const c = $("job-code").value.trim(); if (!/^\d{6}$/.test(c)) { toast("Enter the six digits."); return true; } $("job-code").value = ""; await post({action:"job.answer", answer:c}); return true; }
      case "pi-profile": await post({action:"appid.profile", id:portalItem[1]}); return true;
      case "pi-save": await post({action:"appid.set-groups", id:portalItem[1], groups:groupPicks}); return true;
      case "pi-rename": openEdit(portalItem[0] + ".rename", $("pi-name").textContent); return true;
      case "pi-delete": {
        const [kind, id] = portalItem, asks = {appid:"Delete this App ID? An app that uses it can't be refreshed any more.", group:"Delete this app group? Apps that use it can't be refreshed until they're signed and installed again.", device:"Remove this device? Apps signed with this team stop opening on it."};
        if (confirm(tr(asks[kind]))) { back(); await post({action:kind + (kind === "device" ? ".remove" : ".delete"), id}); }
        return true;
      }
      case "pe-go": {
        const name = $("pe-name").value.trim(), e = EDITS[portalEdit], data = {action:portalEdit, name};
        if (e[2]) data[e[2]] = $("pe-id").value.trim(); else data.id = portalItem[1];
        if (e[2] ? !data[e[2]] : !name) return true;
        back(); await post(data); return true;
      }
      case "an-auto": $("an-server").dataset.own = ""; await post({action:"anisette.server", server:"auto"}); return true;
      case "an-reset": if (confirm(tr("Reset Anisette Data? That signs you out."))) await post({action:"anisette.reset"}); return true;
      case "cc-ask": await post({action:"config.ask"}); wantServer = true; return true;
      case "cc-export": await post({action:"config.export"}); return true;
      case "cc-save": {
        const values = {};
        for (const k in draft) if (draft[k].trim()) values[k] = draft[k].trim();
        await post({action:"config.save", values}); await refresh(); fillConfig(state.client_config); return true;
      }
      case "cc-reset": if (confirm(tr("Go back to altpair's own values?"))) { await post({action:"config.reset"}); await refresh(); fillConfig(state.client_config); } return true;
      case "cert-import-go": {
        const password = $("cert-password").value, file = certUpload; certChosen("", "");
        await post({action:"cert.import", file, password}); return true;
      }
      case "cu-noext": custom.remove_extensions = !custom.remove_extensions; break;
      case "cu-ownids": custom.main_profile = !custom.main_profile; break;
      case "cu-memory": custom.increased_memory = !custom.increased_memory; break;
      case "cu-icon-clear": custom.icon = ""; break;
      case "cu-entitlements-clear": change("entitlements"); return true;
      case "cu-install": await post({action:"app.install-upload", file:customIpa.file, name:customIpa.name, options:chosen()}); return true;
      case "cu-reset": resetCustom(); break;
      case "so-add": await post({action:"source.add", link:$("so-link").value.trim()}); $("so-link").value = ""; return true;
      case "sr-remove": if (confirm(tr("Remove this source? Its apps stay."))) { back(); await post({action:"source.remove", link:openSource}); } return true;
      case "ci-delete": if (lists.crash && lists.crash.items && confirm(tr("Delete these reports?"))) { back(); await post({action:"crash.delete", file:lists.crash.items.file}); } return true;
      case "ci-copy": try { await navigator.clipboard.writeText($("ci-text").textContent); toast("Copied."); } catch (_) { toast("Hold the text to copy it."); } return true;
      case "cs-go": {
        if (!certFiles["cs-ipa"] || !certFiles.p12 || !certFiles.profile) { toast("Choose the app, the certificate and its profile."); return true; }
        const password = $("cs-password").value, f = certFiles; $("cs-password").value = ""; certFiles = {};
        setText("cs-p12", "Choose the Certificate (.p12)"); setText("cs-profile", "Choose the Profile (.mobileprovision)"); setText("cs-ipa", "Choose the App (.ipa)");
        await post({action:"app.install-certificate", file:f["cs-ipa"][0], name:f["cs-ipa"][1].slice(0, 200), p12:f.p12[0], profile:f.profile[0], password, options:chosen()}); return true;
      }
      case "as-jit": await post({action:"app.jit", bundle_id:sheetApp.bundle_id}); return true;
      case "as-backup": await post({action:"app.backup", bundle_id:sheetApp.bundle_id}); return true;
      case "as-update": await post({action:"app.update", bundle_id:sheetApp.bundle_id}); return true;
      case "as-skip": await post({action:"app.skip-update", bundle_id:sheetApp.bundle_id, version:updateOf(sheetApp.bundle_id)}); return true;
      default: return false;
    }
    renderCustom();
    return true;
  }
  $("cu-name").addEventListener("input", e => { custom.name = e.target.value.trim(); renderCustom(); });
  $("cu-id").addEventListener("input", e => { custom.identifier = e.target.value.trim(); renderCustom(); });
  document.querySelectorAll("[data-cht]").forEach(e => e.addEventListener("input", () => change(e.dataset.cht, e.value.trim())));
  document.querySelectorAll("[data-chs]").forEach(e => e.addEventListener("change", () => change(e.dataset.chs, e.value)));
  $("cu-schemes").addEventListener("input", e => change("add_url_schemes", e.target.value.split(/[\s,]+/).map(x => x.replace(/:\/*$/, "")).filter(Boolean)));
  $("jit-apps").addEventListener("change", e => { const s = e.target; post({action:"jit.script", bundle_id:s.dataset.script, script:s.value}).then(() => { s.blur(); return post({action:"jit.list"}); }).catch(x => toast(x.message)); });
  $("sr-words").addEventListener("input", () => { clearTimeout(foundTimer); foundTimer = setTimeout(() => search().then(refresh, () => {}), 250); });
"""
SCRIPT = SCRIPT.replace("__SUGGESTED__", json.dumps(more.SUGGESTED))
