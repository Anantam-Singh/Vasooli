"""Shared fixtures: every test gets its own consent file with all purposes granted (unless it withdraws)."""

import pytest

from vasooli import consent


@pytest.fixture(autouse=True)
def consent_granted(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "CONSENT_FILE", tmp_path / "consent.json")
    for p in consent.PURPOSES:
        consent.grant(p, channel="test")
    yield
