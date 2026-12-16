"""Inspect a quiescent xv6 image from the Linux host. No kernel hooks."""
from pathlib import Path
import struct
import sys


def snapshot(image):
    with open(image, 'rb') as f:
        f.seek(1024)
        magic, size, data, ninodes, _, log, itable, bitmap = struct.unpack(
            '<8I', f.read(32))
        assert magic == 0x10203040
        f.seek(log * 1024)
        assert f.read(4) == bytes(4), "pending log transaction"
        f.seek(itable * 1024)
        types = tuple(t for (t,) in struct.iter_unpack('<H62x', f.read(64 * ninodes)))[1:]
        f.seek(bitmap * 1024)
        bits = int.from_bytes(f.read((size + 7) // 8), 'little')
        bits = (bits >> (size - data)) & ((1 << data) - 1)
        return data, bits, types


def counts(state):
    data, bits, types = state
    return data, data - bits.bit_count(), len(types), types.count(0)


if __name__ == '__main__':
    img = Path(sys.argv[1] if len(sys.argv) > 1 else 'fs.img')
    print('blocks=%d free=%d inodes=%d free=%d' % counts(snapshot(img)))
