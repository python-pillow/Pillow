from __future__ import annotations

import array
import math
import struct
from decimal import Decimal

import pytest

from PIL import Image, ImagePath

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Sequence


def test_path() -> None:
    p = ImagePath.Path(list(range(10)))

    # sequence interface
    assert len(p) == 5
    assert p[0] == (0.0, 1.0)
    assert p[-1] == (8.0, 9.0)
    assert list(p[:1]) == [(0.0, 1.0)]
    assert list(p[-1:]) == [(8.0, 9.0)]
    with pytest.raises(TypeError) as cm:
        p["foo"]  # type: ignore[call-overload]
    assert str(cm.value) == "Path indices must be integers, not str"
    assert list(p) == [(0.0, 1.0), (2.0, 3.0), (4.0, 5.0), (6.0, 7.0), (8.0, 9.0)]

    # method sanity check
    assert p.tolist() == [
        (0.0, 1.0),
        (2.0, 3.0),
        (4.0, 5.0),
        (6.0, 7.0),
        (8.0, 9.0),
    ]
    assert p.tolist(True) == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]

    assert p.getbbox() == (0.0, 1.0, 8.0, 9.0)

    assert p.compact(5) == 2
    assert list(p) == [(0.0, 1.0), (4.0, 5.0), (8.0, 9.0)]

    p.transform((1, 0, 1, 0, 1, 1))
    assert list(p) == [(1.0, 2.0), (5.0, 6.0), (9.0, 10.0)]


@pytest.mark.parametrize(
    "coords",
    (
        (0, 1),
        [0, 1],
        (0.0, 1.0),
        [0.0, 1.0],
        ((0, 1),),
        [(0, 1)],
        [[0, 1]],
        ((0.0, 1.0),),
        [(0.0, 1.0)],
        array.array("f", [0, 1]),
        array.array("f", [0, 1]).tobytes(),
        ImagePath.Path((0, 1)),
    ),
)
def test_path_constructors(
    coords: Sequence[float] | array.array[float] | Image.core._Path,
) -> None:
    # Arrange / Act
    p = ImagePath.Path(coords)

    # Assert
    assert list(p) == [(0.0, 1.0)]


@pytest.mark.parametrize(
    "coords, expected",
    (
        ([[0, 1], [2, 3]], [(0.0, 1.0), (2.0, 3.0)]),
        ([[0.0, 1.0], [2.0, 3.0]], [(0.0, 1.0), (2.0, 3.0)]),
    ),
)
def test_path_list_of_lists(
    coords: list[list[float]], expected: list[tuple[float, float]]
) -> None:
    p = ImagePath.Path(coords)
    assert list(p) == expected


def test_path_item_assignment_requires_tuple() -> None:
    p = ImagePath.Path([(0, 1)])

    with pytest.raises(TypeError, match="argument must be tuple of length 2"):
        p[0] = [4, 5]
    assert p[0] == (0.0, 1.0)

    p[0] = (4, 5)
    assert p[0] == (4.0, 5.0)


def test_path_large_coordinates() -> None:
    large_int = (1 << 30) + 1
    assert ImagePath.Path([large_int, 0])[0] == (large_int, 0)

    with pytest.raises(OverflowError):
        ImagePath.Path([1 << 1024, 0])


