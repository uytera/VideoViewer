from __future__ import annotations

import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.models.container_element import ContainerElement, Span
from app.parsers.base_parser import BaseParser


class EbmlParseError(Exception):
    pass


class WebMStructs:
    EBML_ID = 0x1A45DFA3
    EBML_MAX_ID_SIZE = 4
    EBML_MAX_SIZE_SIZE = 8

    ID_NAMES = {
        0x1A45DFA3: "EBML",
        0x4286: "EBMLVersion",
        0x42F7: "EBMLReadVersion",
        0x42F2: "EBMLMaxIDLength",
        0x42F3: "EBMLMaxSizeLength",
        0x4282: "DocType",
        0x4287: "DocTypeVersion",
        0x4285: "DocTypeReadVersion",
        0x18538067: "Segment",
        0x114D9B74: "SeekHead",
        0x4DBB: "Seek",
        0x53AB: "SeekID",
        0x53AC: "SeekPosition",
        0x1549A966: "Info",
        0x73A4: "SegmentUID",
        0x2AD7B1: "TimecodeScale",
        0x4489: "Duration",
        0x7BA9: "Title",
        0x4D80: "MuxingApp",
        0x5741: "WritingApp",
        0x1654AE6B: "Tracks",
        0xAE: "TrackEntry",
        0xD7: "TrackNumber",
        0x73C5: "TrackUID",
        0x83: "TrackType",
        0xE0: "Video",
        0xB0: "PixelWidth",
        0xBA: "PixelHeight",
        0xE1: "Audio",
        0xB5: "SamplingFrequency",
        0x9F: "Channels",
        0x1F43B675: "Cluster",
        0xE7: "Timecode",
        0xA3: "SimpleBlock",
        0xA0: "BlockGroup",
        0xA1: "Block",
        0x9B: "BlockDuration",
        0xFB: "ReferenceBlock",
        0x75A1: "BlockAdditions",
        0xA5: "BlockAddID",
        0xA6: "BlockAdditional",
        0x1C53BB6B: "Cues",
        0xBB: "CuePoint",
        0xB3: "CueTime",
        0xB7: "CueTrackPositions",
        0xF1: "CueClusterPosition",
        0xF7: "CueTrack",
        0xF0: "CueRelativePosition",
        0x1043A770: "Chapters",
        0x45B9: "EditionEntry",
        0xB6: "ChapterAtom",
        0x91: "ChapterTimeStart",
        0x92: "ChapterTimeEnd",
        0x1254C367: "Tags",
        0x7373: "Tag",
        0x6367: "TagName",
        0x637C: "TagString",
        0xBF: "CRC-32",
        0xEC: "Void",
    }

    CONTAINER_IDS = frozenset({
        0x1A45DFA3,  # EBML
        0x18538067,  # Segment
        0x114D9B74,  # SeekHead
        0x4DBB,      # Seek
        0x1549A966,  # Info
        0x1654AE6B,  # Tracks
        0xAE,        # TrackEntry
        0xE0,        # Video
        0xE1,        # Audio
        0x1F43B675,  # Cluster
        0xA0,        # BlockGroup
        0x75A1,      # BlockAdditions
        0x1B,        # BlockMore
        0x1C53BB6B,  # Cues
        0xBB,        # CuePoint
        0xB7,        # CueTrackPositions
        0x1043A770,  # Chapters
        0x45B9,      # EditionEntry
        0xB6,        # ChapterAtom
        0x1254C367,  # Tags
        0x7373,      # Tag
    })


def read_vint(f) -> Tuple[int, int]:
    first = f.read(1)
    if not first:
        raise EbmlParseError("EOF reading VINT id")
    b = first[0]
    if b & 0x80:
        length = 1; mask = 0x7F
    elif b & 0x40:
        length = 2; mask = 0x3F
    elif b & 0x20:
        length = 3; mask = 0x1F
    elif b & 0x10:
        length = 4; mask = 0x0F
    elif b & 0x08:
        length = 5; mask = 0x07
    elif b & 0x04:
        length = 6; mask = 0x03
    elif b & 0x02:
        length = 7; mask = 0x01
    elif b & 0x01:
        length = 8; mask = 0x00
    else:
        raise EbmlParseError("Invalid VINT prefix (leading bit not set)")
    rest = f.read(length - 1)
    if len(rest) != length - 1:
        raise EbmlParseError("EOF reading VINT rest")
    value = b & mask
    for byte in rest:
        value = (value << 8) | byte
    return value, length


