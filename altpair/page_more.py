# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The page's screens for the tools in more.py. page_tools.py puts them in."""

import json

from . import more


def _row(go, text, extra=""):
    return ('<button class="row" data-go="%s"><span class="grow name">%s</span>%s<svg class="chev"><use href="#chev"/></svg>'
            '</button>' % (go, text, extra))


def _flag(key, text):
    return ('<div class="row"><span class="grow name wrap">%s</span><button class="switch" role="switch" data-flag="%s" '
            'aria-checked="false" aria-label="%s"></button></div>' % (text, key, text))


def _run(action, text, cls="link", ask="", **given):
    return ('<button class="row center %s" data-run="%s"%s%s>%s</button>' % (
        cls, action, " data-with='%s'" % json.dumps(given) if given else "", ' data-ask="%s"' % ask if ask else "", text))


def screens(screen):
    return "".join((
        screen("tools", "Tools", """
    <div class="group">""" + _row("jit", "JIT") + _row("location", "Location", '<span class="value" id="set-location"></span>')
               + _row("other", "Another iPhone") + """</div>
    <div class="group">""" + _row("device-apps", "Apps on This iPhone") + _row("pairing-apps", "Pairing File to Apps")
               + _row("entitlements", "Entitlements") + """</div>
    <div class="group">""" + _row("this-iphone", "This iPhone") + _row("live-logs", "Live Logs") + """</div>"""),
        screen("device-apps", "Apps on This iPhone", """
    <div class="group" id="da-list"></div>
    <p class="foot">Every sideloaded app, also the ones another tool installed. Deleting an app deletes its data too.</p>
    <div class="group">""" + _run("apps.device", "Reload") + "</div>"),
        screen("pairing-apps", "Pairing File to Apps", """
    <p class="intro">Gives an app this iPhone's pairing file. Only sideloaded apps are listed.</p>
    <div class="group" id="pa-list"></div>
    <p class="head">Other File Name…</p>
    <div class="group"><div class="row"><input class="field" id="pa-path" maxlength="300" placeholder="Documents/pairingFile.plist" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="File name inside the app"></div></div>
    <p class="foot">Leave it empty and altpair picks the place the app looks in.</p>
    <div class="group">""" + _run("apps.device", "Reload") + "</div>"),
        screen("entitlements", "Entitlements", """
    <p class="intro">Switched-on entitlements are enabled on the app's App ID with your Apple ID, then added to its signature the next time you install it.</p>
    <p class="head">Presets</p><div class="group">""" + "".join(
            '<button class="row tall" data-run="capability.set" data-with=\'%s\'><div class="grow"><span class="name link">%s</span>'
            '<span class="sub wrap">%s</span></div></button>' % (json.dumps({"ids": ids, "on": True}), name.replace("&", "&amp;"), about)
            for name, about, ids in more.PRESETS) + """</div>""" + "".join(
            '<p class="head">%s</p><div class="group">%s</div><p class="foot">%s</p>' % (head, "".join(
                '<div class="row tall"><div class="grow"><span class="name">%s</span><span class="sub wrap">%s</span></div>'
                '<button class="switch" role="switch" data-cap="%s" aria-checked="false" aria-label="%s"></button></div>' % (
                    name, about, i, name) for i, name, about, costs in more.CAPABILITIES if costs is paid), foot)
            for head, paid, foot in (
                ("Free Apple ID", False, "Personal teams can usually enable these."),
                ("Paid Developer Account", True, "These need an Apple Developer Program membership. altpair leaves them out on a free Apple ID."))) + """
    <div class="group"><button class="row center danger" id="en-off">Turn All Off</button></div>"""),
        screen("this-iphone", "This iPhone", """
    <div id="ti-body"></div>
    <div class="group">""" + _run("device.info", "Reload") + _run(
            "device.restart", "Restart This iPhone", "danger",
            "Restart this iPhone? You need your passcode afterwards, and the VPN has to be turned on again.") + "</div>"),
        screen("live-logs", "Live Logs", """
    <div class="group"><div class="row"><input class="field" id="ll-process" maxlength="100" placeholder="Everything" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="App"></div>
      <div class="row"><span class="grow name">Only Errors</span><button class="switch" role="switch" id="ll-errors" aria-checked="false" aria-label="Only Errors"></button></div>
      <button class="row center link" id="ll-go">Start</button></div>
    <p class="foot">Type an app's name to see only its lines. Start, then use the app. Logs can hold private things, so look before you share them.</p>
    <div class="group"><pre class="report" id="ll-text" data-keep></pre></div>
    <div class="group"><button class="row center link" id="ll-copy">Copy</button>""" + _run("logs.clear", "Clear") + "</div>"),
        screen("news", "News", '\n    <div id="ne-list"></div>'),
        screen("health", "Fix My Connection", """
    <p class="intro">Checks in the order an install needs them, so start with the first problem.</p>
    <div class="group" id="he-list"></div>
    <div class="group">""" + _run("health.check", "Check Again") + "</div><div class=\"group\">"
               + _row("connection", "Connection Details") + _row("help", "Error Help") + "</div>"),
        screen("connection", "Connection Details", """
    <div id="co-body"></div>
    <div class="group">""" + _run("connection.ask", "Ask This iPhone") + """</div>
    <p class="foot">Connects the way an install does.</p>
    <div class="group">""" + _flag("pause_vpn", "Pause to switch VPNs") + """</div>
    <p class="foot">For when you need another VPN to reach Apple. altpair does everything from Apple first, then waits while you switch back. Refreshes don't pause.</p>"""),
        screen("help", "Error Help", '\n    <div id="hl-list"></div>'),
        screen("appearance", "Appearance", """
    <p class="head">Color</p>
    <div class="group"><div class="colors" id="ap-colors"></div>
      <div class="row"><span class="grow name">Another Color</span><input type="color" id="ap-color" aria-label="Another Color"></div></div>
    <p class="foot">For buttons and icons. One too dark to read is made brighter.</p>
    <div class="group">""" + _flag("sounds", "Sounds") + """</div>
    <p class="foot">Short sounds for how an install went.</p>
    <div class="group">""" + _flag("simple_icons", "Simple Icons") + """</div>
    <p class="foot">Shows plain icons instead of each app's own.</p>"""),
        screen("installing", "Installing", """
    <div class="group">""" + _flag("open_after", "Open After Install") + """</div>
    <p class="foot">Opens an app as soon as it's installed. It needs the Developer Disk Image, which altpair downloads.</p>
    <div class="group">""" + _flag("review", "Check Apps from Sources") + """</div>
    <p class="foot">Shows what an app may use, and whether it's the file its source describes, before it's installed. You're only asked again when something changes.</p>
    <p class="head">Certificate Name</p>
    <div class="group"><div class="row"><input class="field" id="in-name" maxlength="40" placeholder="altpair" autocorrect="off" aria-label="Certificate Name"><button class="link" style="min-height:44px" id="in-save">Save</button></div></div>
    <p class="foot">The name your Apple ID shows for the next certificate altpair makes.</p>
    <div class="group">""" + _row("ipas", "Downloaded IPAs") + "</div>"),
        screen("ipas", "Downloaded IPAs", """
    <div class="group" id="ip-list"></div>
    <p class="foot">altpair signs these again when an app needs more than a new profile.</p>
    <div class="group">""" + _run("ipa.delete", "Delete Unused IPAs", "danger", "Delete the IPAs no app uses?", file="") + """</div>
    <div class="group"><button class="row" id="fi-open"><span class="grow name">Browse altpair's Files</span><svg class="chev"><use href="#chev"/></svg></button></div>"""),
        screen("inside", "Inside the App", """
    <div class="group" id="is-facts"></div>
    <p class="head">It can ask for</p><div class="group" id="is-privacy"></div>
    <p class="head">Libraries it loads</p><div class="group" id="is-libraries"></div>
    <p class="head">Files</p>
    <div class="group"><div class="row"><input class="field" id="is-words" type="search" placeholder="Search its files" autocapitalize="none" autocorrect="off" aria-label="Search its files"></div></div>
    <div class="group" id="is-files"></div>"""),
        screen("files", "altpair's Files", """
    <div class="group" id="fi-list"></div>
    <p class="foot">Everything altpair keeps on this iPhone. Only caches can be deleted here.</p>"""),
        screen("settings-backup", "Backup &amp; Restore", """
    <div class="group">""" + _run("backup.make", "Back Up Now") + """</div>
    <p class="foot">Saves your settings, sources, JIT scripts, saved places and the list of your apps. Passwords, keys and the pairing file are never in it, so you sign in again after restoring.</p>
    <div class="group"><button class="row center link" data-file="settings"><span id="sb-restore">Restore from a Backup</span></button></div>
    <p class="foot">Sources, places and apps are added to the ones you have. Your other settings are replaced.</p>"""),
        screen("logs", "Logs", """
    <p class="head">Report a Problem</p>
    <div class="group"><div class="row"><textarea class="field" id="re-text" maxlength="4000" rows="4" placeholder="What did you do, and what happened?" aria-label="Report a Problem"></textarea></div>
      <button class="row center link" id="re-see">Show the Report</button><button class="row center link" id="re-open">Open on GitHub</button></div>
    <p class="foot">Opens a filled-in issue on GitHub. You read it there and send it yourself. Apple IDs, names and IDs are taken out.</p>
    <div id="re-box" hidden><div class="group"><pre class="report" id="re-shown" data-keep></pre></div><div class="group"><button class="row center link" id="re-copy">Copy Report</button></div></div>
    <p class="head">Log</p>
    <div class="group"><pre class="report" id="lg-text" data-keep></pre></div>
    <div class="group"><button class="row center link" id="lg-copy">Copy</button>""" + _run("log.clear", "Clear Log", "danger") + "</div>"),
    ))


