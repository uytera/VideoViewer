from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from app.models.container_element import ContainerElement

if TYPE_CHECKING:
    pass


class BaseParser(ABC):
    supported_extensions: List[str] = []

    @abstractmethod
    def parse(self, path: Path) -> ContainerElement:
        raise NotImplementedError

    @abstractmethod
    def get_element_at_time(self, root: ContainerElement, ts_ns: int) -> ContainerElement | None:
        raise NotImplementedError

    @abstractmethod
    def format_value(self, element: ContainerElement) -> str:
        raise NotImplementedError
