#!/usr/bin/env python3
"""Verify that every release artifact has a matching signature."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import List


IGNORED_SUFFIXES = {".sig"}


@dataclass(frozen=True)
class SignatureVerification:
    ok: bool
    signed: List[str]
    missing: List[str]


def _release_artifacts(directory: Path) -> List[Path]:
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix not in IGNORED_SUFFIXES
    )


def verify_signatures(directory: Path) -> SignatureVerification:
    signed = []
    missing = []

    for artifact in _release_artifacts(directory):
        signature = artifact.with_name(f"{artifact.name}.sig")
        if signature.exists() and signature.stat().st_size > 0:
            signed.append(artifact.name)
        else:
            missing.append(signature.name)

    return SignatureVerification(ok=not missing, signed=signed, missing=missing)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify complete release signing state",
    )
    parser.add_argument("artifact_dir", type=Path)
    args = parser.parse_args()

    result = verify_signatures(args.artifact_dir)
    print(f"signed_artifacts={len(result.signed)}")
    if result.missing:
        print("missing_signatures=" + ",".join(result.missing))
        return 1
    print("missing_signatures=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
