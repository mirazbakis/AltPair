# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# Copyright (c) 2026 BariStore contributors
# Modified by Miraz Bakis, 2026

"""GrandSlam (gsa.apple.com): URL bag, SRP-6a sign-in (s2k / s2k_fo), the
second factor (trusted devices, or a trusted number texted or called), and
the Xcode app token the developer services take. The password never leaves
this device: it only feeds PBKDF2 and the SRP proof. Request shapes follow
nab138/isideload (MIT)."""

import base64
import hashlib
import hmac
import json
import os
import plistlib
import threading
import time

from .. import accounts, client_config, crypto, http, srp, state
from ..log import line as log
from . import anisette

URL_BAG = "https://gsa.apple.com/grandslam/GsService2/lookup"
# The anisette server list SideStore and iloader read.
SERVER_LIST = "https://servers.sidestore.io/servers.json"


def http_client():
    """GrandSlam's client: HTTP/1.1 with its fields as written (title
    case), a fresh connection per request (GSA has answered reused ones with
    5xx: SideSign 35993d7, isideload f6a4d5d)."""
    return http.Client(timeout=60, fresh=True)


class LoginError(Exception):
    pass


class WrongPassword(LoginError):
    """-20101 / -22406, with Apple's own words. -22406 can also mean
    Apple is throttling, or did not believe the anisette identity."""

    def __str__(self):
        return ("Apple rejected the email or password (%s). If they are right, Apple may be limiting sign-ins: "
                "wait a while" % self.args[0])


class UnknownAccount(LoginError):
    """-20970: Apple has no account with this address. The password was not
    sent yet."""

    def __str__(self):
        return ("Apple does not know this Apple ID (%s). Check the address for a typo. The password was not checked, "
                "so there is no need to change it" % self.args[0])


class IdentityRefused(LoginError):
    """Apple refused this anisette identity (-80045/-80046/-23782/-22410/-29004)."""

    def __str__(self):
        return "Apple refused the sign-in identity (%s)" % self.args[0]


class IdentityMismatch(IdentityRefused):
    """-29004, "environment mismatch": Apple refuses many new identities this
    way, from every server and as every Mac, and keeps refusing the same ones.
    It does so before the password is checked, so another one can be tried."""


class IdentitiesRefused(IdentityRefused):
    def __str__(self):
        return ("Apple refused all the sign-in data altpair made (%s). It refuses most of it at the moment, before it "
                "looks at the Apple ID, so the password is not the problem. Try again, or try switching to another "
                "anisette server in Options" % self.args[0])


# New identities one server and claim may make after -29004. On 2026-12-26
# Apple took 3 of 58 new ones, each after 3 to 7 seconds.
NEW_IDENTITIES = 14
# 503 answers one server and claim may get in between.
BUSY_TRIES = 4
# Servers whose identities Apple may all refuse before sign-in stops.
REFUSED_SERVERS = 3

# The app the password requests come from. Since 2026-12-25 Apple answers
# those that name none with -20970 without looking the account up.
APP_NAME = (("X-Apple-I-Client-Bundle-Id", "com.mirazbakis.altpair"), ("X-Apple-Client-App-Name", "altpair"))


class ServiceRefused(LoginError):
    """Apple's front end answered HTTP 503: it refuses the client claimed."""

    def __str__(self):
        return ("Apple's sign-in server refused every client altpair can claim to be (%s). Try again later or "
                "update altpair" % self.args[0])


class NoCode(LoginError):
    """Apple asked for a code and could not send one: another client may get one."""

    def __str__(self):
        return ("Apple could not send a verification code (%s). Add a trusted phone number at account.apple.com, "
                "or wait a while and try again" % self.args[0])


class Stop(LoginError):
    """Retrying cannot help now (429, locked account)."""


class Cancelled(LoginError):
    def __str__(self):
        return "sign-in cancelled"


class Other(LoginError):
    pass


class Refused(Other):
    """Apple answered and refused (its Status, its token, HTTP 401)."""


class SessionEnded(LoginError):
    """Apple refused the saved session: only signing in again helps."""

    def __str__(self):
        return "Apple ended the saved sign-in (%s). Sign in again in Options." % self.args[0]


def check(response):
    status = response.get("Status") if isinstance(response.get("Status"), dict) else {}
    code = status.get("ec", 0) if isinstance(status.get("ec", 0), int) else 0
    if code == 0:
        return
    what = "%d %s" % (code, status.get("em") or "")
    log("gsa: Apple answered %s" % what)
    if code == -20970:
        raise UnknownAccount(what)
    if code in (-20101, -22406):
        raise WrongPassword(what)
    if code == -29004:
        raise IdentityMismatch(what)
    if code in (-80045, -80046, -23782, -22410):   # -22410: an identity provisioned under another client info
        raise IdentityRefused(what)
    if code == -20209:
        raise Stop("Apple locked this Apple Account for security reasons (%s); unlock it at iforgot.apple.com" % what)
    raise Refused("Apple error %s" % what)


