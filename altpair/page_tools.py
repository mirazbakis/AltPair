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

_NAV = ('<div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/>'
        '</svg><span class="bt"></span></button><span class="navtitle"%s>%s</span><span></span></div>')


def _screen(name, title, body, large=True):
    return ('\n<section class="screen" id="%s" data-title="%s">\n  %s\n  <div class="col">\n%s%s\n  </div>\n</section>\n' % (
        name, title, _NAV % (' id="%s-navtitle"' % name, title),
        '    <h1 class="large" id="%s-title">%s</h1>\n' % (name, title) if large else "", body))


def _switch(name, text):
    return ('<div class="row"><span class="grow name wrap">%s</span><button class="switch" role="switch" id="%s" '
            'aria-checked="false" aria-label="%s"></button></div>' % (text, name, text))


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
    <p class="head">Icon</p>
    <div class="group"><button class="row link" data-file="icon"><span class="grow name" id="cu-icon">Choose a Picture</span></button><button class="row danger" id="cu-icon-clear" hidden>Use the App's Own Icon</button></div>
    <p class="head">Tweaks</p>
    <div class="group"><div id="cu-tweaks"></div><button class="row link" data-file="tweak"><span class="grow name" id="cu-tweak">Add a Tweak</span></button></div>
    <p class="foot">.dylib, .deb or .zip. Only add tweaks you trust.</p>
    <p class="head">Extensions and memory</p>
    <div class="group">""" + _switch("cu-noext", "Remove extensions") + _switch("cu-ownids", "Own App ID for each extension")
            + _switch("cu-memory", "Increased Memory Limit") + """</div>
    <p class="foot">Increased Memory Limit helps emulators and big apps.</p>
    <div class="group"><button class="row center danger" id="cu-reset">Reset</button></div>"""),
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
    <div class="group"><div class="row"><input class="field" id="so-link" type="url" inputmode="url" placeholder="https://example.com/apps.json" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Source link"></div>
      <button class="row center link" id="so-add">Add Source</button></div>
    <p class="err" id="so-error"></p>
    <p class="foot">Sources in AltStore's format work. Only add ones you trust.</p>"""),
    _screen("source", "Apps", """
    <div class="group"><div class="row"><input class="field" id="sr-words" type="search" placeholder="Search" autocapitalize="none" autocorrect="off" aria-label="Search"></div></div>
    <div class="group" id="sr-list"></div>
    <p class="foot" id="sr-more" hidden>There are more. Search to find them.</p>
    <div class="group" id="sr-remove-box"><button class="row center danger" id="sr-remove">Remove This Source</button></div>"""),
    _screen("crashes", "Crash Reports", """
    <p class="intro">Which apps crashed, and why.</p>
    <div class="group" id="cr-list"></div>
    <p class="err" id="cr-error"></p>
    <div class="group"><button class="row center link" data-action="crash.list">Look Again</button></div>"""),
    _screen("crash", "Crash", """
    <div class="group"><div class="row tall"><div class="grow"><span class="name wrap" id="ci-title"></span><span class="sub wrap" id="ci-advice"></span></div></div>
      <div class="row"><span class="grow name">Error</span><span class="value" id="ci-error"></span></div></div>
    <div class="group"><button class="row center link" id="ci-copy">Copy Report</button></div>
    <p class="head">Report</p>
    <div class="group"><pre class="report" id="ci-text" data-keep></pre></div>"""),
    _screen("portal", "Developer Portal", """
    <p class="head">App IDs</p><div class="group" id="po-ids"></div>
    <p class="foot">A free Apple ID can make 10 a week. Each ends after 7 days.</p>
    <p class="head">Devices</p><div class="group" id="po-devices"></div>
    <p class="head">App groups</p><div class="group" id="po-groups"></div>"""),
    _screen("history", "History", """
    <div class="group" id="hi-list"></div>
    <div class="group"><button class="row center danger" data-action="history.clear">Clear History</button></div>"""),
))

