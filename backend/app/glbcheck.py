"""Checks an uploaded GLB before anything loads it (CLAUDE.md upload rules). Raises ValueError with a plain message."""

import json
import struct

MAX_BYTES = 50 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024
JSON_CHUNK = 0x4E4F534A


def validate(data: bytes) -> None:
    if len(data) > MAX_BYTES:
        raise ValueError('The GLB file is larger than 50 MB.')
    if len(data) < 20 or data[:4] != b'glTF' or struct.unpack_from('<I', data, 4)[0] != 2:
        raise ValueError('This is not a GLB (glTF 2.0) file.')
    length, kind = struct.unpack_from('<II', data, 12)
    if kind != JSON_CHUNK or length > MAX_JSON or 20 + length > len(data):
        raise ValueError('This GLB file is damaged.')
    try:
        doc = json.loads(data[20 : 20 + length])
    except ValueError:
        raise ValueError('This GLB file is damaged.') from None
    for item in doc.get('buffers', []) + doc.get('images', []):
        if 'uri' in item and not str(item['uri']).startswith('data:'):
            raise ValueError('The GLB refers to external files; export it with everything embedded.')
    if not any((m.get('pbrMetallicRoughness') or {}).get('baseColorTexture') for m in doc.get('materials', [])):
        raise ValueError('The GLB has no colour texture, so no vein map can be painted.')
