from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import struct
from typing import BinaryIO, Iterator


COPY_CHUNK_SIZE = 1024 * 1024


class Mp4MuxError(RuntimeError):
    """B 站单轨 fragmented MP4 无损封装失败。"""


@dataclass(frozen=True, slots=True)
class BoxRef:
    offset: int
    size: int
    box_type: bytes
    header_size: int

    @property
    def end(self) -> int:
        return self.offset + self.size


@dataclass(frozen=True, slots=True)
class FragmentRef:
    path: Path
    moof: BoxRef
    mdat: BoxRef
    decode_time: int
    timescale: int
    audio: bool

    @property
    def timestamp(self) -> Fraction:
        return Fraction(self.decode_time, self.timescale)


def mux_fragmented_mp4(video_path: str | Path, audio_path: str | Path, output_path: str | Path) -> Path:
    """将 B 站 DASH 的单轨视频、音频无损封装为一个 fragmented MP4。"""

    video = Path(video_path)
    audio = Path(audio_path)
    output = Path(output_path)
    video_ftyp = _read_top_box(video, b"ftyp")
    video_moov = _read_top_box(video, b"moov")
    audio_moov = _read_top_box(audio, b"moov")

    video_track_id = _track_id(video_moov)
    audio_track_id = max(video_track_id + 1, 2)
    combined_moov = _combine_moov(
        video_moov,
        audio_moov,
        audio_track_id=audio_track_id,
    )

    video_timescale = _track_timescale(video_moov)
    audio_timescale = _track_timescale(audio_moov)
    fragments = [
        *_fragment_refs(video, timescale=video_timescale, audio=False),
        *_fragment_refs(audio, timescale=audio_timescale, audio=True),
    ]
    if not fragments:
        raise Mp4MuxError("DASH 文件中没有 moof/mdat 分片")
    fragments.sort(key=lambda item: (item.timestamp, item.audio))

    try:
        with output.open("wb") as target:
            target.write(video_ftyp)
            target.write(combined_moov)
            for sequence_number, fragment in enumerate(fragments, 1):
                moof = _read_box(fragment.path, fragment.moof)
                moof = _patch_moof(
                    moof,
                    track_id=audio_track_id if fragment.audio else video_track_id,
                    sequence_number=sequence_number,
                )
                target.write(moof)
                _copy_box(fragment.path, fragment.mdat, target)
    except OSError as exc:
        raise Mp4MuxError(f"写入合并视频失败：{exc}") from exc

    if not output.exists() or output.stat().st_size <= 0:
        raise Mp4MuxError("合并后没有生成有效 MP4 文件")
    return output


def _combine_moov(video_moov: bytes, audio_moov: bytes, *, audio_track_id: int) -> bytes:
    video_children = _box_children(video_moov)
    audio_children = _box_children(audio_moov)
    video_mvhd = _require_child(video_children, b"mvhd")
    video_trak = _require_child(video_children, b"trak")
    audio_trak = _patch_trak_id(_require_child(audio_children, b"trak"), audio_track_id)
    video_mvex = _require_child(video_children, b"mvex")
    audio_mvex = _require_child(audio_children, b"mvex")

    patched_mvhd = _patch_mvhd_next_track_id(video_mvhd, audio_track_id + 1)
    combined_mvex = _combine_mvex(video_mvex, audio_mvex, audio_track_id)

    result: list[bytes] = []
    inserted_audio = False
    for box_type, raw in video_children:
        if box_type == b"mvhd":
            result.append(patched_mvhd)
        elif box_type == b"trak":
            result.append(video_trak)
            if not inserted_audio:
                result.append(audio_trak)
                inserted_audio = True
        elif box_type == b"mvex":
            result.append(combined_mvex)
        else:
            result.append(raw)
    if not inserted_audio:
        raise Mp4MuxError("视频 moov 中缺少 trak")
    return _make_box(b"moov", b"".join(result))


def _combine_mvex(video_mvex: bytes, audio_mvex: bytes, audio_track_id: int) -> bytes:
    video_children = _box_children(video_mvex)
    audio_children = _box_children(audio_mvex)
    audio_trex = [
        _patch_full_box_track_id(raw, audio_track_id)
        for box_type, raw in audio_children
        if box_type == b"trex"
    ]
    if not audio_trex:
        raise Mp4MuxError("音频 mvex 中缺少 trex")
    return _make_box(
        b"mvex",
        b"".join(raw for _, raw in video_children) + b"".join(audio_trex),
    )