def request_body(request):
    return {"Header": {"Version": "1.0.1"}, "Request": request}


def bare_plist(data):
    """A plist dictionary, also when Apple sends a bare <dict> without the
    <plist> root."""
    try:
        text = data.decode("utf-8").strip()
        if text.startswith("<dict"):
            data = ('<plist version="1.0">%s</plist>' % text).encode()
    except UnicodeDecodeError:
        pass
    try:
        d = plistlib.loads(data)
    except Exception:
        return None
    return d if isinstance(d, dict) else None


class UrlBagFailed(RuntimeError):
    """gsa.apple.com gave no URL bag: Apple, not the anisette server."""


class GrandSlam:
    def __init__(self, server, adv, claim, folder=None):
        self.http = http_client()
        a = anisette.Anisette.for_claim(server, adv, claim, folder)
        if a is None:
            raise RuntimeError("%s cannot sign in as %s" % (server, claim))
        self.anisette = a
        self.anisette_lock = threading.Lock()
        self.info = a.info
        self.recent = None
        try:
            r = self.http.get(URL_BAG, headers=self.base_headers(False))
            text = r.read()
            if not r.ok:
                raise http.HttpError("HTTP %d" % r.status)
            bag = plistlib.loads(text)
        except http.HttpError as e:
            raise UrlBagFailed("gsa.apple.com: %s" % e) from e
        except Exception as e:
            raise UrlBagFailed("Apple's URL bag: %s" % e) from e
        urls = bag.get("urls") if isinstance(bag, dict) else None
        if not isinstance(urls, dict):
            raise UrlBagFailed("Apple's URL bag has no urls")
        self.bag = urls

    def base_headers(self, as_json):
        kind = "application/json" if as_json else "text/x-xml-plist"
        return http.Headers([("Content-Type", kind), ("Accept", kind),
                             ("X-Mme-Client-Info", self.info["client_info"]),
                             ("User-Agent", self.info["user_agent"]),
                             ("X-Xcode-Version", client_config.get("customXcodeVersion") or "14.2 (14C18)"),
                             ("X-Apple-App-Info", "com.apple.gs.xcode.auth"),
                             ("X-Apple-I-SRL-NO", self.anisette.serial())])

    def url(self, key):
        v = self.bag.get(key)
        if not isinstance(v, str):
            raise RuntimeError("Apple's URL bag has no %s" % key)
        return v

    def plist_post(self, url, body, extra=None):
        headers = self.base_headers(False)
        if extra:
            headers.update(extra)
        data = plistlib.dumps(body, fmt=plistlib.FMT_XML)
        # A 429 is often momentary (iloader 2.3.4): ask again after 2 s and 5 s.
        for delay in (2, 5, None):
            try:
                r = self.http.post(url, headers=headers, body=data)
                text = r.read()
            except http.HttpError as e:
                raise RuntimeError(str(e)) from e
            if r.status == 429 and delay is not None:
                log("gsa: 429 from Apple; asking again in %d s" % delay)
                time.sleep(delay)
                continue
            break
        if not r.ok:
            # GrandSlam explains some refusals (401) in a plist with a Status.
            d = bare_plist(text)
            if d and isinstance(d.get("Response"), dict) and "Status" in d["Response"]:
                log("gsa: HTTP %d with a Status" % r.status)
                return d["Response"]
            raise RuntimeError("HTTP %d from Apple: %s" % (r.status, text[:200].decode("utf-8", "replace")))
        d = bare_plist(text)
        if d is None:
            raise RuntimeError("Apple answered with something that is not a plist: %s"
                               % text[:200].decode("utf-8", "replace"))
        return d["Response"] if isinstance(d.get("Response"), dict) else d

    def headers(self):
        with self.anisette_lock:
            return self.anisette.headers(self.http, self)

    def portal_headers(self):
        """Headers for the developer services, reused for 30 s: a refresh asks
        for many profiles at once, and each new set costs the anisette server
        a round trip."""
        with self.anisette_lock:
            if self.recent and time.monotonic() - self.recent[0] < 30:
                return self.recent[1]
            h = self.anisette.headers(self.http, self)
            self.recent = (time.monotonic(), h)
            return h

    def resync(self, sim):
        with self.anisette_lock:
            return self.anisette.headers(self.http, self, sim)


