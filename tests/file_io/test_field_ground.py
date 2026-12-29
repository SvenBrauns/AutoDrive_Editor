import struct

import pytest
from field_ground_helpers import ground_file_bytes

from autodrive_editor.file_io.field_ground import FieldGround, FieldGroundError, read_field_ground


@pytest.mark.parametrize("raw", [False, True])
def test_field_pixels_are_told_from_the_rest(tmp_path, raw):
    path = tmp_path / "ground.gdm"
    path.write_bytes(ground_file_bytes([(10, 5, 70, 40)], raw=raw))

    ground = read_field_ground(path)

    assert ground.size == 128
    # Inside, across the chunk borders, and just outside each edge.
    assert all(ground.is_field(*pixel) for pixel in [(10, 5), (69, 39), (33, 33), (40, 20)])
    assert not any(ground.is_field(*pixel) for pixel in [(9, 5), (10, 4), (70, 39), (69, 40)])


def test_palettes_with_more_than_two_values():
    # 2 bits per pixel: 0 no field, 1 sown, 2 harvest ready; the first row reads 0, 1, 2, 0…
    chunk = struct.pack("<2B3H", 2, 3, 0, 7, 12) + bytes([0b00_10_01_00]) + bytes(255)
    data = struct.pack("<4sI4BI", b'"MDF', 0, 0, 5, 2, 11, 1) + chunk

    ground = FieldGround(data)

    assert [ground.is_field(column, 0) for column in range(4)] == [False, True, True, False]


def test_outside_the_map_is_no_field():
    ground = FieldGround(ground_file_bytes([(0, 0, 128, 128)]))

    assert not ground.is_field(-1, 0)
    assert not ground.is_field(0, 128)


GOOD = ground_file_bytes([(10, 5, 70, 40)])


@pytest.mark.parametrize("data", [b"", b"XXXX" + GOOD[4:], GOOD[:-10], GOOD[:200], GOOD + b"\0"])
def test_other_and_damaged_files_are_rejected(data):
    with pytest.raises(FieldGroundError):
        FieldGround(data)
