# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The developer disk image below iOS 26.4: Xcode's personalized image, which
the image mounter takes with a ticket Apple's TSS signs for this device's
nonce. Protocol and TSS request read from jkcoxson/idevice (MIT):
mobile_image_mounter, tss."""

import hashlib
import os
import plistlib
import uuid

from .. import http, state
from ..log import line as log
from . import services

MOUNTER = ("com.apple.mobile.mobile_image_mounter.shim.remote",)
BASES = ("https://raw.githubusercontent.com/doronz88/DeveloperDiskImage/main/PersonalizedImages/"
         "Xcode_iOS_DDI_Personalized",
         "https://cdn.jsdelivr.net/gh/doronz88/DeveloperDiskImage@main/PersonalizedImages/"
         "Xcode_iOS_DDI_Personalized")
TSS_URL = "http://gs.apple.com/TSS/controller?action=2"
IMAGE, TRUSTCACHE, MANIFEST = "Image.dmg", "Image.dmg.trustcache", "BuildManifest.plist"


class MountError(Exception):
    pass


def needed(properties):
    """Whether this iOS takes the personalized image (before 26.4)."""
    try:
        version = [int(x) for x in str(properties.get("OSVersion") or "").split(".")[:2]]
    except ValueError:
        return False
    return (version + [0])[:2] < [26, 4]


def _fetch(client, name):
    folder = state.path("ddi-personalized")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data:
            return data
    except OSError:
        pass
    problem = "no answer"
    for base in BASES:
        try:
            r = client.get("%s/%s" % (base, name), timeout=900)
            data = r.read()
            if r.ok and data:
                with open(path + ".part", "wb") as f:
                    f.write(data)
                os.replace(path + ".part", path)
                return data
            problem = "HTTP %d" % r.status
        except http.HttpError as e:
            problem = str(e)
    raise MountError("Couldn't download %s (%s)." % (name, problem))


def _open(session):
    return services.ServiceConn.open(session, MOUNTER)


def _ask(session, value):
    s = _open(session)
    try:
        return s.request(value)
    finally:
        s.close()


def mounted(session):
    return bool(_ask(session, {"Command": "LookupImage", "ImageType": "Personalized"}).get("ImageSignature"))


def _number(value):
    if isinstance(value, str):
        return int(value, 16) if value.lower().startswith("0x") else int(value)
    return value


def tss_request(manifest, identifiers, nonce, ecid):
    """What Apple is asked to sign: the build identity of this board and chip."""
    board, chip = identifiers.get("BoardId"), identifiers.get("ChipID")
    identity = next((i for i in manifest.get("BuildIdentities") or []
                     if _number(i.get("ApBoardID")) == board and _number(i.get("ApChipID")) == chip), None)
    if identity is None:
        raise MountError("The developer disk image has nothing for this iPhone.")
    request = {"@HostPlatformInfo": "mac", "@VersionInfo": "libauthinstall-1033.0.2",
               "@UUID": str(uuid.uuid4()).upper(), "@ApImg4Ticket": True, "@BBTicket": True,
               "ApBoardID": board, "ApChipID": chip, "ApECID": ecid, "ApNonce": nonce, "ApProductionMode": True,
               "ApSecurityDomain": 1, "ApSecurityMode": True, "SepNonce": bytes(20), "UID_MODE": False}
    request.update({k: v for k, v in identifiers.items() if k.startswith("Ap,")})
    entries = identity.get("Manifest") or {}
    rules = (((entries.get("LoadableTrustCache") or {}).get("Info") or {}).get("RestoreRequestRules")) or []
    known = {"ApRawProductionMode": True, "ApCurrentProductionMode": True, "ApRawSecurityMode": True,
             "ApRequiresImage4": True}
    for name, entry in entries.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("Info"), dict) or entry.get("Trusted") is not True:
            continue
        signed = {k: v for k, v in entry.items() if k != "Info"}
        for rule in rules:
            conditions = rule.get("Conditions") or {}
            if all(known.get(k) is not None and known[k] == v for k, v in conditions.items()):
                signed.update({k: v for k, v in (rule.get("Actions") or {}).items() if v != 255 or v is True})
        signed.setdefault("Digest", b"")
        request[name] = signed
    return request


def _ticket(client, request):
    try:
        r = client.post(TSS_URL, headers={"Cache-Control": "no-cache", "Content-type": 'text/xml; charset="utf-8"',
                                          "User-Agent": "InetURL/1.0"},
                        body=plistlib.dumps(request, fmt=plistlib.FMT_XML), timeout=60)
        text = r.text()
    except http.HttpError as e:
        raise MountError("Apple's signing server: %s" % e) from e
    if "REQUEST_STRING=" not in text:
        raise MountError("Apple's signing server refused the disk image (%s)" % text[:200])
    ticket = plistlib.loads(text.split("REQUEST_STRING=", 1)[1].encode()).get("ApImg4Ticket")
    if not isinstance(ticket, bytes):
        raise MountError("Apple's answer has no ticket")
    return ticket


def ensure(session, client, progress):
    """Mounts the image unless it already is. True when it was mounted now."""
    if mounted(session):
        return False
    progress("Downloading the Developer Disk Image…")
    manifest = plistlib.loads(_fetch(client, MANIFEST))
    image, trustcache = _fetch(client, IMAGE), _fetch(client, TRUSTCACHE)
    progress("Mounting the Developer Disk Image…")
    try:
        reply = _ask(session, {"Command": "QueryPersonalizationManifest", "PersonalizedImageType":
                               "DeveloperDiskImage", "ImageType": "DeveloperDiskImage",
                               "ImageSignature": hashlib.sha384(image).digest()})
    except (services.ServiceError, OSError):
        reply = {}
    ticket = reply.get("ImageSignature")
    if not isinstance(ticket, bytes):
        identifiers = _ask(session, {"Command": "QueryPersonalizationIdentifiers"}).get("PersonalizationIdentifiers")
        nonce = _ask(session, {"Command": "QueryNonce",
                               "PersonalizedImageType": "DeveloperDiskImage"}).get("PersonalizationNonce")
        ecid = session.properties.get("UniqueChipID")
        if not isinstance(identifiers, dict) or not isinstance(nonce, bytes) or not isinstance(ecid, int):
            raise MountError("The iPhone didn't say what the disk image has to be signed for.")
        ticket = _ticket(client, tss_request(manifest, identifiers, nonce, ecid))
    s = _open(session)
    try:
        reply = s.request({"Command": "ReceiveBytes", "ImageType": "Personalized", "ImageSize": len(image),
                           "ImageSignature": ticket})
        if reply.get("Status") != "ReceiveBytesAck":
            raise MountError("The iPhone refused the disk image: %s" % reply.get("Error"))
        s.conn.write_all(image)
        reply = s.recv(300)
        if reply.get("Status") != "Complete":
            raise MountError("The disk image didn't arrive: %s" % reply.get("Error"))
        reply = s.request({"Command": "MountImage", "ImageType": "Personalized", "ImageSignature": ticket,
                           "ImageTrustCache": trustcache})
        if reply.get("Status") != "Complete":
            raise MountError("Couldn't mount the Developer Disk Image: %s" % (reply.get("DetailedError")
                                                                              or reply.get("Error")))
    finally:
        s.close()
    log("jit: developer disk image mounted")
    return True
