"""The current fields of a savegame, from the ground types in its `densityMap_ground.gdm`.

File: 16 bytes header (`"MDF`, uint32 0, uint8 log2(size / 32), uint8 log2(chunk size), uint8
unknown, uint8 bits per pixel, uint32 1), then the chunks row by row. Each chunk: uint8 depth,
uint8 number of palette entries, the entries as uint16, then `depth` bits per pixel, row by row,
lowest bit first. With a palette the pixels are indices into it (depth 0: one value for all),
without one they are the values themselves.

The map is square, column 0 is the west and row 0 the north edge. The lowest 4 bits of a value are
the ground type; 0 is no field.
"""

import struct
from pathlib import Path

GROUND_FILE_NAME = "densityMap_ground.gdm"
MAGIC = b'"MDF'
HEADER = struct.Struct("<4sI4BI")
GROUND_TYPE_MASK = 0x0F


class FieldGroundError(Exception):
    """The file is not a ground map this reader understands."""


class FieldGround:
    """Tells for each pixel whether it is field. The chunks are unpacked when first asked for."""

    def __init__(self, data: bytes):
        if len(data) < HEADER.size:
            raise FieldGroundError("The file is too short.")

        magic, zero, size, chunk_size, _, bits, ranges = HEADER.unpack_from(data)

        if magic != MAGIC or zero != 0 or ranges != 1 or size > 12 or not 3 <= chunk_size <= 8:
            raise FieldGroundError("The file has an unknown layout.")

        self.size = 32 << size
        self._data = data
        self._chunk_size = 1 << chunk_size
        self._bits = bits
        self._chunks_per_row = self.size // self._chunk_size
        self._offsets = self._find_chunks()
        self._chunks: dict[int, bytes] = {}

    def is_field(self, column: int, row: int) -> bool:
        """False outside the map."""

        if not (0 <= column < self.size and 0 <= row < self.size):
            return False

        size = self._chunk_size
        index = row // size * self._chunks_per_row + column // size
        chunk = self._chunks.get(index)

        if chunk is None:
            chunk = self._chunks[index] = self._unpack(self._offsets[index])

        return chunk[row % size * size + column % size] != 0

    def _find_chunks(self) -> list[int]:
        data, offset, offsets = self._data, HEADER.size, []
        bytes_per_bit = self._chunk_size**2 // 8

        try:
            for _ in range(self._chunks_per_row**2):
                offsets.append(offset)
                depth, entries = data[offset], data[offset + 1]

                if not entries and depth != self._bits:
                    raise FieldGroundError("A part of the file has an unknown layout.")

                offset += 2 + 2 * entries + depth * bytes_per_bit
        except IndexError:
            raise FieldGroundError("The file is cut off.") from None

        if offset != len(data):
            raise FieldGroundError("The file has an unexpected length.")

        return offsets

    def _unpack(self, offset: int) -> bytes:
        """One byte per pixel of the chunk, 0 where there is no field."""

        data, size = self._data, self._chunk_size
        depth, entries = data[offset], data[offset + 1]
        palette = struct.unpack_from(f"<{entries}H", data, offset + 2)
        offset += 2 + 2 * entries

        if depth == 0:
            return bytes([palette[0] & GROUND_TYPE_MASK]) * size**2

        mask, row_bytes = (1 << depth) - 1, size * depth // 8
        pixels = bytearray()

        for start in range(offset, offset + size * row_bytes, row_bytes):
            row = int.from_bytes(data[start : start + row_bytes], "little")
            values = [row >> shift & mask for shift in range(0, size * depth, depth)]

            if palette:
                # An index past the palette can only come from a damaged file.
                values = [palette[value] if value < entries else 0 for value in values]

            pixels += bytes(value & GROUND_TYPE_MASK for value in values)

        return bytes(pixels)


def read_field_ground(path: Path) -> FieldGround:
    return FieldGround(Path(path).read_bytes())
