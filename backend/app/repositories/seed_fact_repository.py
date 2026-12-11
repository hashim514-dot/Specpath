"""Read-only FactRepository adapter backed by app/data/seed_tracks.json.

Per SRS CO-08 and Phase 2 decisions:
- Existing seed thresholds and workarounds are PROVISIONAL (FactStatus.PROPOSED),
  not supervisor-approved PUBLISHED facts.
- Unstructured seed workaround strings keep covered_gaps=() so generic workarounds
  are never assumed to cover hardware gaps.
- Deterministic readable fact version IDs (seed-req:<track>:v<n>, seed-wa:<track>:v<n>)
  preserve traceability and remain compatible with future PostgreSQL UUID strings.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.domain.models import FactStatus, HardwareRequirement, Track, Workaround
from app.domain.repositories import FactRepository

DEFAULT_SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed_tracks.json"


class SeedFactRepository(FactRepository):
    """Loads preserved seed data without modifying seed_tracks.json or fabricating approvals."""

    def __init__(self, seed_path: Path | None = None) -> None:
        self._seed_path = seed_path or DEFAULT_SEED_PATH
        raw = json.loads(self._seed_path.read_text(encoding="utf-8"))

        self._interests: tuple[str, ...] = tuple(raw.get("interests", ()))
        self._tracks: list[Track] = []
        self._provisional_requirements: dict[str, HardwareRequirement] = {}
        self._provisional_workarounds: dict[str, list[Workaround]] = {}

        fact_by_track = {
            item["trackId"]: item for item in raw.get("initialFacts", [])
        }

        for item in raw.get("tracks", []):
            track_id = item["id"]
            self._tracks.append(
                Track(
                    id=track_id,
                    name=item["name"],
                    interest=item["interest"],
                    active=True,
                    alternatives=tuple(item.get("alternatives", ())),
                )
            )

            fact = fact_by_track.get(track_id)
            version_no = int(fact["version"]) if fact is not None else 1

            if fact is not None:
                self._provisional_requirements[track_id] = HardwareRequirement(
                    fact_id=f"seed-req:{track_id}",
                    fact_version_id=f"seed-req:{track_id}:v{version_no}",
                    version_no=version_no,
                    track_id=track_id,
                    status=FactStatus.PROPOSED,
                    min_ram_gb=float(fact["minRamGB"]),
                    min_storage_gb=float(fact["minStorageGB"]),
                    min_cores=int(fact["minCores"]),
                    needs_gpu=bool(fact["needsGPU"]),
                    min_vram_gb=float(fact["minVramGB"]),
                    allowed_os=tuple(fact.get("allowedOS", ())),
                )

            workaround_text = item.get("workaround")
            if isinstance(workaround_text, str) and workaround_text.strip():
                self._provisional_workarounds[track_id] = [
                    Workaround(
                        fact_id=f"seed-wa:{track_id}",
                        fact_version_id=f"seed-wa:{track_id}:v{version_no}",
                        version_no=version_no,
                        track_id=track_id,
                        status=FactStatus.PROPOSED,
                        description=workaround_text,
                        covered_gaps=(),
                    )
                ]
            else:
                self._provisional_workarounds[track_id] = []

    @property
    def interests(self) -> tuple[str, ...]:
        return self._interests

    def list_active_tracks(self) -> list[Track]:
        return [t for t in self._tracks if t.active]

    def get_published_requirement(self, track_id: str) -> HardwareRequirement | None:
        req = self._provisional_requirements.get(track_id)
        if req is not None and req.status == FactStatus.PUBLISHED:
            return req
        return None

    def get_published_workarounds(self, track_id: str) -> list[Workaround]:
        return [
            wa
            for wa in self._provisional_workarounds.get(track_id, [])
            if wa.status == FactStatus.PUBLISHED
        ]

    def list_provisional_requirements(self) -> list[HardwareRequirement]:
        """Expose unapproved provisional seed requirements for inspection/review workflows."""
        return list(self._provisional_requirements.values())

    def list_provisional_workarounds(self, track_id: str) -> list[Workaround]:
        """Expose unapproved provisional seed workarounds (with empty covered_gaps)."""
        return list(self._provisional_workarounds.get(track_id, []))