def _patch_trak_id(trak: bytes, track_id: int) -> bytes:
    data = bytearray(trak)
    header_size = _box_header_size(data, 0)
    for offset, _, box_type, _ in _iter_boxes(data, header_size, len(data)):
        if box_type != b"tkhd":
            continue
        version = data[offset + 8]
        track_id_offset = offset + (28 if version == 1 else 20)
        struct.pack_into(">I", data, track_id_offset, track_id)
        return bytes(data)
    raise Mp4MuxError("音频 trak 中缺少 tkhd")


def _patch_mvhd_next_track_id(mvhd: bytes, next_track_id: int) -> bytes:
    if len(mvhd) < 16:
        raise Mp4MuxError("mvhd 长度异常")
    data = bytearray(mvhd)
    struct.pack_into(">I", data, len(data) - 4, next_track_id)
    return bytes(data)


def _patch_full_box_track_id(box: bytes, track_id: int) -> bytes:
    if len(box) < 16:
        raise Mp4MuxError("track id box 长度异常")
    data = bytearray(box)
    struct.pack_into(">I", data, 12, track_id)
    return bytes(data)


def _patch_moof(moof: bytes, *, track_id: int, sequence_number: int) -> bytes:
    data = bytearray(moof)
    moof_header = _box_header_size(data, 0)
    patched_tfhd = False
    for child_offset, child_size, child_type, child_header in _iter_boxes(
        data,
        moof_header,
        len(data),
    ):
        if child_type == b"mfhd":
            struct.pack_into(">I", data, child_offset + 12, sequence_number)
        if child_type != b"traf":
            continue
        for offset, _, box_type, _ in _iter_boxes(
            data,
            child_offset + child_header,
            child_offset + child_size,
        ):
            if box_type == b"tfhd":
                struct.pack_into(">I", data, offset + 12, track_id)
                patched_tfhd = True
    if not patched_tfhd:
        raise Mp4MuxError("moof 中缺少 tfhd")
    return bytes(data)


def _track_id(moov: bytes) -> int:
    trak = _require_child(_box_children(moov), b"trak")
    header_size = _box_header_size(trak, 0)
    for offset, _, box_type, _ in _iter_boxes(trak, header_size, len(trak)):
        if box_type == b"tkhd":
            version = trak[offset + 8]
            track_id_offset = offset + (28 if version == 1 else 20)
            return struct.unpack_from(">I", trak, track_id_offset)[0]
    raise Mp4MuxError("trak 中缺少 tkhd")


def _track_timescale(moov: bytes) -> int:
    trak = _require_child(_box_children(moov), b"trak")
    trak_header = _box_header_size(trak, 0)
    mdia = _require_child(
        [
            (box_type, trak[offset : offset + size])
            for offset, size, box_type, _ in _iter_boxes(trak, trak_header, len(trak))
        ],
        b"mdia",
    )
    mdhd = _require_child(_box_children(mdia), b"mdhd")
    version = mdhd[8]
    timescale_offset = 28 if version == 1 else 20
    timescale = struct.unpack_from(">I", mdhd, timescale_offset)[0]
    if timescale <= 0:
        raise Mp4MuxError("mdhd timescale 异常")
    return timescale


def _fragment_refs(path: Path, *, timescale: int, audio: bool) -> list[FragmentRef]:
    boxes = list(_file_boxes(path))
    fragments: list[FragmentRef] = []
    for index, box in enumerate(boxes[:-1]):
        if box.box_type != b"moof":
            continue
        mdat = boxes[index + 1]
        if mdat.box_type != b"mdat":
            raise Mp4MuxError("moof 后未找到对应 mdat")
        moof = _read_box(path, box)
        fragments.append(
            FragmentRef(
                path=path,
                moof=box,
                mdat=mdat,
                decode_time=_decode_time(moof),
                timescale=timescale,
                audio=audio,
            )
        )
    return fragments


