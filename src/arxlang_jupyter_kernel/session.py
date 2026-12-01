"""
title: Manage persisted session source for the Arx Jupyter kernel.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SessionSourceManager:
    """
    title: Manage successful cell source for one kernel session.
    attributes:
      snapshot_path:
        type: Path | None
      _helper_cells:
        type: list[str]
      _active_main:
        type: str | None
    """

    snapshot_path: Path | None = None
    _helper_cells: list[str] = field(default_factory=list, init=False)
    _active_main: str | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        """
        title: Load persisted source when a snapshot file is configured.
        """
        if self.snapshot_path is None:
            return
        self.snapshot_path = self.snapshot_path.expanduser()
        if not self.snapshot_path.exists():
            return

        persisted = self.snapshot_path.read_text(encoding="utf-8").strip()
        if persisted:
            self._helper_cells = [persisted]

    @classmethod
    def from_env(cls) -> SessionSourceManager:
        """
        title: Create a manager from environment configuration.
        returns:
          type: SessionSourceManager
        """
        raw_path = os.environ.get("ARX_KERNEL_SESSION_FILE", "").strip()
        snapshot_path = Path(raw_path) if raw_path else None
        return cls(snapshot_path=snapshot_path)

    @property
    def source(self) -> str:
        """
        title: Return concatenated source for helper cells and active main.
        returns:
          type: str
        """
        parts = list(self._helper_cells)
        if self._active_main:
            parts.append(self._active_main)
        return "\n\n".join(parts)

    def build_source(self, new_cell: str) -> str:
        """
        title: Build the full source unit for the next cell.
        parameters:
          new_cell:
            type: str
        returns:
          type: str
        """
        cell = new_cell.strip()
        if not cell:
            return self.source

        prelude = "\n\n".join(self._helper_cells)

        if re.search(r"\bfn\s+main\b", cell):
            return f"{prelude}\n\n{cell}" if prelude else cell

        if re.search(r"\b(fn\s+\w+|struct\s+|enum\s+)\b", cell):
            # Helper definition: compile with dummy main so Arx compiles
            dummy_main = "fn main() -> i32:\n    return 0"
            if prelude:
                return f"{prelude}\n\n{cell}\n\n{dummy_main}"
            return f"{cell}\n\n{dummy_main}"

        # Top-level statements: wrap in fn main()
        indented = "\n".join(
            f"    {line}" if line.strip() else ""
            for line in cell.splitlines()
        )
        wrapped = f"fn main() -> i32:\n{indented}\n    return 0"
        return f"{prelude}\n\n{wrapped}" if prelude else wrapped

    def append_successful_cell(self, cell: str) -> None:
        """
        title: Append a successful cell to the session state.
        parameters:
          cell:
            type: str
        """
        normalized = cell.strip()
        if not normalized:
            return

        if re.search(r"\bfn\s+main\b", normalized):
            self._active_main = normalized
        elif re.search(r"\b(fn\s+\w+|struct\s+|enum\s+)\b", normalized):
            self._helper_cells.append(normalized)
        else:
            indented = "\n".join(
                f"    {line}" if line.strip() else ""
                for line in normalized.splitlines()
            )
            self._active_main = f"fn main() -> i32:\n{indented}\n    return 0"

        self._persist()

    def reset(self) -> None:
        """
        title: Clear all persisted and in-memory session source.
        """
        self._helper_cells.clear()
        self._active_main = None
        self._persist()

    def _persist(self) -> None:
        """
        title: Persist the current prelude when snapshot path is configured.
        """
        if self.snapshot_path is None:
            return
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        contents = self.source
        if contents:
            contents = f"{contents}\n"
        self.snapshot_path.write_text(contents, encoding="utf-8")
