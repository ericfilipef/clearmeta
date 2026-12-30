import os
from pathlib import Path

import pytest

from clearmeta import tools


@pytest.fixture(scope="session")
def fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """All synthetic files, generated once per run. Missing tools fail on CI, skip locally."""
    try:
        tools.find("exiftool")
        tools.find("ffmpeg")
    except tools.ToolMissing as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"INTEGRATION TESTS NOT RUN: {error}")
    from fixtures import generate

    out = tmp_path_factory.mktemp("fixtures")
    generate(out)
    return out
