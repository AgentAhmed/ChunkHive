"""
Snapshot (golden-output) tests for ChunkHive's chunking.

These pin the exact output of the public chunking APIs on a small fixture
repository, so refactors (dead-code removal, packaging changes, a parser
registry) can be proven not to change behaviour.

Normalisation, so the snapshots are identical on every OS:
  * file paths are made relative to the fixture root and written with "/".
  * chunk IDs are replaced by stable placeholders ("<id:0>", "<id:1>", ...)
    in order of first appearance. The hierarchy (parent/children links) is
    still fully checked, only the raw hash values are not. Raw IDs currently
    include the OS-specific path string, so they differ between Windows and
    Linux; ID stability within one OS is covered by
    test_chunk_ids_are_deterministic.

To regenerate after an *intentional* behaviour change:

    CHUNKHIVE_UPDATE_SNAPSHOTS=1 pytest test/test_snapshots.py

and review the diff of test/snapshots/ in the pull request.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

import pytest

import chunkhive
from chunkhive.chunkers.repo_parser import RepoChunker

HERE = Path(__file__).parent
FIXTURE_ROOT = HERE / "fixtures" / "sample_repo"
SNAPSHOT_DIR = HERE / "snapshots"
UPDATE = os.environ.get("CHUNKHIVE_UPDATE_SNAPSHOTS") == "1"

PYTHON_FILES = [
    "inventory/__init__.py",
    "inventory/models.py",
    "inventory/service.py",
]
NON_CODE_FILES = [
    "README.md",
    "config.yaml",
    "settings.json",
    "pyproject.toml",
    "requirements.txt",
]


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------

def _to_dict(chunk: Any) -> Dict[str, Any]:
    return chunk.to_dict() if hasattr(chunk, "to_dict") else dict(chunk)


def _fix_path(value: str) -> str:
    root_variants = {str(FIXTURE_ROOT), str(FIXTURE_ROOT.resolve()), FIXTURE_ROOT.as_posix()}
    for root in sorted(root_variants, key=len, reverse=True):
        value = value.replace(root, "<root>")
    return value.replace("\\", "/")


def normalise(chunks: List[Any]) -> List[Dict[str, Any]]:
    dicts = [_to_dict(c) for c in chunks]

    id_map: Dict[str, str] = {}
    for d in dicts:
        cid = d.get("chunk_id")
        if isinstance(cid, str) and cid not in id_map:
            id_map[cid] = f"<id:{len(id_map)}>"

    def walk(obj: Any, key: str = "") -> Any:
        if isinstance(obj, dict):
            return {k: walk(v, k) for k, v in obj.items()}
        if isinstance(obj, list):
            return [walk(v, key) for v in obj]
        if isinstance(obj, str):
            if obj in id_map:
                return id_map[obj]
            if "path" in key or key in {"file", "repo_root", "source"}:
                return _fix_path(obj)
            return obj
        return obj

    return [walk(d) for d in dicts]


def assert_snapshot(name: str, data: Any) -> None:
    path = SNAPSHOT_DIR / f"{name}.json"
    rendered = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(
                f"Missing snapshot {path.name}. Run with CHUNKHIVE_UPDATE_SNAPSHOTS=1 to create it."
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8", newline="\n")
        return
    expected = path.read_text(encoding="utf-8")
    assert rendered == expected, (
        f"Chunking output changed for snapshot '{name}'. If this is intentional, "
        "regenerate with CHUNKHIVE_UPDATE_SNAPSHOTS=1 and review the diff."
    )


@pytest.fixture
def in_fixture_root(monkeypatch):
    """Run with the fixture repo as CWD so chunkers see relative paths."""
    monkeypatch.chdir(FIXTURE_ROOT)
    return FIXTURE_ROOT


def _snapshot_name(prefix: str, rel: str) -> str:
    return prefix + "__" + rel.replace("/", "__").replace(".", "_")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rel", PYTHON_FILES + NON_CODE_FILES)
def test_chunk_file_snapshot(rel, in_fixture_root):
    """Public API: chunkhive.chunk_file()."""
    chunks = chunkhive.chunk_file(rel)
    assert_snapshot(_snapshot_name("chunk_file", rel), normalise(chunks))


@pytest.mark.parametrize("rel", PYTHON_FILES + NON_CODE_FILES)
def test_repo_chunker_snapshot(rel, in_fixture_root):
    """Repo-level path used by the CLI: RepoChunker.chunk_file()."""
    chunks = RepoChunker().chunk_file(Path(rel))
    assert_snapshot(_snapshot_name("repo_chunker", rel), normalise(chunks))


def test_chunk_repository_snapshot(in_fixture_root):
    """Public API: chunkhive.chunk_repository() over the whole fixture repo."""
    chunks = chunkhive.chunk_repository(".")
    # Directory iteration order is filesystem-dependent (it differs between
    # Windows and Linux). Order files by path *before* assigning ID
    # placeholders; the stable sort keeps each file's own chunk order.
    chunks = sorted(chunks, key=lambda c: _fix_path(str(_to_dict(c).get("file_path", ""))))
    assert_snapshot("chunk_repository", normalise(chunks))


def test_javascript_chunk_file_snapshot(in_fixture_root):
    """Experimental JavaScript support (needs the [javascript] extra)."""
    pytest.importorskip("tree_sitter_javascript")
    chunks = chunkhive.chunk_file("app.js")
    assert_snapshot("chunk_file__app_js", normalise(chunks))


@pytest.mark.parametrize("rel", PYTHON_FILES)
def test_chunk_ids_are_deterministic(rel, in_fixture_root):
    """Same input, same OS -> identical raw chunk IDs across runs."""
    first = [_to_dict(c)["chunk_id"] for c in chunkhive.chunk_file(rel)]
    second = [_to_dict(c)["chunk_id"] for c in chunkhive.chunk_file(rel)]
    assert first == second
    assert len(first) == len(set(first)), "chunk IDs within a file must be unique"


@pytest.mark.parametrize(
    "rel",
    [
        "inventory/__init__.py",
        pytest.param(
            "inventory/models.py",
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    "Known bug (v0.3.1): methods after a decorated method and methods of "
                    "nested classes get byte spans that start at the line start (including "
                    "indentation) instead of at 'def'. Remove this xfail when fixed."
                ),
            ),
        ),
        "inventory/service.py",
    ],
)
def test_python_byte_spans_match_source(rel, in_fixture_root):
    """Core promise: a chunk's byte span slices exactly its code from the file."""
    source = Path(rel).read_bytes()
    checked = 0
    for chunk in chunkhive.chunk_file(rel):
        d = _to_dict(chunk)
        span = d.get("span") or {}
        start, end = span.get("start_byte"), span.get("end_byte")
        if start is None or end is None or not d.get("code"):
            continue
        assert source[start:end].decode("utf-8") == d["code"], (
            f"byte span mismatch for {d.get('chunk_type')} {d.get('ast', {}).get('name')}"
        )
        checked += 1
    assert checked > 0, "expected at least one chunk with byte offsets"
