
import cv2
import numpy as np
import math
import json
from pathlib import Path

# Panorama output
OUTPUT_WIDTH = 2048
OUTPUT_HEIGHT = 1024

# Vertical field of view used during capture
FOV_Y_DEG = 72.0


def stitch_views(views, output_path):
    first = cv2.imread(views[0]["path"])

    if first is None:
        raise FileNotFoundError(views[0]["path"])

    image_h, image_w = first.shape[:2]

    # Calculate horizontal FOV from image aspect ratio
    aspect = image_w / image_h

    fov_y = math.radians(FOV_Y_DEG)
    fov_x = 2.0 * math.atan(
        aspect * math.tan(fov_y / 2.0)
    )

    tan_x = math.tan(fov_x / 2.0)
    tan_y = math.tan(fov_y / 2.0)

    # Equirectangular output pixel directions
    lon = (
        -math.pi
        + (np.arange(OUTPUT_WIDTH, dtype=np.float32) + 0.5)
        * (2.0 * math.pi / OUTPUT_WIDTH)
    )

    lat = (
        math.pi / 2.0
        - (np.arange(OUTPUT_HEIGHT, dtype=np.float32) + 0.5)
        * (math.pi / OUTPUT_HEIGHT)
    )

    lon, lat = np.meshgrid(lon, lat)

    dx = -np.sin(lon) * np.cos(lat)
    dy = np.sin(lat)
    dz = np.cos(lon) * np.cos(lat)

    # Accumulation buffers
    accum = np.zeros(
        (OUTPUT_HEIGHT, OUTPUT_WIDTH, 3),
        dtype=np.float32
    )
    weight_sum = np.zeros(
        (OUTPUT_HEIGHT, OUTPUT_WIDTH),
        dtype=np.float32
    )

    for view in views:
        image = cv2.imread(view["path"])

        if image is None:
            raise FileNotFoundError(view["path"])

        if image.shape[:2] != (image_h, image_w):
            raise ValueError("Screenshot sizes do not match")

        yaw = math.radians(view["yaw"])
        pitch = math.radians(view["pitch"])

        # Luanti camera orientation
        forward = np.array([
            -math.sin(yaw) * math.cos(pitch),
            -math.sin(pitch),
            math.cos(yaw) * math.cos(pitch)
        ], dtype=np.float32)

        right = np.array([
            math.cos(yaw),
            0.0,
            math.sin(yaw)
        ], dtype=np.float32)

        up = np.cross(forward, right)

        # Transform panorama directions into camera coordinates
        cx = dx * right[0] + dy * right[1] + dz * right[2]
        cy = dx * up[0] + dy * up[1] + dz * up[2]
        cz = dx * forward[0] + dy * forward[1] + dz * forward[2]

        safe_z = np.where(cz > 1e-6, cz, 1.0)

        nx = (cx / safe_z) / tan_x
        ny = (cy / safe_z) / tan_y

        valid = (
            (cz > 1e-6)
            & (np.abs(nx) <= 1.0)
            & (np.abs(ny) <= 1.0)
        )

        # Map to source screenshot pixels
        map_x = (
            (nx + 1.0) * 0.5 * (image_w - 1)
        ).astype(np.float32)

        map_y = (
            (1.0 - ny) * 0.5 * (image_h - 1)
        ).astype(np.float32)

        sampled = cv2.remap(
            image,
            map_x,
            map_y,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT
        )

        # Feather overlapping image boundaries
        edge = np.maximum(
            np.abs(nx),
            np.abs(ny)
        )

        weight = np.clip(1.0 - edge, 0.0, 1.0) ** 2
        weight *= valid

        accum += sampled.astype(np.float32) * weight[..., None]
        weight_sum += weight

    # Normalize blended pixels
    panorama = accum / np.maximum(
        weight_sum[..., None],
        1e-6
    )

    # Warn about uncovered pixels
    holes = np.count_nonzero(weight_sum < 1e-6)

    if holes:
        print(f"Warning: {holes} pixels are not covered")

    panorama = np.clip(panorama, 0, 255).astype(np.uint8)

    if not cv2.imwrite(str(output_path), panorama):
        raise RuntimeError("Failed to save panorama")

    print(f"Panorama saved: {output_path}")
    print(f"Output: {OUTPUT_WIDTH}x{OUTPUT_HEIGHT}")
    print(f"Uncovered pixels: {holes}")


if __name__ == "__main__":
    with open("views.json", encoding="utf-8") as f:
        views = json.load(f)

    stitch_views(views, "panorama.png")
