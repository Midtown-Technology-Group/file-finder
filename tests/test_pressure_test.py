"""Run the documented read-only preview offline with PowerShell 7.5+."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from file_finder_cli.models import DriveItemCard
from file_finder_cli.output import OutputRenderer


def _preview_pwsh(required: bool) -> Path:
    path = shutil.which("pwsh")
    if path is None:
        reason = "pwsh not found on PATH"
    else:
        pwsh = Path(path).resolve()
        probe = subprocess.run(
            [
                pwsh,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "$PSVersionTable.PSVersion.Major, $PSVersionTable.PSVersion.Minor",
            ],
            text=True,
            stdout=subprocess.PIPE,
            timeout=15,
            check=True,
        )
        major, minor = map(int, probe.stdout.split())
        if (major, minor) >= (7, 5):
            return pwsh
        reason = f"found PowerShell {major}.{minor}"

    message = f"The offline preview requires PowerShell 7.5+ ({reason})"
    if required:
        pytest.fail(message)
    pytest.skip(message)


def test_recent_preview_selects_only_files_older_than_90_days(
    capsys, tmp_path, pytestconfig
):
    # At noon UTC on July 1 the strict cutoff is April 2 at noon UTC.
    timestamps = {
        "old": "2025-07-01T12:00:00Z",
        "new": "2026-06-30T12:00:00Z",
        "cutoff": "2026-04-02T12:00:00Z",
        "offset-old": "2026-04-02T13:59:59.9999999+02:00",
        "offset-cutoff": "2026-04-02T08:00:00-04:00",
        "offset-new": "2026-04-02T08:00:01-04:00",
        "undated": None,
        "empty": "",
        "invalid": "not-a-date",
        "impossible": "2025-02-30T12:00:00Z",
        "invalid-hour": "2025-07-01T24:00:00Z",
        "trailing-newline": "2025-07-01T12:00:00Z\n",
        "no-zone": "2025-07-01T12:00:00",
        "bad-offset": "2025-07-01T12:00:00+25:00",
    }
    rows = [
        DriveItemCard(id=key, name=key, last_modified_at=stamp)
        for key, stamp in timestamps.items()
    ]
    rows.append(rows[0].model_copy(update={"id": "folder", "is_folder": True}))
    OutputRenderer("json").render_items(rows)
    items = json.loads(capsys.readouterr().out)
    assert items[0]["last_modified_at"] == timestamps["old"]
    items.append({"id": "missing", "name": "missing", "is_folder": False})

    # Only substitute the data source and clock. Never run the setup or CLI.
    doc = (Path(__file__).parents[1] / "PRESSURE_TEST.md").read_text(encoding="utf-8")
    source = r".\invoke.ps1 --output json recent --limit 50"
    blocks = [part.split("```", 1)[0] for part in doc.split("```powershell\n")[1:]]
    (preview,) = [block for block in blocks if source in block]
    assert preview.count(r".\invoke.ps1") == 1
    assert preview.count("[DateTimeOffset]::UtcNow") == 1
    preview = preview.replace(source, "[Console]::In.ReadToEnd()").replace(
        "[DateTimeOffset]::UtcNow", "([DateTimeOffset]'2026-07-01T12:00:00Z')"
    )
    script = (
        "$ErrorActionPreference = 'Stop'\n"
        + preview.rstrip()
        + " | ForEach-Object { $_.id }"
    )
    pwsh = _preview_pwsh(pytestconfig.getoption("--require-pwsh"))
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-Command", script],
        input=json.dumps(items),
        text=True,
        stdout=subprocess.PIPE,
        cwd=tmp_path,
        timeout=15,
        check=True,
    )
    assert result.stdout.splitlines() == ["old", "offset-old"]