CUSTOMIZE = """
    <p class="head">Info.plist</p>
    <div class="group"><div id="cu-info"></div><div class="row"><input class="field" id="cu-key" maxlength="200" placeholder="Key" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Key"></div>
      <div class="row"><input class="field" id="cu-value" maxlength="2000" placeholder="Value" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Value"></div>
      <button class="row link" id="cu-set">Set This Key</button><button class="row link" id="cu-unset">Remove This Key</button></div>
    <p class="foot">true, false, numbers, and lists like ["a", "b"] are kept as what they are. The switches above win over what you set here.</p>"""

OUTPUT = """
    <div class="group"><button class="row center link" id="cu-export" hidden>Make an IPA with These Changes</button>
      <button class="row center link" id="cu-share">Share These Settings</button><button class="row center link" data-file="preset"><span id="cu-preset">Use Settings from a File…</span></button></div>
    <p class="foot">Shared settings leave out the icon, the tweak files and the app's name, ID and version.</p>"""

SCRIPT = r"""
  // The tools of more.py. A button with data-run posts that action, with data-with and after data-ask.
  const P = e => esc(JSON.stringify(e));
  const runs = (action, given, text, cls, ask) => '<button class="' + (cls || "link") + '" style="min-height:44px;padding:0 6px" data-run="' + action + '" data-with="' + P(given) + '"' + (ask ? ' data-ask="' + esc(ask) + '"' : "") + '>' + text + '</button>';
  const size = n => { const u = ["B", "KB", "MB", "GB"]; let i = 0; while (n >= 1000 && i < 3) { n /= 1000; i++; } return n.toLocaleString(language, {maximumFractionDigits:i > 1 ? 1 : 0}) + " " + u[i]; };
  const fact = (name, value) => value == null || value === "" ? "" : '<div class="row"><span class="grow name">' + name + '</span><span class="value" data-keep>' + esc(value) + '</span></div>';
  const COLORS = ["", "34C3A6", "40C280", "F2A33A", "F26B4E", "EE5D92", "A070F0", "8E99AB"];
  let onlyErrors = false, appSort = localStorage.getItem("altpair.sort") || "expires", selecting = null, insideFile = "";
  function readable(hex) {
    const c = [0, 2, 4].map(i => parseInt(hex.substr(i, 2), 16)), top = Math.max(...c) || 1, by = Math.max(1, 153 / top);
    return "rgb(" + (Math.max(...c) === 0 ? [153, 153, 153] : c.map(v => Math.min(255, Math.round(v * by)))).join(",") + ")";
  }
  const tones = {done:[[660, 0], [880, .12]], failed:[[330, 0], [247, .16]], attention:[[740, 0], [740, .18]]};
  let audio = null;
  function sound(name) {
    if (!state || !state.options.sounds) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume();
      tones[name].forEach(([pitch, at]) => { const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + at; o.type = "sine"; o.frequency.value = pitch; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.16, t + .01); g.gain.exponentialRampToValueAtTime(.001, t + .22); o.connect(g).connect(audio.destination); o.start(t); o.stop(t + .25); });
    } catch (_) {}
  }
  let heard = "";
  function listen(j) {
    const now = !j ? "" : j.done ? j.started + (j.ok ? "done" : "failed") : j.question ? j.started + "attention" : "";
    if (now && now !== heard && /install|refresh|other/.test(j.kind)) sound(now.replace(/^\d+/, ""));
    heard = now;
  }
  const lines = l => (l || []).map(x => new Date(x.time * 1000).toLocaleTimeString(language) + " " + x.process + ": " + x.text).join("\n");
  const keepText = (id, text) => { const e = $(id); if (e.textContent !== text) { const end = e.scrollTop + e.clientHeight > e.scrollHeight - 30; e.textContent = text; if (end) e.scrollTop = e.scrollHeight; } };
  function renderMore() {
    if (!state) return;
    const o = state.options, L = n => lists[n] || {loading:true};
    document.documentElement.style.setProperty("--accent", o.accent ? readable(o.accent) : "#4a8bf5");
    document.querySelectorAll("[data-flag]").forEach(e => e.setAttribute("aria-checked", String(!!o[e.dataset.flag])));
    document.querySelectorAll("[data-cap]").forEach(e => e.setAttribute("aria-checked", String(o.capabilities.includes(e.dataset.cap))));
    setHTML("ap-colors", COLORS.map(c => '<button data-color="' + c + '" aria-label="Color" aria-pressed="' + (c === o.accent) + '" style="background:#' + (c || "4A8BF5") + '">' + (c === o.accent ? CHECK : "") + '</button>').join(""));
    if (document.activeElement !== $("ap-color")) $("ap-color").value = "#" + (o.accent || "4A8BF5").toLowerCase();
    if (document.activeElement !== $("in-name") && !$("in-name").dataset.typed) $("in-name").value = o.certificate_name;
    const left = a => a.expires ? daysLeft(a.expires) : "";
    rows("da-list", "device-apps", a => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub">' + esc([a.version, left(a)].filter(Boolean).join(" · ")) + '</span></div>' + runs("app.delete", {bundle_id:a.bundle_id}, "Delete App", "danger", "Delete this app? The app and its data are removed from this iPhone. This can't be undone.") + '</div>', "No sideloaded apps on this iPhone yet.");
    rows("pa-list", "device-apps", a => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub" data-keep>' + esc(a.bundle_id) + '</span></div>' + (/sidestore|livecontainer/i.test(a.bundle_id) ? runs("sidestore.fix", {bundle_id:a.bundle_id}, "Fix Sign-In") : "") + '<button class="link" style="min-height:44px;padding:0 6px" data-placein="' + esc(a.bundle_id) + '">Place</button></div>', "No sideloaded apps on this iPhone yet.");
    const t = L("this-iphone"), d = t.items, b = d && d.battery;
    setHTML("ti-body", !d ? '<div class="group">' + note(t.error || "Loading") + '</div>' : '<div class="group">' + fact("Model", d.product) + fact("iOS", d.version + " (" + d.build + ")") + '</div>' + (b ? '<p class="head">Battery</p><div class="group">' + fact("Charge", b.charge == null ? null : b.charge + "%" + (b.charging ? " ⚡︎" : "")) + fact("Health", b.health == null ? null : b.health + "%") + fact("Charge Cycles", b.cycles) + fact("Capacity", b.full && b.design ? b.full + " / " + b.design + " mAh" : null) + fact("Temperature", b.temperature == null ? null : b.temperature.toLocaleString(language, {maximumFractionDigits:1}) + " °C") + '</div>' : "") + (d.storage ? '<p class="head">Storage</p><div class="group">' + fact("Free", size(d.storage.free)) + fact("Total", size(d.storage.total)) + '</div>' : "") + '<div style="height:35px"></div>');
    const ll = (lists["live-logs"] || {}).items || {on:false, lines:[]};
    setText("ll-go", ll.on ? "Stop" : "Start"); $("ll-errors").setAttribute("aria-checked", String(onlyErrors));
    keepText("ll-text", lines(ll.lines) || tr(ll.on ? "Waiting…" : "Nothing here yet."));
    const ne = L("news");
    setHTML("ne-list", ne.items && ne.items.length ? ne.items.map(n => '<div class="group" style="margin-bottom:14px"><' + (n.url ? 'a href="' + esc(n.url) + '" target="_blank" rel="noreferrer"' : "div") + ' class="row tall"><div class="grow"><span class="name wrap" data-keep style="font-weight:600">' + esc(n.title) + '</span><span class="sub wrap" data-keep>' + esc(n.caption) + '</span><span class="sub" data-keep>' + esc([n.source, n.date].filter(Boolean).join(" · ")) + '</span></div>' + (n.url ? CHEV : "") + '</' + (n.url ? "a" : "div") + '></div>').join("") : '<div class="group">' + note(ne.error || (ne.items ? "No news right now. News from the sources you add shows up here." : "Loading")) + '</div>');
    const he = L("health");
    setHTML("he-list", (he.items || []).map(h => '<' + (h.go ? 'button data-go="' + h.go + '"' : "div") + ' class="row tall"><span class="state' + (he.loading ? " wait" : h.good === true ? " ok" : h.good === false ? " bad" : "") + '"></span><div class="grow"><span class="name">' + esc(h.name) + '</span>' + (h.text ? '<span class="sub wrap">' + esc(h.text) + '</span>' : "") + '</div>' + (h.go ? CHEV : "") + '</' + (h.go ? "button" : "div") + '>').join("") || note(he.error || "Checking your connection…"));
    const co = L("connection").items, ci = lists["connection-iphone"] || {}, yes = v => v == null ? "Unknown" : v ? "On" : "Off";
    const word = (name, value) => '<div class="row"><span class="grow name">' + name + '</span><span class="value">' + value + '</span></div>';
    setHTML("co-body", (co ? '<p class="head">Tunnel</p><div class="group">' + word("VPN", (VPN[state.vpn.status] || VPN.checking)[0]) + fact("Address", co.address) + word("Wi-Fi", yes(co.wifi)) + word("Mobile data", yes(co.mobile)) + '</div><p class="head">Network Interfaces</p><div class="group">' + co.interfaces.map(i => '<div class="row tall"><div class="grow"><span class="name">' + esc(i.name) + " · " + esc(tr(i.kind)) + '</span><span class="sub" data-keep>' + esc(i.address) + '</span></div></div>').join("") + '</div>' : '<div class="group">' + note("Loading") + '</div>') + '<p class="head">This iPhone</p>' + (ci.items && !ci.loading ? '<div class="group">' + fact("Model", ci.items.product) + fact("iOS", ci.items.version) + fact("Services", ci.items.services) + word("Developer Mode", yes(ci.items.devmode)) + '</div><div style="height:12px"></div>' : ci.loading || ci.error ? '<div class="group">' + note(ci.error || "Loading") + '</div><div style="height:12px"></div>' : ""));
    setHTML("hl-list", (L("help").items || []).map(h => '<p class="head" style="text-transform:none">' + esc(h.title) + '</p><div class="group"><div class="row tall"><span class="name wrap">' + esc(h.steps) + '</span></div></div>').join(""));
    rows("ip-list", "ipas", i => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(i.name) + '</span><span class="sub">' + esc(size(i.size) + (i.app ? " · used by " + i.app : " · not used")) + '</span></div><button class="link" style="min-height:44px;padding:0 6px" data-inside="' + esc(i.file) + '">Look Inside</button>' + runs("ipa.delete", {file:i.file}, "Delete", "danger", i.app ? "Delete this IPA? The app stays on this iPhone, but altpair may need the IPA again to refresh it." : "Delete this IPA?") + '</div>', "Nothing downloaded yet.");
    const fi = lists.files || {}, f = fi.items;
    setHTML("fi-list", f ? (f.path ? '<button class="row link" data-folder="' + esc(f.path.split("/").slice(0, -1).join("/")) + '">‹ ' + esc(f.path) + '</button>' : "") + f.entries.map(e => { const path = (f.path ? f.path + "/" : "") + e.name; return '<div class="row tall"><' + (e.folder ? 'button data-folder="' + esc(path) + '"' : "div") + ' class="grow"><span class="name" data-keep>' + esc(e.name) + (e.folder ? "/" : "") + '</span><span class="sub" data-keep>' + esc(size(e.size)) + '</span></' + (e.folder ? "button" : "div") + '>' + (e.cache ? runs("files.delete", {path}, "Delete", "danger", "Delete this?") : "") + '</div>'; }).join("") || note("This folder is empty.") : note(fi.error || "Loading"));
    const is = lists.inside || {}, x = is.items && is.items.file === insideFile ? is.items : null, q = $("is-words").value.trim().toLowerCase();
    setHTML("is-facts", x ? fact("Name", x.name) + fact("Bundle ID", x.bundle_id) + fact("Version", x.version + (x.build ? " (" + x.build + ")" : "")) + fact("Needs", x.minimum && "iOS " + x.minimum) + fact("Extensions", String(x.extensions)) : note(is.error || "Reading the app…"));
    setHTML("is-privacy", x && Object.keys(x.privacy).length ? Object.keys(x.privacy).sort().map(k => '<div class="row tall"><div class="grow"><span class="name">' + esc(k) + '</span><span class="sub wrap" data-keep>' + esc(x.privacy[k]) + '</span></div></div>').join("") : note(x ? "It asks for nothing." : "Loading"));
    setHTML("is-libraries", x && x.libraries.length ? x.libraries.map(n => '<div class="row"><span class="name wrap" data-keep style="font-size:13px">' + esc(n) + '</span></div>').join("") : note(x ? "Nothing found" : "Loading"));
    const shown = x ? x.all.filter(i => !q || i.path.toLowerCase().includes(q)) : [];
    setHTML("is-files", shown.length ? shown.slice(0, 400).map(i => '<div class="row"><span class="grow name wrap" data-keep style="font-size:13px">' + esc(i.path) + '</span><span class="value" data-keep style="font-size:13px">' + esc(size(i.size)) + '</span></div>').join("") : note(x ? "Nothing found" : "Loading"));
    keepText("lg-text", (lists.log || {}).items || tr("The log is empty."));
    const re = lists.report || {}; $("re-box").hidden = !re.items; if (re.items) keepText("re-shown", re.items);
    $("re-open").disabled = $("re-see").disabled = !$("re-text").value.trim();
  }
  const copy = async text => { try { await navigator.clipboard.writeText(text); toast("Copied."); } catch (_) { toast("Hold the text to copy it."); } };
  function typed(text) { try { const v = JSON.parse(text); if (v !== null) return v; } catch (_) {} return text; }
  async function moreClick(el) {
    const d = el.dataset;
    if (d.run) { if (d.ask && !confirm(tr(d.ask))) return true; await post(Object.assign({action:d.run}, JSON.parse(d.with || "{}"))); return true; }
    if (d.flag) { await post({action:"setting.flag", key:d.flag, on:!state.options[d.flag]}); return true; }
    if (d.cap) { await post({action:"capability.set", ids:[d.cap], on:!state.options.capabilities.includes(d.cap)}); return true; }
    if (d.color !== undefined) { await post({action:"setting.color", hex:d.color}); return true; }
    if (d.placein) { await post({action:"pairing.place", bundle_id:d.placein, path:$("pa-path").value.trim()}); return true; }
    if (d.inside) { insideFile = d.inside; renderMore(); go("inside"); await post({action:"ipa.look", file:d.inside}); return true; }
    if (d.folder !== undefined && el.closest("#files")) { await post({action:"files.list", path:d.folder}); return true; }
    if (d.uninfo) { const s = Object.assign({}, custom.changes.info_set); delete s[d.uninfo]; change("info_set", Object.keys(s).length ? s : null); change("info_remove", (custom.changes.info_remove || []).filter(k => k !== d.uninfo)); return true; }
    if (d.suggest) { await post({action:"source.add", link:d.suggest}); return true; }
    if (d.pickapp) { const at = selecting.findIndex(a => a[1] === d.pickapp && a[0] === d.link); if (at >= 0) selecting.splice(at, 1); else if (selecting.length < 50) selecting.push([d.link, d.pickapp]); renderLists(); return true; }
    switch (el.id) {
      case "en-off": await post({action:"capability.set", ids:state.options.capabilities, on:false}); return true;
      case "ll-go": { const ll = (lists["live-logs"] || {}).items; await post(ll && ll.on ? {action:"logs.stop"} : {action:"logs.start", process:$("ll-process").value.trim(), errors:onlyErrors}); return true; }
      case "ll-errors": onlyErrors = !onlyErrors; renderMore(); return true;
      case "ll-copy": await copy($("ll-text").textContent); return true;
      case "lg-copy": await copy($("lg-text").textContent); return true;
      case "re-copy": await copy($("re-shown").textContent); return true;
      case "re-see": await post({action:"report.show", text:$("re-text").value}); return true;
      case "re-open": await post({action:"report.open", text:$("re-text").value}); return true;
      case "in-save": $("in-name").dataset.typed = ""; await post({action:"setting.certificate-name", name:$("in-name").value.trim()}); toast("Saved."); return true;
      case "fi-open": go("files"); await post({action:"files.list", path:""}); return true;
      case "as-open": await post({action:"app.open", bundle_id:sheetApp.bundle_id}); return true;
      case "as-back": await post({action:"app.put-back", bundle_id:sheetApp.bundle_id}); return true;
      case "as-off": await post({action:sheetApp.deactivated ? "app.activate" : "app.deactivate", bundle_id:sheetApp.bundle_id}); return true;
      case "as-note-save": $("as-note-text").dataset.typed = ""; await post({action:"app.note", bundle_id:sheetApp.bundle_id, text:$("as-note-text").value}); toast("Saved."); return true;
      case "so-select": selecting = selecting ? null : []; renderLists(); return true;
      case "so-many": { const apps = selecting; selecting = null; renderLists(); await post({action:"source.install-many", apps}); return true; }
      case "cu-set": case "cu-unset": {
        const key = $("cu-key").value.trim(); if (!key) return true;
        if (/^CFBundle(Identifier|Executable|PackageType)$/.test(key)) { toast("The app can't work without that key."); return true; }
        const set = Object.assign({}, custom.changes.info_set), gone = (custom.changes.info_remove || []).filter(k => k !== key);
        delete set[key]; if (el.id === "cu-set") set[key] = typed($("cu-value").value); else gone.push(key);
        change("info_set", Object.keys(set).length ? set : null); change("info_remove", gone); $("cu-key").value = $("cu-value").value = ""; return true;
      }
      case "cu-export": await post({action:"customize.export", file:customIpa.file, options:chosen()}); return true;
      case "cu-share": await post({action:"customize.share", changes:custom.changes}); return true;
    }
    return false;
  }
  $("ap-color").addEventListener("change", e => post({action:"setting.color", hex:e.target.value.slice(1).toUpperCase()}).then(refresh, x => toast(x.message)));
  $("in-name").addEventListener("input", e => { e.target.dataset.typed = "1"; });
  $("as-note-text").addEventListener("input", e => { e.target.dataset.typed = "1"; });
  $("is-words").addEventListener("input", renderMore); $("re-text").addEventListener("input", renderMore);
  $("ap-words").addEventListener("input", () => renderApps());
  $("ap-sort").value = appSort; $("ap-sort").addEventListener("change", e => { appSort = e.target.value; localStorage.setItem("altpair.sort", appSort); renderApps(); });
"""
