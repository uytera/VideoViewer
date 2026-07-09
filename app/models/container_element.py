from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Span:
    byte_offset: int
    size: int
    label: str
    category: str = ""


@dataclass
class ContainerElement:
    name: str
    byte_offset: int = 0
    size: int = 0
    data_type: str = "element"
    value: Optional[str] = None
    children: List["ContainerElement"] = field(default_factory=list)
    spans: List["Span"] = field(default_factory=list)
    parent: Optional["ContainerElement"] = None
    is_error: bool = False
    error_message: str = ""

    time_ns: int = 0
    duration_ns: int = 0
    track_number: int = 0
    frame_size: int = 0
    keyframe: bool = False
    flags: int = 0
    frame_index: int = -1

    def add_child(self, child: "ContainerElement") -> None:
        child.parent = self
        self.children.append(child)

    def path(self) -> List[str]:
        parts: List[str] = []
        cur: Optional[ContainerElement] = self
        while cur:
            parts.append(cur.name)
            cur = cur.parent
        return list(reversed(parts))

    def format_details(self) -> str:
        lines = [
            f"Name: {self.name}",
            f"Type: {self.data_type}",
            f"Offset: {self.byte_offset} (0x{self.byte_offset:x})",
            f"Size: {self.size} bytes",
        ]
        if self.is_error:
            lines.append(f"ERROR: {self.error_message or 'parse error'}")
        if self.frame_index >= 0:
            lines.append(f"Frame #: {self.frame_index}")
        if self.track_number:
            lines.append(f"Track: {self.track_number}")
        if self.time_ns:
            lines.append(f"Time: {self.time_ns / 1_000_000:.3f} ms")
        if self.duration_ns:
            lines.append(f"Duration: {self.duration_ns / 1_000_000:.3f} ms")
        if self.frame_size:
            lines.append(f"Frame size: {self.frame_size} bytes")
        if self.flags:
            lines.append(f"Flags: 0x{self.flags:x}")
        lines.append(f"Keyframe: {'yes' if self.keyframe else 'no'}")
        if self.children:
            lines.append(f"Children: {len(self.children)}")
        return "\n".join(lines)