def read_vint_id(f) -> Tuple[int, int]:
    first = f.read(1)
    if not first:
        raise EbmlParseError("EOF reading VINT id")
    b = first[0]
    if b == 0:
        raise EbmlParseError("VINT id is 0")
    if b >= 0x80:
        length = 1
    elif b >= 0x40:
        length = 2
    elif b >= 0x20:
        length = 3
    elif b >= 0x10:
        length = 4
    elif b >= 0x08:
        length = 5
    elif b >= 0x04:
        length = 6
    elif b >= 0x02:
        length = 7
    elif b >= 0x01:
        length = 8
    else:
        raise EbmlParseError("Invalid VINT prefix")
    rest = f.read(length - 1)
    if len(rest) != length - 1:
        raise EbmlParseError("EOF reading VINT rest")
    value = b
    for byte in rest:
        value = (value << 8) | byte
    return value, length


def read_vint_size(f) -> Tuple[int, int, bool]:
    first = f.read(1)
    if not first:
        raise EbmlParseError("EOF reading VINT size")
    b = first[0]
    if b & 0x80:
        length = 1; mask = 0x7F
    elif b & 0x40:
        length = 2; mask = 0x3F
    elif b & 0x20:
        length = 3; mask = 0x1F
    elif b & 0x10:
        length = 4; mask = 0x0F
    elif b & 0x08:
        length = 5; mask = 0x07
    elif b & 0x04:
        length = 6; mask = 0x03
    elif b & 0x02:
        length = 7; mask = 0x01
    elif b & 0x01:
        length = 8; mask = 0x00
    else:
        raise EbmlParseError("Invalid VINT size prefix (leading bit not set)")
    rest = f.read(length - 1)
    if len(rest) != length - 1:
        raise EbmlParseError("EOF reading VINT size rest")
    value = b & mask
    unknown = (value == mask)
    for byte in rest:
        value = (value << 8) | byte
        if byte != 0xFF:
            unknown = False
    return value, length, unknown


class EBMLReader:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.f = open(path, "rb")
        self.length = self.f.seek(0, 2)
        self.f.seek(0)
        self.error_count = 0

    def close(self) -> None:
        try:
            self.f.close()
        except Exception:
            pass

    def read_bytes(self, n: int) -> bytes:
        data = self.f.read(n)
        if len(data) != n:
            raise EbmlParseError(f"EOF reading {n} bytes")
        return data

    def read_uint(self, n: int) -> int:
        data = self.read_bytes(n)
        value = 0
        for b in data:
            value = (value << 8) | b
        return value

    def read_sint(self, n: int) -> int:
        data = self.read_bytes(n)
        value = int.from_bytes(data, byteorder="big", signed=True)
        return value

    def read_float(self, n: int) -> float:
        data = self.read_bytes(n)
        if n == 4:
            return struct.unpack(">f", data)[0]
        if n == 8:
            return struct.unpack(">d", data)[0]
        return 0.0

    def read_string(self, n: int) -> str:
        data = self.read_bytes(n)
        try:
            return data.decode("utf-8").rstrip("\x00")
        except UnicodeDecodeError:
            return repr(data)

    def seek(self, offset: int, whence: int = 0) -> int:
        return self.f.seek(offset, whence)

    def tell(self) -> int:
        return self.f.tell()

    def try_read_id(self) -> Optional[Tuple[int, int]]:
        pos = self.f.tell()
        try:
            eid, length = read_vint_id(self.f)
            return eid, pos
        except EbmlParseError:
            self.f.seek(pos)
            return None

    def scan_next_id(self) -> Optional[Tuple[int, int]]:
        pos = self.f.tell()
        try:
            data = self.f.read(4)
        except Exception:
            self.f.seek(pos)
            return None
        if len(data) < 4:
            self.f.seek(pos)
            return None
        self.f.seek(pos)
        for start in range(4):
            candidate = data[start:]
            if not candidate:
                continue
            first = candidate[0]
            if first == 0:
                continue
            if first >= 0x80:
                length = 1
            elif first >= 0x40:
                length = 2
            elif first >= 0x20:
                length = 3
            elif first >= 0x10:
                length = 4
            else:
                continue
            if len(candidate) < length:
                continue
            value = first
            rest = candidate[1:length]
            if len(rest) != length - 1:
                continue
            for byte in rest:
                value = (value << 8) | byte
            if value in WebMStructs.ID_NAMES or self._looks_like_known(value):
                self.f.seek(pos + start)
                return value, pos + start
        self.f.seek(pos)
        return None

    def _looks_like_known(self, eid: int) -> bool:
        return eid in WebMStructs.ID_NAMES


