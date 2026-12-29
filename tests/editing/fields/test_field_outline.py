import math

import pytest
from field_ground_helpers import ground_file_bytes

from autodrive_editor.editing.fields.field_outline import FieldOutlines
from autodrive_editor.file_io.field_ground import FieldGround


def outlines(fields) -> FieldOutlines:
    """A map of 128 × 128 pixels, 64 × 64 m: pixel (c, r) is at (c / 2 - 32, r / 2 - 32)."""

    return FieldOutlines(FieldGround(ground_file_bytes(fields)), 0.5)


def area(outline) -> float:
    following = outline[1:] + outline[:1]
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, following, strict=True)) / 2


def bounds(outline):
    xs, zs = zip(*outline, strict=True)
    return min(xs), min(zs), max(xs), max(zs)


def test_a_straight_field_gets_its_edges_clockwise():
    outline = outlines([(20, 30, 100, 90)]).outline_at(0, 0)

    assert bounds(outline) == pytest.approx((-22, -17, 18, 13), abs=0.5)
    assert area(outline) == pytest.approx(40 * 30, rel=0.02)
    assert len(outline) <= 8


def test_slanted_edges_become_straight_lines():
    # Everything below a slanted line, down to row 100.
    outline = outlines(lambda c, r: 10 <= c < 110 and 20 + 0.3 * c <= r < 100).outline_at(0, 5)
    top = [(x, z) for x, z in outline if z < 15]

    assert len(outline) <= 10
    assert all(abs((z + 32) * 2 - (20 + 0.3 * (x + 32) * 2)) < 2 for x, z in top)


def test_touching_fields_are_one_and_fields_with_a_gap_are_two():
    found = outlines([(10, 10, 50, 50), (50, 20, 90, 60), (10, 52, 40, 90)])

    assert found.outline_at(-20, -20) == found.outline_at(5, -10)
    assert bounds(found.outline_at(-20, -20)) == pytest.approx((-27, -27, 13, -2), abs=0.5)
    assert bounds(found.outline_at(-20, 0)) == pytest.approx((-27, -6, -12, 13), abs=0.5)


def test_an_island_does_not_hide_the_outline_of_its_field():
    found = outlines(
        lambda c, r: 10 <= c < 110 and 10 <= r < 110 and math.dist((c, r), (60, 60)) > 15
    )

    # Right of the island: the way west ends at it.
    assert bounds(found.outline_at(12, -2)) == pytest.approx((-27, -27, 23, 23), abs=0.5)
    assert found.outline_at(12, -2) == found.outline_at(-25, 20)
    assert found.outline_at(-2, -2) is None


def test_a_field_on_an_island_of_another_is_its_own():
    found = outlines(
        lambda c, r: (
            10 <= c < 110
            and 10 <= r < 110
            and not (40 <= c < 80 and 40 <= r < 80 and not (50 <= c < 70 and 50 <= r < 70))
        )
    )

    assert bounds(found.outline_at(0, 0)) == pytest.approx((-7, -7, 3, 3), abs=0.5)
    assert bounds(found.outline_at(15, 0)) == pytest.approx((-27, -27, 23, 23), abs=0.5)


def test_a_field_can_reach_the_edge_of_the_map():
    outline = outlines([(0, 0, 128, 128)]).outline_at(0, 0)

    assert bounds(outline) == pytest.approx((-32, -32, 32, 32), abs=0.5)
