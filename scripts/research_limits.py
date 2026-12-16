"""Local workbench limits. No provider client, credentials or paid fallback."""

from copy import deepcopy
import json
from pathlib import Path
import re
import threading
import time

from .private_research import MAX_ATTEMPTS, MAX_PENDING, encode, fingerprint
from .research_library import replace_file


DAILY_ATTEMPTS = 12
WINDOW_SECONDS = 60
REQUESTS_PER_WINDOW = 8
DAY = 86400


class RequestLimit(Exception):
    def __init__(self, seconds):
        self.seconds = seconds
        super().__init__(f"Too many requests. Try again in {seconds} seconds. Approved guides are still available.")


def empty(day):
    return dict(day=day, attempts={}, paused=False, window=0, accepted=0)


def valid(state):
    counts = state["attempts"]
    return (state.keys() == empty(0).keys() and type(state["paused"]) is bool
            and all(type(state[k]) is int and state[k] >= 0 for k in ("day", "window", "accepted"))
            and state["accepted"] <= REQUESTS_PER_WINDOW and isinstance(counts, dict)
            and all(re.fullmatch("[a-f0-9]{64}", version) and type(n) is int and 1 <= n <= MAX_ATTEMPTS
                    for version, n in counts.items())
            and sum(counts.values()) <= DAILY_ATTEMPTS)


class RequestLimits:
    """One workbench per library. Persist reservations before handing work to a worker."""

    def __init__(self, folder=None, clock=time.time):
        self.clock = clock
        self.lock = threading.RLock()
        self.path = Path(folder) / "usage.json" if folder else None
        self.data = empty(int(clock()) // DAY)
        self.content = None
        self.failed = False
        # This is a local simulation. No external allowance is inferred from these numbers.
        self.ceiling = DAILY_ATTEMPTS
        self.totals = dict(submitted=0, limited=0, queued=0, shared=0, reused=0, blocked=0)
        if self.path:
            marker = self.path.with_name(".usage-started")
            try:
                if self.path.exists() or marker.exists():
                    self.content = self.path.read_bytes()
                    saved = json.loads(self.content)
                    if not valid(saved["usage"]) or fingerprint(saved["usage"]) != saved["sha256"]:
                        raise ValueError("Invalid usage file")
                    self.data = saved["usage"]
                elif not self._commit(self.data):
                    return
                marker.touch(exist_ok=True)
            except (OSError, ValueError, TypeError, KeyError):
                self.failed = True

    def _commit(self, data):
        if self.failed:
            return False
        if self.path:
            try:
                if self.content is not None and self.path.read_bytes() != self.content:
                    self.failed = True
                    return False
                content = encode(dict(usage=data, sha256=fingerprint(data))).encode()
                replace_file(self.path, content)
                self.content = content
            except OSError:
                self.failed = True
                return False
        self.data = data
        return True

    def _advance(self):
        now = int(self.clock())
        day = now // DAY
        if day > self.data["day"]:
            # Carry a partially spent minute across midnight. A pause has no automatic expiry.
            self._commit(dict(self.data, day=day, attempts={}))
        return now

    def _remaining(self, now):
        if self.failed or now // DAY < self.data["day"] or now < self.data["window"] or self.ceiling is None:
            return None
        if self.data["paused"]:
            return 0
        return max(0, self.ceiling - sum(self.data["attempts"].values()))

    def set_capacity(self, attempts):
        """For offline tests only. Never raise the daily cap or refund prior work."""
        with self.lock:
            self._advance()
            used = sum(self.data["attempts"].values())
            self.ceiling = None if attempts is None else min(DAILY_ATTEMPTS, used + attempts)

    def remaining(self):
        with self.lock:
            return self._remaining(self._advance())

    def pause(self, paused):
        with self.lock:
            if not self._commit(dict(self.data, paused=paused)):
                raise ValueError("Usage could not be verified. New work remains paused.")

    def _retry(self, now):
        if self.data["accepted"] < REQUESTS_PER_WINDOW:
            return 0
        return max(0, self.data["window"] + WINDOW_SECONDS - now)

    def admit(self):
        """Bound expensive checks and queue writes before doing either. Views bypass this path."""
        with self.lock:
            now = self._advance()
            self.totals["submitted"] += 1
            retry = self._retry(now)
            if retry:
                self.totals["limited"] += 1
                raise RequestLimit(retry)
            if self.failed or now < self.data["window"] or now // DAY < self.data["day"]:
                return False
            data = self.data.copy()
            if not data["accepted"] or now >= data["window"] + WINDOW_SECONDS:
                data.update(window=now, accepted=0)
            data["accepted"] += 1
            return self._commit(data)

    def exhausted(self, version):
        with self.lock:
            self._advance()
            return self.data["attempts"].get(version, 0) >= MAX_ATTEMPTS

    def reserve(self, version):
        with self.lock:
            if not self._remaining(self._advance()) or self.exhausted(version):
                return False
            updated = deepcopy(self.data)
            updated["attempts"][version] = updated["attempts"].get(version, 0) + 1
            if not self._commit(updated):
                return False
            return True

    def report(self):
        with self.lock:
            now = self._advance()
            remaining = self._remaining(now)
            reason = ("unknown" if remaining is None else "manual" if self.data["paused"] else
                      "empty" if not remaining else "open")
            return dict(reason=reason, manual=self.data["paused"], remaining=remaining,
                        used=sum(self.data["attempts"].values()), daily=DAILY_ATTEMPTS,
                        retryAfter=self._retry(now), window=WINDOW_SECONDS, burst=REQUESTS_PER_WINDOW,
                        maxAttempts=MAX_ATTEMPTS, maxPending=MAX_PENDING, totals=self.totals.copy())
