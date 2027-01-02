# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The errors people run into most, with what they mean and what helps."""

# (what a message has in it, title, what to do). The more specific ones first.
ALL = (
    (("0xe8008021", "maximum number of installed apps", "MaximumNumberOfApps"), "Too many apps",
     "A free Apple ID can have 3 apps on an iPhone at once. Deactivate an app you don't need right now. altpair keeps its data."),
    (("maximum App ID limit", "maximum number of App IDs", "App ID limit", "no App ID left", "9120"), "No App IDs left",
     "A free Apple ID can register 10 App IDs a week, and every extension in an app uses one. Turn on Remove extensions in Customize, or wait until the oldest one expires. Developer Portal shows when."),
    (("7460", "already have a current", "maximum number of certificates"), "Too many certificates",
     "Another app made a certificate with this Apple ID. Import its .p12 in Certificates, or revoke it there. Apps signed with a revoked certificate have to be signed again."),
    (("Developer error 1102",), "The Apple ID's owner is too young",
     "Apple doesn't let this Apple ID sign apps because of its owner's age. Sign in with another Apple ID, such as a parent's."),
    (("Developer error 2160",), "The email isn't verified",
     "Sign in at account.apple.com, verify the email address there, then try again."),
    (("0xe8008015", "0xe800801a", "valid provisioning profile"), "The profile doesn't fit",
     "The profile doesn't cover this iPhone or this app. Install it again."),
    (("0xe8008018",), "Certificate revoked",
     "Apple revoked the certificate this app was signed with. Choose another one, or sign with your Apple ID."),
    (("0xe8008001", "0xe8008016", "0xe800801c", "failed to verify code signature", "ApplicationVerificationFailed"),
     "iOS doesn't accept the signature",
     "Turn on Remove extensions and undo the changes made in Customize. If only one IPA does this, download it again."),
    (("MismatchedApplicationIdentifier", "application-identifier entitlement", "MismatchedBundle"),
     "Another copy is in the way",
     "The app is already installed with another Apple ID or certificate, and iOS won't replace it. Delete that copy first. Its data goes with it, so back it up if you can."),
    (("DeviceOSVersionTooLow", "MinimumOSVersion", "requires a newer version of iOS"), "Your iOS is too old for it",
     "Pick an older version of the app, or update iOS."),
    (("(503)", "too many requests", "(429)"), "Apple is busy",
     "Apple turns sign-ins away for a while when there are too many. Wait 10 to 20 minutes before trying again."),
    (("-22406", "-20101", "password is incorrect", "wrong password"), "Wrong Apple ID or password",
     "Type your normal password, not an app-specific one. If you're sure it's right, sign in at account.apple.com once, then try again here."),
    (("-29004", "-45061", "-45054", "-80045", "-22410", "anisette"), "Apple refused the sign-in data",
     "Switch to another server in Settings › Anisette, then try again in a few minutes. If that doesn't help, tap Reset Anisette Data there."),
    (("-20209", "is locked", "has been locked"), "The Apple ID is locked", "Unlock it at iforgot.apple.com."),
    (("no longer accepts altpair's pairing", "InvalidHostID", "pair-verify"), "The pairing doesn't work any more",
     "iOS forgets pairings after an update or a reset of Location & Privacy. Pair again."),
    (("Connection refused", "Broken pipe", "Connection reset"), "altpair can't reach this iPhone",
     "Check that the VPN is on and that no other VPN is. Join Wi-Fi if you're on mobile data. Fix My Connection checks all of it."),
    (("Developer Disk Image",), "The Developer Disk Image is missing",
     "JIT, Location and opening apps need it. Check your internet connection and try again. After an iOS update, restart the iPhone first."),
    (("No space left", "InsufficientStorage", "not enough space"), "Not enough space",
     "An install needs about three times the app's size for a moment. Delete unused IPAs in Downloaded IPAs, or free up space in iOS Settings."),
)


def helped(text):
    """The message, after what helps against it."""
    low = text.lower()
    found = next((steps for signs, _, steps in ALL if any(s.lower() in low for s in signs)), "")
    return "%s %s" % (found, text) if found and found not in text else text


def listing():
    return [{"title": title, "steps": steps} for _, title, steps in ALL]
