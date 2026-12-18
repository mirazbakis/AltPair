# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Quick local check for altpair's two WireGuard loopback listeners.

Run `python3 ashell-check.py --selftest` for the cryptographic known answers,
or run it without arguments on the device to watch the loopback ports.
"""

import argparse
import threading
import time

from altpair import tunnel


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="run protocol known-answer tests")
    parser.add_argument("--seconds", type=int, default=15, help="how long to check the listeners")
    options = parser.parse_args(argv)
    failures = tunnel.self_test()
    handshake = tunnel.handshake_self_test()
    if failures or handshake:
        print("WireGuard self-test failed: %s" % (", ".join(failures) or handshake))
        return 1
    print("WireGuard cryptographic self-test passed.")
    if options.selftest:
        return 0

    stop = threading.Event()
    state = {}

    def report(port, message):
        state[port] = message
        print("127.0.0.1:%d: %s" % (port, message), flush=True)

    workers = tunnel.serve_tunnels(stop, report)
    try:
        stop.wait(max(1, options.seconds))
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for worker in workers:
            worker.join(timeout=2)
    for port in (tunnel.PORT, tunnel.OLDER_PORT):
        if state.get(port) != "listening":
            print("Port %d did not become available; close its current owner and retry." % port)
    print("This checks local listeners only; it does not confirm the iOS VPN route.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
