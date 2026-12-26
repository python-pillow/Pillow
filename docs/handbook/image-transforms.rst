.. _image-transforms:

Image transforms
================

The :py:meth:`~PIL.Image.Image.transform` method creates a new image by applying
a geometric transform to the source image.

.. code-block:: python

    from PIL import Image, ImageTransform

    im = Image.open("hopper.ppm")

``EXTENT``
----------

Cuts out a rectangular subregion. The ``data`` argument is a 4-tuple giving the
left, upper, right and lower pixel coordinates of the source rectangle.

.. code-block:: python

    extent = im.transform((100, 100), Image.Transform.EXTENT, (0, 0, 100, 100))

.. image:: transform_extent.webp
    :alt: EXTENT transform result

``AFFINE``
----------

Applies an affine transform. The ``data`` argument is a 6-tuple ``(a, b, c, d, e, f)``
which maps an output pixel ``(x, y)`` to a source position
``(a * x + b * y + c, d * x + e * y + f)``.

.. code-block:: python

    affine = im.transform(
        im.size,
        Image.Transform.AFFINE,
        (1, 0.2, -20, 0.1, 1, -10),
        Image.Resampling.BILINEAR,
    )

.. image:: transform_affine.webp
    :alt: AFFINE transform result

``PERSPECTIVE``
---------------

Applies a perspective transform. The ``data`` argument is an 8-tuple of coefficients
``(a, b, c, d, e, f, g, h)`` for the perspective projection.

.. code-block:: python

    perspective = im.transform(
        im.size,
        Image.Transform.PERSPECTIVE,
        (1, 0.1, -20, 0.05, 1, -10, 0.0005, 0.0001),
        Image.Resampling.BILINEAR,
    )

.. image:: transform_perspective.webp
    :alt: PERSPECTIVE transform result

``QUAD``
--------

Maps a quadrilateral in the source image to the output rectangle. The ``data``
argument is an 8-tuple ``(x0, y0, x1, y1, x2, y2, x3, y3)`` with the upper left,
lower left, lower right and upper right source corners.

.. code-block:: python

    quad = im.transform(
        (200, 200),
        Image.Transform.QUAD,
        (0, 0, 0, 128, 128, 128, 128, 0),
        Image.Resampling.BILINEAR,
    )

.. image:: transform_quad.webp
    :alt: QUAD transform result

``MESH``
--------

Maps one or more source quadrilaterals in a single operation. The ``data``
argument is a list of regions, where each region is a 4-tuple defining the output
box and a QUAD mapping for the source.

.. code-block:: python

    mesh = im.transform(
        im.size,
        Image.Transform.MESH,
        [((0, 0, 64, 64), (0, 0, 0, 128, 128, 128, 128, 0))],
        Image.Resampling.BILINEAR,
    )

.. image:: transform_mesh.webp
    :alt: MESH transform result
