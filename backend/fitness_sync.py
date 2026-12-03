"""Bounded, private replay bookkeeping for fitness daily aggregates."""
import hashlib
import json

HISTORY_KIND = "fitness_sync_history"
HISTORY_LIMIT = 128


def fingerprint(*parts):
    """Hash separate fields canonically so separators in IDs cannot alias a token."""
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def history_id(owner, scope):
    return fingerprint(HISTORY_KIND, owner, *scope)[:32]


def remember_key(keys, new_key):
    """An older key may be accepted after the documented retention window."""
    return [*keys[-(HISTORY_LIMIT - 1):], new_key]