class Account:
    """What a signed-in account keeps (no password)."""

    def __init__(self, email="", adsid="", idms_token="", session_key=b"", c=b"", first_name="", last_name="",
                 xcode_token="", xcode_expiry_ms=0):
        self.email, self.adsid, self.idms_token = email, adsid, idms_token
        self.session_key, self.c = session_key, c
        self.first_name, self.last_name = first_name, last_name
        self.xcode_token, self.xcode_expiry_ms = xcode_token, xcode_expiry_ms
        self.ended = False      # the developer services refused its token (portal.SessionEnded)
        self.device = ""        # the Client Config it signed in with (client_config.device)

    def name(self):
        """The account holder's name as Apple has it, or ""."""
        return " ".join(n.strip() for n in (self.first_name, self.last_name) if isinstance(n, str) and n.strip())

    def save(self):
        d = {"email": self.email, "adsid": self.adsid, "GsIdmsToken": self.idms_token, "sk": self.session_key,
             "c": self.c, "firstName": self.first_name, "lastName": self.last_name, "xcodeToken": self.xcode_token,
             "xcodeExpiry": int(self.xcode_expiry_ms), "device": self.device}
        state.write_private(os.path.join(accounts.folder(self.email), "account.plist"),
                            plistlib.dumps(d, fmt=plistlib.FMT_XML))

    @classmethod
    def load(cls, email=None):
        """The saved session of an Apple ID, by default the checked one."""
        email = email or accounts.default()
        if not email:
            return None
        try:
            with open(os.path.join(accounts.folder(email), "account.plist"), "rb") as f:
                d = plistlib.load(f)
        except Exception:
            return None
        s = lambda k: d.get(k) if isinstance(d.get(k), str) else ""
        b = lambda k: bytes(d.get(k)) if isinstance(d.get(k), bytes) else b""
        a = cls(s("email"), s("adsid"), s("GsIdmsToken"), b("sk"), b("c"), s("firstName"), s("lastName"),
                s("xcodeToken"), d.get("xcodeExpiry") if isinstance(d.get("xcodeExpiry"), int) else 0)
        a.device = s("device")
        return a if a.email else None

    def token_fresh(self):
        return self.xcode_expiry_ms > time.time() * 1000 + 10 * 60 * 1000


def _session_hmac(key, label):
    return hmac.new(key, label.encode(), hashlib.sha256).digest()


def _gsa_failure(e):
    """HTTP failures from gsa.apple.com: a 503 is Apple refusing the request
    before it reads the anisette data, and a 429 left after the retries is
    throttling, so no other server would do better."""
    text = str(e)
    if "HTTP 503" in text:
        return ServiceRefused("HTTP 503")
    if "HTTP 429" in text:
        return Stop("Apple is limiting sign-ins for this account or network. Wait a while: every attempt can "
                    "extend the wait")
    if "HTTP 401" in text:
        return Refused(text)
    return Other(text)


def _resync_sim(response):
    """The resync data (base64) of a response whose Status asks for an
    anisette resync (hsc 434)."""
    status = response.get("Status")
    if not isinstance(status, dict) or status.get("hsc") != 434:
        return None
    v = status.get("X-Apple-I-MD-DATA")
    if isinstance(v, str):
        return v
    if isinstance(v, bytes):
        return base64.b64encode(v).decode()
    return None


def _post(gs, url, body):
    try:
        return gs.plist_post(url, body, dict(APP_NAME))
    except RuntimeError as e:
        raise _gsa_failure(e) from e


def _other(f, *args):
    try:
        return f(*args)
    except LoginError:
        raise
    except Exception as e:
        raise Other(str(e)) from e


# What srp_login ends in: ("logged_in", spd), ("devices", spd, sent) where
# `sent` means Apple pushed a code already (hsc 409), or ("phone", spd).

