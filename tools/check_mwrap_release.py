#!/usr/bin/env python3
"""Check the immutable mwrap release coordinate and the retained documents.

Run in CI before a tag is created (`--tag` omitted, a PR check) and again on the
tag itself (`--tag mwrap-1.92.0`), where a mismatch refuses the release. It
verifies only facts a machine can read: identity, version scheme, licence split,
deployed notices and the bytes of every retained upstream/legacy document.
"""

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path


def check_release(root=None, tag=None):
    """Validate release coordinates, notices, retained docs, and entry pages.

    Returns ``(identity_at_version, errors)``.
    """
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    errors = []

    def require(cond, message):
        if not cond:
            errors.append(str(message))

    manifest = tomllib.loads((root / "mcpp.toml").read_text(encoding="utf-8"))
    package = manifest["package"]
    require(
        package["namespace"] == "mcpplibs.mwrap", f"unexpected namespace: {package}"
    )
    require(
        bool(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", package["name"])),
        f"invalid package name: {package['name']!r}",
    )
    require(package["name"] == "boost", f"unexpected package name: {package['name']!r}")

    upstream = package["metadata"]["mwrap"]["upstream-version"]
    version = package["version"]
    # The first mwrap release is the upstream version itself; a wrapper fix
    # appends .1, .2, ... and never publishes 1.92.0.0 (which sorts equal).
    require(
        version == upstream
        or bool(re.fullmatch(re.escape(upstream) + r"\.[1-9][0-9]*", version)),
        f"version {version!r} does not match upstream-version {upstream!r}",
    )
    require(
        package["metadata"]["mwrap"].get("wrapper-revision", 0) == 0
        or version != upstream,
        "wrapper-revision > 0 requires a wrapper version suffix",
    )
    if tag:
        require(tag == "mwrap-" + version, f"tag {tag!r} != mwrap-{version}")

    require(
        package["license"] == "Apache-2.0",
        f"unexpected license: {package['license']!r}",
    )
    require(
        package.get("authors") == ["mcpp-community"],
        f"unexpected authors: {package.get('authors')!r}",
    )
    require(
        package["repo"] == "https://github.com/mcpplibs/boost-m",
        f"unexpected repo: {package['repo']!r}",
    )

    license_text = (root / "LICENSE").read_text(encoding="utf-8")
    require(
        "Apache License" in license_text and "Version 2.0" in license_text,
        "LICENSE must contain Apache License Version 2.0",
    )
    notice_text = (root / "NOTICE").read_text(encoding="utf-8")
    require(
        "mcpp-community" in notice_text and "Boost Software License" in notice_text,
        "NOTICE must cite mcpp-community and Boost Software License",
    )

    # Retained documents: upstream Boost's README/licence and the pre-mwrap
    # wrapper's licence/README. Byte-identical to their sources, hashed here so
    # a rewrite is caught before publication.
    documents = json.loads(
        (root / "upstream/documents.json").read_text(encoding="utf-8")
    )["documents"]
    require(
        any(Path(d["path"]).name.startswith("README") for d in documents),
        "upstream/documents.json must include an upstream README",
    )
    require(
        any(Path(d["path"]).name.startswith(("LICENSE", "COPYING")) for d in documents),
        "upstream/documents.json must include an upstream LICENSE/COPYING file",
    )
    require(
        any(d["path"].startswith("upstream/boost-module/") for d in documents),
        "upstream/documents.json must include upstream/boost-module/ documents",
    )

    deployed = {
        entry["from"] for entry in manifest.get("runtime", {}).get("deploy", [])
    }
    require(
        {"LICENSE", "NOTICE"} <= deployed,
        f"LICENSE/NOTICE missing from deploy: {deployed}",
    )
    for document in documents:
        path = Path(document["path"])
        if path.is_absolute() or ".." in path.parts or path.parts[0] != "upstream":
            errors.append(f"invalid retained document path: {path}")
            continue
        digest = hashlib.sha256((root / path).read_bytes()).hexdigest()
        require(digest == document["sha256"], f"sha256 mismatch for {path}")
        require(bool(document["source"]), f"empty source for {path}")
        require(path.as_posix() in deployed, f"retained document not deployed: {path}")

    # The wrapper's own licence and NOTICE land beside the upstream ones but in
    # distinct directories, so equal basenames can never overwrite each other.
    destinations = {entry["to"] for entry in manifest["runtime"]["deploy"]}
    for expected_dest in (
        "licenses/boost/wrapper",
        "licenses/boost/upstream/boost",
        "licenses/boost/upstream/boost-module",
    ):
        require(
            expected_dest in destinations,
            f"missing deploy destination {expected_dest!r}: {destinations}",
        )

    identity = package["namespace"] + "." + package["name"]
    for name, other in (("README.md", "README.zh.md"), ("README.zh.md", "README.md")):
        text = (root / name).read_text(encoding="utf-8")
        require(len(text.splitlines()) <= 150, f"{name}: exceeds 150 lines")
        require(
            "](" + other + ")" in "\n".join(text.splitlines()[:12]),
            f"{name}: missing link to {other} in first 12 lines",
        )
        require(
            identity in text and version in text,
            f"{name}: must reference {identity} and {version}",
        )
        require(text.count("```") % 2 == 0, f"{name}: unbalanced fenced code blocks")

    require(
        (root / "templates/basic/template.toml").is_file(),
        "templates/basic/template.toml is missing",
    )
    return identity + "@" + version, errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="release tag; omitted during PR checks")
    args = parser.parse_args(argv)
    coord, errors = check_release(tag=args.tag)
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    print(coord)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
