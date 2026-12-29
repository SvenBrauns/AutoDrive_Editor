import math

import pytest

from autodrive_editor.editing.fields.field_ring import FieldRingOptions, field_rings

SQUARE = [(0, 0), (200, 0), (200, 100), (0, 100)]


def area(ring) -> float:
    following = ring[1:] + ring[:1]
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, following, strict=True)) / 2


def bounds(ring):
    xs, zs = zip(*ring, strict=True)
    return min(xs), min(zs), max(xs), max(zs)


@pytest.mark.parametrize(
    "offset, expected", [(-3, (3, 3, 197, 97)), (0, (0, 0, 200, 100)), (3, (-3, -3, 203, 103))]
)
def test_the_offset_moves_the_ring_into_the_field_or_out_of_it(offset, expected):
    (ring,) = field_rings(SQUARE, FieldRingOptions(offset=offset))

    assert bounds(ring) == pytest.approx(expected, abs=0.1)


def test_the_ring_runs_counterclockwise_unless_told_otherwise():
    (ring,) = field_rings(SQUARE, FieldRingOptions())
    (clockwise,) = field_rings(SQUARE, FieldRingOptions(clockwise=True))

    # z grows downwards: clockwise as seen on the map is a positive area.
    assert area(ring) < 0 < area(clockwise)


def test_the_same_ring_comes_from_an_outline_of_either_direction():
    (ring,) = field_rings(SQUARE, FieldRingOptions())
    (other,) = field_rings(SQUARE[::-1], FieldRingOptions())

    assert area(ring) == pytest.approx(area(other), rel=0.001)


def test_corners_are_rounded_and_nodes_at_most_the_spacing_apart():
    (ring,) = field_rings(SQUARE, FieldRingOptions(offset=-2, spacing=10))
    gaps = [math.dist(a, b) for a, b in zip(ring, ring[1:] + ring[:1], strict=True)]

    # 6 m around the corner leaves (√2 - 1) × 6 m to the sharp corner at (2, 2).
    assert min(math.dist(point, (2, 2)) for point in ring) == pytest.approx(2.49, abs=0.3)
    assert max(gaps) <= 10.01
    assert min(gaps) >= 1


def test_no_node_turns_sharply_not_even_where_the_ring_closes():
    (ring,) = field_rings(SQUARE, FieldRingOptions())

    for a, b, c in zip(ring[-1:] + ring[:-1], ring, ring[1:] + ring[:1], strict=True):
        before = math.atan2(b[1] - a[1], b[0] - a[0])
        after = math.atan2(c[1] - b[1], c[0] - b[0])
        assert abs(math.degrees((after - before + math.pi) % math.tau - math.pi)) < 40


def test_a_narrow_part_in_the_middle_splits_the_ring():
    # Two squares joined by a strip 8 m wide.
    outline = [(0, 0), (60, 0), (60, 26), (90, 26), (90, 0), (150, 0)]
    outline += [(150, 60), (90, 60), (90, 34), (60, 34), (60, 60), (0, 60)]

    assert len(field_rings(outline, FieldRingOptions(offset=-2))) == 2
    assert len(field_rings(outline, FieldRingOptions(offset=6))) == 1


def test_a_field_too_small_for_the_offset_gets_no_ring():
    assert field_rings(SQUARE, FieldRingOptions(offset=-60)) == []


def test_a_ring_outside_a_horseshoe_has_only_its_outer_side():
    # The opening at the top is 6 m wide, so 5 m outside it closes around the gap.
    outline = [(0, 0), (47, 0), (47, 20), (20, 20), (20, 80), (80, 80), (80, 20), (53, 20)]
    outline += [(53, 0), (100, 0), (100, 100), (0, 100)]

    (ring,) = field_rings(outline, FieldRingOptions(offset=5))

    assert bounds(ring) == pytest.approx((-5, -5, 105, 105), abs=0.1)