def srp_login(gs, email, password):
    url = _other(gs.url, "gsService")
    headers = _other(gs.headers)
    client = srp.Client(srp.GRANDSLAM)

    def init(h):
        return request_body({"A2k": client.public(), "cpd": h.cpd(), "o": "init", "ps": ["s2k", "s2k_fo"],
                             "u": email})

    r1 = _post(gs, url, init(headers))
    # Windows-library servers get hsc 434 (-22421) on a machine's first
    # sign-in, with resync data for ADI; once applied, the same request works.
    sim = _resync_sim(r1)
    if sim is not None:
        log("gsa: Apple asked for an anisette resync (hsc 434)")
        headers = _other(gs.resync, sim)
        r1 = _post(gs, url, init(headers))
    check(r1)

    def data(d, k):
        v = d.get(k)
        if not isinstance(v, bytes):
            raise Other("Apple's answer lacks %s" % k)
        return v

    salt, b_pub = data(r1, "s"), data(r1, "B")
    iterations, c = r1.get("i"), r1.get("c")
    if not isinstance(iterations, int):
        raise Other("no iteration count")
    if not isinstance(c, str):
        raise Other("no c")
    protocol = r1.get("sp") if isinstance(r1.get("sp"), str) else "s2k"
    if protocol not in ("s2k", "s2k_fo"):
        raise Other("Apple asked for an unsupported protocol: %s" % protocol)
    digest = hashlib.sha256(password.encode()).digest()
    pin = digest.hex().encode() if protocol == "s2k_fo" else digest
    derived = hashlib.pbkdf2_hmac("sha256", pin, salt, iterations, 32)
    x = srp.x_without_user(srp.GRANDSLAM, salt, derived)
    session = _other(client.process, email.encode(), salt, b_pub, x)

    r2 = _post(gs, url, request_body({"M1": session.client_proof, "c": c, "cpd": headers.cpd(), "o": "complete",
                                      "u": email}))
    check(r2)
    if not srp.same(data(r2, "M2"), session.server_proof):
        raise Other("Apple's server proof did not verify")
    sealed = data(r2, "spd")
    # isideload keys the session data on S, pysrp-based clients on H(S);
    # take whichever opens it (as the earlier Python sign-in did).
    spd = None
    for base in (session.premaster, hashlib.sha256(session.premaster).digest()):
        try:
            key, iv = _session_hmac(base, "extra data key:"), _session_hmac(base, "extra data iv:")[:16]
            spd = bare_plist(crypto.pkcs7_unpad(crypto.aes_cbc(key, iv, sealed, False)))
        except ValueError:
            spd = None
        if spd is not None:
            break
    if spd is None:
        raise Other("cannot decrypt Apple's session data")
    status = r2.get("Status") if isinstance(r2.get("Status"), dict) else {}
    au = status.get("au")
    if au == "trustedDeviceSecondaryAuth":
        log("gsa: Apple asks for a code from the trusted devices")
        return ("devices", spd, False)
    if au == "secondaryAuth":
        log("gsa: Apple asks for a code by phone")
        return ("phone", spd)
    # No second factor set up on the account: nothing more to do; `au=repair`
    # wins over `hsc==409` (SideStore/isideload), even when Apple sends no
    # `noTrustedDevices` and lists no trusted number.
    if au == "repair":
        log("gsa: no second factor on this Apple ID (repair)")
        return ("logged_in", spd)
    if au is not None:
        log("gsa: unknown extra step %s; continuing" % au)
    if status.get("hsc") == 409:
        log("gsa: Apple sent a code to the trusted devices (hsc 409)")
        return ("devices", spd, True)
    return ("logged_in", spd)


def _second_factor_headers(gs, spd, as_json):
    a = _other(gs.headers)
    h = gs.base_headers(as_json)
    h.update(dict(a.pairs()))
    s = lambda k: spd.get(k) if isinstance(spd.get(k), str) else ""
    h["X-Apple-Identity-Token"] = base64.b64encode(("%s:%s" % (s("adsid"), s("GsIdmsToken"))).encode()).decode()
    h["X-Apple-I-MD-RINFO"] = a.routing_info
    return h


# Where a second-factor code goes: ("devices",) or ("phone", id, call).
DEVICES = ("devices",)


class Ways:
    """The account's ways to get a code, from GET /auth: its trusted numbers
    [(id, how it shows, calls only)], and whether Apple says it has no
    trusted devices."""

    def __init__(self, numbers=(), no_devices=False):
        self.numbers, self.no_devices = list(numbers), no_devices


def ways_of(reply):
    numbers = []
    listed = reply.get("trustedPhoneNumbers") if isinstance(reply, dict) else None
    for n in listed if isinstance(listed, list) else []:
        if isinstance(n, dict) and isinstance(n.get("id"), int) and n["id"] >= 0:
            shown = n.get("numberWithDialCode") if isinstance(n.get("numberWithDialCode"), str) else \
                "your trusted number"
            numbers.append((n["id"], shown, n.get("pushMode") == "voice"))
    no_devices = isinstance(reply, dict) and reply.get("noTrustedDevices") is True
    return Ways(numbers, no_devices)


def _json(resp):
    try:
        v = json.loads(resp.read() or b"null")
        return v if isinstance(v, dict) else {}
    except (ValueError, http.HttpError):
        return {}


