"""
Check that the home copy of the humanizer matches the repo's, which is canonical.
The home writing hook imports that copy. Skips on a machine without one, such as CI.
"""
import os
import pathlib

import pytest

SOURCE = pathlib.Path(__file__).resolve().parents[2] / ".claude/skills/humanizing-writing/scripts"
COPY = pathlib.Path(os.environ.get("HOME_WRITING_COPY") or pathlib.Path.home() / ".claude/hooks/writing")
FILES = ("humanizer_check.py", "data/banned_phrases.txt", "data/limits.json")


@pytest.mark.skipif(not COPY.is_dir(), reason="no home copy on this machine")
@pytest.mark.parametrize("rel", FILES)
def test_home_copy_matches_the_repo(rel):
    assert (COPY / rel).read_bytes() == (SOURCE / rel).read_bytes(), f"copy {SOURCE / rel} to {COPY / rel}"
