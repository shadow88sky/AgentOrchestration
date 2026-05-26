from src.common.release import build_release_archive


def test_release_checksums_ignore_platform_line_endings(tmp_path):
    linux_archive = tmp_path / "linux-release.tar.gz"
    windows_archive = tmp_path / "windows-release.tar.gz"

    linux = build_release_archive(
        linux_archive,
        {
            "generated/manifest.txt": b"name=agent-orchestrator\nversion=2.4.1\n",
            "generated/checksums.txt": b"abc123  dist/app.tar.gz\n",
        },
    )
    windows = build_release_archive(
        windows_archive,
        {
            "generated/manifest.txt": b"name=agent-orchestrator\r\nversion=2.4.1\r\n",
            "generated/checksums.txt": b"abc123  dist/app.tar.gz\r\n",
        },
    )

    assert linux.sha256 == windows.sha256
    assert linux.manifest["line_endings"] == "LF"
    assert windows.manifest["line_endings"] == "LF"
