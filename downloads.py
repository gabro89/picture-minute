"""What the page downloads: finished photos in the format, size and quality asked for, one by one or in a ZIP.

The finished photos on the disk stay as they are, in full size.
"""

import io
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, PngImagePlugin

import photos

TYPES = {"jpg": ("JPEG", "image/jpeg"), "png": ("PNG", "image/png"), "webp": ("WEBP", "image/webp")}
BEST = 95  # the quality the finished photos have; more would only make the files larger


class Tail(io.BytesIO):
    """The end of a file that is being written: what was taken is gone, but still counts in the positions."""
    gone = 0

    def tell(self) -> int:
        return self.gone + super().tell()

    def seek(self, position: int, whence: int = 0) -> int:
        return self.gone + super().seek(position - self.gone)

    def take(self) -> bytes:
        data = self.getvalue()
        self.gone += len(data)
        self.seek(self.gone)
        self.truncate(0)
        return data


def options_from(query: dict) -> dict:
    """format: jpg, png or webp; size: the longest side in pixels, 0 = as it is; quality: 50..95;
    names: original, or facts = the date and the caption."""
    try:
        options = {"format": query.get("format", "jpg"), "size": int(query.get("size", "0")),
                   "quality": int(query.get("quality", BEST)), "names": query.get("names", "original")}
    except ValueError:
        raise ValueError("invalid size or quality") from None
    if not (options["size"] == 0 or 100 <= options["size"] <= 20_000) or not 50 <= options["quality"] <= BEST:
        raise ValueError("invalid size or quality")
    if options["format"] not in TYPES or options["names"] not in ("original", "facts"):
        raise ValueError("unknown format or name")
    return options


def convert(result: Path, options: dict) -> bytes:
    """The finished photo with its caption, dates and names; never enlarged."""
    with Image.open(result, formats=photos.FORMATS) as picture:
        limit = options["size"] or max(picture.size)
        if options["format"] == "webp":
            limit = min(limit, 16383)  # the format can't hold more
        if options["format"] == "jpg" and options["quality"] == BEST and limit >= max(picture.size):
            return result.read_bytes()
        exif, xmp = picture.info.get("exif", b""), picture.info.get("xmp", b"")
        picture.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        # the faster settings: with hundreds of photos seconds become minutes, for a few percent of size
        extra = {"jpg": {"subsampling": 0 if options["quality"] == BEST else -1}, "png": {"compress_level": 2}, "webp": {"method": 2}}
        if options["format"] == "png" and xmp:  # Pillow reads it from a PNG, but does not write it by itself
            extra["png"]["pnginfo"] = PngImagePlugin.PngInfo()
            extra["png"]["pnginfo"].add_itxt("XML:com.adobe.xmp", xmp.decode())
        file = io.BytesIO()
        picture.convert("RGB").save(file, TYPES[options["format"]][0], quality=options["quality"], exif=exif, xmp=xmp, **extra[options["format"]])
        return file.getvalue()


def file_name(stem: str, edits: dict, options: dict) -> str:
    if options["names"] == "facts":
        # what no system refuses in a file name; shortened, because paths have a limit too
        caption = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", edits.get("caption", ""))
        caption = " ".join(caption.split())[:100].strip(". ")
        stem = " ".join(part for part in (edits.get("date"), caption or stem) if part)
    return f"{stem}.{options['format']}"


def zip_parts(chosen: list[tuple[Path, dict]], options: dict):
    """A ZIP of [(finished photo, its edits)], piece by piece; photos with a date are in a folder for each year."""
    tail, taken = Tail(), set()
    with zipfile.ZipFile(tail, "w", zipfile.ZIP_STORED) as archive:
        for path, edits in chosen:
            name, year = Path(file_name(path.stem, edits, options)), edits.get("date", "")[:4]
            folder, target, n = f"{year}/" if year else "", str(name), 2
            while (folder + target).lower() in taken:
                target = f"{name.stem} ({n}){name.suffix}"
                n += 1
            taken.add((folder + target).lower())
            archive.writestr(zipfile.ZipInfo.from_file(path, folder + target), convert(path, options))
            yield tail.take()
    yield tail.take()


def expected_size(paths: list[Path], options: dict) -> int:
    """Bytes; with more than three photos, reckoned from three of them."""
    sample = paths if len(paths) <= 3 else [paths[0], paths[len(paths) // 2], paths[-1]]
    before = sum(path.stat().st_size for path in sample)
    with ThreadPoolExecutor() as pool:  # at once: someone is waiting for the answer
        share = sum(map(len, pool.map(lambda path: convert(path, options), sample))) / before if before else 0
    return round(share * sum(path.stat().st_size for path in paths))
