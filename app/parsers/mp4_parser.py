from __future__ import annotations

from pathlib import Path

from app.models.container_element import ContainerElement
from app.parsers.base_parser import BaseParser


class Mp4Parser(BaseParser):
    supported_extensions = [".mp4", ".m4v", ".mov"]

    def parse(self, path: Path) -> ContainerElement:
        root = ContainerElement(name="root", data_type="container")
        stub = ContainerElement(
            name="MP4",
            byte_offset=0,
            size=0,
            data_type="container",
            value="MP4 parser stub",
        )
        root.add_child(stub)
        return root

    def get_element_at_time(self, root: ContainerElement, ts_ns: int) -> ContainerElement | None:
        return root

    def format_value(self, element: ContainerElement) -> str:
        return element.value or ""
