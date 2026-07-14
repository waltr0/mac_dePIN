"""Command-line surfaces: exit codes, JSON output, and the run_battery reuse.

These cover the market-ready CLI additions (argparse, --json, --table, the
unified ``python -m depin_popw`` dispatcher) and the harness performance fix
(the battery is run once and reused by the economics model).
"""
from __future__ import annotations

import json

import pytest

from depin_popw import __main__ as pkg_main
from depin_popw import cli, harness

# -- harness ----------------------------------------------------------------


def test_run_economics_reuses_supplied_outcomes() -> None:
    outcomes = harness.run_battery()
    reused = harness.run_economics(outcomes=outcomes)
    fresh = harness.run_economics()
    assert reused == fresh  # identical profiles either way


def test_tables_as_dict_shape() -> None:
    outcomes = harness.run_battery()
    matrix = harness.run_defense_matrix()
    economics = harness.run_economics(outcomes=outcomes)
    tables = harness.tables_as_dict(outcomes, matrix, economics)
    assert set(tables) == {"forgeability", "countermeasures", "economics"}
    assert len(tables["forgeability"]) == len(outcomes)
    assert len(tables["economics"]) == len(economics)


def test_harness_main_json_all(capsys: pytest.CaptureFixture[str]) -> None:
    assert harness.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"forgeability", "countermeasures", "economics"}


def test_harness_main_json_single_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert harness.main(["--json", "--table", "economics"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"economics"}


def test_harness_main_default_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert harness.main([]) == 0
    out = capsys.readouterr().out
    assert "Forgeability of the reference defence" in out
    assert "Countermeasure matrix" in out
    assert "Attack economics" in out


# -- cli --------------------------------------------------------------------


def test_cli_main_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"per_proof", "corpus"}
    assert len(data["per_proof"]) == 6  # 3 categories x (genuine + forged)


def test_cli_main_default_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "[sensing] genuine" in out
    assert "[corpus] independent fleet" in out


# -- unified package entry point --------------------------------------------


def test_package_main_usage(capsys: pytest.CaptureFixture[str]) -> None:
    assert pkg_main.main([]) == 0
    assert "usage" in capsys.readouterr().out


def test_package_main_unknown_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert pkg_main.main(["bogus"]) == 2


def test_package_main_measure(capsys: pytest.CaptureFixture[str]) -> None:
    assert pkg_main.main(["measure", "--table", "forgeability"]) == 0
    assert "category" in capsys.readouterr().out