def account_ways(gs, spd):
    try:
        r = gs.http.get("https://gsa.apple.com/auth", headers=_second_factor_headers(gs, spd, True))
    except http.HttpError as e:
        raise Other(str(e)) from e
    reply = _json(r)
    ways = ways_of(reply)
    log("gsa: the account's ways (%d): %d trusted number(s), trusted devices %s, type %s" % (
        r.status, len(ways.numbers), "none" if ways.no_devices else "maybe", reply.get("authenticationType", "?")))
    return ways


def service_error(reply):
    """Apple's first `serviceErrors` entry of a JSON answer: (code, words)."""
    errors = reply.get("serviceErrors") if isinstance(reply, dict) else None
    if not isinstance(errors, list) or not errors or not isinstance(errors[0], dict):
        return None
    e = errors[0]
    text = lambda k: e.get(k) if isinstance(e.get(k), str) else ""
    return text("code"), ": ".join(t for t in (text("title"), text("message")) if t)


def send_code(gs, spd, way):
    """Asks Apple to send a code `way`: (None, way) when one is on its way
    (or the last one still holds), else (why Apple would not, way). The
    devices' request may be turned away (a bare 403) with a code pushed all
    the same. A number: PUT /auth/verify/phone, "sms" or "voice" (a call
    reads the code out); a 412 names the number Apple has when ours is not
    it (its id is not always 1, xtool #424); -22979/-22981 (codes sent
    recently) leave the last one valid; a bare 403 (Apple refusing the old
    Mac's client since October 2026) or e.g. -28248 is a refusal."""
    try:
        if way == DEVICES:
            r = gs.http.get(gs.url("trustedDeviceSecondaryAuth"), headers=_second_factor_headers(gs, spd, False))
            r.read()
            log("gsa: code to the trusted devices requested (%d)" % r.status)
            return None, way
        _, number, call = way
        mode = "voice" if call else "sms"
        for retried in (False, True):
            r = gs.http.put("https://gsa.apple.com/auth/verify/phone", headers=_second_factor_headers(gs, spd, True),
                            json={"phoneNumber": {"id": number}, "mode": mode})
            reply = _json(r)
            error = service_error(reply)
            log("gsa: code by %s to number %d requested (%d)%s" % (mode, number, r.status,
                                                                  ": %s %s" % error if error else ""))
            way = ("phone", number, call)
            if 200 <= r.status < 300:
                return None, way
            if r.status == 412:
                listed = ways_of(reply).numbers
                theirs = listed[0][0] if listed else None
                if theirs is not None and theirs != number and not retried:
                    number = theirs
                    continue
                return None, way
            if error and error[0] in ("-22979", "-22981"):
                return None, way
            return ("%s %s" % error if error else "HTTP %d" % r.status), way
        return None, way
    except (http.HttpError, RuntimeError) as e:
        raise Other(str(e)) from e


def check_code(gs, spd, way, code):
    """Whether Apple takes `code` for `way` (False: a wrong code)."""
    try:
        if way == DEVICES:
            h = _second_factor_headers(gs, spd, False)
            h["security-code"] = code
            reply = bare_plist(gs.http.get(gs.url("validateCode"), headers=h).read()) or {}
            try:
                check(reply)
                return True
            except Other as e:
                if "-21669" in str(e):
                    return False
                raise
        _, number, call = way
        r = gs.http.post("https://gsa.apple.com/auth/verify/phone/securitycode",
                         headers=_second_factor_headers(gs, spd, True),
                         json={"securityCode": {"code": code}, "phoneNumber": {"id": number},
                               "mode": "voice" if call else "sms"})
        reply = _json(r)
        if 200 <= r.status < 300:
            return True
        error = service_error(reply)
        if error and error[0] != "-21669":
            raise Other("Apple refused the code: %s %s" % error)
        return False
    except (http.HttpError, RuntimeError) as e:
        raise Other(str(e)) from e


class CodePrompt:
    """What the user is asked: where the code went, and the other ways
    [(answer, label)]: a trusted number texted ("text:<id>") or called
    ("call:<id>"), the trusted devices ("devices"), the same way again
    ("again")."""

    def __init__(self, message, options):
        self.message, self.options = message, options


