"""Idempotent seed loader from app/data/seed_tracks.json into local PostgreSQL.

Rules preserved:
- Existing seed thresholds and workarounds are inserted ONLY as FactStatus.PROPOSED.
- Workarounds keep covered_gaps=[] (never assumed to cover hardware gaps).
- Repeated runs are strictly idempotent and NEVER overwrite reviewed or published records.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import FactModel, ResourceModel, RoadmapStepModel, TrackModel
from app.domain.models import FactStatus
from app.repositories.postgres_fact_repository import (
    HARDWARE_REQUIREMENT_KEY,
    WORKAROUND_KEY,
)
from app.repositories.seed_fact_repository import DEFAULT_SEED_PATH


@dataclass(frozen=True)
class SeedSummary:
    tracks_inserted: int
    steps_inserted: int
    resources_inserted: int
    provisional_facts_inserted: int


def seed_tracks_only(
    session: Session,
    seed_path: Path | None = None,
) -> int:
    """Idempotently initialize TrackModel rows from seed_tracks.json without creating facts or thresholds."""
    path = seed_path or DEFAULT_SEED_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))

    tracks_inserted = 0
    for track_item in raw.get("tracks", []):
        slug = track_item["id"]
        existing = session.scalar(select(TrackModel).where(TrackModel.slug == slug))
        if existing is None:
            session.add(
                TrackModel(
                    slug=slug,
                    name=track_item["name"],
                    interest=track_item["interest"],
                    alternatives=list(track_item.get("alternatives", [])),
                    active=True,
                )
            )
            tracks_inserted += 1

    if tracks_inserted > 0:
        session.flush()
    return tracks_inserted


def seed_roadmaps_only(
    session: Session,
    seed_path: Path | None = None,
) -> tuple[int, int]:
    """Idempotently initialize roadmap_steps and resources from seed_tracks.json without creating facts."""
    seed_tracks_only(session, seed_path)
    path = seed_path or DEFAULT_SEED_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))

    steps_inserted = 0
    resources_inserted = 0

    for track_item in raw.get("tracks", []):
        slug = track_item["id"]
        track = session.scalar(select(TrackModel).where(TrackModel.slug == slug))
        if track is None:
            continue

        for position, step_item in enumerate(track_item.get("roadmap", []), start=1):
            step = session.scalar(
                select(RoadmapStepModel).where(
                    RoadmapStepModel.track_id == track.id,
                    RoadmapStepModel.position == position,
                )
            )
            if step is None:
                step = RoadmapStepModel(
                    track_id=track.id,
                    position=position,
                    title=step_item["step"],
                )
                session.add(step)
                session.flush()
                steps_inserted += 1

            for res_item in step_item.get("resources", []):
                ext_id = res_item["id"]
                existing_res = session.scalar(
                    select(ResourceModel).where(ResourceModel.external_id == ext_id)
                )
                if existing_res is None:
                    resource = ResourceModel(
                        step_id=step.id,
                        external_id=ext_id,
                        title=res_item["title"],
                        url=res_item["url"],
                        is_free=(res_item["type"] == "Free"),
                        default_rating=(
                            Decimal(str(res_item["defaultRating"]))
                            if res_item.get("defaultRating") is not None
                            else None
                        ),
                        status="active",
                    )
                    session.add(resource)
                    resources_inserted += 1

    if steps_inserted > 0 or resources_inserted > 0:
        session.flush()
    return steps_inserted, resources_inserted


def seed_provisional_data(
    session: Session,
    seed_path: Path | None = None,
) -> SeedSummary:
    """Load tracks, roadmap steps, resources, and provisional facts without overwriting existing data."""
    path = seed_path or DEFAULT_SEED_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))

    fact_by_track = {item["trackId"]: item for item in raw.get("initialFacts", [])}

    tracks_inserted = 0
    steps_inserted = 0
    resources_inserted = 0
    provisional_facts_inserted = 0

    for track_item in raw.get("tracks", []):
        slug = track_item["id"]
        track = session.scalar(select(TrackModel).where(TrackModel.slug == slug))
        if track is None:
            track = TrackModel(
                slug=slug,
                name=track_item["name"],
                interest=track_item["interest"],
                alternatives=list(track_item.get("alternatives", [])),
                active=True,
            )
            session.add(track)
            session.flush()
            tracks_inserted += 1

        # Insert roadmap steps & resources idempotently.
        for position, step_item in enumerate(track_item.get("roadmap", []), start=1):
            step = session.scalar(
                select(RoadmapStepModel).where(
                    RoadmapStepModel.track_id == track.id,
                    RoadmapStepModel.position == position,
                )
            )
            if step is None:
                step = RoadmapStepModel(
                    track_id=track.id,
                    position=position,
                    title=step_item["step"],
                )
                session.add(step)
                session.flush()
                steps_inserted += 1

            for res_item in step_item.get("resources", []):
                ext_id = res_item["id"]
                existing_res = session.scalar(
                    select(ResourceModel).where(ResourceModel.external_id == ext_id)
                )
                if existing_res is None:
                    resource = ResourceModel(
                        step_id=step.id,
                        external_id=ext_id,
                        title=res_item["title"],
                        url=res_item["url"],
                        is_free=(res_item["type"] == "Free"),
                        default_rating=(
                            Decimal(str(res_item["defaultRating"]))
                            if res_item.get("defaultRating") is not None
                            else None
                        ),
                        status="active",
                    )
                    session.add(resource)
                    resources_inserted += 1

        # Insert provisional requirement fact ONLY if no requirement fact exists for this track yet.
        seed_fact = fact_by_track.get(slug)
        if seed_fact is not None:
            req_count = session.scalar(
                select(func.count(FactModel.id)).where(
                    FactModel.track_id == track.id,
                    FactModel.key == HARDWARE_REQUIREMENT_KEY,
                )
            )
            if not req_count:
                session.add(
                    FactModel(
                        track_id=track.id,
                        key=HARDWARE_REQUIREMENT_KEY,
                        value={
                            "min_ram_gb": seed_fact["minRamGB"],
                            "min_storage_gb": seed_fact["minStorageGB"],
                            "min_cores": seed_fact["minCores"],
                            "needs_gpu": seed_fact["needsGPU"],
                            "min_vram_gb": seed_fact["minVramGB"],
                            "allowed_os": list(seed_fact.get("allowedOS", [])),
                        },
                        status=FactStatus.PROPOSED.value,
                        proposed_by="seed_tracks.json",
                    )
                )
                provisional_facts_inserted += 1

        # Insert provisional workaround fact (with empty covered_gaps) ONLY if none exist yet.
        workaround_text = track_item.get("workaround")
        if isinstance(workaround_text, str) and workaround_text.strip():
            wa_count = session.scalar(
                select(func.count(FactModel.id)).where(
                    FactModel.track_id == track.id,
                    FactModel.key == WORKAROUND_KEY,
                )
            )
            if not wa_count:
                session.add(
                    FactModel(
                        track_id=track.id,
                        key=WORKAROUND_KEY,
                        value={
                            "description": workaround_text,
                            "covered_gaps": [],
                        },
                        status=FactStatus.PROPOSED.value,
                        proposed_by="seed_tracks.json",
                    )
                )
                provisional_facts_inserted += 1

    session.flush()
    return SeedSummary(
        tracks_inserted=tracks_inserted,
        steps_inserted=steps_inserted,
        resources_inserted=resources_inserted,
        provisional_facts_inserted=provisional_facts_inserted,
    )
