"""Shared test setup: voice turn logs go to a temporary folder (never apps/ai/logs), and synthetic voice transcripts
never reach a running ERP instance."""

import dataclasses
from unittest.mock import AsyncMock

import pytest

from app.services import turn_log, voice_session


@pytest.fixture(autouse=True)
def turn_log_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(turn_log, "settings", dataclasses.replace(turn_log.settings, turn_log_dir=tmp_path / "logs"))
    return tmp_path / "logs"


@pytest.fixture(autouse=True)
def isolated_voice_audit(monkeypatch):
    monkeypatch.setattr(voice_session, "persist_turn", AsyncMock())
