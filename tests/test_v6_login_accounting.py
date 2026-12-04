"""V6 regression: adversarial login names must not grow process memory indefinitely."""
from time import monotonic

import pytest
from fastapi import HTTPException

from backend.security_identity import IdentityStore, MAX_TRACKED_LOGIN_FAILURES


def test_many_unknown_login_names_have_bounded_accounting(tmp_path):
    store = IdentityStore(tmp_path, bootstrap_secret="synthetic-unused-bootstrap-secret")
    # Seed tracked failures without doing 1024 expensive password hashes.
    store.failures.update({
        f"unknown{i:04}": (1, monotonic() - 1)
        for i in range(MAX_TRACKED_LOGIN_FAILURES)
    })
    first = next(iter(store.failures))
    with pytest.raises(HTTPException) as error:
        store.login("newunknown", "Synthetic-not-a-real-password")
    assert error.value.status_code == 401
    assert len(store.failures) == MAX_TRACKED_LOGIN_FAILURES
    assert first not in store.failures
    assert "newunknown" in store.failures


def test_existing_throttle_lockout_still_enforced(tmp_path):
    store = IdentityStore(tmp_path, bootstrap_secret="synthetic-unused-bootstrap-secret")
    store.failures["blocked"] = (5, monotonic() + 60)
    with pytest.raises(HTTPException) as error:
        store.login("blocked", "irrelevant")
    assert error.value.status_code == 429
    assert store.failures["blocked"][0] == 5
