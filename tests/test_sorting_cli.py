import json

import pytest

from rnis.cli import main


def test_sort_and_search_cli(capsys):
    main(["sort", "--values", "8,1,-5,1", "--variant", "baseline"])
    assert json.loads(capsys.readouterr().out) == [-5, 1, 1, 8]
    main(["sort", "--values", ""])
    assert json.loads(capsys.readouterr().out) == []
    main(["search", "--values", "8,1,1", "--target", "1"])
    assert json.loads(capsys.readouterr().out)["count"] == 2
    with pytest.raises(SystemExit):
        main(["sort", "--values", "1,no"])


def test_research_dispatch(monkeypatch, tmp_path):
    observed = []
    monkeypatch.setattr(
        "benchmarks.sorting_sweep.sweep",
        lambda path, resume: observed.append((path, resume)),
    )
    main(["benchmark", "sorting", "--output-dir", str(tmp_path), "--resume"])
    assert observed == [(tmp_path, True)]
    monkeypatch.setattr(
        "benchmarks.sorting_report.main", lambda args: observed.append(args)
    )
    main(["plot", "--input", str(tmp_path), "--check"])
    assert observed[-1][-1] == "--check"
    main(["plot", "--input", str(tmp_path)])
    assert observed[-1][-1] == "--write"


def test_flat_cli_is_explicit(capsys):
    main(["sort", "--values", "8,1,-5,1", "--layout", "flat", "--variant", "baseline"])
    assert json.loads(capsys.readouterr().out) == [-5, 1, 1, 8]
