"""Deleted photos go to photos/deleted/, one folder per deletion, until they are deleted for good.

A deletion has the same folders as photos/: originals/ (with _edits/) and enhanced/.
"""

import os
import shutil
import time
from pathlib import Path

import config
import photos


def move(source: Path, target: Path) -> None:
    for attempt in range(10):
        try:
            return os.rename(source, target)
        except PermissionError:  # Windows refuses while the file is being read, e.g. for a preview
            if attempt == 9:
                raise
            time.sleep(0.1)


def move_all(pairs: list[tuple[Path, Path]]) -> None:
    """Move every (from, to), or nothing."""
    moved = []
    try:
        for source, target in pairs:
            target.parent.mkdir(parents=True, exist_ok=True)
            move(source, target)
            moved.append((source, target))
    except OSError:
        for source, target in reversed(moved):
            move(target, source)
        raise ValueError("a program is using the photos: close it and try again") from None


def delete(files: list[Path], originals: Path, results: Path) -> str:
    """The name of the deletion, for restore()."""
    first = name = time.strftime("%Y-%m-%d %H.%M.%S")
    n = 2
    while (config.DELETED / name).exists():
        name = f"{first} {n}"
        n += 1
    folder = config.DELETED / name
    move_all([(path, folder / "enhanced" / path.name if path.parent == results
               else folder / "originals" / path.relative_to(originals)) for path in files])
    return name


def deletions() -> list[Path]:
    """Newest first."""
    return sorted((p for p in config.DELETED.iterdir() if p.is_dir()), reverse=True) if config.DELETED.exists() else []


def restore(originals: Path, results: Path, name: str = "") -> bool:
    """Bring one deletion back, or all of them. False if some had to stay: another photo has the name now."""
    for folder in deletions():
        if name and folder.name != name:
            continue
        kept = [p for p in (folder / "originals").glob("*.*") if (originals / p.name).exists()]
        names, stems = {p.name for p in kept}, {p.stem for p in kept} | {p.name for p in kept}
        pairs = [(p, originals / p.name) for p in (folder / "originals").glob("*.*") if p.name not in names]
        pairs += [(p, originals / "_edits" / p.name) for p in (folder / "originals" / "_edits").glob("*.json")
                  if p.stem not in names and not (originals / "_edits" / p.name).exists()]
        pairs += [(p, results / p.name) for p in (folder / "enhanced").glob("*.jpg")
                  if p.stem not in stems and not (results / p.name).exists()]
        move_all(pairs)
        if not pictures(folder):
            shutil.rmtree(folder)
    return not any(folder.name == name or not name for folder in deletions())


def empty() -> None:
    try:
        if config.DELETED.exists():
            shutil.rmtree(config.DELETED)
    except OSError:
        raise ValueError("a program is using the photos: close it and try again") from None


def pictures(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*") if p.suffix.lower() in photos.IMAGE_EXTENSIONS]


def storage(originals: Path, results: Path) -> dict:
    """How many photos there are and how many bytes they take."""
    def entry(count: int, files: list[Path]) -> dict:
        return {"count": count, "size": sum(p.stat().st_size for p in files)}

    kept = [p for p in originals.glob("*.*") if p.suffix.lower() in photos.IMAGE_EXTENSIONS]
    enhanced = list(results.glob("*.jpg"))
    deleted = [(folder, pictures(folder)) for folder in deletions()]
    # an original and its result are one photo
    count = sum(len({p.stem for p in files}) for _, files in deleted)
    return {"path": str(originals.parent), "originals": entry(len(kept), kept), "enhanced": entry(len(enhanced), enhanced),
            "deleted": entry(count, [p for _, files in deleted for p in files])}