SCRIPT = r"""
  // Customize, files, and the lists altpair gets when a screen asks for them.
  const NOTHING = () => ({name:"", identifier:"", icon:"", tweaks:[], remove_extensions:false, main_profile:true, increased_memory:false});
  let custom = NOTHING(), iconName = "", lists = {}, listTimes = "", certFiles = {}, openSource = "", foundTimer = null;
  const LOADS = {certs:["cert.list"], sources:["source.list"], crashes:["crash.list"], portal:["appid.list","device.list","group.list"], history:["history.list"], apps:["source.list"]};
  const changes = () => [custom.name, custom.identifier, custom.icon, custom.tweaks.length, custom.remove_extensions, !custom.main_profile, custom.increased_memory].filter(Boolean).length;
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
    const n = changes(), text = n ? tr(n === 1 ? "1 change" : n + " changes") : "";
    document.querySelectorAll("[data-custom]").forEach(e => { if (e.textContent !== text) e.textContent = text; });
  }
  function renderLists() {
    const so = lists.sources || {}, found = so.items || {sources:[], updates:{}};
    setHTML("so-list", found.sources.length ? '<button class="row" data-source=""><span class="grow name">All Apps</span>' + CHEV + '</button>' + found.sources.map(x =>
      '<button class="row tall" data-source="' + esc(x.link) + '"><div class="grow"><span class="name" data-keep>' + esc(x.name) + '</span><span class="sub"' + (x.error ? ' style="color:var(--bad)"' : "") + '>' + esc(x.error || x.count + " apps") + '</span></div>' + CHEV + '</button>').join("")
      : note(so.loading ? "Loading" : "No sources yet"));
    setText("so-error", so.error || "");
    const sr = lists.found || {}, apps = sr.items && sr.items.link === openSource ? sr.items : null;
    setHTML("sr-list", apps && apps.apps.length ? apps.apps.map(a =>
      '<button class="row tall" data-srcapp="' + esc(a.bundle_id) + '" data-link="' + esc(a.link) + '" data-name="' + esc(a.name) + '"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub" data-keep>' + esc([a.developer, a.version].filter(Boolean).join(" · ")) + '</span></div><span class="link">Install</span></button>').join("")
      : note(apps ? "Nothing found" : "Loading"));
    $("sr-more").hidden = !(apps && apps.more); $("sr-remove-box").hidden = !openSource;
    const cr = lists.crashes || {};
    rows("cr-list", "crashes", c => { const d = c.date.match(/(\d+)-(\d+)-(\d+)-(\d\d)(\d\d)/); const when = d ? new Date(+d[1], d[2] - 1, +d[3], +d[4], +d[5]).toLocaleString(language, {dateStyle:"medium", timeStyle:"short"}) : c.date;
      return '<button class="row tall" data-crash="' + esc(c.file) + '"><div class="grow"><span class="name" data-keep>' + esc(c.app) + '</span><span class="sub" data-keep>' + esc(when) + '</span></div>' + CHEV + '</button>'; }, "No crashes. iOS deletes old reports by itself.");
    setText("cr-error", cr.items ? cr.error || "" : "");
    const ci = lists.crash || {}, c = ci.loading ? null : ci.items;
    setText("ci-title", c ? c.title : ci.error || "Loading"); setText("ci-advice", c ? c.advice : ""); setText("ci-error", c ? c.error : "");
    if ($("ci-text").textContent !== (c ? c.text : "")) $("ci-text").textContent = c ? c.text : "";
    rows("po-ids", "app-ids", a => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(a.name) + '</span><span class="sub">' + esc(daysLeft(a.expires) || a.identifier) + '</span></div>' + (a.used ? '<span class="dim">In use</span>' : '<button class="danger" style="min-height:44px" data-appid="' + esc(a.id) + '">Delete</button>') + '</div>', "No App IDs yet.");
    rows("po-devices", "devices", d => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(d.name) + '</span><span class="sub" data-keep>' + esc(d.udid) + '</span></div></div>', "No devices yet.");
    rows("po-groups", "groups", g => '<div class="row tall"><div class="grow"><span class="name" data-keep>' + esc(g.name) + '</span><span class="sub" data-keep>' + esc(g.identifier) + '</span></div></div>', "No app groups yet.");
    rows("hi-list", "history", h => '<div class="row tall"><span class="state ' + (h.ok ? "ok" : "bad") + '"></span><div class="grow"><span class="name" data-keep>' + esc(h.name) + '</span><span class="sub wrap">' + esc(h.text) + '</span><span class="sub" data-keep>' + esc(new Date(h.at * 1000).toLocaleString(language, {dateStyle:"medium", timeStyle:"short"})) + '</span></div></div>', "Nothing yet.");
  }
  const updateOf = id => { const so = lists.sources && lists.sources.items; return so && so.updates[id] || ""; };
  async function loadLists() {
    const now = JSON.stringify(state.lists || {});
    if (now === listTimes) return;
    try {
      const r = await fetch(base + "/lists", {headers:headers(), cache:"no-store"});
      if (r.ok) { lists = await r.json(); listTimes = now; renderLists(); renderApps(); }
    } catch (_) {}
  }
  const search = () => post({action:"source.search", link:openSource, words:$("sr-words").value.trim().slice(0, 100)});
  // No list of endings: iOS greys out files it has no type for, such as .ipa.
  const UPLOADS = {ipa:"ipa", tweak:"tweak", icon:"icon", "cs-ipa":"ipa", p12:"p12", profile:"profile", restore:"backup"};
  const LABELS = {ipa:"file-ipa", tweak:"cu-tweak", icon:"cu-icon", "cs-ipa":"cs-ipa", p12:"cs-p12", profile:"cs-profile", restore:"as-restore"};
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
      arrived(what, JSON.parse(r.responseText).file, file.name).catch(e => toast(e.message));
    };
    r.send(file);
  }
  async function arrived(what, file, name) {
    if (what === "ipa") { await post({action:"app.install-upload", file, name:name.slice(0, 200), options:chosen()}); refresh(); }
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
    if (d.untweak) { custom.tweaks.splice(+d.untweak, 1); renderCustom(); return true; }
    if (d.source !== undefined) {
      openSource = d.source; $("sr-words").value = "";
      const x = ((lists.sources || {}).items || {sources:[]}).sources.find(s => s.link === openSource), title = x ? x.name : tr("All Apps");
      $("source-title").textContent = $("source-navtitle").textContent = title; go("source"); await search(); return true;
    }
    if (d.srcapp) { if (confirm(tr("Install " + d.name + "?"))) await post({action:"app.install-source", link:d.link, bundle_id:d.srcapp, version:"", options:chosen()}); return true; }
    if (d.crash) { await post({action:"crash.open", file:d.crash}); go("crash"); return true; }
    if (d.appid) { if (confirm(tr("Delete this App ID? An app that uses it can't be refreshed any more."))) await post({action:"appid.delete", id:d.appid}); return true; }
    switch (el.id) {
      case "cu-noext": custom.remove_extensions = !custom.remove_extensions; break;
      case "cu-ownids": custom.main_profile = !custom.main_profile; break;
      case "cu-memory": custom.increased_memory = !custom.increased_memory; break;
      case "cu-icon-clear": custom.icon = ""; break;
      case "cu-reset": custom = NOTHING(); $("cu-name").value = $("cu-id").value = ""; break;
      case "so-add": await post({action:"source.add", link:$("so-link").value.trim()}); $("so-link").value = ""; return true;
      case "sr-remove": if (confirm(tr("Remove this source? Its apps stay."))) { back(); await post({action:"source.remove", link:openSource}); } return true;
      case "ci-copy": try { await navigator.clipboard.writeText($("ci-text").textContent); toast("Copied."); } catch (_) { toast("Hold the text to copy it."); } return true;
      case "cs-go": {
        if (!certFiles["cs-ipa"] || !certFiles.p12 || !certFiles.profile) { toast("Choose the app, the certificate and its profile."); return true; }
        const password = $("cs-password").value, f = certFiles; $("cs-password").value = ""; certFiles = {};
        setText("cs-p12", "Choose the Certificate (.p12)"); setText("cs-profile", "Choose the Profile (.mobileprovision)"); setText("cs-ipa", "Choose the App (.ipa)");
        await post({action:"app.install-certificate", file:f["cs-ipa"][0], name:f["cs-ipa"][1].slice(0, 200), p12:f.p12[0], profile:f.profile[0], password, options:chosen()}); return true;
      }
      case "as-jit": await post({action:"app.jit", bundle_id:sheetApp.bundle_id}); return true;
      case "as-backup": await post({action:"app.backup", bundle_id:sheetApp.bundle_id}); return true;
      case "as-update": await post({action:"app.install-source", link:sheetApp.origin, bundle_id:sheetApp.original_id, version:"", options:{}}); return true;
      case "as-skip": await post({action:"app.skip-update", bundle_id:sheetApp.bundle_id, version:updateOf(sheetApp.bundle_id)}); return true;
      default: return false;
    }
    renderCustom();
    return true;
  }
  $("cu-name").addEventListener("input", e => { custom.name = e.target.value.trim(); renderCustom(); });
  $("cu-id").addEventListener("input", e => { custom.identifier = e.target.value.trim(); renderCustom(); });
  $("sr-words").addEventListener("input", () => { clearTimeout(foundTimer); foundTimer = setTimeout(() => search().then(refresh, () => {}), 250); });
"""
