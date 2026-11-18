from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import BinaryIO, Iterator


@dataclass(frozen=True, slots=True)
class Mp4Box:
    offset: int
    size: int
    box_type: bytes
    header_size: int

    @property
    def content_offset(self) -> int:
        return self.offset + self.header_size

    @property
    def end(self) -> int:
        return self.offset + self.size


def read_mp4_dimensions(file_path: str | Path) -> tuple[int, int] | None:
    path = Path(file_path)
    try:
        file_size = path.stat().st_size
        with path.open("rb") as file:
            for box in _iter_boxes(file, 0, file_size):
                if box.box_type != b"moov":
                    continue
                dimensions = _read_moov_dimensions(file, box)
                if dimensions is not None:
                    return dimensions
    except (OSError, struct.error, ValueError):
        return None
    return None


def describe_mp4_quality(file_path: str | Path) -> str:
    dimensions = read_mp4_dimensions(file_path)
    if dimensions is None:
        return ""
    width, height = dimensions
    short_edge = min(width, height)
    if short_edge >= 4000:
        quality = "8K"
    elif short_edge >= 2000:
        quality = "4K"
    elif short_edge >= 1400:
        quality = "2K"
    elif short_edge >= 1000:
        quality = "1080P"
    elif short_edge >= 700:
        quality = "720P"
    elif short_edge >= 520:
        quality = "540P"
    elif short_edge >= 460:
        quality = "480P"
    elif short_edge >= 340:
        quality = "360P"
    elif short_edge >= 220:
        quality = "240P"
    else:
        quality = f"{short_edge}P"
    return quality


def _read_moov_dimensions(
    file: BinaryIO,
    moov: Mp4Box,
) -> tuple[int, int] | None:
    for box in _iter_boxes(file, moov.content_offset, moov.end):
        if box.box_type != b"trak":
            continue
        dimensions = _read_track_dimensions(file, box)
        if dimensions is not None:
            return dimensions
    return None


def _read_track_dimensions(
    file: BinaryIO,
    track: Mp4Box,
) -> tuple[int, int] | None:
    for box in _iter_boxes(file, track.content_offset, track.end):
        if box.box_type != b"tkhd" or box.size < box.header_size + 8:
            continue
        file.seek(box.end - 8)
        raw = file.read(8)
        if len(raw) != 8:
            return None
        width_fixed, height_fixed = struct.unpack(">II", raw)
        width = int(round(width_fixed / 65536))
        height = int(round(height_fixed / 65536))
        if width > 0 and height > 0:
            return width, height
    return None


def _iter_boxes(
    file: BinaryIO,
    start: int,
    end: int,
) -> Iterator[Mp4Box]:
    offset = start
    while offset + 8 <= end:
        file.seek(offset)
        header = file.read(8)
        if len(header) != 8:
            return
        size_32, box_type = struct.unpack(">I4s", header)
        header_size = 8
        if size_32 == 1:
            extended = file.read(8)
            if len(extended) != 8:
                return
            size = struct.unpack(">Q", extended)[0]
            header_size = 16
        elif size_32 == 0:
            size = end - offset
        else:
            size = size_32
        if size < header_size or offset + size > end:
            return
        yield Mp4Box(
            offset=offset,
            size=size,
            box_type=box_type,
            header_size=header_size,
        )
        offset += size
