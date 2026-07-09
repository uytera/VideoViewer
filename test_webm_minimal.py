import io, os, struct
from pathlib import Path
from app.parsers.webm_parser import read_vint, read_vint_size, EBMLReader, EbmlParseError


def make_vint(value: int) -> bytes:
    if value < 0x80:
        return bytes([value | 0x80])
    if value < 0x4000:
        return bytes([(value >> 8) | 0x40, value & 0xFF])
    if value < 0x200000:
        return bytes([(value >> 16) | 0x20, (value >> 8) & 0xFF, value & 0xFF])
    if value < 0x10000000:
        return bytes([(value >> 24) | 0x10, (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF])
    raise ValueError("too large")


def make_unknown_size_vint(nbytes: int) -> bytes:
    if nbytes < 1 or nbytes > 8:
        raise ValueError("unsupported")
    return bytes([0xFF] * nbytes)


def eid_bytes(eid: int) -> bytes:
    if eid <= 0xFE:
        return bytes([eid])
    if eid <= 0x7FFE:
        return bytes([(eid >> 8) & 0x3F | 0x40, eid & 0xFF])
    if eid <= 0x3FFFFE:
        return bytes([(eid >> 16) & 0x1F | 0x20, (eid >> 8) & 0xFF, eid & 0xFF])
    if eid <= 0x1FFFFFFE:
        return bytes([(eid >> 24) & 0x0F | 0x10, (eid >> 16) & 0xFF, (eid >> 8) & 0xFF, eid & 0xFF])
        
    raise ValueError("eid too large")

def encode_string(s: str) -> bytes:
    b = s.encode("utf-8")
    return make_vint(len(b)) + b


def encode_uint(n: int, size: int) -> bytes:
    return make_vint(size) + n.to_bytes(size, "big")


def encode_float(n: float, size: int) -> bytes:
    import struct
    return make_vint(size) + struct.pack(">d" if size == 8 else ">f", n)


def el(eid: int, payload: bytes) -> bytes:
    return eid_bytes(eid) + make_vint(len(payload)) + payload


def build_webm(path: Path, clusters):
    ebml_body = (
        el(0x4286, bytes([1]))        # EBMLVersion
        + el(0x42F7, bytes([1]))      # EBMLReadVersion
        + el(0x42F2, bytes([4]))      # EBMLMaxIDLength
        + el(0x42F3, bytes([8]))      # EBMLMaxSizeLength
        + el(0x4282, b"webm")         # DocType
        + el(0x4287, bytes([2]))      # DocTypeVersion
        + el(0x4285, bytes([2]))      # DocTypeReadVersion
    )
    ebml = el(0x1A45DFA3, ebml_body)

    seg_id = eid_bytes(0x18538067)
    seg_unknown = make_unknown_size_vint(8)

    info = el(
        0x1549A966,
        el(0x2AD7B1, (1000000).to_bytes(4, "big"))   # TimecodeScale
        + el(0x4489, struct.pack(">d", 0.0)),         # Duration
    )

    track_entry = el(0xAE, el(0xD7, bytes([1])) + el(0x83, bytes([1])))
    tracks = el(0x1654AE6B, track_entry)

    seg_body = info + tracks
    for tc_value, blocks in clusters:
        seg_body += build_cluster(tc_value, blocks)

    seg = seg_id + seg_unknown + seg_body
    path.write_bytes(ebml + seg)


def build_cluster(tc_value: int, blocks):
    parts = el(0xE7, tc_value.to_bytes(2, "big"))
    for rel_tc, keyframe in blocks:
        parts += build_simple_block(rel_tc, keyframe)
    return el(0x1F43B675, parts)


def build_simple_block(rel_tc: int, keyframe: bool):
    track_num = make_vint(1)
    block_tc = rel_tc.to_bytes(2, "big", signed=True)
    flags = bytes([0x80 if keyframe else 0x00])
    frame = track_num + block_tc + flags + b"\x00" * 8
    return el(0xA3, frame)


def build_minimal_webm(path: Path):
    build_webm(path, [(0, [(0, True)])])



def test_vint():
    f = io.BytesIO(bytes([0x80]))
    v, l = read_vint(f)
    assert v == 0 and l == 1, f"got {v},{l}"

    f = io.BytesIO(bytes([0x40, 0xFF]))
    v, l = read_vint(f)
    assert v == 0xFF and l == 2, f"got {v},{l}"

    f = io.BytesIO(bytes([0x01, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]))
    v, l = read_vint(f)
    assert v == 0xFFFFFFFFFFFFFF and l == 8, f"got {v},{l}"

    f = io.BytesIO(bytes([0x02, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]))
    v, l = read_vint(f)
    # 7-byte VINT: first byte 0x02 -> 6 leading zeros + 1 -> 7 bytes. Data bits: 1 bit (0) + 48 bits = 49 bits total.
    assert v == 0x00FFFFFFFFFFFF and l == 7, f"got {v},{l}"

    print("VINT tests passed")


def test_parse_minimal():
    p = Path("test_minimal.webm")
    build_minimal_webm(p)
    from app.parsers.webm_parser import WebMParser
    parser = WebMParser()
    root = parser.parse(p)
    assert root is not None
    assert not root.is_error, root.error_message
    assert not parser.corrupted, "clean file should not trigger fallback"
    print("Parse minimal test passed")
    print(root.format_details())
    p.unlink()


def test_time_mapping():
    p = Path("test_time.webm")
    build_webm(p, [
        (0, [(0, True), (1000, False)]),
        (2000, [(0, True), (500, False)]),
    ])
    from app.parsers.webm_parser import WebMParser
    parser = WebMParser()
    root = parser.parse(p)
    assert not root.is_error, root.error_message

    def ts(seconds):
        return parser.get_element_at_time(root, int(seconds * 1_000_000_000))

    el_0 = ts(0.0)
    assert el_0.time_ns == 0, el_0.time_ns
    el_05 = ts(0.5)
    assert el_05.time_ns == 0, el_05.time_ns
    el_15 = ts(1.5)
    assert el_15.time_ns == 1_000_000_000, el_15.time_ns
    el_25 = ts(2.5)
    assert el_25.time_ns == 2_500_000_000, el_25.time_ns
    print("Time mapping test passed")
    p.unlink()


if __name__ == "__main__":
    test_vint()
    test_parse_minimal()
    test_time_mapping()
