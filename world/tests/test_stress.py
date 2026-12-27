import sqlite3

import pytest

import world
from world.eval.stress import EMPLOYEES, PAYMENTS, generate


def test_stress_company_is_full_scale_reproducible_and_keeps_labels_private(tmp_path):
    first, second = tmp_path / "first.sqlite", tmp_path / "second.sqlite"
    hidden = generate(first, 42)
    assert hidden == generate(second, 42)
    assert len(hidden) == PAYMENTS // 200
    with sqlite3.connect(first) as db:
        assert db.execute("SELECT count(*) FROM payments").fetchone()[0] == PAYMENTS
        assert db.execute("SELECT count(*) FROM evidence WHERE tool='get_employee'").fetchone()[0] == EMPLOYEES
        assert db.execute("SELECT count(*) FROM evidence WHERE tool='get_account'").fetchone()[0] == EMPLOYEES
        assert db.execute("SELECT count(*) FROM evidence WHERE tool='get_device'").fetchone()[0] == EMPLOYEES
        assert not db.execute("SELECT 1 FROM evidence WHERE data LIKE '%is_fraud%' OR data LIKE '%hidden_fraud%' LIMIT 1").fetchone()
        assert db.execute("SELECT count(*) FROM evidence WHERE tool='get_logins'").fetchone()[0] == PAYMENTS * 2
    with sqlite3.connect(first) as left, sqlite3.connect(second) as right:
        assert left.execute("SELECT amount FROM payments WHERE payment_id='S-00200'").fetchone() == (
            right.execute("SELECT amount FROM payments WHERE payment_id='S-00200'").fetchone())


def test_stress_generator_refuses_the_demo_data_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path / "demo")
    with pytest.raises(ValueError, match="outside"):
        generate(world.DATA / "main.sqlite")
