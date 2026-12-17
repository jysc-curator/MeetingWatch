"""One trusted computer user can grant short-lived access to individual studio tabs."""

import argparse
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from pathlib import Path
import re
import secrets
import tempfile
import time

from .research_library import replace_file


CODE_SECONDS = 5 * 60
IDLE_SECONDS = 15 * 60
MAX_SECONDS = 8 * 3600
MAX_TABS = 8
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
VERIFIER = "reviewer.pending"


class AccessDenied(Exception):
    """A sign-in or authorization failure safe to report to the browser."""


def issue_code(port):
    """Run as the workspace owner. Only a digest crosses the local file boundary."""
    connection = HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        connection.request("GET", "/studio")
        reply = connection.getresponse()
        name = reply.getheader("X-Reviewer-Workspace", "")
        if reply.status != 200 or not re.fullmatch(r"meetingwatch-desk-[a-z0-9_]{8,64}", name):
            raise ValueError("Open the updated research workspace first.")
    finally:
        connection.close()
    # The server chooses a fresh private temporary directory on each start.
    folder = Path(tempfile.gettempdir()) / name
    if folder.is_symlink() or not folder.is_dir() or folder.resolve() != folder.parent.resolve() / name:
        raise ValueError("Run this from the same computer account as the workspace.")
    code = "".join(secrets.choice(ALPHABET) for _ in range(12))
    digest = sha256(code.encode()).hexdigest()
    replace_file(folder / VERIFIER, f"{int(time.time())} {digest}".encode())
    return "-".join([code[:4], code[4:8], code[8:]])


class ReviewerAccess:
    """All operations run under the trial lock, including the action they authorize."""

    def __init__(self, folder, clock=time.time):
        self.pending = Path(folder) / VERIFIER
        self.clock = clock
        self.sessions = {}
        self.failures = []

    def sign_in(self, code):
        now = self.clock()
        self.failures = [t for t in self.failures if 0 <= now - t < 60]
        if len(self.failures) >= 5:
            raise AccessDenied("Too many attempts. Wait one minute before trying again.")
        self.failures.append(now)
        invalid = "That code is invalid, expired or already used. Try the latest code or get a new one."
        if not isinstance(code, str) or not code.isascii() or len(code) > 32:
            raise AccessDenied(invalid)
        value = code.replace("-", "").replace(" ", "").strip().upper()
        try:
            issued, digest = self.pending.read_text("ascii").split()
            if (not 0 <= now - int(issued) < CODE_SECONDS or
                    not secrets.compare_digest(sha256(value.encode()).hexdigest(), digest)):
                raise AccessDenied(invalid)
            self.pending.unlink()
        except (OSError, ValueError, TypeError):
            raise AccessDenied(invalid) from None
        self.failures.clear()
        self.expire(now)
        if len(self.sessions) >= MAX_TABS:
            del self.sessions[min(self.sessions, key=lambda k: self.sessions[k][1])]
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (now, now)
        return token

    def expire(self, now):
        for key, (start, last) in list(self.sessions.items()):
            if not (0 <= now - last < IDLE_SECONDS and 0 <= now - start < MAX_SECONDS):
                del self.sessions[key]

    def require(self, key, *, active=False):
        now = self.clock()
        self.expire(now)
        if key not in self.sessions:
            raise AccessDenied("Reviewer access ended. Sign in with a new code to continue.")
        if active:
            self.sessions[key] = (self.sessions[key][0], now)

    def session(self, action, key, code):
        if action == "signIn" and not key:
            return {"session": self.sign_in(code)}
        self.require(key, active=action == "activity")
        if action == "signOutAll":
            self.sessions.clear()
            try:
                self.pending.unlink(missing_ok=True)
            except OSError:
                raise AccessDenied("Signed out. Stop the workspace to cancel an unused code.") from None
        elif action == "signOut":
            del self.sessions[key]
        elif action not in ("check", "activity"):
            raise ValueError("Unknown reviewer action.")
        return {}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--choose", action="store_true")
    args = parser.parse_args()
    try:
        port = int(input("Press Enter for saved research or type the studio port [8770]  ") or "8770") if args.choose else args.port
        if not 1 <= port <= 65535:
            raise ValueError
        code = issue_code(port)
    except (OSError, ValueError, HTTPException, EOFError):
        raise SystemExit("Open the updated workspace first. Check the port and use the same computer account.")
    print(f"\nMeetingWatch reviewer code for port {port}\n\n    {code}\n")
    print("Use once within 5 minutes. Keep this code private. Close this window after signing in.")
