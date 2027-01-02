# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Command-line entry point for altpair."""

import argparse
import importlib.util
import os
import sys
import threading
import time

from . import __version__, ashell, commands, install, settings_icons, state, tunnel, vpn, web
from .log import line as log

PACKAGE_URLS = (
    "https://github.com/mirazbakis/AltPair/releases/latest/download/altpair.zip",
    "https://altload.org/altpair/altpair.zip",
)
INSTALL_SCRIPT_URL = "https://raw.githubusercontent.com/mirazbakis/AltPair/beta/install.sh"


def _parser():
    parser = argparse.ArgumentParser(
        prog="altpair",
        description="Install and refresh apps from a-Shell.",
    )
    parser.add_argument("--app", metavar="NAME", help="install an app: altload, sidestore, ..., an https link or an .ipa file")
    parser.add_argument("--refresh", action="store_true", help="refresh installed apps")
    parser.add_argument("--no-sign-in", action="store_true", help="skip in-app sign-in handover")
    parser.add_argument("--pause-vpn", action="store_true", help="pause while switching VPNs")
    teams = parser.add_mutually_exclusive_group()
    teams.add_argument("--team", metavar="ID", help="choose a developer team")
    teams.add_argument("--choose-team", action="store_true", help="choose a team again")
    parser.add_argument("--doctor", action="store_true", help="check this device")
    parser.add_argument("--terminal", action="store_true", help="use the text-only interface")
    parser.add_argument("--verbose", "-v", action="store_true", help="show diagnostic details")
    parser.add_argument("--mock", action="store_true", help="run the local interface with mocked device state")
    parser.add_argument("--version", "-V", action="version", version="altpair " + __version__)
    commands.add_arguments(parser)
    parser.add_subparsers(dest="command").add_parser("update", help="download and verify the latest altpair release")
    return parser


def _doctor():
    checks = [
        ("a-Shell or a-Shell mini", ashell.is_ashell()),
        ("WireGuard protocol self-test", not tunnel.self_test()),
        ("Tunnel handshake self-test", not tunnel.handshake_self_test()),
        ("Pairing record", os.path.isfile(state.path("pairing.plist"))
         or os.path.isfile(state.path("lockdown.plist"))),
        ("cryptography package", importlib.util.find_spec("cryptography") is not None),
    ]
    for label, good in checks:
        print("%s: %s" % (label, "OK" if good else "not ready"))
    print("Developer Mode: check on the device in Settings.")
    print("Live iPhone tunnel: not verified on this computer.")
    return 0 if all(value for _, value in checks[:3]) else 1


def _update():
    archive = state.path("update.zip")
    app_root = os.path.join(state.home(), "app")
    try:
        install.install_update(PACKAGE_URLS, INSTALL_SCRIPT_URL, archive, app_root)
    except (install.InstallError, OSError) as error:
        print("altpair update: " + str(error), file=sys.stderr)
        return 1
    launcher = os.path.join(app_root, "launcher")
    os.environ["PYTHONPATH"] = app_root + os.pathsep + os.environ.get("PYTHONPATH", "")
    os.execv(sys.executable, [sys.executable, "-m", "altpair"])


def _terminal():
    page_state = web.PageState()
    from .controller import PairingController
    controller = PairingController(page_state)
    print("altpair")
    while True:
        current = page_state.snapshot()
        print("\nTunnel: %s | Pairing: %s | Apple ID: %s" % (
            "connected" if current["ready"]["tunnel"] else "not ready",
            "paired" if current["ready"]["pairing"] else "not paired",
            "signed in" if current["account"]["signed_in"] else "not signed in",
        ))
        print("1 Pair this iPhone  2 Open Settings  3 Check status  q Quit")
        try:
            choice = input("> ").strip().lower()
        except EOFError:
            return 0
        if choice == "q":
            controller("pair.return")
            return 0
        if choice == "1":
            controller("pair.start")
            continue
        if choice == "2":
            controller("open.settings")
            continue
        if choice == "3":
            continue
        print("Choose 1, 2, 3 or q.")


