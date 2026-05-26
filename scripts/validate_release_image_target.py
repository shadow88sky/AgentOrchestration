#!/usr/bin/env python3
"""Preflight validation for release container image push targets."""

import argparse
import os
import sys

from src.release.image_targets import (
    ReleaseImageTargetError,
    parse_allowed_namespaces,
    validate_release_image_target,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_ref", help="Full image reference to be pushed")
    parser.add_argument(
        "--allowed-namespaces",
        default=os.getenv("AO_RELEASE_ALLOWED_NAMESPACES", ""),
        help="Comma-separated registry/namespace allowlist",
    )
    args = parser.parse_args()

    try:
        allowed = parse_allowed_namespaces(args.allowed_namespaces)
        target = validate_release_image_target(args.image_ref, allowed)
    except ReleaseImageTargetError as exc:
        print(f"release image target rejected: {exc}", file=sys.stderr)
        return 2

    print(target.summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