def size_str(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


class WebMParser(BaseParser):
    supported_extensions = [".webm", ".weba"]

    def __init__(self) -> None:
        self.reader: Optional[EBMLReader] = None
        self.mode_detailed: bool = True
        self._timecode_scale: int = 1_000_000
        self._cluster_tc: int = 0
        self.reader_error_count: int = 0
        self.corrupted: bool = False
        self._frame_count: int = 0

    def parse(self, path: Path) -> ContainerElement:
        self.corrupted = False
        root = self._try_parse(path, detailed=True)
        if root.is_error or self.reader_error_count > 0:
            self.corrupted = True
            root = self._try_parse(path, detailed=False)
        return root

    def _try_parse(self, path: Path, detailed: bool) -> ContainerElement:
        self.reader = EBMLReader(path)
        self.mode_detailed = detailed
        self._timecode_scale = 1_000_000
        self._cluster_tc = 0
        self._frame_count = 0
        self.reader_error_count = 0
        root = ContainerElement(name=path.name, byte_offset=0, size=self.reader.length, data_type="file")
        try:
            self._parse_stream(root)
        except Exception as exc:
            root.is_error = True
            root.error_message = f"parse error: {exc}"
        self.reader_error_count = self.reader.error_count
        self.reader.close()
        self.reader = None
        return root

    def set_detailed_mode(self, detailed: bool) -> None:
        self.mode_detailed = detailed

    def _parse_stream(self, root: ContainerElement) -> None:
        count = 0
        while count < 100000:
            c = self._read_element(root, max_depth=64)
            if c is None:
                break
            count += 1
        if not any(ch.name == "EBML" for ch in root.children):
            root.is_error = True
            root.error_message = "Missing EBML header"
    def _read_element(
        self,
        parent: ContainerElement,
        parse_children: bool = True,
        max_depth: int = 64,
    ) -> Optional[ContainerElement]:
        pos = self.reader.tell()
        try:
            eid, _eid_len = read_vint_id(self.reader.f)
        except EbmlParseError:
            return None
        name = WebMStructs.ID_NAMES.get(eid, "0x%X" % eid)
        try:
            size, size_length, unknown = read_vint_size(self.reader.f)
        except EbmlParseError:
            return None
        start = self.reader.tell()
        header_len = start - pos
        data_size = 0 if unknown else size
        end = None if unknown else start + size
        child = ContainerElement(
            name=name,
            byte_offset=pos,
            size=header_len + data_size,
            data_type="element",
        )

        if max_depth <= 0 or self.reader.tell() >= self.reader.length:
            self._skip_to(end)
            parent.add_child(child)
            return child

        if not unknown:
            if eid == 0x2AD7B1:  # TimecodeScale
                try:
                    v = self.reader.read_uint(size)
                    self._timecode_scale = v
                    child.value = f"{v} ns"
                except EbmlParseError as exc:
                    child.is_error = True
                    child.error_message = str(exc)
                parent.add_child(child)
                return child
            if eid == 0x4489:  # Duration
                try:
                    d = self.reader.read_float(size)
                    child.value = f"{d:g}"
                    child.duration_ns = int(d * self._timecode_scale)
                except EbmlParseError as exc:
                    child.is_error = True
                    child.error_message = str(exc)
                parent.add_child(child)
                return child
            if eid == 0xE7:  # Cluster Timecode
                try:
                    tc = self.reader.read_uint(size)
                    self._cluster_tc = tc
                    child.value = str(tc)
                    child.time_ns = tc * self._timecode_scale
                except EbmlParseError as exc:
                    child.is_error = True
                    child.error_message = str(exc)
                parent.add_child(child)
                return child

        if eid in (0xA3, 0xA1) and not unknown:  # SimpleBlock / Block
            if self.mode_detailed:
                child = self._read_block_like(child, end)
            else:
                self._skip_to(end)
            parent.add_child(child)
            if getattr(child.parent, "data_type", None) == "blockgroup":
                child.parent.time_ns = child.time_ns
                child.parent.keyframe = child.keyframe
                child.parent.track_number = child.track_number
                child.parent.frame_index = child.frame_index
            return child

        if eid == 0x1F43B675:  # Cluster
            child.data_type = "cluster"
            self._cluster_tc = 0
            self._parse_children(child, end, max_depth - 1)
            child.time_ns = self._cluster_tc * self._timecode_scale
            parent.add_child(child)
            return child

        if eid == 0xA0:  # BlockGroup
            child.data_type = "blockgroup"
            if self.mode_detailed:
                self._parse_children(child, end, max_depth - 1)
            else:
                self._skip_to(end)
            parent.add_child(child)
            return child

        if eid in WebMStructs.CONTAINER_IDS and parse_children:
            self._parse_children(child, end, max_depth - 1)
            parent.add_child(child)
            return child

        if unknown and eid not in WebMStructs.CONTAINER_IDS:
            return None
        self._skip_to(end)
        parent.add_child(child)
        return child

    def _read_block_like(self, child: ContainerElement, end: Optional[int]) -> ContainerElement:
        try:
            track_off = self.reader.tell()
            track, track_len = read_vint(self.reader.f)
            rel_tc_off = self.reader.tell()
            rel_tc = self.reader.read_sint(2)
            flags_off = self.reader.tell()
            flags = self.reader.read_bytes(1)[0]
            frame_off = self.reader.tell()
            data_remaining = (end - frame_off) if end else (self.reader.length - frame_off)
            child.track_number = track
            child.time_ns = (self._cluster_tc + rel_tc) * self._timecode_scale
            child.flags = flags
            child.keyframe = bool(flags & 0x80)
            child.frame_size = data_remaining
            child.frame_index = self._frame_count
            self._frame_count += 1
            child.spans = [
                Span(child.byte_offset, track_off - child.byte_offset, "header", "block"),
                Span(track_off, track_len, "track", "block"),
                Span(rel_tc_off, 2, "rel timecode", "block"),
                Span(flags_off, 1, "flags", "block"),
                Span(frame_off, data_remaining, "frame data", "frame"),
            ]
            self._skip(self.reader, data_remaining)
        except EbmlParseError as exc:
            child.is_error = True
            child.error_message = str(exc)
            self.reader.error_count += 1
            self._skip_to(end)
        return child

    def _parse_children(self, parent: ContainerElement, end: Optional[int], max_depth: int) -> None:
        limit = end if end is not None else self.reader.length
        while self.reader.tell() < limit:
            c = self._read_element(parent, parse_children=True, max_depth=max_depth)
            if c is None:
                break

    def _skip(self, reader: EBMLReader, n: int) -> None:
        to_skip = max(0, n)
        cur = reader.tell()
        end = cur + to_skip
        if end > reader.length:
            end = reader.length
            to_skip = end - cur
        if to_skip > 0:
            reader.f.seek(to_skip, 1)

    def _skip_to(self, end: Optional[int]) -> None:
        if end is None:
            return
        pos = self.reader.tell()
        if pos >= end:
            return
        self._skip(self.reader, end - pos)

    def get_element_at_time(self, root: ContainerElement, ts_ns: int) -> Optional[ContainerElement]:
        best: Optional[ContainerElement] = None
        best_time = -1

        def _more_specific(el: ContainerElement) -> bool:
            return el.name in ("SimpleBlock", "BlockGroup")

        def walk(element: ContainerElement) -> None:
            nonlocal best, best_time
            if element.time_ns and element.time_ns <= ts_ns:
                if element.time_ns > best_time or (
                    element.time_ns == best_time
                    and best is not None
                    and _more_specific(element)
                    and not _more_specific(best)
                ):
                    best_time = element.time_ns
                    best = element
            for ch in element.children:
                walk(ch)

        walk(root)
        return best if best is not None else root

    def format_value(self, element: ContainerElement) -> str:
        if element.is_error:
            return f"ERROR: {element.error_message or 'parse error'}"
        if element.data_type == "cluster":
            child_blocks = sum(1 for c in element.children if c.name in ("SimpleBlock", "BlockGroup"))
            return f"Cluster at {element.time_ns / 1_000_000:.3f} ms; blocks: {child_blocks}"
        if element.name == "SimpleBlock":
            return (
                f"track={element.track_number} time={element.time_ns / 1_000_000:.3f} ms "
                f"keyframe={'yes' if element.keyframe else 'no'} size={element.frame_size}"
            )
        if element.name == "BlockGroup":
            return (
                f"track={element.track_number} time={element.time_ns / 1_000_000:.3f} ms "
                f"keyframe={'yes' if element.keyframe else 'no'} size={element.frame_size}"
            )
        return element.value or ""