def prompt(way, ways, hint=None):
    def shown(number):
        return next((s for i, s, _ in ways.numbers if i == number), "your trusted number")

    if way == DEVICES:
        sent = "Enter the code Apple sent to your Apple devices."
    elif way[2]:
        sent = "Apple is calling %s: enter the code it reads out." % shown(way[1])
    else:
        sent = "Enter the code Apple texted to %s." % shown(way[1])
    options = []
    for number, label, calls_only in ways.numbers:
        if not calls_only:
            options.append(("text:%d" % number, "Text %s" % label))
        options.append(("call:%d" % number, "Call %s" % label))
    if not ways.no_devices:
        options.append(("devices", "Send it to my Apple devices"))
    options.append(("again", "Send the code again"))
    return CodePrompt("%s %s" % (hint, sent) if hint else sent, options)


def answer_of(text):
    """("code", digits), ("way", way) or ("again",)."""
    text = text.strip()
    kind, _, rest = text.partition(":")
    if kind in ("text", "call") and rest.isdigit():
        return ("way", ("phone", int(rest), kind == "call"))
    if text == "devices":
        return ("way", DEVICES)
    if text == "again":
        return ("again",)
    return ("code", "".join(ch for ch in text if ch.isascii() and ch.isdigit()))


def second_factor(gs, spd, by_phone, sent, ask):
    """The second factor: a code from the trusted devices or a trusted number,
    with the other ways on offer (each number texted or called, the devices,
    the same again), as SideStore offers them. Apple refusing to
    send the code the way it asked for, or an account with nowhere to send
    one (no trusted number or device: an Apple ID made without a phone), is
    NoCode at once, so the other client is tried: Apple may not ask that one
    for a code."""
    ways = account_ways(gs, spd)
    if not ways.numbers and ways.no_devices:
        raise NoCode("this Apple ID has no trusted phone number or Apple device")
    if by_phone:
        # `secondaryAuth` names no number: the first that takes texts (Apple's id 1 when /auth lists none).
        first = next((n for n in ways.numbers if not n[2]), ways.numbers[0] if ways.numbers else None)
        way = ("phone", first[0], first[2]) if first else ("phone", 1, False)
    else:
        way = DEVICES
    send, chosen, hint = not sent, False, None
    for _ in range(8):
        if send:
            why, way = send_code(gs, spd, way)
            if why is not None:
                if not chosen:
                    raise NoCode(why)
                hint = "Apple did not send it that way (%s): choose another." % why
            send = False
        answer = ask(prompt(way, ways, hint))
        hint = None
        if answer is None:
            raise Cancelled()
        a = answer_of(answer)
        if a[0] == "way":
            way, send, chosen = a[1], True, True
        elif a[0] == "again":
            send, chosen = True, True
        elif len(a[1]) == 6:
            if check_code(gs, spd, way, a[1]):
                return
            hint = "That code was wrong. Try again."
        else:
            hint = "The code has 6 digits."
    raise Other("too many tries for the verification code")


def app_token(gs, account):
    app = "com.apple.gs.xcode.auth"
    headers = _other(gs.headers)
    checksum = hmac.new(account.session_key, b"apptokens" + account.adsid.encode() + app.encode(),
                        hashlib.sha256).digest()
    request = {"app": [app], "c": account.c, "checksum": checksum, "cpd": headers.cpd(), "o": "apptokens",
               "u": account.adsid, "t": account.idms_token}
    reply = _post(gs, _other(gs.url, "gsService"), request_body(request))
    check(reply)
    sealed = reply.get("et")
    if not isinstance(sealed, bytes):
        raise Refused("no encrypted token")
    if len(sealed) < 35 or sealed[:3] != b"XYZ":
        raise Refused("unknown app token format")
    try:
        opened = crypto.aes_gcm_open(account.session_key, sealed[3:19], sealed[19:], sealed[:3])
    except ValueError:
        raise Refused("cannot decrypt the app token")
    token = bare_plist(opened)
    if token is None:
        raise Refused("the app token is not a plist")
    if token.get("status-code") != 200:
        raise Refused("app token refused: %r" % token)
    entry = (token.get("t") or {}).get(app) if isinstance(token.get("t"), dict) else None
    if not isinstance(entry, dict):
        raise Refused("no xcode token")
    account.xcode_token = entry.get("token") if isinstance(entry.get("token"), str) else ""
    account.xcode_expiry_ms = entry.get("expiry") if isinstance(entry.get("expiry"), int) else 0


def login_on(gs, email, password, ask):
    """Full sign-in on one anisette server."""
    stage = srp_login(gs, email, password)
    for _ in range(2):
        if stage[0] == "logged_in":
            break
        if stage[0] == "devices":
            second_factor(gs, stage[1], False, stage[2], ask)
        else:
            second_factor(gs, stage[1], True, False, ask)
        stage = srp_login(gs, email, password)
    if stage[0] != "logged_in":
        raise Other("Apple kept asking for a second factor")
    spd = stage[1]
    s = lambda k: spd.get(k) if isinstance(spd.get(k), str) else ""
    b = lambda k: bytes(spd.get(k)) if isinstance(spd.get(k), bytes) else b""
    account = Account(email, s("adsid"), s("GsIdmsToken"), b("sk"), b("c"), s("fn"), s("ln"))
    account.device = client_config.device()
    app_token(gs, account)
    return account


