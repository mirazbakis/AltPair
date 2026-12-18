# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# The Picture in Picture keep-alive follows BariStore's page (MIT, see THIRD_PARTY_NOTICES.md).
"""altpair's page, shown inside a-Shell's own web view. Same look as the
AltLoad app: black with a navy glow, see-through cards, a blue accent."""

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="dark">
<title>altpair</title>
<style>
:root{--bg:#000;--glow:#0e204a;--card:rgba(255,255,255,.045);--raised:rgba(255,255,255,.07);--row:#111215;
--line:rgba(255,255,255,.08);--text:#fff;--dim:rgba(255,255,255,.55);--accent:#4a8bf5;--accent-deep:#1f489e;
--sky:#7db0fa;--ok:#40c280;--bad:#f56166;--warn:#f5a524;color-scheme:dark}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
[hidden]{display:none!important}
html,body{margin:0;background:var(--bg);color:var(--text);font:400 16px/1.4 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",sans-serif;-webkit-font-smoothing:antialiased}
body{min-height:100vh;background:radial-gradient(120% 60% at 50% -10%,var(--glow) 0%,rgba(14,32,74,.35) 40%,#000 75%) fixed}
button,input{font:inherit;color:inherit}
button{cursor:pointer;border:0;background:none;padding:0}
a{color:var(--sky);text-decoration:none}
main{max-width:600px;margin:0 auto;padding:calc(env(safe-area-inset-top) + 18px) 18px calc(env(safe-area-inset-bottom) + 96px)}
.view{display:none;animation:in .18s ease}
.view.active{display:block}
@keyframes in{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.view,.sheet,.backdrop{animation:none!important;transition:none!important}}
.title{font-size:34px;font-weight:700;letter-spacing:-.6px;margin:6px 4px 16px}
.sub{color:var(--dim);font-size:15px;margin:-10px 4px 18px}
.label{color:var(--dim);font-size:13px;font-weight:500;text-transform:uppercase;letter-spacing:.04em;margin:22px 6px 8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:16px;margin-bottom:12px;backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px)}
.group{background:var(--row);border:1px solid var(--line);border-radius:14px;overflow:hidden;margin-bottom:8px}
.row{display:flex;align-items:center;gap:12px;padding:12px 14px;min-height:50px;width:100%;text-align:left}
.group .row+.row{border-top:1px solid var(--line)}
.row .grow{flex:1;min-width:0}
.row .name{font-size:16px}
.row .detail{color:var(--dim);font-size:14px;margin-top:1px;overflow:hidden;text-overflow:ellipsis}
.row .value{color:var(--dim);font-size:15px;text-align:right;white-space:nowrap}
.chev{color:rgba(255,255,255,.3);font-size:18px}
.tile{width:30px;height:30px;border-radius:8px;display:grid;place-items:center;flex:none}
.tile svg{width:18px;height:18px;stroke:#fff;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.t-blue{background:#0a84ff}.t-green{background:#30d158}.t-orange{background:#ff9f0a}.t-gray{background:#8e8e93}.t-red{background:#ff453a}.t-indigo{background:#5e5ce6}.t-teal{background:#40c8e0}
.appicon{width:58px;height:58px;border-radius:14px;display:grid;place-items:center;font-size:26px;font-weight:600;color:#fff;flex:none;background:linear-gradient(160deg,#091321,#05331f);border:1px solid var(--line)}
.appicon.small{width:44px;height:44px;border-radius:11px;font-size:20px}
.appicon img{width:100%;height:100%;border-radius:inherit;object-fit:cover}
.hero{display:flex;align-items:center;gap:14px;margin-bottom:14px}
.hero h2{margin:0;font-size:20px;font-weight:600}
.hero p{margin:2px 0 0;color:var(--dim);font-size:14px}
.picker{display:flex;align-items:center;gap:12px;width:100%;background:var(--raised);border:1px solid var(--line);border-radius:14px;padding:10px 12px;margin-bottom:12px}
.picker .grow{flex:1;text-align:left}
.picker .name{font-weight:600}
.picker .detail{color:var(--dim);font-size:13px}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:52px;border-radius:16px;font-size:16px;font-weight:600;background:var(--raised);border:1px solid var(--line)}
.btn.primary{background:linear-gradient(180deg,var(--accent),var(--accent-deep));border-color:transparent;color:#fff;box-shadow:0 6px 20px rgba(74,139,245,.25)}
.btn.danger{color:var(--bad)}
.btn[disabled]{opacity:.45;box-shadow:none}
.btn svg{width:19px;height:19px;stroke:currentColor;fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.btns{display:flex;gap:10px}.btns .btn{flex:1}
.link{color:var(--sky);font-size:15px;font-weight:500;padding:4px 2px}
.setup .row{padding:10px 2px;min-height:44px}
.setup .row+.row{border-top:1px solid var(--line)}
.dot{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;flex:none;border:1.5px solid rgba(255,255,255,.25)}
.dot.ok{background:var(--ok);border-color:var(--ok)}
.dot.ok:after{content:"";width:8px;height:4px;border:2px solid #000;border-top:0;border-right:0;transform:rotate(-45deg) translate(1px,-1px)}
.dot.warn{border-color:var(--warn)}
.dot.wait{border-color:var(--accent);border-top-color:transparent;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.bar{height:6px;border-radius:6px;background:rgba(255,255,255,.1);overflow:hidden;margin:12px 0 4px}
.bar span{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--sky));transition:width .3s ease}
.steps{list-style:none;padding:0;margin:14px 0 0}
.steps li{display:flex;align-items:center;gap:10px;padding:7px 0;color:var(--dim);font-size:15px}
.steps li.now{color:#fff}
.steps li.done{color:#fff}
.code{font-size:56px;font-weight:300;letter-spacing:.12em;text-align:center;font-variant-numeric:tabular-nums;margin:8px 0}
.center{text-align:center}
.note{color:var(--dim);font-size:13px;line-height:1.45}
.ok-text{color:var(--ok)}.bad-text{color:var(--bad)}
.field{width:100%;background:var(--row);border:1px solid var(--line);border-radius:12px;padding:14px;font-size:17px;margin-bottom:10px;outline:none}
.field:focus{border-color:var(--accent)}
.otp{letter-spacing:.5em;text-align:center;font-size:26px;font-variant-numeric:tabular-nums}
.tabbar{position:fixed;left:0;right:0;bottom:0;display:flex;justify-content:center;gap:6px;padding:8px 12px calc(env(safe-area-inset-bottom) + 8px);background:rgba(10,10,12,.82);backdrop-filter:blur(24px);-webkit-backdrop-filter:blur(24px);border-top:1px solid var(--line);z-index:5}
.tab{flex:1;max-width:160px;display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;color:rgba(255,255,255,.45);font-size:11px;font-weight:500}
.tab svg{width:25px;height:25px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.tab.active{color:var(--accent)}
.hide-tabs .tabbar{display:none}
.backdrop{position:fixed;inset:0;background:rgba(0,0,0,.55);opacity:0;pointer-events:none;transition:opacity .2s;z-index:10}
.backdrop.show{opacity:1;pointer-events:auto}
.sheet{position:fixed;left:0;right:0;bottom:0;max-width:600px;margin:0 auto;max-height:88vh;overflow:auto;background:#0d0e11;border:1px solid var(--line);border-bottom:0;border-radius:24px 24px 0 0;padding:10px 18px calc(env(safe-area-inset-bottom) + 18px);transform:translateY(105%);transition:transform .25s ease;z-index:11}
.sheet.show{transform:none}
.grab{width:38px;height:5px;border-radius:3px;background:rgba(255,255,255,.2);margin:0 auto 12px}
.sheet h2{font-size:22px;margin:4px 0 6px}
.sheet .row{border-radius:12px}
.sheet .row:hover{background:var(--raised)}
.toggle{width:51px;height:31px;border-radius:16px;background:rgba(120,120,128,.32);position:relative;flex:none;transition:background .2s}
.toggle:after{content:"";position:absolute;width:27px;height:27px;border-radius:50%;background:#fff;top:2px;left:2px;transition:transform .2s}
.toggle[aria-checked=true]{background:var(--ok)}
.toggle[aria-checked=true]:after{transform:translateX(20px)}
.toast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 84px);max-width:92%;background:rgba(30,32,38,.96);border:1px solid var(--line);border-radius:14px;padding:12px 16px;font-size:14px;z-index:20;display:none}
.toast.show{display:block}
.stopped{position:fixed;inset:0;background:#000;display:none;place-items:center;text-align:center;padding:30px;z-index:30}
.stopped.show{display:grid}
.guide-art{height:140px;border-radius:18px;background:var(--raised);display:grid;place-items:center;margin-bottom:14px}
.guide-art svg{width:64px;height:64px;stroke:var(--sky);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.dots{display:flex;justify-content:center;gap:6px;margin:14px 0}
.dots i{width:7px;height:7px;border-radius:50%;background:rgba(255,255,255,.25)}
.dots i.on{background:#fff}
.welcome{min-height:80vh;display:grid;place-items:center;text-align:center}
.mark{width:96px;height:96px;border-radius:24px;margin:0 auto 14px;display:grid;place-items:center;font-size:44px;font-weight:600;background:linear-gradient(160deg,#091321,#05331f);border:1px solid var(--line)}
#pip-wrap{position:fixed;width:2px;height:2px;left:-10px;top:-10px;overflow:hidden;opacity:.01;pointer-events:none}
</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute">
<symbol id="i-down" viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></symbol>
<symbol id="i-grid" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></symbol>
<symbol id="i-gear" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></symbol>
<symbol id="i-person" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></symbol>
<symbol id="i-key" viewBox="0 0 24 24"><circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3"/></symbol>
<symbol id="i-link" viewBox="0 0 24 24"><path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></symbol>
<symbol id="i-shield" viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/></symbol>
<symbol id="i-wifi" viewBox="0 0 24 24"><path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/></symbol>
<symbol id="i-phone" viewBox="0 0 24 24"><rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/></symbol>
<symbol id="i-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></symbol>
<symbol id="i-refresh" viewBox="0 0 24 24"><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4"/></symbol>
<symbol id="i-doc" viewBox="0 0 24 24"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></symbol>
<symbol id="i-check" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></symbol>
</svg>
<div id="pip-wrap" aria-hidden="true"><canvas id="pip-canvas" width="640" height="352"></canvas><video id="pip-video" muted playsinline webkit-playsinline></video></div>
<main>

<section class="view" id="welcome"><div class="welcome"><div><div class="mark">a</div><div style="font-size:28px;font-weight:700">altpair</div><p class="note" style="font-size:15px">Created by Miraz Bakis</p></div></div></section>

<section class="view" id="guide">
  <div style="height:30px"></div>
  <div class="card">
    <div class="guide-art"><svg id="guide-icon"><use href="#i-wifi"/></svg></div>
    <h2 id="guide-title" style="margin:0 0 6px;font-size:24px"></h2>
    <p id="guide-copy" class="note" style="font-size:15px;margin:0 0 14px"></p>
    <div id="guide-extra"></div>
    <div class="dots" id="guide-dots"><i></i><i></i><i></i></div>
    <button class="btn primary" data-guide="next" id="guide-next">Next</button>
  </div>
  <div class="center"><button class="link" data-action="guide.skip">Skip</button></div>
</section>

<section class="view" id="install">
  <h1 class="title">Install</h1>
  <div class="card">
    <div class="hero"><div class="appicon" id="hero-icon">A</div><div><h2 id="hero-name">AltLoad</h2><p id="hero-status">Ready when you are</p></div></div>
    <button class="picker" data-sheet="apps-sheet"><div class="appicon small" id="pick-icon">A</div><div class="grow"><div class="name" id="pick-name">AltLoad</div><div class="detail" id="pick-about"></div></div><span class="chev">⌄</span></button>
    <button class="btn primary" id="install-button"><svg><use href="#i-down"/></svg><span id="install-label">Install AltLoad</span></button>
    <div class="row" style="padding:12px 2px 0;min-height:0"><div class="grow note" id="install-note"></div></div>
  </div>
  <div class="label">Setup</div>
  <div class="card setup">
    <div class="row"><span class="dot" id="dot-tunnel"></span><div class="grow"><div class="name">AltLoad tunnel</div><div class="detail" id="setup-tunnel">Turn it on in WireGuard</div></div><button class="link" data-action="open.wireguard" id="fix-tunnel">Open</button></div>
    <div class="row"><span class="dot" id="dot-pair"></span><div class="grow"><div class="name">Pairing</div><div class="detail" id="setup-pair">Not paired</div></div><button class="link" data-go="pairing" id="fix-pair">Pair</button></div>
    <div class="row"><span class="dot" id="dot-dev"></span><div class="grow"><div class="name">Developer Mode</div><div class="detail" id="setup-dev">Checked when connected</div></div><button class="link" data-action="open.developer-mode" id="fix-dev">Open</button></div>
    <div class="row"><span class="dot" id="dot-account"></span><div class="grow"><div class="name">Apple ID</div><div class="detail" id="setup-account">Not signed in</div></div><button class="link" data-sheet="signin-sheet" id="fix-account">Sign in</button></div>
  </div>
  <p class="note" style="margin:6px 6px 0">Your Apple ID password goes only to Apple. altpair never saves it.</p>
</section>

<section class="view" id="pairing">
  <button class="link" data-back style="margin:4px 0 10px">‹ Back</button>
  <h1 class="title" style="margin-top:0">Pair this iPhone</h1>
  <div class="card">
    <ol class="note" style="font-size:15px;padding-left:20px;margin:0 0 6px;line-height:1.7">
      <li>Tap <b style="color:#fff">Open Settings</b> below.</li>
      <li>Go to <b style="color:#fff">Privacy &amp; Security › Developer Mode</b>, scroll down.</li>
      <li>Tap <b style="color:#fff">Pair with AltLoad</b> and enter this code.</li>
    </ol>
    <div class="code" id="pair-code">--- ---</div>
    <p class="center note" id="pair-message" aria-live="polite">Tap Start to get a code.</p>
    <div class="btns" style="margin-top:12px"><button class="btn primary" id="pair-start">Start</button><button class="btn" id="pair-settings">Open Settings</button></div>
    <p class="center note" id="pair-attempt" style="margin-top:8px"></p>
  </div>
  <p class="note" style="margin:0 6px">Keep altpair open: a small window keeps it running while you are in Settings. Come back when Settings says it's paired.</p>
</section>

<section class="view" id="apps">
  <h1 class="title">My Apps</h1>
  <div id="apps-list"></div>
  <div id="apps-empty" class="card center" hidden><div class="guide-art" style="height:110px"><svg><use href="#i-grid"/></svg></div><h2 style="margin:0 0 4px">No apps yet</h2><p class="note">Apps you install with altpair show here, with the days they have left.</p><button class="btn primary" data-tab-go="install">Install an app</button></div>
  <button class="btn primary" id="refresh-all" style="margin-top:6px"><svg><use href="#i-refresh"/></svg>Refresh all</button>
  <p class="note" style="margin:10px 6px">Free Apple IDs: apps last 7 days. Refresh every few days, or add <b style="color:#fff">altpair --refresh</b> to a Shortcut with a-Shell's "Execute Command".</p>
</section>

<section class="view" id="settings">
  <h1 class="title">Settings</h1>
  <div class="label">Account</div>
  <div class="group">
    <button class="row" data-sheet="signin-sheet"><span class="tile t-blue"><svg><use href="#i-person"/></svg></span><div class="grow"><div class="name">Apple ID</div><div class="detail" id="set-account">Not signed in</div></div><span class="chev">›</span></button>
    <button class="row" id="open-certs"><span class="tile t-orange"><svg><use href="#i-key"/></svg></span><div class="grow name">Certificates</div><span class="chev">›</span></button>
  </div>
  <div class="label">This iPhone</div>
  <div class="group">
    <button class="row" data-go="pairing"><span class="tile t-green"><svg><use href="#i-link"/></svg></span><div class="grow name">Pairing</div><span class="value" id="set-pair">Not paired</span><span class="chev">›</span></button>
    <button class="row" data-action="pairing.export"><span class="tile t-teal"><svg><use href="#i-doc"/></svg></span><div class="grow name">Export pairing file</div><span class="chev">›</span></button>
    <button class="row" data-action="open.wireguard"><span class="tile t-indigo"><svg><use href="#i-wifi"/></svg></span><div class="grow name">AltLoad tunnel</div><span class="value" id="set-tunnel"></span><span class="chev">›</span></button>
    <button class="row" data-action="open.developer-mode"><span class="tile t-gray"><svg><use href="#i-shield"/></svg></span><div class="grow name">Developer Mode</div><span class="value" id="set-dev"></span><span class="chev">›</span></button>
  </div>
  <div class="label">Installing</div>
  <div class="group">
    <div class="row"><span class="tile t-blue"><svg><use href="#i-person"/></svg></span><div class="grow"><div class="name">Sign in to installed apps</div><div class="detail">AltStore and SideStore get your Apple ID</div></div><button class="toggle" role="switch" id="toggle-signin" aria-checked="true" aria-label="Sign in to installed apps"></button></div>
  </div>
  <div class="label">About</div>
  <div class="group">
    <button class="row" data-action="guide.show"><span class="tile t-gray"><svg><use href="#i-info"/></svg></span><div class="grow name">Show the guide again</div><span class="chev">›</span></button>
    <a class="row" href="./license" target="_blank" rel="noreferrer"><span class="tile t-gray"><svg><use href="#i-doc"/></svg></span><div class="grow"><div class="name" style="color:#fff">Licence</div><div class="detail">GNU AGPL v3 or later</div></div><span class="chev">›</span></a>
    <a class="row" href="./notices" target="_blank" rel="noreferrer"><span class="tile t-gray"><svg><use href="#i-doc"/></svg></span><div class="grow"><div class="name" style="color:#fff">Credits</div><div class="detail">BariStore and the others</div></div><span class="chev">›</span></a>
    <a class="row" href="https://github.com/mirazbakis/AltPair" target="_blank" rel="noreferrer"><span class="tile t-gray"><svg><use href="#i-link"/></svg></span><div class="grow"><div class="name" style="color:#fff">Source code</div></div><span class="chev">›</span></a>
  </div>
  <p class="center note" style="margin-top:18px">altpair <span id="version"></span><br>Created by Miraz Bakis</p>
</section>
</main>

<nav class="tabbar" aria-label="Tabs">
  <button class="tab" data-tab="install"><svg><use href="#i-down"/></svg>Install</button>
  <button class="tab" data-tab="apps"><svg><use href="#i-grid"/></svg>My Apps</button>
  <button class="tab" data-tab="settings"><svg><use href="#i-gear"/></svg>Settings</button>
</nav>

<div class="backdrop" id="backdrop"></div>

<div class="sheet" id="apps-sheet" role="dialog" aria-label="Choose an app"><div class="grab"></div><h2>Choose an app</h2><div id="catalog"></div>
  <div class="label">Your own</div>
  <input class="field" id="ipa-url" type="url" inputmode="url" placeholder="https://…/app.ipa" autocapitalize="none" spellcheck="false">
  <button class="btn" id="ipa-url-go"><svg><use href="#i-link"/></svg>Use this link</button>
</div>

<div class="sheet" id="signin-sheet" role="dialog" aria-label="Apple ID"><div class="grab"></div>
  <div id="si-form"><h2>Sign in</h2><p class="note">Your Apple ID signs the apps you install. A free one works. The password goes only to Apple.</p>
    <input class="field" id="si-email" type="email" inputmode="email" placeholder="Apple ID" autocomplete="off" autocapitalize="none" spellcheck="false">
    <input class="field" id="si-password" type="password" placeholder="Password" autocomplete="new-password">
    <button class="btn primary" id="si-go">Sign in</button></div>
  <div id="si-busy" hidden><h2>Signing in</h2><p class="note" id="si-busy-text">Talking to Apple…</p><div class="bar"><span style="width:60%"></span></div></div>
  <div id="si-code" hidden><h2>Verification code</h2><p class="note" id="si-code-text">Enter the code Apple sent you.</p>
    <input class="field otp" id="si-otp" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••">
    <button class="btn primary" id="si-otp-go">Continue</button><div id="si-choices" style="margin-top:10px"></div></div>
  <div id="si-team" hidden><h2>Choose a team</h2><div id="si-teams"></div></div>
  <div id="si-done" hidden><h2>Signed in</h2><p class="note" id="si-done-text"></p><div class="btns"><button class="btn" id="si-out">Sign out</button><button class="btn primary" data-close>Done</button></div></div>
  <p class="note bad-text" id="si-error" aria-live="polite"></p>
</div>

<div class="sheet" id="job-sheet" role="dialog" aria-label="Progress"><div class="grab"></div>
  <div class="hero"><div class="appicon" id="job-icon">A</div><div><h2 id="job-title">Installing</h2><p id="job-message">Starting</p></div></div>
  <div class="bar"><span id="job-bar"></span></div>
  <ul class="steps" id="job-steps"></ul>
  <div id="job-question" hidden class="card" style="margin-top:12px"><h3 id="job-q-title" style="margin:0 0 4px"></h3><p class="note" id="job-q-text"></p><div id="job-q-options"></div></div>
  <div id="job-end" hidden style="margin-top:14px"><p id="job-result" style="font-size:15px"></p><div id="job-trust" hidden class="card"><b>One more step</b><p class="note">Open Settings › General › VPN &amp; Device Management, tap your Apple ID and tap Trust. Then open the app.</p></div><div class="btns"><button class="btn" id="job-retry" hidden>Try again</button><button class="btn primary" id="job-close">Done</button></div></div>
  <div id="job-running"><p class="note">Keep a-Shell open until it's done.</p><button class="btn" id="job-cancel">Cancel</button></div>
</div>

<div class="sheet" id="app-sheet" role="dialog" aria-label="App"><div class="grab"></div>
  <div class="hero"><div class="appicon" id="as-icon"></div><div><h2 id="as-name"></h2><p id="as-detail"></p></div></div>
  <div class="group"><button class="row" id="as-refresh"><span class="tile t-blue"><svg><use href="#i-refresh"/></svg></span><div class="grow name">Refresh</div></button>
  <button class="row" id="as-remove"><span class="tile t-red"><svg><use href="#i-doc"/></svg></span><div class="grow name" style="color:var(--bad)">Remove from this iPhone</div></button></div>
</div>

<div class="sheet" id="certs-sheet" role="dialog" aria-label="Certificates"><div class="grab"></div><h2>Certificates</h2><p class="note">Development certificates on your Apple ID. A free one can have two.</p><div class="group" id="certs-list"><div class="row note">Loading…</div></div>
  <button class="btn" data-action="cert.export"><svg><use href="#i-down"/></svg>Export the signing certificate</button></div>

<div class="toast" id="toast" role="status" aria-live="polite"></div>
<div class="stopped" id="stopped" role="alert"><div><h2>altpair stopped.</h2><p class="note">Go back to a-Shell and type altpair.</p></div></div>

<script>
(() => {
  "use strict";
  const base = location.pathname.replace(/\/+$/, "");
  const token = base.split("/").pop();
  const $ = id => document.getElementById(id);
  const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  let state = null, current = "install", lastTab = "install", choice = localStorage.getItem("altpair.app") || "altload";
  let guideIndex = 0, openSheet = null, pipStream = null, lastNotice = 0, lastJobDone = null, sheetApp = null;

  async function post(data) {
    const r = await fetch(base + "/action", {method:"POST", headers:{"Content-Type":"application/json","X-AltPair-Token":token}, body:JSON.stringify(data), cache:"no-store"});
    if (!r.ok) throw new Error("altpair couldn't do that.");
  }
  function toast(text) { const t = $("toast"); t.textContent = text; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 4500); }

  function show(name) {
    if (!$(name)) name = "install";
    current = name;
    document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === name));
    const tabs = ["install","apps","settings"];
    if (tabs.includes(name)) lastTab = name;
    document.body.classList.toggle("hide-tabs", !tabs.includes(name));
    document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === name));
    if (name === "guide") drawGuide();
    window.scrollTo(0, 0);
  }
  function sheet(id) {
    if (openSheet) $(openSheet).classList.remove("show");
    openSheet = id;
    if (id) { $(id).classList.add("show"); $("backdrop").classList.add("show"); }
    else $("backdrop").classList.remove("show");
    if (id === "certs-sheet") post({action:"cert.list"}).catch(() => {});
  }

  const guide = [
    {icon:"i-wifi", title:"Turn on the AltLoad tunnel", copy:"In WireGuard, add the AltLoad tunnel once, then switch it on. It lets altpair reach this iPhone.",
     extra:'<div class="btns" style="margin-bottom:6px"><button class="btn" data-action="open.altload-tunnel">Add the tunnel</button><button class="btn" data-action="open.wireguard">Open WireGuard</button></div>'},
    {icon:"i-link", title:"Pair this iPhone", copy:"altpair shows a code. In Settings › Privacy & Security › Developer Mode, tap Pair with AltLoad and type it. Only once.", extra:""},
    {icon:"i-person", title:"Sign in with your Apple ID", copy:"It signs the apps you install. A free Apple ID works. Your password goes only to Apple.", extra:""}];
  function drawGuide() {
    const g = guide[guideIndex];
    $("guide-icon").innerHTML = '<use href="#' + g.icon + '"/>';
    $("guide-title").textContent = g.title; $("guide-copy").textContent = g.copy; $("guide-extra").innerHTML = g.extra;
    [...$("guide-dots").children].forEach((d, i) => d.classList.toggle("on", i === guideIndex));
    $("guide-next").textContent = guideIndex === 2 ? "Get started" : "Next";
  }

  const STAGES = [["download","Download"],["sign","Sign"],["install","Install"],["handover","Finish"]];
  function letter(name) { return esc((name || "?").replace(/[^A-Za-z0-9]/g, "").slice(0, 1).toUpperCase() || "?"); }
  function appByKey(k) { return (state && state.catalog || []).find(a => a.key === k); }
  function daysLeft(expires) { if (!expires) return ""; const d = Math.ceil((expires * 1000 - Date.now()) / 86400000); return d <= 0 ? "Expired" : d === 1 ? "Expires in 1 day" : "Expires in " + d + " days"; }

  function render() {
    const s = state;
    const tunnelOk = s.ready.tunnel, pairOk = s.ready.pairing, dev = s.developer_mode, acct = s.account.signed_in;
    const ports = Object.values(s.tunnel || {});
    const dot = (id, ok, warn) => { $(id).className = "dot" + (ok ? " ok" : warn ? " warn" : ""); };
    dot("dot-tunnel", tunnelOk, !tunnelOk); $("setup-tunnel").textContent = tunnelOk ? "Connected" : ports.some(v => v === "listening") ? "Switch it on in WireGuard" : "Starting";
    $("fix-tunnel").hidden = tunnelOk;
    dot("dot-pair", pairOk, !pairOk); $("setup-pair").textContent = pairOk ? "Paired" : "Not paired yet"; $("fix-pair").hidden = pairOk;
    dot("dot-dev", dev === true, dev === false); $("setup-dev").textContent = dev === true ? "On" : dev === false ? "Off: turn it on and restart" : "Checked when connected"; $("fix-dev").hidden = dev === true;
    dot("dot-account", acct, !acct); $("setup-account").textContent = acct ? (s.account.email || "Signed in") : "Not signed in"; $("fix-account").hidden = acct;
    const ready = tunnelOk && pairOk && dev !== false && acct;
    const app = choice === "custom" ? {name:"Your IPA", about:"From a link"} : (appByKey(choice) || appByKey("altload") || {name:"AltLoad", about:""});
    $("hero-name").textContent = app.name; $("hero-icon").innerHTML = letter(app.name);
    $("pick-name").textContent = app.name; $("pick-about").textContent = app.about || ""; $("pick-icon").innerHTML = letter(app.name);
    $("install-label").textContent = "Install " + app.name;
    const busy = s.job && !s.job.done;
    $("install-button").disabled = !ready || busy;
    $("hero-status").textContent = busy ? s.job.message : ready ? "Ready to install" : "Finish the setup below first";
    $("install-note").textContent = ready ? (s.sign_in_apps && /altstore|sidestore|livecontainer/.test(choice) ? app.name + " will be signed in with your Apple ID." : "") : "";
    // Settings.
    $("set-account").textContent = acct ? (s.account.email || "Signed in") : "Not signed in";
    $("set-pair").textContent = pairOk ? "Paired" : "Not paired"; $("set-tunnel").textContent = tunnelOk ? "Connected" : "Off";
    $("set-dev").textContent = dev === true ? "On" : dev === false ? "Off" : "";
    $("toggle-signin").setAttribute("aria-checked", s.sign_in_apps ? "true" : "false");
    $("version").textContent = s.version || "";
    renderCatalog(); renderApps(); renderSignin(); renderPairing(); renderJob(); renderCerts();
    if (s.notice && s.notice.at !== lastNotice) { lastNotice = s.notice.at; toast(s.notice.text); }
  }
  function renderCatalog() {
    $("catalog").innerHTML = (state.catalog || []).map(a => '<button class="row" data-pick="' + esc(a.key) + '"><div class="appicon small">' + letter(a.name) + '</div><div class="grow"><div class="name">' + esc(a.name) + '</div><div class="detail">' + esc(a.about) + '</div></div>' + (a.key === choice ? '<span style="color:var(--accent)">✓</span>' : '') + '</button>').join("");
  }
  function renderApps() {
    const apps = state.apps || [];
    $("apps-empty").hidden = apps.length > 0; $("refresh-all").hidden = apps.length === 0;
    $("apps-list").innerHTML = apps.length ? '<div class="group">' + apps.map(a => {
      const left = daysLeft(a.expires), warn = /Expired|1 day|2 days/.test(left);
      return '<button class="row" data-app="' + esc(a.bundle_id) + '"><div class="appicon small">' + letter(a.name) + '</div><div class="grow"><div class="name">' + esc(a.name) + '</div><div class="detail' + (warn ? ' bad-text' : '') + '">' + esc((a.version ? a.version + " · " : "") + left) + '</div></div><span class="chev">›</span></button>';
    }).join("") + '</div>' : "";
  }
  function renderSignin() {
    const si = state.signin || {}, st = si.status;
    const show_ = (id, on) => { $(id).hidden = !on; };
    show_("si-form", st === "signed-out" || st === "error"); show_("si-busy", st === "signing-in");
    show_("si-code", st === "verification"); show_("si-team", st === "team-choice"); show_("si-done", st === "signed-in");
    $("si-error").textContent = st === "error" ? si.message : "";
    if (st === "signing-in") $("si-busy-text").textContent = si.message || "Talking to Apple…";
    if (st === "verification") {
      $("si-code-text").textContent = si.message || "Enter the code Apple sent you.";
      $("si-choices").innerHTML = (si.choices || []).map(c => '<button class="link" style="display:block;padding:8px 2px" data-answer="' + esc(c.value) + '">' + esc(c.label) + '</button>').join("");
    }
    if (st === "team-choice") $("si-teams").innerHTML = '<div class="group">' + (si.choices || []).map(c => '<button class="row" data-team="' + esc(c.value) + '"><div class="grow name">' + esc(c.label) + '</div><span class="chev">›</span></button>').join("") + '</div>';
    if (st === "signed-in") $("si-done-text").textContent = "Signed in as " + (si.email || state.account.email || "your Apple ID") + (si.team_name ? ". Team: " + si.team_name + "." : ".");
  }
  function renderPairing() {
    const p = state.pairing || {};
    $("pair-code").textContent = p.code ? p.code.slice(0,3) + " " + p.code.slice(3) : (p.status === "paired" ? "✓" : "--- ---");
    $("pair-message").textContent = p.message || "";
    $("pair-message").className = "center note" + (p.status === "paired" ? " ok-text" : p.status === "failed" ? " bad-text" : "");
    $("pair-attempt").textContent = p.attempt > 1 ? "Trying again (" + p.attempt + " of 6)" : "";
    const running = ["starting","waiting","code","wrong"].includes(p.status);
    $("pair-start").textContent = running ? "Cancel" : p.status === "paired" ? "Pair again" : "Start";
    $("pair-start").className = "btn" + (running ? "" : " primary");
    if (p.code) drawPip(p.code, p.message);
  }
  function renderJob() {
    const j = state.job;
    if (!j) { if (openSheet === "job-sheet") sheet(null); return; }
    if (openSheet !== "job-sheet" && (!j.done || lastJobDone !== j.started)) sheet("job-sheet");
    $("job-title").textContent = j.title; $("job-icon").innerHTML = letter(j.app && j.app.name || j.title.replace(/^\w+ /, ""));
    $("job-message").textContent = j.done ? (j.ok ? "Done" : "It stopped") : j.message;
    $("job-bar").style.width = (j.done && j.ok ? 100 : j.progress || 0) + "%";
    const order = STAGES.map(x => x[0]), at = order.indexOf(j.stage);
    $("job-steps").innerHTML = j.kind === "install" ? STAGES.map(([k, label], i) => {
      const done = j.done && j.ok || i < at, now = !j.done && i === at;
      return '<li class="' + (done ? "done" : now ? "now" : "") + '"><span class="dot' + (done ? " ok" : now ? " wait" : "") + '"></span>' + label + '</li>';
    }).join("") : "";
    const q = j.question;
    $("job-question").hidden = !q;
    if (q) { $("job-q-title").textContent = q.title; $("job-q-text").textContent = q.message; $("job-q-options").innerHTML = q.options.map(o => '<button class="btn" style="margin-top:8px" data-job-answer="' + esc(o) + '">' + esc(o) + '</button>').join(""); }
    $("job-end").hidden = !j.done; $("job-running").hidden = j.done;
    if (j.done) {
      $("job-result").textContent = j.result; $("job-result").className = j.ok ? "" : "bad-text";
      $("job-retry").hidden = j.ok || j.kind !== "install";
      $("job-trust").hidden = !(j.ok && j.kind === "install" && state.last_install && state.last_install.first);
    }
  }
  function renderCerts() {
    if (!state.certificates) return;
    $("certs-list").innerHTML = state.certificates.length ? state.certificates.map(c => '<div class="row"><div class="grow"><div class="name">' + esc(c.name || "Certificate") + (c.current ? ' <span class="note">(this one signs)</span>' : '') + '</div><div class="detail">Until ' + esc(c.expires ? new Date(c.expires * 1000).toLocaleDateString() : "?") + '</div></div><button class="link bad-text" data-revoke="' + esc(c.serial) + '">Revoke</button></div>').join("") : '<div class="row note">None yet. One is made with your first install.</div>';
  }

  function drawPip(code, message) {
    const ctx = $("pip-canvas").getContext("2d"); if (!ctx) return;
    const g = ctx.createRadialGradient(320, 0, 10, 320, 0, 420); g.addColorStop(0, "#0e204a"); g.addColorStop(1, "#000");
    ctx.fillStyle = g; ctx.fillRect(0, 0, 640, 352);
    ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.font = "300 84px -apple-system, sans-serif";
    ctx.fillText(code ? code.slice(0,3) + " " + code.slice(3) : "--- ---", 320, 190);
    ctx.font = "500 24px -apple-system, sans-serif"; ctx.fillStyle = "#a3b8d6"; ctx.fillText((message || "Waiting for Settings").slice(0, 48), 320, 250);
  }
  async function startPip() {
    const video = $("pip-video"), canvas = $("pip-canvas");
    if (!video.requestPictureInPicture || !canvas.captureStream) return;
    drawPip(state && state.pairing && state.pairing.code, state && state.pairing && state.pairing.message);
    if (!pipStream) { pipStream = canvas.captureStream(1); video.srcObject = pipStream; }
    try { await video.play(); await video.requestPictureInPicture(); } catch (_) {}
  }
  function stopPip() { if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {}); }

  async function refresh() {
    try {
      const r = await fetch(base + "/state", {headers:{"X-AltPair-Token":token}, cache:"no-store"});
      if (!r.ok) throw new Error();
      const prev = state && state.pairing && state.pairing.status;
      state = await r.json(); $("stopped").classList.remove("show");
      render();
      if (state.pairing.status === "paired" && prev && prev !== "paired") { stopPip(); toast("Paired."); setTimeout(() => { if (current === "pairing") show(lastTab); }, 1200); }
    } catch (_) { $("stopped").classList.add("show"); }
  }

  document.addEventListener("click", async e => {
    const el = e.target.closest("button, a"); if (!el) { if (e.target === $("backdrop")) sheet(null); return; }
    try {
      if (el.dataset.tab) { show(el.dataset.tab); post({screen: el.dataset.tab}).catch(() => {}); return; }
      if (el.dataset.tabGo) { show(el.dataset.tabGo); return; }
      if (el.dataset.go) { show(el.dataset.go); return; }
      if (el.hasAttribute("data-back")) { show(lastTab); return; }
      if (el.dataset.sheet) { sheet(el.dataset.sheet); return; }
      if (el.hasAttribute("data-close")) { sheet(null); return; }
      if (el.dataset.guide === "next") {
        if (guideIndex < 2) { guideIndex++; drawGuide(); }
        else { await post({action:"guide.skip"}); show("install"); }
        return;
      }
      if (el.dataset.action) {
        if (el.dataset.action === "guide.skip") { await post({action:"guide.skip"}); show("install"); return; }
        if (el.dataset.action === "guide.show") { await post({action:"guide.show"}); guideIndex = 0; show("guide"); return; }
        if (el.dataset.action === "open.developer-mode" && current === "pairing") startPip();
        await post({action: el.dataset.action}); return;
      }
      if (el.dataset.pick) { choice = el.dataset.pick; localStorage.setItem("altpair.app", choice); sheet(null); render(); return; }
      if (el.id === "ipa-url-go") { const u = $("ipa-url").value.trim(); if (!/^https:\/\//.test(u)) { toast("Paste a link that starts with https://"); return; } sheet(null); await post({action:"app.install-url", url:u}); return; }
      if (el.id === "install-button") {
        if (choice === "custom") { sheet("apps-sheet"); return; }
        await post({action:"app.install", key: choice}); return;
      }
      if (el.id === "si-go") {
        const email = $("si-email").value.trim(), pw = $("si-password").value;
        if (!email || !pw) { $("si-error").textContent = "Enter your Apple ID and password."; return; }
        $("si-password").value = ""; await post({action:"account.sign-in", email, password: pw}); return;
      }
      if (el.id === "si-otp-go") { const c = $("si-otp").value.trim(); if (!/^\d{6}$/.test(c)) { $("si-error").textContent = "Enter the six digits."; return; } $("si-otp").value = ""; await post({action:"account.answer", answer:c}); return; }
      if (el.dataset.answer) { await post({action:"account.answer", answer: el.dataset.answer}); return; }
      if (el.dataset.team) { await post({action:"account.choose-team", team_id: el.dataset.team}); return; }
      if (el.id === "si-out") { await post({action:"account.sign-out"}); return; }
      if (el.id === "pair-start") {
        const running = ["starting","waiting","code","wrong"].includes(state.pairing.status);
        await post({action: running ? "pair.cancel" : "pair.start"}); return;
      }
      if (el.id === "pair-settings") { startPip(); await post({action:"open.developer-mode"}); return; }
      if (el.id === "refresh-all") { await post({action:"apps.refresh", bundle_id:""}); return; }
      if (el.dataset.app) {
        const a = state.apps.find(x => x.bundle_id === el.dataset.app); if (!a) return;
        sheetApp = a; $("as-name").textContent = a.name; $("as-icon").innerHTML = letter(a.name);
        $("as-detail").textContent = (a.version ? a.version + " · " : "") + daysLeft(a.expires); sheet("app-sheet"); return;
      }
      if (el.id === "as-refresh") { sheet(null); await post({action:"apps.refresh", bundle_id: sheetApp.bundle_id}); return; }
      if (el.id === "as-remove") { if (!confirm("Remove " + sheetApp.name + " from this iPhone? Its data goes too.")) return; sheet(null); await post({action:"app.remove", bundle_id: sheetApp.bundle_id}); return; }
      if (el.id === "open-certs") { sheet("certs-sheet"); return; }
      if (el.dataset.revoke) { if (!confirm("Revoke this certificate? Apps signed with it stop opening until they're installed again.")) return; sheet(null); await post({action:"cert.revoke", serial: el.dataset.revoke}); return; }
      if (el.id === "toggle-signin") { await post({action:"setting.sign-in-apps", on: !state.sign_in_apps}); refresh(); return; }
      if (el.dataset.jobAnswer) { await post({action:"job.answer", answer: el.dataset.jobAnswer}); return; }
      if (el.id === "job-cancel") { if (confirm("Stop this?")) await post({action:"job.cancel"}); return; }
      if (el.id === "job-close") { lastJobDone = state.job && state.job.started; sheet(null); await post({action:"job.dismiss"}); return; }
      if (el.id === "job-retry") { lastJobDone = state.job && state.job.started; const k = state.job.app && state.job.app.key; await post({action:"job.dismiss"}); if (k && k !== "custom") await post({action:"app.install", key:k}); else sheet(null); return; }
    } catch (err) { toast(err.message || "altpair couldn't do that."); }
    finally { refresh(); }
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  window.addEventListener("pageshow", refresh);

  async function init() {
    await refresh();
    if (!state) return;
    if (location.hash === "#apps") show("apps");
    else if (location.hash === "#settings") show("settings");
    else if (!state.guide_complete) { show("welcome"); setTimeout(() => { if (current === "welcome") { guideIndex = 0; show("guide"); } }, 1500); }
    else show(state.tab || "install");
    setInterval(refresh, 1000);
  }
  init();
})();
</script>
</body>
</html>"""
