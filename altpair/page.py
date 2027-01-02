# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# The Picture in Picture keep-alive follows BariStore's page (MIT, see THIRD_PARTY_NOTICES.md).
"""altpair's page, shown inside a-Shell's own web view. It is laid out like
Apple's Settings in dark mode, with AltLoad's blue as the accent."""

import base64
import json
from pathlib import Path

from . import page_tools

_ASSETS = Path(__file__).resolve().parent / "assets"
_IMAGES = {
    "logo": "altload.png", "altstore": "app-altstore.png", "sidestore": "app-sidestore.png",
    "livecontainer": "app-livecontainer.png", "husk": "app-husk.png", "utm": "app-utm.png",
    "melonx": "app-melonx.png", "madeira": "app-madeira.png",
}


def _embedded():
    found = {}
    for key, name in _IMAGES.items():
        try:
            found[key] = "data:image/png;base64," + base64.b64encode((_ASSETS / name).read_bytes()).decode("ascii")
        except OSError:
            found[key] = ""
    return found


_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="dark">
<title>AltLoad</title>
<style>
:root{--bg:#000;--cell:#111215;--cell-hi:#1f2127;--sep:rgba(255,255,255,.12);--text:#fff;--dim:rgba(255,255,255,.55);--faint:rgba(255,255,255,.3);
--accent:#4a8bf5;--ok:#30d158;--bad:#ff5a5f;--warn:#ffa31a;--side:max(16px,env(safe-area-inset-left),env(safe-area-inset-right));color-scheme:dark}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
[hidden]{display:none!important}
html,body{margin:0;height:100%;background:var(--bg);color:var(--text);overflow:hidden;
font:400 17px/1.29 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",sans-serif;-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}
button,input{font:inherit;color:inherit;margin:0}
button{cursor:pointer;border:0;background:none;padding:0;text-align:start}
.lang{font:inherit;color:var(--accent);background:transparent;border:0;min-height:44px;max-width:46vw;padding:0 4px;-webkit-appearance:none;appearance:none}
[dir=rtl] .chev,[dir=rtl] .back svg{transform:scaleX(-1)}
a{color:inherit;text-decoration:none}
.screen{position:fixed;inset:0;overflow-y:auto;overflow-x:hidden;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;background:var(--bg);
transform:translateX(100%);visibility:hidden;transition:transform .36s cubic-bezier(.32,.72,0,1),visibility 0s .36s}
.screen.on{transform:none;visibility:visible;transition:transform .36s cubic-bezier(.32,.72,0,1)}
.screen.under{transform:translateX(-28%);visibility:visible;transition:transform .36s cubic-bezier(.32,.72,0,1)}
.screen.flat{transition:none}
.nav{position:sticky;top:0;z-index:4;height:calc(44px + env(safe-area-inset-top));padding:env(safe-area-inset-top) var(--side) 0;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;
background:transparent;border-bottom:.5px solid transparent;transition:background .15s,border-color .15s}
.scrolled .nav{background:rgba(22,22,24,.8);-webkit-backdrop-filter:saturate(180%) blur(20px);backdrop-filter:saturate(180%) blur(20px);border-bottom-color:var(--sep)}
.navtitle{font-size:17px;font-weight:600;opacity:0;transition:opacity .15s;white-space:nowrap;max-width:50vw;overflow:hidden;text-overflow:ellipsis}
.scrolled .navtitle{opacity:1}
.back{display:flex;align-items:center;gap:6px;min-height:44px;min-width:44px;color:var(--accent);font-size:17px;margin-left:-8px;padding-right:8px;overflow:hidden;white-space:nowrap}
.back svg{width:12px;height:21px;stroke:var(--accent);fill:none;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round;flex:none}
.back .bt{overflow:hidden;text-overflow:ellipsis}
.col{max-width:680px;margin:0 auto;padding:0 0 calc(env(safe-area-inset-bottom) + 40px)}
.large{font-size:34px;line-height:41px;font-weight:700;letter-spacing:.37px;margin:0;padding:2px var(--side) 8px}
.intro{color:var(--dim);font-size:15px;line-height:20px;padding:0 var(--side) 12px;margin:0}
.head{color:var(--dim);font-size:13px;line-height:18px;text-transform:uppercase;letter-spacing:-.08px;padding:0 calc(var(--side) + 16px) 6px;margin:25px 0 0}
.foot{color:var(--dim);font-size:13px;line-height:18px;padding:8px calc(var(--side) + 16px) 0;margin:0}
.group{background:var(--cell);border-radius:10px;margin:0 var(--side);overflow:hidden}
.group+.group{margin-top:35px}
.row{position:relative;display:flex;align-items:center;gap:12px;min-height:44px;padding:0 16px;width:100%;background:none}
.row.tall{min-height:60px;padding-top:8px;padding-bottom:8px}
.row+.row:before{content:"";position:absolute;top:0;right:0;left:var(--inset,16px);height:.5px;background:var(--sep)}
.row.ic{--inset:57px}
.row.ic.big{--inset:92px}
button.row:active,a.row:active{background:var(--cell-hi)}
.row .grow{flex:1;min-width:0}
.row .grow:not(.name){padding:11px 0}
.row .name{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .name.wrap{white-space:normal}
.row .sub{display:block;color:var(--dim);font-size:13px;line-height:18px;margin-top:1px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .sub.wrap{white-space:normal}
.row .value{color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:48%;flex:none}
.chev{flex:none;width:8px;height:14px;stroke:var(--faint);fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.center{justify-content:center;text-align:center}
.link{color:var(--accent)}.danger{color:var(--bad)}
.ico{width:29px;height:29px;border-radius:6.5px;flex:none;display:block;overflow:hidden}
.ico svg,.ico img{width:100%;height:100%;display:block}
.app{width:40px;height:40px;border-radius:9px;flex:none;display:block;overflow:hidden}
.app svg,.app img{width:100%;height:100%;display:block}
.avatar{width:60px;height:60px;border-radius:50%;flex:none;overflow:hidden}
.avatar svg,.avatar img{width:100%;height:100%;display:block}
.hero{display:flex;flex-direction:column;align-items:center;text-align:center;padding:4px var(--side) 18px}
.hero .big{width:96px;height:96px;border-radius:22px;margin-bottom:12px;display:block;overflow:hidden}
.hero .big svg,.hero .big img{width:100%;height:100%;display:block}
.hero h2{font-size:22px;line-height:28px;font-weight:700;margin:0;letter-spacing:.35px}
.hero p{color:var(--dim);font-size:15px;line-height:20px;margin:3px 0 0}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;margin:0 var(--side);width:calc(100% - 2*var(--side));min-height:50px;border-radius:12px;font-size:17px;font-weight:600;background:var(--cell);color:var(--accent);text-align:center}
.btn.primary{background:var(--accent);color:#fff}
.btn.primary:active{filter:brightness(.85)}
.colors{display:flex;flex-wrap:wrap;gap:12px;padding:14px 16px}
.colors button{width:44px;height:44px;border-radius:50%;display:grid;place-items:center}
.colors .check{stroke:#fff}
input[type=color]{width:44px;height:30px;border:0;background:none;padding:0}
textarea.field{height:auto;min-height:90px;padding:12px 0;font:inherit;color:inherit;resize:none}
.btn[disabled]{opacity:.4}
.btn+.btn,.btn+.group,.group+.btn{margin-top:12px}
#pair-own+.group,#pair-old+.group{margin-top:12px}
.foot+.group,.foot+.btn{margin-top:28px}
.switch{flex:none;width:51px;height:31px;border-radius:16px;background:rgba(120,120,128,.36);position:relative;transition:background .2s}
.switch:after{content:"";position:absolute;top:2px;left:2px;width:27px;height:27px;border-radius:50%;background:#fff;box-shadow:0 3px 8px rgba(0,0,0,.25),0 1px 1px rgba(0,0,0,.16);transition:transform .2s}
.switch[aria-checked=true]{background:var(--ok)}
.switch[aria-checked=true]:after{transform:translateX(20px)}
.field{flex:1;min-width:0;height:44px;background:none;border:0;outline:none;font-size:17px;padding:0}
.field::placeholder{color:var(--faint)}
.field.otp{letter-spacing:.4em;font-variant-numeric:tabular-nums}
.codebox{padding:22px 16px 18px;text-align:center}
.code{font-size:52px;line-height:58px;font-weight:300;letter-spacing:.1em;font-variant-numeric:tabular-nums;margin:0;padding-left:.1em}
.status{display:flex;align-items:center;justify-content:center;gap:8px;color:var(--dim);font-size:15px;line-height:20px;margin-top:8px}
.status.ok{color:var(--ok)}.status.bad{color:var(--bad)}
.num{flex:none;width:26px;height:26px;border-radius:50%;background:var(--accent);color:#fff;font-size:15px;font-weight:600;display:grid;place-items:center}
.state{width:12px;height:12px;border-radius:50%;flex:none;background:var(--faint)}
.state.ok{background:var(--ok)}.state.bad{background:var(--bad)}.state.wait{background:none;border:2px solid var(--accent);border-top-color:transparent;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.bar{height:4px;border-radius:2px;background:rgba(255,255,255,.14);overflow:hidden;margin:14px 16px 6px}
.bar span{display:block;height:100%;width:0;background:var(--accent);transition:width .3s}
.check{width:16px;height:16px;stroke:var(--accent);fill:none;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round;flex:none}
.report{margin:0;padding:12px 16px;font:12px/16px ui-monospace,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:60vh;overflow:auto;-webkit-user-select:text;user-select:text}
.map+.group{margin-top:12px}
.map{position:relative;height:320px;margin:0 var(--side);border-radius:14px;overflow:hidden;background:#1b1d22;touch-action:none;-webkit-user-select:none;user-select:none}
#lo-tiles{position:absolute;inset:0;filter:invert(1) hue-rotate(180deg) brightness(.92) contrast(.9)}
#lo-tiles img{position:absolute;left:0;top:0;width:256px;height:256px;pointer-events:none}
#lo-line{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#lo-line polyline{fill:none;stroke:var(--accent);stroke-width:4;stroke-linejoin:round;stroke-linecap:round}
#lo-pins{position:absolute;inset:0;pointer-events:none}
#lo-pins i{position:absolute;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;border:3px solid #fff;box-shadow:0 1px 5px rgba(0,0,0,.6);background:var(--accent)}
#lo-pins .me{background:var(--ok)}#lo-pins .stop{background:#e08a2e;width:22px;height:22px;margin:-11px 0 0 -11px;border-width:2px;color:#fff;font:600 12px/18px -apple-system,sans-serif;text-align:center}
.map .zoom{position:absolute;right:10px;top:10px;display:grid;gap:8px}
.map .zoom button{width:44px;height:44px;border-radius:12px;background:rgba(30,31,36,.92);font-size:24px;text-align:center}
.map .credit{position:absolute;left:8px;bottom:6px;font-size:11px;color:#fff;background:rgba(0,0,0,.55);border-radius:5px;padding:1px 6px}
input[type=range]{min-width:0;accent-color:var(--accent)}
.row .name.text{white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px;line-height:20px}
.shots{display:flex;gap:10px;overflow-x:auto;padding:16px var(--side) 0}
.shots:empty{display:none}
.shots img{height:360px;min-width:120px;border-radius:14px;background:var(--cell);flex:none}
.err{color:var(--bad);font-size:13px;line-height:18px;padding:8px calc(var(--side) + 16px) 0;margin:0}
.dim{color:var(--dim)}
.backdrop{position:fixed;inset:0;background:rgba(0,0,0,.5);opacity:0;pointer-events:none;transition:opacity .25s;z-index:20}
.backdrop.show{opacity:1;pointer-events:auto}
.sheet{position:fixed;left:0;right:0;bottom:0;z-index:21;max-width:680px;margin:0 auto;max-height:90%;overflow:auto;background:#1a1b1f;border-radius:14px 14px 0 0;padding:8px 0 calc(env(safe-area-inset-bottom) + 20px);transform:translateY(105%);visibility:hidden;transition:transform .36s cubic-bezier(.32,.72,0,1),visibility 0s .36s}
.sheet.show{transform:none;visibility:visible;transition:transform .36s cubic-bezier(.32,.72,0,1)}
.grab{width:36px;height:5px;border-radius:3px;background:rgba(255,255,255,.25);margin:0 auto 14px}
.sheet h2{font-size:20px;line-height:25px;font-weight:700;margin:0;text-align:center;padding:0 var(--side)}
.sheet .msg{color:var(--dim);font-size:15px;line-height:20px;text-align:center;margin:4px 0 0;padding:0 var(--side)}
.steps .row{min-height:44px}
.toast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 20px);width:max-content;max-width:calc(100% - 32px);background:rgba(44,44,48,.96);border-radius:14px;padding:12px 16px;font-size:15px;z-index:40;display:none;-webkit-backdrop-filter:blur(20px);backdrop-filter:blur(20px)}
.toast.show{display:block}
.stopped{position:fixed;inset:0;background:#000;display:none;place-items:center;text-align:center;padding:30px;z-index:50}
.stopped.show{display:grid}
.stopped h2{margin:0 0 6px}
.slide{margin:0 var(--side) 16px;height:150px;border-radius:14px;background:var(--cell);display:grid;place-items:center}
.slide svg{width:70px;height:70px;stroke:var(--accent);fill:none;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.dots{display:flex;justify-content:center;gap:7px;margin:4px 0 18px}
.dots i{width:7px;height:7px;border-radius:50%;background:rgba(255,255,255,.25)}
.dots i.on{background:#fff}
.welcome{min-height:100%;display:flex;align-items:center;justify-content:center;text-align:center;padding:30px}
.welcome img{width:120px;height:120px;border-radius:27px;margin-bottom:16px}
.welcome h1{font-size:34px;margin:0;font-weight:700}
.welcome p{color:var(--dim);margin:6px 0 0;font-size:15px}
#pip-wrap{position:fixed;width:2px;height:2px;right:0;bottom:0;overflow:hidden;opacity:.02;pointer-events:none}
#pip-wrap video,#pip-wrap canvas{width:2px;height:2px;display:block}
@media (max-width:340px){.large{font-size:30px;line-height:36px}.code{font-size:44px;letter-spacing:.06em}.row .value{max-width:42%}}
@media (prefers-reduced-motion:reduce){*{transition-duration:0s!important;animation-duration:0s!important;transition-delay:0s!important}.state.wait{animation:none;border-top-color:var(--accent)}}
</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
<defs>
<linearGradient id="g-blue" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4ea1ff"/><stop offset="1" stop-color="#0a64f0"/></linearGradient>
<linearGradient id="g-green" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#62dc7c"/><stop offset="1" stop-color="#2cb34b"/></linearGradient>
<linearGradient id="g-gray" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a2a2a9"/><stop offset="1" stop-color="#6b6b72"/></linearGradient>
<symbol id="i-wifi" viewBox="0 0 24 24"><path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/></symbol>
<symbol id="i-link" viewBox="0 0 24 24"><path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></symbol>
<symbol id="i-person" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></symbol>
<symbol id="chev" viewBox="0 0 8 14"><path d="M1 1l6 6-6 6"/></symbol>
</defs>
</svg>
<div id="pip-wrap" aria-hidden="true"><canvas id="pip-canvas" width="640" height="352"></canvas><video id="pip-video" muted playsinline webkit-playsinline></video></div>

<section class="screen" id="welcome"><div class="welcome"><div><img id="welcome-logo" alt="AltLoad"><h1>AltLoad</h1><p>altpair, for a-Shell</p><p>Created by Miraz Bakis</p></div></div></section>

<section class="screen" id="guide" data-title="Guide">
  <div class="nav"><select class="lang" data-lang aria-label="Language"></select><span class="navtitle"></span><button class="back" data-action="guide.skip" style="justify-self:end;margin:0;padding:0 0 0 8px">Skip</button></div>
  <div class="col">
    <div class="slide"><svg id="guide-icon"><use href="#i-wifi"/></svg></div>
    <h1 class="large" id="guide-title" style="font-size:28px;line-height:34px"></h1>
    <p class="intro" id="guide-copy" style="font-size:17px;line-height:22px"></p>
    <div id="guide-extra"></div>
    <div class="dots" id="guide-dots"><i></i><i></i><i></i></div>
    <button class="btn primary" data-guide="next" id="guide-next">Continue</button>
  </div>
</section>

<section class="screen on" id="settings" data-title="Settings">
  <div class="nav"><span></span><span class="navtitle">Settings</span><span></span></div>
  <div class="col">
    <h1 class="large">Settings</h1>
    <div class="group">
      <button class="row ic big" data-go="account" style="min-height:84px"><div class="avatar" id="set-avatar"></div><div class="grow"><span class="name" id="set-account-name" style="font-size:20px">Apple ID</span><span class="sub wrap" id="set-account-sub">Sign in to install apps</span></div><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <div class="group">
      <button class="row ic" data-go="install"><span class="ico" data-ic="app-installation"></span><span class="grow name">Install</span><span class="value" id="set-install"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="apps"><span class="ico" data-ic="background-app-refresh"></span><span class="grow name">My Apps</span><span class="value" id="set-apps"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="sources"><span class="ico" data-ic="sources"></span><span class="grow name">Sources</span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <div class="group">
      <button class="row ic" data-go="health"><span class="ico" data-ic="connection"></span><span class="grow name">Fix My Connection</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="vpn"><span class="ico" data-ic="vpn"></span><span class="grow name">VPN</span><span class="value" id="set-vpn"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="pairing"><span class="ico" data-ic="paired-devices"></span><span class="grow name">Pairing</span><span class="value" id="set-pair"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="devmode"><span class="ico" data-ic="developer-tools"></span><span class="grow name">Developer Mode</span><span class="value" id="set-dev"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="anisette"><span class="ico" data-ic="secure-element"></span><span class="grow name">Anisette</span><span class="value" id="set-anisette"></span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <div class="group">
      <button class="row ic" data-go="tools"><span class="ico" data-ic="jit"></span><span class="grow name">Tools</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="crashes"><span class="ico" data-ic="crash-reports"></span><span class="grow name">Crash Reports</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="history"><span class="ico" data-ic="history"></span><span class="grow name">History</span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <div class="group">
      <button class="row ic" data-go="portal"><span class="ico" data-ic="portal"></span><span class="grow name">Developer Portal</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="certs"><span class="ico" data-ic="person-passkey"></span><span class="grow name">Certificates</span><svg class="chev"><use href="#chev"/></svg></button>
      <div class="row"><span class="grow name">Sign in to installed apps</span><button class="switch" role="switch" id="toggle-signin" aria-checked="true" aria-label="Sign in to installed apps"></button></div>
    </div>
    <p class="foot">AltStore and SideStore get your Apple ID after they are installed.</p>
    <div class="group">
      <div class="row"><span class="grow name">Check for updates automatically</span><button class="switch" role="switch" id="toggle-updates" aria-checked="true" aria-label="Check for updates automatically"></button></div>
      <button class="row link" data-action="update.check">Check Now</button>
    </div>
    <p class="foot" id="update-note"></p>
    <div class="group">
      <button class="row ic" data-go="installing"><span class="ico" data-ic="app-installation"></span><span class="grow name">Installing</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="appearance"><span class="ico" data-ic="appearance"></span><span class="grow name">Appearance</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="settings-backup"><span class="ico" data-ic="backup"></span><span class="grow name">Backup &amp; Restore</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row ic" data-go="logs"><span class="ico" data-ic="crash-reports"></span><span class="grow name">Logs</span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <div class="group">
      <div class="row"><span class="grow name">Language</span><select class="lang" data-lang aria-label="Language"></select></div>
    </div>
    <div class="group">
      <button class="row ic" data-go="about"><span class="ico" data-ic="iphone-on-iphone"></span><span class="grow name">About</span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
  </div>
</section>

<section class="screen" id="install" data-title="Install">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Install</span><span></span></div>
  <div class="col">
    <div class="hero"><img class="big" data-logo alt="AltLoad"><h2 id="hero-name">AltLoad</h2><p id="hero-status"></p></div>
    <button class="btn primary" id="install-button"><span id="install-label">Install AltLoad</span></button>
    <p class="foot" id="install-note" style="text-align:center"></p>
    <p class="head">App</p>
    <div class="group"><button class="row ic tall" data-go="choose" style="--inset:68px"><span class="app" id="pick-icon"></span><div class="grow"><span class="name" id="pick-name"></span><span class="sub" id="pick-about"></span></div><svg class="chev"><use href="#chev"/></svg></button><button class="row" data-go="customize"><span class="grow name">Customize</span><span class="value" data-custom></span><svg class="chev"><use href="#chev"/></svg></button></div>
    <p class="head">Setup</p>
    <div class="group">
      <button class="row" data-go="vpn"><span class="state" id="dot-tunnel"></span><span class="grow name">VPN</span><span class="value" id="setup-tunnel"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row" data-go="pairing"><span class="state" id="dot-pair"></span><span class="grow name">Pairing</span><span class="value" id="setup-pair"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row" data-go="devmode"><span class="state" id="dot-dev"></span><span class="grow name">Developer Mode</span><span class="value" id="setup-dev"></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row" data-go="account"><span class="state" id="dot-account"></span><span class="grow name">Apple ID</span><span class="value" id="setup-account"></span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <p class="foot">Your Apple ID password goes only to Apple. altpair never saves it.</p>
  </div>
</section>

<section class="screen" id="choose" data-title="Choose an App">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Choose an App</span><span></span></div>
  <div class="col">
    <h1 class="large">Choose an App</h1>
    <div class="group" id="catalog"></div>
    <p class="head">Your own</p>
    <div class="group"><div class="row"><input class="field" id="ipa-url" type="url" inputmode="url" placeholder="https://example.com/app.ipa" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="IPA link"></div>
      <button class="row center link" id="ipa-url-go">Install from This Link</button></div>
    <div class="group"><button class="row center link" data-file="ipa"><span id="file-ipa">Choose an IPA File</span></button></div>
    <div class="group"><button class="row" data-go="customize"><span class="grow name">Customize</span><span class="value" data-custom></span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row" data-go="sources"><span class="grow name">Sources</span><svg class="chev"><use href="#chev"/></svg></button>
      <button class="row" data-go="certsign"><span class="grow name">Sign with a Certificate</span><svg class="chev"><use href="#chev"/></svg></button></div>
  </div>
</section>

<section class="screen" id="apps" data-title="My Apps">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">My Apps</span><span></span></div>
  <div class="col">
    <h1 class="large">My Apps</h1>
    <div class="group" id="apps-tools"><div class="row"><input class="field" id="ap-words" type="search" placeholder="Search" autocapitalize="none" autocorrect="off" aria-label="Search"></div>
      <div class="row"><span class="grow name">Sort</span><select class="lang" id="ap-sort" aria-label="Sort"><option value="expires">Expires First</option><option value="name">Name</option><option value="newest">Newest</option></select></div></div>
    <div class="group" id="apps-list"></div>
    <div class="group" id="apps-none"><div class="row tall"><div class="grow"><span class="name wrap">No apps yet</span><span class="sub wrap">Apps you install with altpair show here, with the days they have left.</span></div></div>
      <button class="row center link" data-go="install">Install an App</button></div>
    <div id="apps-refresh"><div class="group"><button class="row center link" id="refresh-all">Refresh All</button><button class="row center link" id="update-all" data-run="apps.update-all" hidden>Update All</button></div></div>
    <p class="foot">Free Apple IDs: apps last 7 days. Refresh every few days, or run altpair --refresh from a Shortcut with a-Shell's Execute Command.</p>
  </div>
</section>

<section class="screen" id="app" data-title="App">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle" id="app-navtitle"></span><span></span></div>
  <div class="col">
    <div class="hero"><span class="big" id="as-icon"></span><h2 id="as-name"></h2><p id="as-detail"></p></div>
    <div class="group" id="as-updates" hidden><button class="row center link" id="as-update"><span id="as-update-text">Update</span></button><button class="row center" id="as-skip">Skip This Update</button></div>
    <div class="group" id="as-opens"><button class="row center link" id="as-open">Open</button><button class="row center link" id="as-jit">Open with JIT</button></div>
    <div class="group"><div class="row"><input class="field" id="as-note-text" maxlength="200" placeholder="Add a Note…" aria-label="Add a Note…"><button class="link" style="min-height:44px" id="as-note-save">Save</button></div></div>
    <div class="group"><button class="row center link" id="as-backup">Back Up Its Data</button><button class="row center link" data-file="restore"><span id="as-restore">Restore a Backup</span></button></div>
    <div class="group"><button class="row center link" id="as-refresh">Refresh</button><button class="row center link" id="as-back" hidden>Put Data Back</button><button class="row center link" id="as-off">Deactivate</button><button class="row center danger" id="as-remove">Remove from This iPhone</button></div>
    <p class="foot" id="as-note">Removing an app also removes its data.</p>
  </div>
</section>

<section class="screen" id="account" data-title="Apple ID">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Apple ID</span><span></span></div>
  <div class="col">
    <h1 class="large">Apple ID</h1>
    <div id="si-form">
      <p class="intro">Your Apple ID signs the apps you install. A free one works. The password goes only to Apple.</p>
      <div class="group">
        <div class="row"><input class="field" id="si-email" type="email" inputmode="email" placeholder="Apple ID" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" aria-label="Apple ID"></div>
        <div class="row"><input class="field" id="si-password" type="password" placeholder="Password" autocomplete="new-password" aria-label="Password"></div>
      </div>
      <div style="height:20px"></div>
      <button class="btn primary" id="si-go">Sign In</button>
    </div>
    <div id="si-busy" hidden><div class="group"><div class="row"><span class="state wait"></span><span class="grow name wrap" id="si-busy-text">Talking to Apple</span></div></div></div>
    <div id="si-code" hidden>
      <p class="intro" id="si-code-text">Enter the code Apple sent you.</p>
      <div class="group"><div class="row"><input class="field otp" id="si-otp" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="------" aria-label="Verification code"></div></div>
      <div style="height:20px"></div>
      <button class="btn primary" id="si-otp-go">Continue</button>
      <div class="group" id="si-choices"></div>
    </div>
    <div id="si-team" hidden><p class="intro">Choose the team to sign with.</p><div class="group" id="si-teams"></div></div>
    <div id="si-done" hidden>
      <div class="group"><div class="row tall"><div class="avatar" style="width:44px;height:44px" id="done-avatar"></div><div class="grow"><span class="name" id="si-done-name"></span><span class="sub" id="si-done-text"></span></div></div></div>
      <div class="group"><button class="row center danger" id="si-out">Sign Out</button></div>
    </div>
    <p class="err" id="si-error" aria-live="polite"></p>
    <div class="group" id="si-cancel-box" hidden><button class="row center link" id="si-cancel">Cancel</button></div>
    <div id="si-accounts" hidden>
      <p class="head">Apple IDs</p>
      <div class="group" id="si-list"></div>
      <div class="group" id="si-add-box"><button class="row center link" id="si-add">Add Apple ID</button></div>
      <p class="foot">The checked Apple ID is used by default. Each app keeps the one that signed it.</p>
    </div>
  </div>
</section>

<section class="screen" id="vpn" data-title="VPN">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">VPN</span><span></span></div>
  <div class="col">
    <h1 class="large">VPN</h1>
    <p class="intro">altpair reaches this iPhone through a local VPN. Use either LocalDevVPN or WireGuard.</p>
    <div class="group"><div class="row tall"><span class="state" id="vpn-dot"></span><div class="grow"><span class="name" id="vpn-name">Checking</span><span class="sub wrap" id="vpn-sub"></span></div></div></div>
    <p class="head">Choose one</p>
    <div class="group">
      <div class="row tall"><div class="grow"><span class="name">LocalDevVPN</span><span class="sub wrap">Open the LocalDevVPN app and turn it on.</span></div></div>
      <div class="row tall"><div class="grow"><span class="name">WireGuard</span><span class="sub wrap">Add the AltLoad tunnel once, then turn it on in WireGuard.</span></div></div>
    </div>
    <div class="group">
      <button class="row link" data-action="open.altload-tunnel">Add the AltLoad Tunnel</button>
      <button class="row link" data-action="open.wireguard">Open WireGuard</button>
    </div>
    <p class="foot">Pairing needs Wi-Fi, not the VPN. You can pair first and turn the VPN on later.</p>
    <p class="foot">On mobile data (beta), altpair asks you to turn on Airplane Mode while it connects.</p>
  </div>
</section>

<section class="screen" id="pairing" data-title="Pairing">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Pairing</span><span></span></div>
  <div class="col">
    <h1 class="large">Pairing</h1>
    <div id="pair-own">
    <div class="group codebox"><p class="code" id="pair-code" aria-live="polite">--- ---</p><div class="status" id="pair-status"><span class="state" id="pair-dot"></span><span id="pair-message">Not paired yet.</span></div></div>
    <p class="foot" id="pair-attempt" style="text-align:center"></p>
    <p class="head">Steps</p>
    <div class="group steps">
      <div class="row tall"><span class="num">1</span><span class="grow name wrap">Tap Start Pairing below.</span></div>
      <div class="row tall"><span class="num">2</span><span class="grow name wrap">Tap Open Settings.</span></div>
      <div class="row tall"><span class="num">3</span><span class="grow name wrap">In Developer Mode, tap Pair with AltLoad and enter the code.</span></div>
    </div>
    <p class="foot">A small video window keeps altpair running while you are in Settings. Leave it open.</p>
    <div style="height:28px"></div>
    <button class="btn primary" id="pair-start">Start Pairing</button>
    <button class="btn" id="pair-settings">Open Settings</button>
    </div>
    <p class="intro" id="pair-old" hidden>This iOS can't pair by itself: that needs iOS 27. Import a pairing file made with a computer.</p>
    <div class="group"><button class="row link" data-file="pairing"><span class="grow name" id="pair-import">Import Pairing File</span></button><button class="row link" data-action="pairing.export">Export Pairing File</button></div>
    <p class="foot">A pairing file made with a computer (a .plist or .mobiledevicepairing). With a lockdown record in it, altpair connects with no VPN on Wi-Fi or Personal Hotspot.</p>
  </div>
</section>

<section class="screen" id="devmode" data-title="Developer Mode">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Developer Mode</span><span></span></div>
  <div class="col">
    <h1 class="large">Developer Mode</h1>
    <p class="intro">Apps signed by a free Apple ID need Developer Mode to open.</p>
    <div class="group"><div class="row"><span class="state" id="dev-dot"></span><span class="grow name">Status</span><span class="value" id="dev-value"></span></div></div>
    <div class="group"><button class="row link" data-action="open.developer-mode">Open Settings</button><button class="row link" data-run="devmode.show">Show the Switch in iOS Settings</button><button class="row link" data-run="devmode.on" data-ask="Turn on Developer Mode? This iPhone restarts.">Turn On and Restart</button></div>
    <p class="foot">Go to Privacy &amp; Security, then Developer Mode. Turn it on and restart the iPhone. iOS refuses to turn it on from here when you have a passcode. altpair can read the status once the iPhone is paired and the VPN is on.</p>
  </div>
</section>

<section class="screen" id="certs" data-title="Certificates">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">Certificates</span><span></span></div>
  <div class="col">
    <h1 class="large">Certificates</h1>
    <p class="intro">Development certificates on your Apple ID. A free one can have two.</p>
    <div class="group" id="certs-list"><div class="row dim">Loading</div></div>
    <div class="group"><button class="row link" data-action="cert.export">Export the Signing Certificate</button></div>
    <div class="group"><button class="row link" data-file="cert-import"><span class="grow name" id="cert-import">Import Certificate or Key</span></button>
      <div class="row" id="cert-password-row" hidden><input class="field" id="cert-password" type="password" placeholder="Password of the .p12" autocomplete="off" aria-label="Password of the .p12"></div>
      <button class="row center link" id="cert-import-go" hidden>Import</button></div>
    <p class="foot">Sign with the certificate altpair made on another device with this Apple ID, instead of revoking it. Export it there and import the .p12 here.</p>
  </div>
</section>

<section class="screen" id="about" data-title="About">
  <div class="nav"><button class="back" data-back><svg viewBox="0 0 12 21"><path d="M10.5 1.5L2 10.5l8.5 9"/></svg><span class="bt"></span></button><span class="navtitle">About</span><span></span></div>
  <div class="col">
    <div class="hero"><img class="big" data-logo alt="AltLoad"><h2>AltLoad</h2><p>altpair <span id="version"></span></p></div>
    <div class="group"><button class="row link" data-action="open.discord">Join the Discord</button></div>
    <div class="group">
      <button class="row" data-action="guide.show"><span class="grow name">Show the Guide Again</span><svg class="chev"><use href="#chev"/></svg></button>
      <a class="row" href="./license" target="_blank" rel="noreferrer"><span class="grow"><span class="name">Licence</span><span class="sub">GNU AGPL v3 or later</span></span><svg class="chev"><use href="#chev"/></svg></a>
      <a class="row" href="./notices" target="_blank" rel="noreferrer"><span class="grow"><span class="name">Credits</span><span class="sub">BariStore and the others</span></span><svg class="chev"><use href="#chev"/></svg></a>
      <a class="row" href="https://github.com/mirazbakis/AltPair" target="_blank" rel="noreferrer"><span class="grow name">Source Code</span><svg class="chev"><use href="#chev"/></svg></a>
      <a class="row" href="https://github.com/mirazbakis/AltPair/releases" target="_blank" rel="noreferrer"><span class="grow name">Release Notes</span><svg class="chev"><use href="#chev"/></svg></a>
      <a class="row" href="https://altload.org/altpair/" target="_blank" rel="noreferrer"><span class="grow name">Website</span><svg class="chev"><use href="#chev"/></svg></a>
      <button class="row" data-go="logs"><span class="grow name">Report a Problem</span><svg class="chev"><use href="#chev"/></svg></button>
    </div>
    <p class="foot" style="text-align:center">Created by Miraz Bakis</p>
  </div>
</section>

__SCREENS__
<div class="backdrop" id="backdrop"></div>

<div class="sheet" id="job-sheet" role="dialog" aria-label="Progress"><div class="grab"></div>
  <h2 id="job-title">Installing</h2><p class="msg" id="job-message">Starting</p>
  <div class="bar"><span id="job-bar"></span></div>
  <div class="group steps" id="job-steps" style="margin-top:14px"></div>
  <div id="job-question" hidden><div class="group" style="margin-top:14px"><div class="row tall"><div class="grow"><span class="name wrap" id="job-q-title"></span><span class="sub wrap" id="job-q-text"></span></div></div><div class="group" id="job-code-box" style="margin-top:12px" hidden><div class="row"><input class="field otp" id="job-code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="------" aria-label="Verification code"><button class="link" style="min-height:44px" id="job-code-go">Continue</button></div></div><span id="job-q-options"></span></div></div>
  <div id="job-end" hidden><p class="msg" id="job-result" style="margin-top:14px"></p>
    <div class="group" id="job-trust" hidden style="margin-top:14px"><div class="row tall"><div class="grow"><span class="name">One more step</span><span class="sub wrap">Open Settings, General, VPN &amp; Device Management, tap your Apple ID and tap Trust. Then open the app.</span></div></div></div>
    <button class="btn" id="job-retry" hidden style="margin-top:16px">Try Again</button>
    <button class="btn primary" id="job-close" style="margin-top:12px">Done</button></div>
  <div id="job-running"><p class="msg" style="margin-top:12px">Keep a-Shell open until it is done.</p><div class="group" style="margin-top:16px"><button class="row center danger" id="job-cancel">Cancel</button></div></div>
</div>

<div class="toast" id="toast" role="status" aria-live="polite"></div>
<div class="stopped" id="stopped" role="alert"><div><h2>altpair stopped.</h2><p class="dim">Go back to a-Shell and type altpair.</p></div></div>

<script>
(() => {
  "use strict";
  const ASSETS = __ASSETS__;
  const base = location.pathname.replace(/\/+$/, "");
  const token = base.split("/").pop();
  const $ = id => document.getElementById(id);
  const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const CHEV = '<svg class="chev"><use href="#chev"/></svg>';
  const CHECK = '<svg class="check" viewBox="0 0 16 16"><path d="M2.5 8.5l3.5 3.5 7.5-8.5"/></svg>';
  let state = null, stack = ["settings"], choice = localStorage.getItem("altpair.app") || "altload";
  let guideIndex = 0, openSheet = null, lastJobDone = null, sheetApp = null, lastNotice = 0, addingAccount = false;
  let sysIcons = {}, iconTries = 0;
  const sigs = {};
  // The texts are written in English and looked up here, whole or as a pattern with {0}.
  let words = null, patterns = [], language = "en";
  function tr(text) {
    if (!words || !text) return text;
    const key = String(text).trim();
    if (words[key]) return words[key];
    for (const [shape, to] of patterns) {
      const m = shape.exec(key);
      if (m) return to.replace(/\{(\d)\}/g, (_, n) => tr(m[+n + 1]));
    }
    const parts = key.split(/(?<=[.!?]) (?=[A-Z])/);
    return parts.length > 1 ? parts.map(tr).join(" ") : text;
  }
  function trAll(root) {
    if (!words) return;
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n; (n = walk.nextNode());) {
      if (n.parentElement.closest("script, style, [data-keep]")) continue;
      const to = tr(n.data); if (to !== n.data) n.data = to;
    }
    root.querySelectorAll("[placeholder], [aria-label], [data-title]").forEach(e => {
      for (const a of ["placeholder", "aria-label", "data-title"]) if (e.hasAttribute(a)) e.setAttribute(a, tr(e.getAttribute(a)));
    });
  }
  function offerLanguages(codes) {
    const named = ["en", ...codes].map(c => {
      let name = c;
      try { name = new Intl.DisplayNames([c], {type:"language"}).of(c) || c; } catch (_) {}
      return [c, name.charAt(0).toUpperCase() + name.slice(1)];
    }).sort((a, b) => a[1].localeCompare(b[1]));
    document.querySelectorAll("[data-lang]").forEach(e => {
      e.innerHTML = named.map(([c, n]) => '<option data-keep value="' + esc(c) + '">' + esc(n) + "</option>").join("");
      e.value = language;
      e.onchange = () => { localStorage.setItem("altpair.language", e.value); location.reload(); };
    });
  }
  async function loadWords() {
    try {
      const r = await fetch(base + "/words/" + (localStorage.getItem("altpair.language") || (navigator.languages || [navigator.language]).slice(0, 4).join(",")), {headers:headers(), cache:"no-store"});
      const found = await r.json();
      if (!r.ok) return;
      language = found.language;
      offerLanguages(found.all || []);
      if (!found.words) return;
      words = found.words;
      patterns = Object.keys(words).filter(k => k.includes("{0}")).sort((a, b) => b.length - a.length)
        .map(k => [new RegExp("^" + k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{\d\}/g, "([^]*?)") + "$"), words[k]]);
      document.documentElement.lang = language;
      if (/^(ar|ckb|dv|fa|he|ps|ur)$/.test(language)) document.documentElement.dir = "rtl";
      trAll(document.body);
    } catch (_) {}
  }
  const list = items => { try { return new Intl.ListFormat(language, {type:"conjunction"}).format(items); } catch (_) { return items.join(", "); } };
  const setHTML = (id, html) => { if (sigs[id] !== html) { sigs[id] = html; $(id).innerHTML = html; trAll($(id)); } };
  const setText = (id, text) => { const e = $(id); text = tr(text); if (e.textContent !== text) e.textContent = text; };

  function headers(extra) { return Object.assign({"X-AltPair-Token": token}, extra || {}); }
  async function post(data) {
    const r = await fetch(base + "/action", {method:"POST", headers:headers({"Content-Type":"application/json"}), body:JSON.stringify(data), cache:"no-store"});
    if (!r.ok) throw new Error("altpair couldn't do that.");
  }
  function toast(text) { const t = $("toast"); t.textContent = tr(text); t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 4500); }

  const GLYPHS = {
    "account": ["gray", '<circle cx="15" cy="11.5" r="4.6" fill="#fff"/><path d="M6.2 24.5c.9-5 4.3-7.2 8.8-7.2s7.9 2.2 8.8 7.2z" fill="#fff"/>'],
    "vpn": ["blue", '<g fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round"><circle cx="15" cy="15" r="8"/><ellipse cx="15" cy="15" rx="3.4" ry="8"/><path d="M7 15h16M8.2 10.5h13.6M8.2 19.5h13.6"/></g>'],
    "paired-devices": ["green", '<g fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 17a3.8 3.8 0 0 0 5.4 0l3-3a3.8 3.8 0 0 0-5.4-5.4l-1 1"/><path d="M17 13a3.8 3.8 0 0 0-5.4 0l-3 3a3.8 3.8 0 0 0 5.4 5.4l1-1"/></g>'],
    "developer-tools": ["gray", '<path fill="#fff" d="M20.6 7.2a5 5 0 0 0-6.2 6.3l-6.2 6.2a1.9 1.9 0 0 0 2.7 2.7l6.2-6.2a5 5 0 0 0 6.3-6.2l-3 3-2.300-.5-.6-2.300z"/>'],
    "person-passkey": ["blue", '<g fill="#fff"><circle cx="12" cy="10.5" r="3.7"/><path d="M5.2 22c.6-4.200 3.300-6 6.800-6 1 0 1.800.2 2.600.5l-.9 5.500z"/></g><g fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round"><circle cx="20.500" cy="15" r="2.600"/><path d="M20.500 17.600V24M20.500 21.500h2.300M20.500 23.800h1.800"/></g>'],
    "app-installation": ["blue", '<g fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 6.500v11.500M10.500 13.500L15 18l4.500-4.500M7.500 22.500h15"/></g>'],
    "background-app-refresh": ["gray", '<g fill="none" stroke="#fff" stroke-width="2.100" stroke-linecap="round" stroke-linejoin="round"><path d="M21.500 13A7 7 0 0 0 9 10.200M8.500 17A7 7 0 0 0 21 19.800"/><path d="M9.500 6.500v4h4M20.500 23.500v-4h-4"/></g>'],
    "sources": ["blue", '<g fill="none" stroke="#fff" stroke-width="2.1" stroke-linejoin="round"><path d="M15 7l8 4-8 4-8-4z"/><path d="M7 15l8 4 8-4M7 19l8 4 8-4" stroke-linecap="round"/></g>'],
    "crash-reports": ["gray", '<path fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="M6 16h4l2.500-7 4.500 13 2.500-6H24"/>'],
    "history": ["gray", '<g fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="15" cy="15" r="8"/><path d="M15 10.500V15l3 2"/></g>'],
    "jit": ["green", '<path d="M16.500 5.500l-8 11h6l-1.500 8 8.500-11.500h-6z" fill="#fff"/>'],
    "location": ["blue", '<path d="M23 7L7.500 13.700l6.600 2.200 2.200 6.600z" fill="#fff"/>'],
    "other": ["green", '<g fill="none" stroke="#fff" stroke-width="1.900" stroke-linejoin="round"><rect x="7" y="6" width="9" height="17" rx="2.200"/><path d="M19 9.500h1.500A2.200 2.200 0 0 1 22.700 11.700v9.100a2.200 2.200 0 0 1-2.200 2.200H19"/></g>'],
    "connection": ["green", '<path d="M8 15.500l4.600 4.600L22.500 10" fill="none" stroke="#fff" stroke-width="2.600" stroke-linecap="round" stroke-linejoin="round"/>'],
    "appearance": ["blue", '<circle cx="15" cy="15" r="8" fill="none" stroke="#fff" stroke-width="1.900"/><path d="M15 7a8 8 0 0 1 0 16z" fill="#fff"/>'],
    "backup": ["gray", '<g fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18.500V8M11 12l4-4 4 4M8 18v4h14v-4"/></g>'],
    "portal": ["blue", '<g fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M11 10l-5 5 5 5M19 10l5 5-5 5"/></g>'],
    "secure-element": ["blue", '<g fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round"><rect x="7" y="7" width="16" height="6.5" rx="2"/><rect x="7" y="16.500" width="16" height="6.5" rx="2"/><path d="M10.500 10.200h.1M10.500 19.700h.1"/></g>'],
    "iphone-on-iphone": ["gray", '<g fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"><rect x="9.500" y="5.500" width="11" height="19" rx="2.800"/><path d="M13.500 21.500h3"/></g>']};
  function svgIcon(name) {
    const g = GLYPHS[name] || GLYPHS["iphone-on-iphone"];
    return '<svg viewBox="0 0 30 30" aria-hidden="true"><rect width="30" height="30" fill="url(#g-' + g[0] + ')"/>' + g[1] + '</svg>';
  }
  function icon(name) { return sysIcons[name] ? '<img src="' + sysIcons[name] + '" alt="">' : svgIcon(name); }
  const NEUTRAL = '<svg viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" fill="url(#g-gray)"/><g fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"><rect x="11" y="11" width="7.500" height="7.500" rx="1.800"/><rect x="21.500" y="11" width="7.500" height="7.500" rx="1.800"/><rect x="11" y="21.500" width="7.500" height="7.500" rx="1.800"/><rect x="21.500" y="21.500" width="7.500" height="7.500" rx="1.800"/></g></svg>';
  function appIcon(nameOrKey) {
    if (state && state.options.simple_icons) return NEUTRAL;
    const n = String(nameOrKey || "").toLowerCase().replace(/[^a-z]/g, "");
    const hit = ["altload","altstore","sidestore","livecontainer","husk","utm","melonx","madeira"].find(k => n.indexOf(k) >= 0);
    if (!hit) return NEUTRAL;
    const src = hit === "altload" ? ASSETS.logo : ASSETS[hit];
    return src ? '<img src="' + src + '" alt="">' : NEUTRAL;
  }
  function paintIcons() {
    document.querySelectorAll("[data-ic]").forEach(e => { const html = icon(e.dataset.ic); if (e._h !== html) { e._h = html; e.innerHTML = html; } });
  }

  const currentScreen = () => stack[stack.length - 1];
  function layout(animate) {
    document.querySelectorAll(".screen").forEach(e => {
      const i = stack.indexOf(e.id);
      e.classList.toggle("flat", !animate);
      e.classList.toggle("on", i === stack.length - 1);
      e.classList.toggle("under", i >= 0 && i === stack.length - 2);
    });
  }
  function go(name) {
    if (!$(name) || name === currentScreen()) return;
    const prev = $(currentScreen()), e = $(name);
    stack.push(name);
    const label = e.querySelector(".bt"); if (label) label.textContent = prev.dataset.title || "Back";
    e.scrollTop = 0; e.classList.remove("scrolled");
    layout(true);
    (LOADS[name] || []).forEach(action => post({action}).then(refresh, () => {}));
    if (name === "guide") drawGuide();
  }
  function back() { if (stack.length > 1) { stack.pop(); layout(true); } }
  function reset(name) { stack = [name]; layout(false); }
  document.querySelectorAll(".screen").forEach(e => e.addEventListener("scroll", () => {
    const large = e.querySelector(".large");
    e.classList.toggle("scrolled", e.scrollTop > (large ? large.offsetTop - 4 : 8));
  }, {passive:true}));

  function sheet(id) {
    if (openSheet) $(openSheet).classList.remove("show");
    openSheet = id;
    if (id) { $(id).classList.add("show"); $("backdrop").classList.add("show"); }
    else $("backdrop").classList.remove("show");
  }

  const guide = [
    {icon:"i-wifi", title:"Turn on a VPN", copy:"altpair reaches this iPhone through a local VPN. Use LocalDevVPN, or add the AltLoad tunnel to WireGuard once and switch it on.",
     extra:'<div class="group" style="margin-bottom:16px"><button class="row link" data-action="open.altload-tunnel">Add the AltLoad Tunnel</button><button class="row link" data-action="open.wireguard">Open WireGuard</button></div>'},
    {icon:"i-link", title:"Pair this iPhone", copy:"altpair shows a code. In Settings, Privacy & Security, Developer Mode, tap Pair with AltLoad and enter it. You do this once.", extra:""},
    {icon:"i-person", title:"Sign in with your Apple ID", copy:"It signs the apps you install. A free Apple ID works. Your password goes only to Apple.", extra:""}];
  function drawGuide() {
    const g = guide[guideIndex];
    // Below iOS 27 the iPhone can't pair by itself.
    const old = guideIndex === 1 && state && state.ios > 0 && state.ios < 27;
    $("guide-icon").innerHTML = '<use href="#' + g.icon + '"/>';
    setText("guide-title", g.title); setText("guide-copy", old ? "Import a pairing file made with a computer, in Settings › Pairing. You do this once." : g.copy); $("guide-extra").innerHTML = g.extra; trAll($("guide-extra"));
    [...$("guide-dots").children].forEach((d, i) => d.classList.toggle("on", i === guideIndex));
    setText("guide-next", guideIndex === 2 ? "Get Started" : "Continue");
  }

  const STAGES = [["download","Download"],["sign","Sign"],["install","Install"],["handover","Finish"]];
  const appByKey = k => (state && state.catalog || []).find(a => a.key === k);
  function daysLeft(expires) { if (!expires) return ""; const d = Math.ceil((expires * 1000 - Date.now()) / 86400000); return tr(d <= 0 ? "Expired" : d === 1 ? "Expires in 1 day" : "Expires in " + d + " days"); }
  const endsSoon = expires => !!expires && expires * 1000 - Date.now() < 2 * 86400000;
  const dot = (id, cls) => { $(id).className = "state" + (cls ? " " + cls : ""); };

  const VPN = {
    direct: ["Not needed", "ok", "altpair connects with your pairing file on Wi-Fi or Personal Hotspot. The VPN is the backup."],
    checking: ["Checking", "", "altpair is looking for the VPN."],
    connected: ["Connected", "ok", "The VPN reaches altpair."],
    off: ["Not connected", "bad", "Turn on LocalDevVPN, or turn on the AltLoad tunnel in WireGuard."],
    other: ["Another VPN is on", "bad", "A VPN is on, but it doesn't reach altpair. Turn it off, then use LocalDevVPN or the AltLoad tunnel in WireGuard."]};

  function render() {
    const s = state;
    const pairOk = s.ready.pairing, dev = s.developer_mode, acct = s.account.signed_in;
    const vstate = (s.vpn && s.vpn.status) || "checking";
    const vpn = VPN[s.direct && vstate !== "connected" ? "direct" : s.ready.tunnel ? "connected" : vstate] || VPN.checking, vpnOk = s.ready.tunnel;
    $("pair-own").hidden = s.ios > 0 && s.ios < 27; $("pair-old").hidden = !$("pair-own").hidden;
    const email = s.account.email || "Signed in";
    setText("set-account-name", acct ? email : "Apple ID");
    setText("set-account-sub", !acct ? "Sign in to install apps" : s.accounts.length > 1 ? s.accounts.length + " Apple IDs saved" : s.signin && s.signin.team_name ? "Team: " + s.signin.team_name : "Signed in");
    setHTML("set-avatar", icon("account"));
    setText("set-vpn", vpn[0]); setText("set-pair", pairOk ? "Paired" : "Not paired");
    setText("set-dev", dev === true ? "On" : dev === false ? "Off" : "");
    setText("set-apps", (s.apps || []).length ? String(s.apps.length) : "");
    $("toggle-signin").setAttribute("aria-checked", s.sign_in_apps ? "true" : "false");
    $("toggle-updates").setAttribute("aria-checked", s.check_updates ? "true" : "false");
    setText("update-note", s.update || "altpair looks for new versions, and for new fixes to this one, when it opens.");
    setText("version", s.version || "");
    const app = appByKey(choice) || appByKey("altload") || {name:"AltLoad", about:"", key:"altload"};
    const missing = [];
    if (!vpnOk) missing.push(tr("the VPN"));
    if (!pairOk) missing.push(tr("pairing"));
    if (dev === false) missing.push(tr("Developer Mode"));
    if (!acct) missing.push(tr("your Apple ID"));
    const busy = s.job && !s.job.done, ready = missing.length === 0;
    setText("hero-name", app.name); setText("pick-name", app.name); setText("pick-about", app.about || "");
    setHTML("pick-icon", appIcon(app.key));
    setText("install-label", "Install " + app.name);
    const pairFirst = !pairOk && !busy; if (pairFirst) setText("install-label", "Pair This iPhone");
    $("install-button").disabled = !pairFirst && (!ready || busy);
    setText("hero-status", busy ? s.job.message : ready ? "Ready to install" : "Not ready yet");
    setText("install-note", ready ? (s.sign_in_apps && /altstore|sidestore|livecontainer/.test(app.key) ? app.name + " will be signed in with your Apple ID." : "") : "Still needed: " + list(missing) + ".");
    setText("set-install", ready ? "" : "Setup needed");
    dot("dot-tunnel", vpnOk ? "ok" : vstate === "checking" ? "wait" : "bad"); setText("setup-tunnel", vpn[0]);
    dot("dot-pair", pairOk ? "ok" : "bad"); setText("setup-pair", pairOk ? "Paired" : "Not paired");
    dot("dot-dev", dev === true ? "ok" : dev === false ? "bad" : ""); setText("setup-dev", dev === true ? "On" : dev === false ? "Off" : "Not checked");
    dot("dot-account", acct ? "ok" : "bad"); setText("setup-account", acct ? email : "Not signed in");
    dot("vpn-dot", vpnOk ? "ok" : vstate === "checking" ? "wait" : "bad");
    setText("vpn-name", vpn[0]); setText("vpn-sub", vpn[2]);
    dot("dev-dot", dev === true ? "ok" : dev === false ? "bad" : ""); setText("dev-value", dev === true ? "On" : dev === false ? "Off" : "Not checked");
    renderCatalog(); renderApps(); renderSignin(); renderPairing(); renderJob(); renderCerts(); renderCustom(); renderAnisette(); renderJit(); renderLocation(); renderOther(); renderMore(); setText("set-location", s.location && s.location.on ? "On" : ""); loadLists(); paintIcons();
    document.querySelectorAll("[data-logo]").forEach(e => { if (!e.getAttribute("src")) e.src = ASSETS.logo; });
    if (s.notice && s.notice.at !== lastNotice) { lastNotice = s.notice.at; toast(s.notice.text); }
  }
  function renderCatalog() {
    setHTML("catalog", (state.catalog || []).map(a => '<button class="row ic tall" data-pick="' + esc(a.key) + '" style="--inset:68px"><span class="app">' + appIcon(a.key) + '</span><div class="grow"><span class="name">' + esc(a.name) + '</span><span class="sub">' + esc(a.about) + '</span></div>' + (a.key === choice ? CHECK : '') + '</button>').join(""));
  }
  function renderApps() {
    const all = state.apps || [], words = $("ap-words").value.trim().toLowerCase();
    const apps = all.filter(a => !words || (a.name + " " + a.bundle_id + " " + a.note).toLowerCase().includes(words)).sort((a, b) => appSort === "name" ? a.name.localeCompare(b.name) : appSort === "newest" ? 0 : (a.expires || 1e12) - (b.expires || 1e12));
    if (appSort === "newest") apps.reverse();
    $("apps-tools").hidden = all.length < 6 && !words; $("update-all").hidden = all.filter(a => updateOf(a.bundle_id)).length < 2;
    $("apps-none").hidden = all.length > 0; $("apps-list").hidden = apps.length === 0; $("apps-refresh").hidden = all.length === 0;
    setHTML("apps-list", apps.map(a => {
      const left = a.deactivated ? tr("Deactivated") : daysLeft(a.expires), warn = !a.deactivated && endsSoon(a.expires);
      return '<button class="row tall" data-app="' + esc(a.bundle_id) + '" style="--inset:68px"><span class="app">' + appIcon(a.name) + '</span><div class="grow"><span class="name">' + esc(a.name) + '</span><span class="sub" style="' + (warn ? 'color:var(--bad)' : '') + '">' + esc((a.version ? a.version + " · " : "") + left) + '</span>' + (a.note ? '<span class="sub" data-keep>' + esc(a.note) + '</span>' : "") + '</div>' + (updateOf(a.bundle_id) ? '<span class="link">Update</span>' : '') + CHEV + '</button>';
    }).join(""));
    if (currentScreen() === "app" && sheetApp) {
      const a = all.find(x => x.bundle_id === sheetApp.bundle_id);
      if (a) { const off = a.deactivated; $("as-opens").hidden = off; $("as-back").hidden = !a.waiting; $("as-off").hidden = !off && (!a.has_ipa || !!a.signer); setText("as-off", off ? "Activate" : "Deactivate"); if (document.activeElement !== $("as-note-text") && !$("as-note-text").dataset.typed) $("as-note-text").value = a.note; }
      if (a) { sheetApp = a; const to = updateOf(a.bundle_id); $("as-updates").hidden = !to; if (to) setText("as-update-text", "Update to " + to); $("as-refresh").hidden = !!a.signer || a.deactivated; setText("as-note", a.deactivated ? "It frees a slot. altpair keeps its data and puts it back when you activate it." : a.signer ? "It is signed with your own certificate, so it can't be refreshed here." : "Removing an app also removes its data."); setText("as-detail", (a.version ? a.version + " · " : "") + daysLeft(a.expires)); }
    }
  }
  function renderSignin() {
    const si = state.signin || {}, st = si.status;
    const on = (id, v) => { $(id).hidden = !v; };
    const saved = state.accounts || [], idle = st === "signed-in" || st === "signed-out" || st === "error" || !st;
    const adding = addingAccount && st === "signed-in";
    on("si-form", adding || st === "signed-out" || st === "error" || !st); on("si-busy", st === "signing-in");
    on("si-code", st === "verification"); on("si-team", st === "team-choice"); on("si-done", st === "signed-in" && !adding);
    on("si-cancel-box", adding || (st === "error" && saved.length > 0));
    on("si-accounts", saved.length > 0 && idle); on("si-add-box", st === "signed-in" && !adding);
    setHTML("si-list", saved.map(a => '<div class="row"><button class="grow" data-use="' + esc(a.email) + '" aria-pressed="' + a.default + '" style="display:flex;align-items:center;gap:10px;min-height:44px"><span style="width:16px;display:flex;flex:none">' + (a.default ? CHECK : "") + '</span><span class="grow name" data-keep>' + esc(a.email) + '</span></button><button class="danger" style="min-height:44px;padding:0 4px" data-forget="' + esc(a.email) + '">Forget</button></div>').join(""));
    setText("si-error", st === "error" ? si.message : "");
    if (st === "signing-in") setText("si-busy-text", si.message || "Talking to Apple");
    if (st === "verification") {
      setText("si-code-text", si.message || "Enter the code Apple sent you.");
      setHTML("si-choices", (si.choices || []).map(c => '<button class="row link" data-answer="' + esc(c.value) + '">' + esc(c.label) + '</button>').join(""));
      $("si-choices").hidden = !(si.choices || []).length;
    }
    if (st === "team-choice") setHTML("si-teams", (si.choices || []).map(c => '<button class="row" data-team="' + esc(c.value) + '"><span class="grow name">' + esc(c.label) + '</span>' + CHEV + '</button>').join(""));
    if (st === "signed-in") {
      setText("si-done-name", si.email || state.account.email || "Apple ID");
      setText("si-done-text", si.team_name ? "Team: " + si.team_name : "Signed in");
      setHTML("done-avatar", icon("account"));
    }
  }
  const RUNNING = ["starting","waiting","code","wrong"];
  function renderPairing() {
    const p = state.pairing || {}, st = p.status;
    const bad = st === "failed" || st === "cancelled" || st === "wrong";
    setText("pair-code", st === "paired" ? "Paired" : p.code ? p.code.slice(0,3) + " " + p.code.slice(3) : "--- ---");
    $("pair-code").style.fontSize = st === "paired" ? "40px" : "";
    setText("pair-message", p.message || (st === "paired" ? "This iPhone is paired." : "Not paired yet."));
    $("pair-status").className = "status" + (st === "paired" ? " ok" : bad ? " bad" : "");
    dot("pair-dot", st === "paired" ? "ok" : bad ? "bad" : RUNNING.includes(st) ? "wait" : "");
    setText("pair-attempt", "");
    const running = RUNNING.includes(st);
    setText("pair-start", running ? "Cancel Pairing" : st === "paired" ? "Pair Again" : "Start Pairing");
    $("pair-start").className = "btn" + (running ? "" : " primary");
    pip.update(running ? (p.code || "") : "", tr(p.message || ""), running);
  }
  function renderJob() {
    const j = state.job; listen(j);
    if (j && j.done && j.ok && j.kind === "location") { lastJobDone = j.started; post({action:"job.dismiss"}).catch(() => {}); if (openSheet === "job-sheet") sheet(null); return; }
    if (!j) { if (openSheet === "job-sheet") sheet(null); return; }
    if (openSheet !== "job-sheet" && (!j.done || lastJobDone !== j.started)) sheet("job-sheet");
    setText("job-title", j.title);
    setText("job-message", j.done ? (j.ok ? "Done" : "It stopped") : j.message);
    $("job-bar").style.width = (j.done && j.ok ? 100 : j.progress || 0) + "%";
    const at = STAGES.map(x => x[0]).indexOf(j.stage);
    const HOW = {waiting:["", "Waiting"], working:[" wait", "Refreshing"], done:[" ok", "Done"], failed:[" bad", "Not refreshed"], gone:["", "Not on this iPhone"]};
    setHTML("job-steps", (j.apps || []).length ? j.apps.map(a => '<div class="row"><span class="state' + (HOW[a.state] || HOW.waiting)[0] + '"></span><span class="grow name" data-keep>' + esc(a.name) + '</span><span class="value">' + (HOW[a.state] || HOW.waiting)[1] + '</span></div>').join("") : /^(install|other)$/.test(j.kind) ? STAGES.map(([k, label], i) => {
      const done = j.done && j.ok || i < at, now = !j.done && i === at;
      return '<div class="row"><span class="state' + (done ? " ok" : now ? " wait" : "") + '"></span><span class="grow name">' + label + '</span></div>';
    }).join("") : "");
    $("job-steps").hidden = !/^(install|other)$/.test(j.kind) && !(j.apps || []).length;
    const q = j.question;
    $("job-question").hidden = !q; $("job-code-box").hidden = !(q && q.field);
    if (q) { setText("job-q-title", q.title); setText("job-q-text", q.message); setHTML("job-q-options", q.options.map(o => '<div class="group" style="margin-top:12px"><button class="row center link" data-job-answer="' + esc(o) + '">' + esc(o) + '</button></div>').join("")); }
    $("job-end").hidden = !j.done; $("job-running").hidden = j.done;
    if (j.done) {
      setText("job-result", j.result); $("job-result").style.color = j.ok ? "" : "var(--bad)";
      $("job-retry").hidden = j.ok || j.kind !== "install";
      $("job-trust").hidden = !(j.ok && j.kind === "install" && state.last_install && state.last_install.first);
    }
  }
  function renderCerts() {
    if (!state.certificates) { setHTML("certs-list", '<div class="row dim">Loading</div>'); return; }
    setHTML("certs-list", state.certificates.length ? state.certificates.map(c => '<div class="row tall"><div class="grow"><span class="name">' + esc(c.name || "Certificate") + (c.current ? ' <span class="dim">(signs now)</span>' : '') + '</span><span class="sub">Until ' + esc(c.expires ? new Date(c.expires * 1000).toLocaleDateString(language) : "?") + '</span></div><button class="danger" style="min-height:44px;padding:0 4px" data-revoke="' + esc(c.serial) + '">Revoke</button></div>').join("") : '<div class="row tall"><div class="grow"><span class="name wrap dim">None yet. One is made with your first install.</span></div></div>');
  }

  const pip = (() => {
    const canvas = $("pip-canvas"), video = $("pip-video"), ctx = canvas.getContext("2d");
    let wanted = false, code = "", text = "", flip = 0, timer = null, keep = null;
    try { if (canvas.captureStream) video.srcObject = canvas.captureStream(8); } catch (_) {}
    function draw() {
      if (!ctx) return;
      const g = ctx.createRadialGradient(320, 0, 10, 320, 0, 420); g.addColorStop(0, "#0e204a"); g.addColorStop(1, "#000");
      ctx.fillStyle = g; ctx.fillRect(0, 0, 640, 352);
      ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.font = "300 96px -apple-system, sans-serif";
      ctx.fillText(code ? code.slice(0,3) + " " + code.slice(3) : "--- ---", 320, 180);
      ctx.font = "500 24px -apple-system, sans-serif"; ctx.fillStyle = "#a3b8d6"; ctx.fillText((text || tr("AltLoad pairing")).slice(0, 46), 320, 250);
      flip ^= 1; ctx.fillStyle = flip ? "#0a1b4d" : "#0a1b4e"; ctx.fillRect(639, 351, 1, 1);
    }
    const mode = () => video.webkitPresentationMode || (document.pictureInPictureElement === video ? "picture-in-picture" : "inline");
    function enter() {
      try {
        if (video.webkitSupportsPresentationMode && video.webkitSupportsPresentationMode("picture-in-picture")) video.webkitSetPresentationMode("picture-in-picture");
        else if (video.requestPictureInPicture) video.requestPictureInPicture().catch(() => {});
      } catch (_) {}
    }
    function play() { const r = video.play(); if (r && r.catch) r.catch(() => {}); }
    video.addEventListener("webkitpresentationmodechanged", () => {
      if (mode() === "fullscreen") { try { video.webkitSetPresentationMode(wanted ? "picture-in-picture" : "inline"); } catch (_) {} }
    });
    video.addEventListener("pause", () => { if (wanted) play(); });
    document.addEventListener("visibilitychange", () => { if (wanted && document.hidden) play(); });
    function start() {
      wanted = true; draw();
      enter(); play();
      if (!timer) timer = setInterval(draw, 250);
      if (!keep) keep = setInterval(() => { if (wanted && video.paused) play(); }, 1000);
    }
    function stop() {
      if (!wanted && !timer) return;
      wanted = false; clearInterval(timer); clearInterval(keep); timer = keep = null;
      try { video.pause(); } catch (_) {}
      try {
        if (video.webkitSetPresentationMode && mode() !== "inline") video.webkitSetPresentationMode("inline");
        else if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {});
      } catch (_) {}
    }
    return {
      start,
      update(newCode, message, running) { code = newCode; text = message; if (wanted) { if (running) draw(); else stop(); } }
    };
  })();

__TOOLS__
  let lastPair = null;
  async function refresh() {
    try {
      const r = await fetch(base + "/state", {headers:headers(), cache:"no-store"});
      if (!r.ok) throw new Error();
      const prev = lastPair;
      state = await r.json(); $("stopped").classList.remove("show");
      lastPair = state.pairing.status;
      render();
      if (lastPair === "paired" && RUNNING.includes(prev)) toast("Paired.");
    } catch (_) { $("stopped").classList.add("show"); }
  }
  async function loadIcons() {
    try {
      const r = await fetch(base + "/icons", {headers:headers(), cache:"no-store"});
      if (!r.ok) return;
      const found = await r.json();
      if (found.icons && Object.keys(found.icons).length) { sysIcons = found.icons; if (state) render(); }
      if (found.state === "loading" && ++iconTries < 40) setTimeout(loadIcons, 1500);
    } catch (_) {}
  }
  function beacon(hidden) {
    fetch(base + "/visibility", {method:"POST", keepalive:true, headers:headers({"Content-Type":"application/json"}), body:JSON.stringify({hidden})}).catch(() => {});
  }

  document.addEventListener("click", async e => {
    const el = e.target.closest("button, a"); if (!el) { if (e.target === $("backdrop") && openSheet !== "job-sheet") sheet(null); return; }
    try {
      if (await toolClick(el)) return;
      if (el.id === "pair-start") {
        const running = RUNNING.includes(state.pairing.status);
        if (!running) pip.start();
        await post({action: running ? "pair.cancel" : "pair.start"}); return;
      }
      if (el.id === "pair-settings") {
        if (RUNNING.includes(state.pairing.status)) pip.start();
        await post({action:"open.developer-mode"}); return;
      }
      if (el.dataset.go) { go(el.dataset.go); return; }
      if (el.hasAttribute("data-back")) { back(); return; }
      if (el.dataset.guide === "next") {
        if (guideIndex < 2) { guideIndex++; drawGuide(); }
        else { await post({action:"guide.skip"}); reset("settings"); }
        return;
      }
      if (el.dataset.action) {
        if (el.dataset.action === "guide.skip") { await post({action:"guide.skip"}); reset("settings"); return; }
        if (el.dataset.action === "guide.show") { await post({action:"guide.show"}); guideIndex = 0; go("guide"); return; }
        await post({action: el.dataset.action}); return;
      }
      if (el.dataset.pick) { choice = el.dataset.pick; localStorage.setItem("altpair.app", choice); back(); render(); return; }
      if (el.id === "ipa-url-go") { const u = $("ipa-url").value.trim(); if (!/^https:\/\//.test(u)) { toast("Paste a link that starts with https://"); return; } await post({action:"app.install-url", url:u, options:chosen()}); return; }
      if (el.id === "install-button" && !state.ready.pairing) { go("pairing"); return; }
      if (el.id === "install-button") { await post({action:"app.install", key: choice, options:chosen()}); return; }
      if (el.id === "si-go") {
        const email = $("si-email").value.trim(), pw = $("si-password").value;
        if (!email || !pw) { setText("si-error", "Enter your Apple ID and password."); return; }
        $("si-password").value = ""; await post({action:"account.sign-in", email, password: pw}); addingAccount = false; return;
      }
      if (el.id === "si-add") { addingAccount = true; $("si-email").value = $("si-password").value = ""; renderSignin(); $("account").scrollTop = 0; return; }
      if (el.id === "si-cancel") {
        addingAccount = false; $("si-password").value = "";
        const a = state.accounts.find(x => x.default);
        if (state.signin.status === "error" && a) await post({action:"account.use", email:a.email});
        else renderSignin();
        return;
      }
      if (el.dataset.use) { addingAccount = false; await post({action:"account.use", email:el.dataset.use}); return; }
      if (el.dataset.forget) { await post({action:"account.forget", email:el.dataset.forget}); return; }
      if (el.id === "si-otp-go") { const c = $("si-otp").value.trim(); if (!/^\d{6}$/.test(c)) { setText("si-error", "Enter the six digits."); return; } $("si-otp").value = ""; await post({action:"account.answer", answer:c}); return; }
      if (el.dataset.answer) { await post({action:"account.answer", answer: el.dataset.answer}); return; }
      if (el.dataset.team) { await post({action:"account.choose-team", team_id: el.dataset.team}); return; }
      if (el.id === "si-out") { await post({action:"account.sign-out"}); return; }
      if (el.id === "refresh-all") { await post({action:"apps.refresh", bundle_id:""}); return; }
      if (el.dataset.app) {
        const a = state.apps.find(x => x.bundle_id === el.dataset.app); if (!a) return;
        sheetApp = a; $("as-note-text").dataset.typed = ""; setText("as-name", a.name); setText("app-navtitle", a.name); setHTML("as-icon", appIcon(a.name));
        setText("as-detail", (a.version ? a.version + " · " : "") + daysLeft(a.expires)); go("app"); return;
      }
      if (el.id === "as-refresh") { back(); await post({action:"apps.refresh", bundle_id: sheetApp.bundle_id}); return; }
      if (el.id === "as-remove") { if (!confirm(tr("Remove " + sheetApp.name + " from this iPhone? Its data goes too."))) return; back(); await post({action:"app.remove", bundle_id: sheetApp.bundle_id}); return; }
      if (el.dataset.revoke) { if (!confirm(tr("Revoke this certificate? Apps signed with it stop opening until they are installed again."))) return; await post({action:"cert.revoke", serial: el.dataset.revoke}); return; }
      if (el.id === "toggle-updates") { await post({action:"setting.check-updates", on: !state.check_updates}); return; }
      if (el.id === "toggle-signin") { await post({action:"setting.sign-in-apps", on: !state.sign_in_apps}); return; }
      if (el.dataset.jobAnswer) { await post({action:"job.answer", answer: el.dataset.jobAnswer}); return; }
      if (el.id === "job-cancel") { if (confirm(tr("Stop this?"))) await post({action:"job.cancel"}); return; }
      if (el.id === "job-close") {
        // The changes were for that app; the next one starts without them.
        if (state.job && state.job.ok && state.job.kind === "install" && changes()) resetCustom();
        lastJobDone = state.job && state.job.started; sheet(null); const kind = state.job && state.job.kind; await post({action:"job.dismiss"}); if (kind === "certificate" && currentScreen() === "certs") await post({action:"cert.list"}); return; }
      if (el.id === "job-retry") { lastJobDone = state.job && state.job.started; const k = state.job.app && state.job.app.key; await post({action:"job.dismiss"}); if (k && k !== "custom") await post({action:"app.install", key:k, options:chosen()}); else sheet(null); return; }
    } catch (err) { toast(err.message || "altpair couldn't do that."); }
    finally { refresh(); }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) beacon(true);
    else { beacon(false); refresh(); }
  });
  window.addEventListener("pageshow", refresh);

  async function init() {
    await loadWords();
    paintIcons();
    $("welcome-logo").src = ASSETS.logo;
    await refresh();
    if (!state) return;
    loadIcons();
    if (!state.guide_complete) { reset("welcome"); setTimeout(() => { if (currentScreen() === "welcome") { guideIndex = 0; reset("guide"); drawGuide(); } }, 1500); }
    setInterval(refresh, 1000);
  }
  init();
})();
</script>
</body>
</html>"""

PAGE = _TEMPLATE.replace("__SCREENS__", page_tools.SCREENS).replace("__TOOLS__", page_tools.SCRIPT).replace("__ASSETS__", json.dumps(_embedded()))
