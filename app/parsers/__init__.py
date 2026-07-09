from app.parsers.base_parser import BaseParser
from app.parsers.mp4_parser import Mp4Parser
from app.parsers.webm_parser import WebMParser

__all__ = ["BaseParser", "WebMParser", "Mp4Parser"]

PARSERS = [WebMParser(), Mp4Parser()]


def parser_for_path(path) -> BaseParser | None:
    suffix = path.suffix.lower()
    for p in PARSERS:
        if suffix in p.supported_extensions:
            return p
    return None
