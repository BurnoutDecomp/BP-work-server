"""Project milestones and independently published reconstruction targets."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from bp_work_server import bytematch
from bp_work_server.store import WorkStore, iso

ACTIVE = "artist"
PHASES = (
    "Original Engine Reconstruction",
    "Cross-Platform Reconstruction",
    "Definitive PC Port & Engine Modernization",
    "DLCs & Post-Release Features",
    "Historical Preservation",
    "Paradise Recombined",
)


@dataclass(frozen=True)
class Build:
    name: str
    platform: str
    phase: int
    objective: str

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.platform.strip():
            raise ValueError("A reconstruction target needs a build name and a platform")

    @property
    def label(self) -> str:
        return f"{self.name} · {self.platform}"


BUILDS = {
    ACTIVE: Build("Artist Breaker", "Xbox 360", 1,
                  "Reconstruct the original engine and verify the compiled code against Artist Breaker."),
    "internal": Build("Internal Breaker", "Xbox 360", 1, "Byte-match the Internal build of Breaker on Xbox 360."),
    "external": Build("External Breaker", "Xbox 360", 1, "Byte-match the External build of Breaker on Xbox 360."),
    "v16-x360": Build("Version 1.6", "Xbox 360", 2, "Reconstruct version 1.6 on Xbox 360."),
    "v16-ps3": Build("Version 1.6", "PlayStation 3", 2, "Reconstruct version 1.6 on PlayStation 3."),
    "tub-pc": Build("The Ultimate Box", "PC", 2,
                    "Recover the PC architecture that will underpin the definitive Breaker port."),
    "v19": Build("Version 1.9", "Xbox 360 or PlayStation 3", 4,
                 "Reconstruct a later console release to recover its gameplay features and DLC systems."),
    "2006-11": Build("November 13, 2006", "Xbox 360", 5,
                     "Preserve the November 2006 build and document the early engine."),
    "2007-02-22": Build("February 22, 2007", "Xbox 360", 5,
                        "Preserve the February build and document how the engine and gameplay evolved."),
    "2007-08-31": Build("August 31, 2007", "PlayStation 3", 5,
                        "Preserve the August build and compare it with the earlier development builds."),
}

# A build key represents a measurable objective. The other milestones are editorial.
MILESTONES = (
    (ACTIVE, "Build a temporary native x64 PC port from scratch, using the legacy port as a reference.",
     "internal", "external"),
    ("v16-x360", "v16-ps3", "tub-pc"),
    ("Build the definitive Breaker PC port on the reconstructed architecture of The Ultimate Box.",
     "Modernize the engine while preserving the original behavior.",
     "Introduce a modern rendering hardware interface (RHI). Diligent Engine is a candidate.",
     "Support modern graphics APIs and rendering techniques.",
     "Improve performance, scalability and hardware utilization.",
     "Add modern PC features and quality-of-life improvements.",
     "Extend platform support to Linux and macOS."),
    ("v19", "Recover later gameplay features and DLC systems.",
     "Backport DLC support to the definitive PC port.",
     "Integrate later engine improvements where appropriate."),
    ("2006-11", "2007-02-22", "2007-08-31", "Document engine and gameplay evolution across builds."),
    ("Select the driving mechanics, events and systems to bring back from each prototype.",
     "Combine them in a single playable edition of Burnout Paradise.",
     "Run the combined build on the modernized native PC engine."),
)


def target_store(store: WorkStore, key: str) -> WorkStore:
    """Keep the original ledger intact. Other builds have their own verdicts and run history."""
    if key not in BUILDS:
        raise KeyError(key)
    if key == ACTIVE:
        return store
    db = store.db_path
    return WorkStore(db.with_name(f"{db.stem}-match-{key}{db.suffix}"))


def publish_target(store: WorkStore, key: str, progress: Path) -> int:
    if key == ACTIVE:
        raise ValueError("Artist Breaker uses the normal workflow import")
    if not (progress / bytematch.SUMMARY_FILE).is_file():
        raise FileNotFoundError(progress / bytematch.SUMMARY_FILE)
    with target_store(store, key).connect(ensure_wal=True) as con:
        bytematch.migrate(con)
        return bytematch.import_bytematch(con, progress, iso())


def target_url(key: str) -> str:
    return "/" if key == ACTIVE else f"/builds/{key}"


@dataclass(frozen=True)
class BuildProgress:
    percent: float | None = None
    complete: bool = False

    @classmethod
    def from_summary(cls, summary: dict | None) -> BuildProgress:
        if not summary or not summary.get("available"):
            return cls()
        whole = summary.get("totals", {}).get("all", {})
        # A rounded 100.00% can still have unmatched bytes.
        complete = bool(whole.get("bytes")) and whole.get("matched_bytes") == whole["bytes"]
        return cls(summary.get("percent", {}).get("image_bytes"), complete)

    def icon(self, key: str) -> str:
        status = "planned"
        if self.complete:
            status = "complete"
        elif key == ACTIVE or self.percent is not None:
            status = "active"
        label = status.capitalize()
        return (
            f'<svg class="build-icon" data-build="{key}" role="img" aria-label="{label}" '
            f'viewBox="0 0 20 20" width="18" height="18">'
            f'<title>{label}</title><use href="#build-{status}"></use></svg>'
        )


def build_options(selected: str, progress: dict[str, BuildProgress], *, history: bool = False) -> str:
    items = []
    for key, build in BUILDS.items():
        current = ' aria-current="page"' if key == selected else ""
        url = target_url(key)
        if history:
            url = ("" if key == selected else url) + "#match-history"
        value = progress.get(key, BuildProgress())
        badge = ""
        if value.percent is not None:
            badge = f'<small data-match="{key}">{value.percent:.2f}%</small>'
        elif history and key != ACTIVE:
            badge = "<small>Planned</small>"
        items.append(f'<a href="{url}"{current}>{value.icon(key)}<span>{escape(build.label)}</span>{badge}</a>')
    return "".join(items)


# Phase signs sit at the start of each leg of the 440 × 620 circuit.
STOPS = ((109, 104), (344, 143), (241, 231), (386, 318), (162, 461), (74, 380))
EMBLEMS = ("engine", "platforms", "pc", "expansion", "history", "finish")


def route_stops() -> str:
    pins = []
    for number, (title, (x, y)) in enumerate(zip(PHASES, STOPS, strict=True), 1):
        pins.append(
            f'<a class="route-stop" href="#phase-{number}" style="--x:{x / 440:.3%};--y:{y / 620:.3%}" '
            f'aria-label="Phase {number:02} · {escape(title)}" title="{escape(title)}">{number:02}</a>'
        )
    return "".join(pins)


def roadmap(selected: str, progress: dict[str, BuildProgress]) -> str:
    phases = []
    for number, (title, items) in enumerate(zip(PHASES, MILESTONES, strict=True), 1):
        active = number == BUILDS[ACTIVE].phase
        status = "Active" if active else "Final build" if number == 6 else "Planned"
        opened = " open" if active or number == BUILDS[selected].phase else ""
        rows = []
        for step, item in enumerate(items, 1):
            anchor = f'id="checkpoint-{number}-{step}" tabindex="-1"'
            if item not in BUILDS:
                rows.append(f'<li {anchor}>{escape(item)}</li>')
                continue
            build = BUILDS[item]
            link = "#bytematch" if item == selected else target_url(item)
            state = "Current target" if item == ACTIVE else "Planned"
            icon = progress.get(item, BuildProgress()).icon(item)
            rows.append(
                f'<li {anchor} class="build-step{" current" if item == ACTIVE else ""}" '
                f'data-label="{escape(build.label)}">'
                f'<a href="{link}">{icon}Byte-match {escape(build.label)}'
                f'<strong id="step-{item}">{state}</strong><span aria-hidden="true">↗</span></a></li>'
            )
        if number == 3:
            rows.append('<li class="phase-note">The goal is a definitive native PC experience with '
                        'the fidelity of the original engine and the technical quality of a modern remaster.</li>')
        phases.append(
            f'<details id="phase-{number}" class="phase{" active" if active else ""}"{opened}>'
            f'<summary><svg class="phase-emblem" aria-hidden="true">'
            f'<use href="/static/motorsport.svg#{EMBLEMS[number - 1]}"></use></svg>'
            f'<span class="phase-caption"><small>Phase {number:02} <b>{status}</b></small>'
            f'{escape(title)}</span></summary>'
            f'<ul>{"".join(rows)}</ul></details>'
        )
    return "".join(phases)