@pytest.mark.parametrize(
    "coords, message",
    (
        ([[1, 2, 3]], "coordinate list must contain exactly 2 coordinates"),
        ([[1]], "coordinate list must contain exactly 2 coordinates"),
        ([[[1, 2], [3, 4]]], "coordinate list must contain numbers"),
        ([["a", "b"]], "coordinate list must contain numbers"),
        ([[Decimal("sNaN"), 0]], "[Cc]annot convert signaling NaN to float"),
    ),
)
def test_invalid_list_coords(coords: list[list[object]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ImagePath.Path(coords)


def test_invalid_path_constructors() -> None:
    # Arrange / Act
    with pytest.raises(ValueError, match="incorrect coordinate type"):
        ImagePath.Path(("a", "b"))

    class CustomList(list[int]):
        pass

    with pytest.raises(TypeError, match="argument must be list or tuple"):
        ImagePath.Path(CustomList())

    class CustomTuple(tuple[int]):
        pass

    with pytest.raises(TypeError, match="argument must be list or tuple"):
        ImagePath.Path(CustomTuple())


@pytest.mark.parametrize(
    "coords",
    (
        (0,),
        [0],
        (0, 1, 2),
        [0, 1, 2],
    ),
)
def test_path_odd_number_of_coordinates(coords: Sequence[int]) -> None:
    with pytest.raises(ValueError, match="wrong number of coordinates"):
        ImagePath.Path(coords)


@pytest.mark.parametrize(
    "coords, expected",
    [
        ([0, 1, 2, 3], (0.0, 1.0, 2.0, 3.0)),
        ([3, 2, 1, 0], (1.0, 0.0, 3.0, 2.0)),
        (0, (0.0, 0.0, 0.0, 0.0)),
        (1, (0.0, 0.0, 0.0, 0.0)),
    ],
)
def test_getbbox(
    coords: int | list[int], expected: tuple[float, float, float, float]
) -> None:
    # Arrange
    p = ImagePath.Path(coords)

    # Act / Assert
    assert p.getbbox() == expected


def test_getbbox_no_args() -> None:
    # Arrange
    p = ImagePath.Path([0, 1, 2, 3])

    # Act / Assert
    with pytest.raises(TypeError):
        p.getbbox(1)


@pytest.mark.parametrize(
    "coords, expected",
    [
        (0, []),
        (list(range(6)), [(0.0, 3.0), (4.0, 9.0), (8.0, 15.0)]),
    ],
)
def test_map(coords: int | list[int], expected: list[tuple[float, float]]) -> None:
    # Arrange
    p = ImagePath.Path(coords)

    # Act
    # Modifies the path in-place
    p.map(lambda x, y: (x * 2, y * 3))

    # Assert
    assert list(p) == expected


def test_transform() -> None:
    # Arrange
    p = ImagePath.Path([0, 1, 2, 3])
    theta = math.pi / 15

    # Act
    # Affine transform, in-place
    p.transform(
        (math.cos(theta), math.sin(theta), 20, -math.sin(theta), math.cos(theta), 20),
    )

    # Assert
    assert p.tolist() == [
        (20.20791169081776, 20.978147600733806),
        (22.58003027392089, 22.518619420565898),
    ]


def test_transform_with_wrap() -> None:
    # Arrange
    p = ImagePath.Path([0, 1, 2, 3])
    theta = math.pi / 15

    # Act
    # Affine transform, in-place, with wrap parameter
    p.transform(
        (math.cos(theta), math.sin(theta), 20, -math.sin(theta), math.cos(theta), 20),
        1.0,
    )

    # Assert
    assert p.tolist() == [
        (0.20791169081775962, 20.978147600733806),
        (0.5800302739208902, 22.518619420565898),
    ]


def test_overflow_segfault() -> None:
    with pytest.raises((OverflowError, MemoryError)):
        # post patch, this fails with a memory error on 64-bit
        x = Evil()

        # This fails due to the invalid malloc above,
        # and segfaults
        for i in range(200000):
            x[i] = b"0" * 16


def test_compact_empty_path() -> None:
    p = ImagePath.Path(0)
    assert p.compact() == 0


def test_compact_within_map() -> None:
    p = ImagePath.Path([0, 1])

    def map_func(x: float, y: float) -> tuple[float, float]:
        p.compact()
        return 0, 0

    with pytest.raises(ValueError):
        p.map(map_func)


class Evil:
    def __init__(self) -> None:
        self.corrupt = Image.core.path(0x4000000000000000)

    def __getitem__(self, i: int) -> bytes:
        x = self.corrupt[i]
        return struct.pack("dd", x[0], x[1])

    def __setitem__(self, i: int, x: bytes) -> None:
        self.corrupt[i] = struct.unpack("dd", x)
