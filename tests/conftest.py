"""Retired comparison tests are opt-in and need no routine Node/source setup."""

import os

collect_ignore_glob = (
    []
    if os.environ.get("RNIS_TEST_ARCHIVED_INFLECTION") == "1"
    else ["test_inflection*.py"]
)
