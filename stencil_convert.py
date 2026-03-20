"""Core image conversion logic for the stencil generator.

This module takes a source image and reduces it to a strict 2-color result:
black for outlines and dark features, white for everything else.
"""

import argparse
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter


def build_outline_mask(gray):
    """Extract the linework mask from a grayscale image.

    The result is a binary mask where white pixels mark areas that should
    become black outlines in the final image.
    """
    # Dark strokes from line art.
    dark_strokes = gray.point(lambda p: 255 if p < 125 else 0, mode="1")

    # Edge-driven support to recover weak contour segments.
    edges = gray.filter(ImageFilter.FIND_EDGES).point(lambda p: 255 if p > 28 else 0, mode="1")

    outlines = ImageChops.lighter(dark_strokes.convert("L"), edges.convert("L")).convert("1")
    return outlines


def build_dark_feature_mask(gray):
    """Keep only the darkest filled regions that should remain solid black."""
    # Keep only truly dark filled regions (e.g., pupils/lenses), not mid-tone body fills.
    return gray.point(lambda p: 255 if p < 70 else 0, mode="1")


def remove_small_black_regions(mask, min_size=20):
    """Delete tiny black components that are most likely noise."""
    # Remove isolated black specks while keeping meaningful linework and shapes.
    w, h = mask.size
    pix = mask.load()
    visited = [[False] * w for _ in range(h)]
    out = Image.new("1", (w, h), 0)
    out_pix = out.load()

    for y in range(h):
        for x in range(w):
            # Skip anything already handled or anything that is not part of a black region.
            if visited[y][x] or pix[x, y] == 0:
                continue

            # Flood-fill the current connected component using 4-connectivity.
            q = deque([(x, y)])
            visited[y][x] = True
            comp = []

            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                # Only orthogonal neighbors are used so thin diagonals do not merge unrelated regions.
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and pix[nx, ny] != 0:
                        visited[ny][nx] = True
                        q.append((nx, ny))

            # Keep the region only if it is large enough to look intentional.
            if len(comp) >= min_size:
                for px, py in comp:
                    out_pix[px, py] = 255

    return out


def fill_small_white_holes(mask, max_size=16):
    """Fill small white islands that are completely enclosed by black pixels."""
    # Fill only enclosed white pinholes inside black regions.
    w, h = mask.size
    pix = mask.load()
    visited = [[False] * w for _ in range(h)]
    out = mask.copy()
    out_pix = out.load()

    for y in range(h):
        for x in range(w):
            # Skip anything already explored or anything that is not white space.
            if visited[y][x] or pix[x, y] != 0:
                continue

            # Flood-fill one white component so we can decide whether it is a real region or just a pinhole.
            q = deque([(x, y)])
            visited[y][x] = True
            comp = []
            touches_border = False

            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                # If the component reaches the border, it is part of the real background and must stay white.
                if cx == 0 or cy == 0 or cx == w - 1 or cy == h - 1:
                    touches_border = True

                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and pix[nx, ny] == 0:
                        visited[ny][nx] = True
                        q.append((nx, ny))

            # Only fill fully enclosed holes that are small enough to count as artifacts.
            if not touches_border and len(comp) <= max_size:
                for px, py in comp:
                    out_pix[px, py] = 255

    return out


def to_two_flat_colors(img):
    """Convert a source image into a hard-edged black-and-white stencil."""
    # Upscale before processing so thin boundaries survive thresholding.
    scale = 3
    up = img.resize((img.width * scale, img.height * scale), Image.Resampling.BICUBIC)

    # Light denoise reduces noise without destroying line art.
    up = up.filter(ImageFilter.MedianFilter(size=3))

    # Work in grayscale so thresholds and edge detection are stable.
    g = up.convert("L")

    # Build the line-art and filled-dark-region masks independently.
    outline_mask = build_outline_mask(g)
    dark_feature_mask = build_dark_feature_mask(g)

    # Merge both masks into a single black/white stencil map.
    black_mask = ImageChops.lighter(outline_mask.convert("L"), dark_feature_mask.convert("L")).convert("1")

    # Clean artifacts: first remove black dust, then close tiny white pinholes inside outlines.
    black_mask = remove_small_black_regions(black_mask, min_size=28)
    black_mask = fill_small_white_holes(black_mask, max_size=20)

    # Compose strict two-color image: white background/fills + black outlines/features.
    out = Image.new("RGB", up.size, (255, 255, 255))
    out.paste((0, 0, 0), mask=black_mask)

    # Return to original size with nearest-neighbor to keep hard edges.
    out = out.resize((img.width, img.height), Image.Resampling.NEAREST)
    return out


def convert_file(input_path, out_png=None, out_jpg=None):
    """Read an image file, convert it, and write PNG and JPG outputs."""
    in_path = Path(input_path)

    # If explicit paths are not provided, save next to the source file using a predictable suffix.
    if out_png is None:
        out_png = in_path.with_name(f"{in_path.stem}_stencil.png")
    if out_jpg is None:
        out_jpg = in_path.with_name(f"{in_path.stem}_stencil.jpg")

    # Load the source in RGB so the downstream logic always sees a consistent format.
    img = Image.open(in_path).convert("RGB")
    out = to_two_flat_colors(img)

    # PNG preserves exact flat colors; JPG is exported only as a convenience copy.
    out_q = out.quantize(colors=2, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    out_q.save(out_png)
    out_q.convert("RGB").save(out_jpg, quality=100, subsampling=0)

    return Path(out_png), Path(out_jpg)


def main():
    """CLI entry point for batch or manual command-line conversion."""
    parser = argparse.ArgumentParser(description="Convert an image into a 2-color outline-preserving stencil.")
    parser.add_argument("input", nargs="?", default="j.jpg.jpeg", help="Input image path")
    parser.add_argument("--out-png", default="j_stencil.png", help="Output PNG path")
    parser.add_argument("--out-jpg", default="j_stencil.jpg", help="Output JPG path")
    args = parser.parse_args()

    # Keep argument names short for the actual conversion call.
    inp = args.input
    out_png = args.out_png
    out_jpg = args.out_jpg

    convert_file(inp, out_png=out_png, out_jpg=out_jpg)


if __name__ == "__main__":
    main()
