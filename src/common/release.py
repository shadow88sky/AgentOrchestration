import gzip
import hashlib
import io
import json
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Union


ArchiveInput = Union[bytes, str]


@dataclass(frozen=True)
class ReleaseArchive:
    path: Path
    sha256: str
    manifest: Dict[str, object]


def _normalize_generated_text(content: bytes) -> bytes:
    return content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _tar_info(name: str, content: bytes) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = len(content)
    info.mtime = 0
    info.mode = 0o644
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    return info


def build_release_archive(
    destination: Union[str, Path],
    generated_files: Mapping[str, ArchiveInput],
) -> ReleaseArchive:
    """Build a deterministic release archive from generated text files."""
    destination = Path(destination)
    normalized_files: Dict[str, bytes] = {}

    for name, content in generated_files.items():
        if isinstance(content, str):
            content = content.encode("utf-8")
        normalized_files[name] = _normalize_generated_text(content)

    manifest: Dict[str, object] = {
        "line_endings": "LF",
        "files": sorted(normalized_files),
    }
    manifest_bytes = (
        json.dumps(manifest, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    )

    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as raw:
        with gzip.GzipFile(
            filename="",
            mode="wb",
            fileobj=raw,
            compresslevel=9,
            mtime=0,
        ) as gzip_file:
            with tarfile.open(fileobj=gzip_file, mode="w") as archive:
                archive.addfile(
                    _tar_info("RELEASE-MANIFEST.json", manifest_bytes),
                    io.BytesIO(manifest_bytes),
                )
                for name in sorted(normalized_files):
                    content = normalized_files[name]
                    archive.addfile(_tar_info(name, content), io.BytesIO(content))

    checksum = hashlib.sha256(destination.read_bytes()).hexdigest()
    return ReleaseArchive(path=destination, sha256=checksum, manifest=manifest)
