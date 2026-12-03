"""Embed the readable diagnostic PowerShell body in a standalone Windows CMD."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = "# LEGAL_REVIEW_EMBEDDED_POWERSHELL"
BOOTSTRAP = (
    "$body=[IO.File]::ReadAllText($env:LEGAL_REVIEW_CHECK_FILE); "
    "$marker='" + MARKER + "'; "
    "$position=$body.LastIndexOf($marker,[StringComparison]::Ordinal); "
    "if($position -lt 0){throw 'The checker is incomplete. Copy the complete CMD file again.'}; "
    "& ([ScriptBlock]::Create($body.Substring($position+$marker.Length)))"
)


def build():
    script = (ROOT / "windows/check-running-review.ps1").read_text(encoding="utf-8")
    assert MARKER not in script
    header = (
        '@echo off\nsetlocal\n'
        'set "LEGAL_REVIEW_CHECK_ROOT=%~dp0"\n'
        'set "LEGAL_REVIEW_CHECK_FILE=%~f0"\n'
        f'powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "{BOOTSTRAP}"\n'
        'set "LegalReviewStatusExit=%ERRORLEVEL%"\n'
        'pause\nexit /b %LegalReviewStatusExit%\n'
    )
    data = (header + MARKER + "\n" + script).replace("\n", "\r\n").encode("utf-8")
    (ROOT / "CHECK_RUNNING_REVIEW.cmd").write_bytes(data)
    return data


if __name__ == "__main__":
    data = build()
    target = ROOT.parent / "CHECK_REVIEW_NOW.cmd"
    target.write_bytes(data)
    print(f"Standalone checker: {target} ({len(data):,} bytes)")
