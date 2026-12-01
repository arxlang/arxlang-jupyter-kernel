from __future__ import annotations

from pathlib import Path

import pytest

from arxlang_jupyter_kernel.session import SessionSourceManager


def test_from_env_without_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARX_KERNEL_SESSION_FILE", raising=False)

    session = SessionSourceManager.from_env()

    assert session.snapshot_path is None
    assert session.source == ""


def test_from_env_loads_existing_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "session.x"
    snapshot.write_text("let answer = 42\n", encoding="utf-8")
    monkeypatch.setenv("ARX_KERNEL_SESSION_FILE", str(snapshot))

    session = SessionSourceManager.from_env()

    assert session.snapshot_path == snapshot
    assert session.source == "let answer = 42"
    assert session.build_source("print(answer)") == (
        "let answer = 42\n\n"
        "fn main() -> i32:\n    print(answer)\n    return 0"
    )
    assert session.build_source("   ") == "let answer = 42"


def test_snapshot_path_missing_file(tmp_path: Path) -> None:
    session = SessionSourceManager(snapshot_path=tmp_path / "missing.x")

    assert session.source == ""


def test_build_source_when_prelude_empty() -> None:
    session = SessionSourceManager()

    assert session.build_source("  new_value() ") == (
        "fn main() -> i32:\n    new_value()\n    return 0"
    )


def test_append_and_reset_persist(tmp_path: Path) -> None:
    session = SessionSourceManager()
    snapshot = tmp_path / "nested" / "snapshot.x"
    session.snapshot_path = snapshot

    # Top-level statement cells become the wrapped active main
    session.append_successful_cell("  first()  ")
    session.append_successful_cell("   ")

    expected_first = "fn main() -> i32:\n    first()\n    return 0"
    assert session.source == expected_first
    assert snapshot.read_text(encoding="utf-8") == f"{expected_first}\n"

    # A new top-level cell replaces the previous active main
    session.append_successful_cell("second()")

    expected_second = "fn main() -> i32:\n    second()\n    return 0"
    assert session.source == expected_second
    assert snapshot.read_text(encoding="utf-8") == f"{expected_second}\n"

    session.reset()

    assert session.source == ""
    assert snapshot.read_text(encoding="utf-8") == ""


def test_append_successful_cell_skips_main() -> None:
    session = SessionSourceManager()

    # Helper function without main should be appended to session source
    session.append_successful_cell("fn helper() -> i32: return 42")
    assert session.source == "fn helper() -> i32: return 42"

    # Cell defining fn main() updates the active main
    session.append_successful_cell(
        "fn main() -> i32: print(helper()); return 0"
    )
    assert session.source == (
        "fn helper() -> i32: return 42\n\n"
        "fn main() -> i32: print(helper()); return 0"
    )

    # Top-level statement builds with helper prelude and wrapping main
    assert session.build_source("print(99)") == (
        "fn helper() -> i32: return 42\n\n"
        "fn main() -> i32:\n    print(99)\n    return 0"
    )