def _open_page(mock=False, verbose=False, team_id="", choose_team=False):
    if not mock and not ashell.is_ashell():
        print("altpair runs inside a-Shell or a-Shell mini on your iPhone or iPad.", file=sys.stderr)
        return 1

    instance = web.claim_server_instance()
    if not instance.owned:
        if instance.existing_url:
            if mock:
                print(instance.existing_url, flush=True)
                return 0
            if ashell.show_page(instance.existing_url):
                return 0
        print("altpair is already starting. Go back to its page or try again in a moment.", file=sys.stderr)
        return 1

    page_state = web.PageState(mock=mock)
    from .controller import PairingController
    on_action = PairingController(
        page_state, mock=mock, team_id=team_id, choose_team=choose_team
    )
    server = None
    stop = threading.Event()
    tunnel_workers = []
    monitor = None
    try:
        page_state.icons = settings_icons.SystemIcons(enabled=False if mock else None)
        server, _ = web.start_server(state=page_state, on_action=on_action)
        instance.publish(server.url)
        def tunnel_status(port, status):
            page_state.set_tunnel_port(port, status)
            if verbose:
                print("WireGuard %d: %s" % (port, status), flush=True)

        tunnel_workers = tunnel.serve_tunnels(stop, tunnel_status)
        if mock:
            log("Mock mode enabled; only device and Apple responses are simulated.")
            print(server.url, flush=True)
            if verbose:
                print("Local mock interface is ready; press Ctrl-C to stop.", flush=True)
        else:
            if not ashell.show_page(server.url):
                raise OSError("a-Shell could not open its internal web view.")
            monitor = vpn.VpnMonitor(page_state.set_vpn, busy=page_state.job_active).start()
            page_state.on_visible = monitor.poke
            page_state.icons.start()
            threading.Thread(target=on_action.look_for_update, daemon=True).start()
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print("altpair: " + str(error), file=sys.stderr)
        return 1
    finally:
        stop.set()
        if monitor is not None:
            monitor.stop()
        on_action.close()
        if server is not None:
            server.shutdown()
            server.server_close()
        for worker in tunnel_workers:
            worker.join(timeout=2)
        instance.close()


def _headless(args):
    """--app and --refresh without the page, for Shortcuts: progress on
    stdout, questions asked in the terminal, exit code 0 when it worked."""
    page_state = web.PageState()
    from .signin import SignInController
    from .jobs import Jobs, JobError
    signin = SignInController(page_state, team_id=args.team or "", choose_team=args.choose_team)
    jobs = Jobs(page_state, signin)
    jobs.pause_vpn = args.pause_vpn

    def ask(title, message, options, until=None, field=False):
        print("%s: %s" % (title, message))
        for n, o in enumerate(options, 1):
            print("  %d. %s" % (n, o))
        try:
            pick = int(input("Choose a number: ").strip())
            return options[pick - 1]
        except (ValueError, IndexError, EOFError):
            return None
    jobs.ask = ask
    stop = threading.Event()
    workers = tunnel.serve_tunnels(stop, lambda port, status: page_state.set_tunnel_port(port, status))
    try:
        target = args.app or ""
        sign_in = not args.no_sign_in
        if args.refresh:
            started = jobs.refresh("")
        elif target.startswith("https://"):
            started = jobs.install_url(target, sign_in)
        elif target.endswith(".ipa") and os.path.isfile(target):
            started = jobs.install_file(os.path.abspath(target), sign_in)
        else:
            started = jobs.install_app(target, sign_in)
        if not started:
            print("Something else is running.", file=sys.stderr)
            return 1
        shown = ""
        while True:
            job = page_state.snapshot()["job"]
            if job and job["message"] != shown and not job["done"]:
                shown = job["message"]
                print(shown, flush=True)
            if job and job["done"]:
                print(job["result"], flush=True)
                return 0 if job["ok"] else 1
            time.sleep(0.3)
    except JobError as e:
        print(str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        jobs.cancel()
        return 1
    finally:
        stop.set()
        jobs.close()
        for worker in workers:
            worker.join(timeout=2)


def main(argv=None):
    args = _parser().parse_args(argv)
    install_options = (
        args.app, args.refresh, args.no_sign_in, args.pause_vpn, args.team, args.choose_team,
    )
    install_requested = any(install_options)
    if args.command == "update":
        if not ashell.is_ashell():
            print("altpair update runs inside a-Shell or a-Shell mini.", file=sys.stderr)
            return 1
        if install_requested or args.doctor or args.terminal or args.mock:
            print("altpair update cannot be combined with other options.", file=sys.stderr)
            return 2
        return _update()
    if args.command:
        print("Unknown command: " + args.command, file=sys.stderr)
        return 2
    if args.mock and (install_requested or args.doctor or args.terminal):
        print("--mock cannot be combined with device actions.", file=sys.stderr)
        return 2
    if args.doctor:
        return _doctor()
    named = commands.wanted(args)
    if named and not args.mock:
        if not ashell.is_ashell():
            print("altpair runs inside a-Shell or a-Shell mini on your iPhone or iPad.", file=sys.stderr)
            return 1
        return commands.main(named, args)
    if args.app or args.refresh:
        if not ashell.is_ashell():
            print("altpair runs inside a-Shell or a-Shell mini on your iPhone or iPad.", file=sys.stderr)
            return 1
        return _headless(args)
    if args.pause_vpn:
        print("--pause-vpn goes with --app.", file=sys.stderr)
        return 2
    if args.terminal:
        if not ashell.is_ashell():
            print("altpair runs inside a-Shell or a-Shell mini on your iPhone or iPad.", file=sys.stderr)
            return 1
        return _terminal()
    return _open_page(
        mock=args.mock, verbose=args.verbose, team_id=args.team or "",
        choose_team=args.choose_team,
    )


if __name__ == "__main__":
    raise SystemExit(main())
