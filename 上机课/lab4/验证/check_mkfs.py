"""Check the largefile mkfs utility in a temporary Linux directory."""
from pathlib import Path
import argparse
import struct
import subprocess
import tempfile


def verify(root, temp):
    mkfs = temp / 'mkfs'
    subprocess.run(['gcc', '-Wno-unknown-attributes', '-I.', '-o', mkfs,
                    'mkfs/mkfs.c'], cwd=root, check=True)
    sample = temp / 'sample'
    # Exceed a bitmap block (8192 bits), and end on a partial data block.
    sample.write_bytes(b''.join(struct.pack('<I', i) * 256 for i in range(8400)) + b'partial')
    subprocess.run([mkfs, 'test.img', sample.name], cwd=temp, check=True)
    image = (temp / 'test.img').read_bytes()
    magic, size, _, _, _, _, itable, bitmap = struct.unpack_from('<8I', image, 1024)
    assert magic == 0x10203040 and len(image) == size * 1024

    def entries(block):
        return struct.unpack_from('<256I', image, block * 1024)

    # Root is inode 1. The only input is inode 2.
    length, *addr = struct.unpack_from('<14I', image, itable * 1024 + 2 * 64 + 8)
    blocks = addr[:11] + list(entries(addr[11]))
    for child in entries(addr[12]):
        if child:
            blocks.extend(b for b in entries(child) if b)
    assert length == sample.stat().st_size
    assert len(blocks) == len(set(blocks)) == 8401
    content = b''.join(image[b * 1024:(b + 1) * 1024] for b in blocks)
    assert content[:length] == sample.read_bytes()
    start = bitmap * 1024
    bits = int.from_bytes(image[start:start + (size + 7) // 8], 'little')
    assert bits == (1 << (max(blocks) + 1)) - 1
    print(f'mkfs: PASS {length} bytes, {len(blocks)} data blocks, '
          f'{bits.bit_count()} allocated blocks, two bitmap blocks verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        verify(args.source, Path(tmp))
