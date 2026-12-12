"""Unit tests for job specs and the audit log."""

import json
import os
from datetime import datetime, timedelta

import pytest

import jobs
from errors import InputError


class TestJobIds:
    def test_new_job_id_format(self):
        job_id = jobs.new_job_id()
        assert job_id[0].isdigit()
        assert jobs.validate_job_id(job_id) == job_id

    @pytest.mark.parametrize("bad", ["../etc", "a/b", "", None, "job id", ".."])
    def test_reject_unsafe_ids(self, bad):
        with pytest.raises(InputError):
            jobs.validate_job_id(bad)

    def test_safe_characters_accepted(self):
        assert jobs.validate_job_id("20261212-101112-ab12") == "20261212-101112-ab12"


class TestSpecRoundtrip:
    def test_save_and_load(self, data_dir):
        spec = {"job_id": jobs.new_job_id(), "copies": 2,
                "pdf_path": "/tmp/x.pdf"}
        jobs.save_spec(spec)
        loaded = jobs.load_spec(spec["job_id"])
        assert loaded["copies"] == 2
        assert (jobs.spec_path(spec["job_id"])).exists()

    def test_load_missing_raises(self, data_dir):
        with pytest.raises(InputError):
            jobs.load_spec("20260101-000000-dead")


class TestAuditLog:
    def test_append_and_list(self, data_dir):
        jobs.audit({"action": "print", "job_id": "j1", "result": "sent"})
        jobs.audit({"action": "dry-run", "job_id": "j2", "result": "dry-run"})
        records = jobs.list_jobs(limit=10)
        assert [r["job_id"] for r in records] == ["j1", "j2"]
        assert records[0]["ts"]

    def test_limit_returns_most_recent(self, data_dir):
        for index in range(5):
            jobs.audit({"action": "print", "job_id": f"j{index}"})
        records = jobs.list_jobs(limit=2)
        assert [r["job_id"] for r in records] == ["j3", "j4"]

    def test_empty_log(self, data_dir):
        assert jobs.list_jobs() == []

    def test_broken_lines_are_skipped(self, data_dir):
        path = data_dir / "jobs.jsonl"
        path.write_text("not json\n" + json.dumps({"job_id": "ok"}) + "\n")
        assert [r["job_id"] for r in jobs.list_jobs()] == ["ok"]


class TestCleanup:
    def test_removes_old_dirs_keeps_recent(self, data_dir):
        root = jobs.jobs_root()
        old = root / "20260101-000000-aa01"
        old.mkdir(parents=True)
        stale = (datetime.now() - timedelta(days=10)).timestamp()
        os.utime(old, (stale, stale))
        fresh = root / jobs.new_job_id()
        fresh.mkdir()
        removed = jobs.cleanup(days=7)
        assert removed == 1
        assert not old.exists()
        assert fresh.exists()
