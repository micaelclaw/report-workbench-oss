"""HWPX ZIP package writing helpers."""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Dict, Iterable


def read_hwpx_files(path: Path) -> tuple[Dict[str, bytes], Iterable[zipfile.ZipInfo]]:
    """Read all files and original ZipInfo objects from an HWPX package."""

    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()
        files = {info.filename: zf.read(info.filename) for info in infos}
    return files, infos


def save_hwpx_preserving_package(
    output_path: Path,
    files: Dict[str, bytes],
    original_infos: Iterable[zipfile.ZipInfo],
) -> None:
    """Save an HWPX package while preserving entry order and compression style."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    infos = list(original_infos)
    stored = {info.filename for info in infos if info.compress_type == zipfile.ZIP_STORED}

    with zipfile.ZipFile(output_path, "w") as zf:
        for info in infos:
            if info.filename not in files:
                continue
            compress_type = zipfile.ZIP_STORED if info.filename in stored else zipfile.ZIP_DEFLATED
            zf.writestr(info.filename, files[info.filename], compress_type=compress_type)

    patch_deflate_flags(output_path)


def patch_deflate_flags(path: Path) -> None:
    """Set general-purpose flag 0x0004 on all DEFLATED entries."""

    path = Path(path)
    raw = bytearray(path.read_bytes())
    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()

    for info in infos:
        if info.compress_type != zipfile.ZIP_DEFLATED:
            continue
        struct.pack_into(
            "<H",
            raw,
            info.header_offset + 6,
            struct.unpack_from("<H", raw, info.header_offset + 6)[0] | 0x0004,
        )

    eocd = bytes(raw).rfind(b"PK\x05\x06")
    if eocd >= 0:
        cd_size = struct.unpack_from("<I", raw, eocd + 12)[0]
        cd_offset = struct.unpack_from("<I", raw, eocd + 16)[0]
        pos = cd_offset
        while pos < cd_offset + cd_size:
            if raw[pos : pos + 4] != b"PK\x01\x02":
                break
            method = struct.unpack_from("<H", raw, pos + 10)[0]
            if method == zipfile.ZIP_DEFLATED:
                struct.pack_into("<H", raw, pos + 8, struct.unpack_from("<H", raw, pos + 8)[0] | 0x0004)
            filename_len = struct.unpack_from("<H", raw, pos + 28)[0]
            extra_len = struct.unpack_from("<H", raw, pos + 30)[0]
            comment_len = struct.unpack_from("<H", raw, pos + 32)[0]
            pos += 46 + filename_len + extra_len + comment_len

    path.write_bytes(bytes(raw))