def login_with_new_identities(gs, email, password, ask, host, status=lambda text: None):
    """login_on, with another identity each time Apple answers -29004. A 503 in
    between is a busy moment, not a refused claim: Apple read the one before."""
    busy = 0
    for left in range(NEW_IDENTITIES, -1, -1):
        try:
            while True:
                try:
                    return login_on(gs, email, password, ask)
                except LoginError as e:
                    if left == NEW_IDENTITIES or busy >= BUSY_TRIES or "HTTP 503" not in str(e.args[:1]):
                        raise
                    busy += 1
                    log("gsa: %s: Apple answered 503; trying again" % host)
                    time.sleep(busy)
        except IdentityMismatch as e:
            if not left:
                raise
            log("gsa: %s: %s; making a new identity" % (host, e.args[0]))
            status("Signing in to Apple (try %d)" % (NEW_IDENTITIES - left + 2))
            with gs.anisette_lock:
                gs.anisette.forget()


def _save_route(folder, server, claim, adv):
    """The server, the claim and what the server advertised: the saved
    session needs no answer from that server to go on through another."""
    try:
        state.write_private(os.path.join(folder, "anisette-server"), "%s\n%s\n%s\n%s" % (
            server, claim, adv["client_info"].strip(), adv["user_agent"].strip()))
    except OSError:
        pass


def saved_route(folder):
    """(server, claim, what it advertised or None) that signed the Apple ID of
    `folder` in last, or None. A route from before 1.4.4 has two lines."""
    try:
        with open(os.path.join(folder, "anisette-server"), encoding="utf-8") as f:
            lines = [l.strip() for l in f.read().splitlines()]
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or not lines[0]:
        return None
    claim = lines[1] if len(lines) > 1 and lines[1] in anisette.CLAIMS else anisette.ADVERTISED
    adv = {"client_info": lines[2], "user_agent": lines[3] if len(lines) > 3 else ""} \
        if len(lines) > 2 and lines[2] else None
    return lines[0], claim, adv


def candidate_servers(client, folder):
    """The server chosen in Options alone; else the saved server first, then
    ours, then macOS- and Windows-library servers from SideStore's live list
    (kind 2 and 1) we do not know yet."""
    c = anisette.chosen()
    if c:
        return [c]
    route = saved_route(folder)
    out = [route[0]] if route else []
    out += [s for s in anisette.SERVERS if s not in out]
    try:
        listed = client.get(SERVER_LIST, timeout=10).json().get("servers") or []
    except (http.HttpError, AttributeError):
        listed = []
    for s in listed:
        if isinstance(s, dict) and s.get("kind") in (1, 2) and isinstance(s.get("address"), str):
            a = s["address"].rstrip("/")
            if a.startswith("https://") and a not in out:
                out.append(a)
    return out