def _decode_time(moof: bytes) -> int:
    moof_header = _box_header_size(moof, 0)
    for child_offset, child_size, child_type, child_header in _iter_boxes(
        moof,
        moof_header,
        len(moof),
    ):
        if child_type != b"traf":
            continue
        for offset, _, box_type, _ in _iter_boxes(
            moof,
            child_offset + child_header,
            child_offset + child_size,
        ):
            if box_type != b"tfdt":
                continue
            version = moof[offset + 8]
            return (
                struct.unpack_from(">Q", moof, offset + 12)[0]
                if version == 1
                else struct.unpack_from(">I", moof, offset + 12)[0]
            )
    raise Mp4MuxError("moof 中缺少 tfdt")


def _box_children(box: bytes) -> list[tuple[bytes, bytes]]:
    header_size = _box_header_size(box, 0)
    return [
        (box_type, box[offset : offset + size])
        for offset, size, box_type, _ in _iter_boxes(box, header_size, len(box))
    ]


def _require_child(children: list[tuple[bytes, bytes]], box_type: bytes) -> bytes:
    for current_type, raw in children:
        if current_type == box_type:
            return raw
    raise Mp4MuxError(f"缺少 {box_type.decode('ascii', errors='replace')} box")


def _make_box(box_type: bytes, payload: bytes) -> bytes:
    size = 8 + len(payload)
    if size >= 2**32:
        return struct.pack(">I4sQ", 1, box_type, 16 + len(payload)) + payload
    return struct.pack(">I4s", size, box_type) + payload


def _read_top_box(path: Path, box_type: bytes) -> bytes:
    for box in _file_boxes(path):
        if box.box_type == box_type:
            return _read_box(path, box)
    raise Mp4MuxError(f"{path.name} 中缺少 {box_type.decode('ascii')} box")


def _read_box(path: Path, box: BoxRef) -> bytes:
    try:
        with path.open("rb") as file:
            file.seek(box.offset)
            data = file.read(box.size)
    except OSError as exc:
        raise Mp4MuxError(f"读取 {path.name} 失败：{exc}") from exc
    if len(data) != box.size:
        raise Mp4MuxError(f"{path.name} box 数据不完整")
    return data


def _copy_box(path: Path, box: BoxRef, target: BinaryIO) -> None:
    remaining = box.size
    try:
        with path.open("rb") as source:
            source.seek(box.offset)
            while remaining > 0:
                chunk = source.read(min(COPY_CHUNK_SIZE, remaining))
                if not chunk:
                    raise Mp4MuxError(f"{path.name} mdat 数据不完整")
                target.write(chunk)
                remaining -= len(chunk)
    except OSError as exc:
        raise Mp4MuxError(f"复制 {path.name} 失败：{exc}") from exc


def _file_boxes(path: Path) -> Iterator[BoxRef]:
    try:
        file_size = path.stat().st_size
        with path.open("rb") as file:
            offset = 0
            while offset + 8 <= file_size:
                file.seek(offset)
                header = file.read(16)
                if len(header) < 8:
                    break
                size = struct.unpack_from(">I", header, 0)[0]
                box_type = header[4:8]
                header_size = 8
                if size == 1:
                    if len(header) < 16:
                        raise Mp4MuxError(f"{path.name} extended box header 不完整")
                    size = struct.unpack_from(">Q", header, 8)[0]
                    header_size = 16
                elif size == 0:
                    size = file_size - offset
                if size < header_size or offset + size > file_size:
                    raise Mp4MuxError(f"{path.name} box 大小异常")
                yield BoxRef(offset, size, box_type, header_size)
                offset += size
    except OSError as exc:
        raise Mp4MuxError(f"扫描 {path.name} 失败：{exc}") from exc


def _iter_boxes(
    data: bytes | bytearray,
    start: int,
    end: int,
) -> Iterator[tuple[int, int, bytes, int]]:
    offset = start
    while offset + 8 <= end:
        size = struct.unpack_from(">I", data, offset)[0]
        box_type = bytes(data[offset + 4 : offset + 8])
        header_size = 8
        if size == 1:
            if offset + 16 > end:
                raise Mp4MuxError("extended box header 不完整")
            size = struct.unpack_from(">Q", data, offset + 8)[0]
            header_size = 16
        elif size == 0:
            size = end - offset
        if size < header_size or offset + size > end:
            raise Mp4MuxError("内层 box 大小异常")
        yield offset, size, box_type, header_size
        offset += size


def _box_header_size(data: bytes | bytearray, offset: int) -> int:
    if len(data) < offset + 8:
        raise Mp4MuxError("box header 不完整")
    return 16 if struct.unpack_from(">I", data, offset)[0] == 1 else 8
