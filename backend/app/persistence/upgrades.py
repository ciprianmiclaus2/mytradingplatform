"""In-place upgrades of older dataset files, run at startup before validation.

Used for additive changes to datasets that are not part of backups (caches),
so the data directory's schema version, and therefore every existing backup,
stays valid. An upgrade must be idempotent and safe to re-run after a crash
part-way through: it is run on every startup and only acts on old files.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.persistence.parquet import ParquetStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DatasetUpgrade:
    name: str
    # Upgrades old files; returns how many files it changed (0 when there was nothing to do).
    run: Callable[[ParquetStore], int]


class UpgradeRegistry:
    def __init__(self) -> None:
        self._items: dict[str, DatasetUpgrade] = {}

    def register(self, upgrade: DatasetUpgrade) -> DatasetUpgrade:
        if self._items.get(upgrade.name, upgrade) is not upgrade:
            raise ValueError(f"Upgrade {upgrade.name!r} already registered")
        self._items[upgrade.name] = upgrade
        return upgrade

    def run_all(self, store: ParquetStore) -> dict[str, int]:
        """Run every upgrade; returns the number of files changed per upgrade that did something."""
        done: dict[str, int] = {}
        for name, upgrade in self._items.items():
            with store.lock.hold():
                changed = upgrade.run(store)
            if changed:
                logger.warning("data files upgraded", extra={"upgrade": name, "files": changed})
                done[name] = changed
        return done


upgrade_registry = UpgradeRegistry()
