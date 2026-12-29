"""Small ground maps for tests (see field_ground)."""

import struct

CHUNK = 32
SOWN = 7
# The bits above the ground type hold other things, such as the angle.
OTHER_BITS = 0x340


def ground_file_bytes(fields, chunks=4, bits=11, raw=False) -> bytes:
    """A map of chunks × chunks chunks; `fields` holds (column 1, row 1, column 2, row 2)
    rectangles of field, or a function (column, row) → bool. `raw` writes the values themselves
    instead of palettes."""

    if callable(fields):
        is_field = fields
    else:

        def is_field(column, row):
            return any(c1 <= column < c2 and r1 <= row < r2 for c1, r1, c2, r2 in fields)

    data = bytearray(struct.pack("<4sI4BI", b'"MDF', 0, chunks.bit_length() - 1, 5, 2, bits, 1))

    for top in range(0, chunks * CHUNK, CHUNK):
        for left in range(0, chunks * CHUNK, CHUNK):
            rows = [
                [is_field(column, row) for column in range(left, left + CHUNK)]
                for row in range(top, top + CHUNK)
            ]
            data += _chunk(rows, bits if raw else 0)

    return bytes(data)


def _chunk(rows, raw_bits: int) -> bytes:
    value = SOWN | OTHER_BITS

    if raw_bits:
        return bytes([raw_bits, 0]) + _packed(rows, raw_bits, value, OTHER_BITS)

    kinds = {pixel for row in rows for pixel in row}

    if len(kinds) == 1:
        return struct.pack("<2BH", 0, 1, value if kinds.pop() else OTHER_BITS)

    return struct.pack("<2B2H", 1, 2, OTHER_BITS, value) + _packed(rows, 1, 1, 0)


def _packed(rows, depth: int, field: int, other: int) -> bytes:
    packed = b""

    for row in rows:
        number = sum((field if pixel else other) << i * depth for i, pixel in enumerate(row))
        packed += number.to_bytes(CHUNK * depth // 8, "little")

    return packed