def login(email, password, ask, status, store_client):
    """Signs in through every server and claim in turn until one works.

    * HTTP 503 from Apple, or -80045/-80046/-23782/-22410: Apple refused that
      client or identity before looking at the password; the next claim or
      server is tried. A claim refused with 503 on two servers is skipped
      after that.
    * -29004: the identity is replaced and the same claim tried again, up to
      NEW_IDENTITIES times. Apple decides it by the identity, so the other
      claim is left out, and after REFUSED_SERVERS servers sign-in stops.
    * No code (NoCode): the other claim is tried; that claim is not tried
      again on other servers (Apple decides it by the client).
    * -20970 (no such account) stops at once.
    * -20101/-22406 (credentials) stop at once: more attempts with the
      same password risk a lock.
    * 429 and a locked account stop at once.
    * No URL bag from gsa.apple.com twice: Apple is not answering, which no
      other server changes (issue 53: "no anisette server answered" hid it)."""
    email = email.strip().lower()
    last = Other("no anisette server answered")
    refused, no_code, attempts, no_bag, mismatched = [], [], 0, 0, 0
    folder = accounts.folder(email)
    accounts.adopt_anisette(email)
    route = saved_route(folder)
    for server in candidate_servers(store_client, folder):
        try:
            adv = anisette.advertised(http_client(), server)
        except RuntimeError as e:
            log("gsa: %s" % e)
            # A server that does not answer says nothing about the sign-in:
            # Apple's answer to an earlier one is kept (issue 40: the last
            # server's 502 was all a failed sign-in said).
            if not attempts:
                last = Other(str(e))
            continue
        claims = list(anisette.CLAIMS)
        if route and route[0] == server:
            claims.remove(route[1])
            claims.insert(0, route[1])
        for claim in claims:
            if refused.count(claim) >= 2 or claim in no_code or not anisette.fits(adv, claim):
                continue
            try:
                gs = GrandSlam(server, adv, claim, folder)
            except UrlBagFailed as e:
                log("gsa: %s" % e)
                if not attempts:
                    last = Other(str(e))
                no_bag += 1
                if no_bag >= 2:
                    raise last
                continue
            host = server.removeprefix("https://")
            attempts += 1
            status("Signing in to Apple" if attempts == 1 else "Signing in to Apple (attempt %d)" % attempts)
            log("gsa: trying %s as %s (%s)" % (host, claim, gs.info["client_info"]))
            try:
                account = login_with_new_identities(gs, email, password, ask, host, status)
                _save_route(folder, server, claim, adv)
                return gs, account
            except ServiceRefused as e:
                log("gsa: %s as %s: %s" % (host, claim, e.args[0]))
                refused.append(claim)
                last = e
            except NoCode as e:
                log("gsa: %s as %s: Apple sent no code (%s)" % (host, claim, e.args[0]))
                no_code.append(claim)
                last = e
            except IdentityMismatch as e:
                with gs.anisette_lock:
                    gs.anisette.forget()
                last = e
                mismatched += 1
                if mismatched >= REFUSED_SERVERS:
                    raise IdentitiesRefused(e.args[0]) from e
                break
            except IdentityRefused as e:
                log("gsa: %s as %s: identity refused (%s)" % (host, claim, e.args[0]))
                with gs.anisette_lock:
                    gs.anisette.forget()
                last = e
            except WrongPassword:
                # It may be the identity Apple refused, and kept it would be
                # refused every time. The next sign-in makes a new one.
                with gs.anisette_lock:
                    gs.anisette.forget()
                raise
            except (UnknownAccount, Stop, Cancelled):
                raise
            except Other as e:
                log("gsa: %s as %s: %s" % (host, claim, e))
                last = e
    raise last


def resume(email=None):
    """Reuses an Apple ID's saved session (the checked one by default): refreshes the Xcode token without a
    password, with the anisette identity that signed in (the token belongs
    to it; anisette.Anisette asks another server for its headers when its
    own does not answer). SessionEnded when Apple refuses the session;
    RuntimeError when it could not be asked."""
    account = Account.load(email)
    if account is None:
        raise RuntimeError("not signed in")
    if account.device != client_config.device():
        raise SessionEnded("Client Config changed")
    folder = accounts.folder(account.email)
    server, claim, adv = saved_route(folder) or (anisette.chosen() or anisette.SERVERS[0], anisette.ADVERTISED, None)
    if adv is None:
        adv = anisette.advertised_for(http_client(), server, claim, folder)
    gs = GrandSlam(server, adv, claim, folder)
    if not account.token_fresh():
        try:
            app_token(gs, account)
        except (WrongPassword, UnknownAccount, IdentityRefused, Refused) as e:
            raise SessionEnded(e.args[0] if e.args else type(e).__name__) from e
        except LoginError as e:
            raise RuntimeError(str(e)) from e
        try:
            account.save()
        except OSError:
            pass
    return gs, account


def probe(server, claim):
    """Whether Apple takes `claim` through `server` right now, asked with a
    made-up account (Options › Run checks): -20970 means Apple read the
    request and looked the account up; HTTP 503 or -8004x mean it refused the
    client or identity. No real account or password is involved."""
    try:
        gs = GrandSlam(server, anisette.advertised(http_client(), server), claim)
    except RuntimeError as e:
        return str(e)
    email = "altpair.probe%s@icloud.com" % os.urandom(4).hex()
    try:
        login_on(gs, email, "not-a-password", lambda prompt: None)
        return "signed in?"
    except UnknownAccount:
        return "Apple accepts it"
    except IdentityMismatch as e:
        # About the identity made just now, not the claim: sign-in makes another.
        with gs.anisette_lock:
            gs.anisette.forget()
        return "Apple refused this identity (%s); sign-in makes a new one" % e.args[0]
    except ServiceRefused as e:
        return "Apple refuses it (%s)" % e.args[0]
    except LoginError as e:
        return "%s(%s)" % (type(e).__name__, e.args[0] if e.args else "")
