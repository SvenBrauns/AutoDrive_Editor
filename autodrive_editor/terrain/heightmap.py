from dataclasses import dataclass

from autodrive_editor.file_io.heightmap_image import HeightmapData, HeightmapFormat, load_heightmap
from autodrive_editor.i18n import tr

# Height in metres of the largest 16-bit value.
HEIGHT_SCALE = 255.0
MAX_16_BIT_VALUE = 65535
# Width of a map with scale 1 in metres.
BASE_MAP_SIZE = 2048


@dataclass(frozen=True)
class HeightSample:
    """The terrain height at a map position, interpolated between the four nearest pixels.

    pixel_x and pixel_y are the nearest pixel.
    """

    pixel_x: int
    pixel_y: int
    raw_value: float
    height: float


class Heightmap:
    """Reads terrain heights from a loaded dem.png."""

    def __init__(self):
        self.heightmap_data: HeightmapData | None = None

    def load(self, file_path) -> HeightmapData:
        self.heightmap_data = load_heightmap(file_path)

        return self.heightmap_data

    def clear(self):
        self.heightmap_data = None

    def has_heightmap(self) -> bool:
        return self.heightmap_data is not None

    def get_height_at(self, world_x: float, world_z: float, map_scale: int) -> HeightSample:
        """Only call with a loaded heightmap. ValueError if the position is outside the map."""

        size = BASE_MAP_SIZE * map_scale
        share_x, share_z = world_x / size + 0.5, world_z / size + 0.5

        if not 0 <= share_x <= 1:
            raise ValueError(tr("The X coordinate {value} is outside the map.", value=world_x))

        if not 0 <= share_z <= 1:
            raise ValueError(tr("The Z coordinate {value} is outside the map.", value=world_z))

        # Between the pixel centers.
        x = share_x * (self.heightmap_data.width - 1)
        y = share_z * (self.heightmap_data.height - 1)
        raw_value = self._interpolated(x, y)

        return HeightSample(
            round(x), round(y), raw_value, raw_value / MAX_16_BIT_VALUE * HEIGHT_SCALE
        )

    def _interpolated(self, x: float, y: float) -> float:
        """Bilinear interpolation between the four pixels around the position."""

        left = min(int(x), self.heightmap_data.width - 2)
        top = min(int(y), self.heightmap_data.height - 2)
        right_share, lower_share = x - left, y - top

        def row(pixel_y):
            left_value, right_value = (self._raw_value(left + i, pixel_y) for i in range(2))

            return left_value * (1 - right_share) + right_value * right_share

        return row(top) * (1 - lower_share) + row(top + 1) * lower_share

    def _raw_value(self, pixel_x: int, pixel_y: int) -> int:
        value = self.heightmap_data.image.getpixel((pixel_x, pixel_y))

        if self.heightmap_data.heightmap_format == HeightmapFormat.RGB_ENCODED_8:
            return (value[0] << 8) + value[1]

        if self.heightmap_data.heightmap_format == HeightmapFormat.GRAYSCALE_8:
            return value * 257

        return value
