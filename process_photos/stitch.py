
import cv2
import numpy as np
import math
import json

from pathlib import Path


# ============================================================
# Settings
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

FEATHER_START = 0.65

# Process panorama in horizontal strips to reduce memory usage.
TILE_ROWS = 128


# ============================================================
# Luanti FOV calculation
# ============================================================

def calculate_luanti_fov(fov_deg, width, height):
    """
    Reproduce the FOV calculation in Luanti 5.18.1.

    The configured FOV is adjusted according to
    the screenshot aspect ratio.
    """

    if not math.isfinite(fov_deg) or not 1.0 <= fov_deg <= 160.0:
        raise ValueError("FOV must be between 1 and 160 degrees")

    aspect = width / height

    correction = math.sqrt(1.6 / aspect)
    correction = max(1.0, min(1.4, correction))

    fov_y = math.radians(fov_deg * correction)

    fov_x = 2.0 * math.atan(
        aspect * math.tan(fov_y / 2.0)
    )

    return fov_x, fov_y


# ============================================================
# Automatic panorama resolution
# ============================================================

def calculate_max_resolution(width, height, fov_x, fov_y):
    """
    Calculate a native-resolution equirectangular panorama.

    The calculation uses the angular distance between
    neighboring pixel centers around the optical axis.

    The output is always 2:1.
    """

    step_x = 2.0 * math.atan(
        math.tan(fov_x / 2.0) / width
    )

    step_y = 2.0 * math.atan(
        math.tan(fov_y / 2.0) / height
    )

    # Use the less detailed axis as the limiting resolution.
    angular_step = max(step_x, step_y)

    output_height = max(
        2,
        math.floor(math.pi / angular_step)
    )

    output_width = output_height * 2

    return output_width, output_height


# ============================================================
# Input validation
# ============================================================

def resolve_image_path(value, index):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Invalid image path at view {index}: {value!r}"
        )

    if value.strip().lower() == "none":
        raise ValueError(
            f"Image path is None at view {index}. "
            "Please regenerate views.json."
        )

    path = Path(value)

    if not path.is_absolute():
        candidates = [
            BASE_DIR / path,
            Path.cwd() / path,
        ]

        for candidate in candidates:
            if candidate.is_file():
                return candidate.resolve()

    path = path.resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Image not found at view {index}: {path}"
        )

    return path


def validate_views(views):
    if not isinstance(views, list) or not views:
        raise ValueError("No input views found.")

    validated = []

    for index, view in enumerate(views, start=1):

        if not isinstance(view, dict):
            raise ValueError(f"Invalid view entry: {index}")

        if "yaw" not in view or "pitch" not in view:
            raise ValueError(
                f"Missing yaw or pitch at view {index}"
            )

        yaw = float(view["yaw"])
        pitch = float(view["pitch"])

        if not math.isfinite(yaw) or not math.isfinite(pitch):
            raise ValueError(
                f"Invalid angles at view {index}"
            )

        if not -90.0 <= pitch <= 90.0:
            raise ValueError(
                f"Pitch out of range at view {index}: {pitch}"
            )

        path = resolve_image_path(
            view.get("path"),
            index
        )

        validated.append({
            "path": path,
            "yaw": yaw,
            "pitch": pitch
        })

    return validated


# ============================================================
# Camera coordinate calculation
# ============================================================

def calculate_camera_vectors(yaw_deg, pitch_deg):
    """
    Calculate camera forward, right and up vectors.

    Luanti coordinate conventions:

    Yaw:
        0   = +Z
        90  = -X
        180 = -Z
        270 = +X

    Pitch:
        Negative = Up
        Zero     = Horizontal
        Positive = Down
    """

    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)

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

    return forward, right, up


# ============================================================
# Feather blending
# ============================================================

def calculate_blend_weight(nx, ny, valid):
    edge = np.maximum(
        np.abs(nx),
        np.abs(ny)
    )

    t = np.clip(
        (1.0 - edge) / (1.0 - FEATHER_START),
        0.0,
        1.0
    )

    # Smoothstep interpolation
    weight = t * t * (3.0 - 2.0 * t)

    weight *= valid.astype(np.float32)

    return weight


# ============================================================
# Panorama stitching
# ============================================================

def stitch_views(
    views,
    output_path,
    fov_deg
):
    """
    Convert perspective images into an automatically
    sized equirectangular panorama.

    Parameters:
        views:
            List containing path, yaw and pitch.

        output_path:
            Destination PNG path.

        fov_deg:
            Client-side Luanti FOV setting.

    The game FOV is never modified.
    """

    print("Initializing panorama stitching...")

    # --------------------------------------------------------
    # Validate input
    # --------------------------------------------------------

    views = validate_views(views)

    print(f"Input images: {len(views)}")

    first_image = cv2.imread(
        str(views[0]["path"]),
        cv2.IMREAD_COLOR
    )

    if first_image is None:
        raise RuntimeError(
            f"Cannot read image: {views[0]['path']}"
        )

    image_h, image_w = first_image.shape[:2]

    print(
        f"Input resolution: {image_w}x{image_h}"
    )

    # --------------------------------------------------------
    # Verify all image dimensions
    # --------------------------------------------------------

    for index, view in enumerate(views, start=1):
        image = cv2.imread(
            str(view["path"]),
            cv2.IMREAD_COLOR
        )

        if image is None:
            raise RuntimeError(
                f"Cannot read image: {view['path']}"
            )

        if image.shape[:2] != (image_h, image_w):
            raise ValueError(
                f"Image resolution mismatch: {view['path']}"
            )

        del image

    # --------------------------------------------------------
    # Calculate actual FOV
    # --------------------------------------------------------

    fov_x, fov_y = calculate_luanti_fov(
        float(fov_deg),
        image_w,
        image_h
    )

    print(f"Configured FOV: {fov_deg:.2f} degrees")
    print(
        f"Actual horizontal FOV: "
        f"{math.degrees(fov_x):.3f} degrees"
    )
    print(
        f"Actual vertical FOV: "
        f"{math.degrees(fov_y):.3f} degrees"
    )

    # --------------------------------------------------------
    # Calculate maximum native output resolution
    # --------------------------------------------------------

    output_width, output_height = calculate_max_resolution(
        image_w,
        image_h,
        fov_x,
        fov_y
    )

    print("--------------------------------")
    print("Automatic panorama resolution")
    print(f"Width:  {output_width}")
    print(f"Height: {output_height}")
    print("--------------------------------")

    tan_x = math.tan(fov_x / 2.0)
    tan_y = math.tan(fov_y / 2.0)

    # --------------------------------------------------------
    # Allocate accumulation buffers
    # --------------------------------------------------------

    accum = np.zeros(
        (output_height, output_width, 3),
        dtype=np.float32
    )

    weight_sum = np.zeros(
        (output_height, output_width),
        dtype=np.float32
    )

    # --------------------------------------------------------
    # Generate longitude coordinates
    # --------------------------------------------------------

    longitude = (
        -math.pi
        + (
            np.arange(output_width, dtype=np.float32)
            + 0.5
        ) * (2.0 * math.pi / output_width)
    )

    sin_lon = np.sin(longitude)
    cos_lon = np.cos(longitude)

    # --------------------------------------------------------
    # Process images
    # --------------------------------------------------------

    for index, view in enumerate(views, start=1):

        image = cv2.imread(
            str(view["path"]),
            cv2.IMREAD_COLOR
        )

        if image is None:
            raise RuntimeError(
                f"Failed to load: {view['path']}"
            )

        yaw = view["yaw"]
        pitch = view["pitch"]

        print(
            f"[{index}/{len(views)}] "
            f"Yaw={yaw:.2f}, Pitch={pitch:.2f}"
        )

        forward, right, up = calculate_camera_vectors(
            yaw,
            pitch
        )

        # ----------------------------------------------------
        # Process panorama in horizontal strips
        # ----------------------------------------------------

        for y0 in range(0, output_height, TILE_ROWS):

            y1 = min(
                y0 + TILE_ROWS,
                output_height
            )

            latitude = (
                math.pi / 2.0
                - (
                    np.arange(y0, y1, dtype=np.float32)
                    + 0.5
                ) * (math.pi / output_height)
            )

            sin_lat = np.sin(latitude)[:, None]
            cos_lat = np.cos(latitude)[:, None]

            # World-space ray directions
            dx = -sin_lon[None, :] * cos_lat
            dy = np.broadcast_to(
                sin_lat,
                (y1 - y0, output_width)
            )

            dz = cos_lon[None, :] * cos_lat

            # ------------------------------------------------
            # Transform into camera coordinates
            # ------------------------------------------------

            cx = (
                dx * right[0]
                + dy * right[1]
                + dz * right[2]
            )

            cy = (
                dx * up[0]
                + dy * up[1]
                + dz * up[2]
            )

            cz = (
                dx * forward[0]
                + dy * forward[1]
                + dz * forward[2]
            )

            valid_front = cz > 1e-6

            safe_z = np.where(
                valid_front,
                cz,
                1.0
            )

            # ------------------------------------------------
            # Perspective projection
            # ------------------------------------------------

            nx = (cx / safe_z) / tan_x
            ny = (cy / safe_z) / tan_y

            valid = (
                valid_front
                & (np.abs(nx) <= 1.0)
                & (np.abs(ny) <= 1.0)
            )

            # ------------------------------------------------
            # Source image coordinates
            # ------------------------------------------------

            map_x = (
                (nx + 1.0)
                * 0.5
                * (image_w - 1)
            ).astype(np.float32)

            map_y = (
                (1.0 - ny)
                * 0.5
                * (image_h - 1)
            ).astype(np.float32)

            # ------------------------------------------------
            # Remap source image
            # ------------------------------------------------

            sampled = cv2.remap(
                image,
                map_x,
                map_y,
                interpolation=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=(0, 0, 0)
            )

            # ------------------------------------------------
            # Blend overlapping regions
            # ------------------------------------------------

            weight = calculate_blend_weight(
                nx,
                ny,
                valid
            )

            accum[y0:y1] += (
                sampled.astype(np.float32)
                * weight[..., None]
            )

            weight_sum[y0:y1] += weight

        del image

    # --------------------------------------------------------
    # Calculate coverage
    # --------------------------------------------------------

    print("Calculating coverage...")

    uncovered = weight_sum <= 1e-6

    hole_count = int(
        np.count_nonzero(uncovered)
    )

    total_pixels = output_width * output_height

    coverage = (
        1.0 - hole_count / total_pixels
    ) * 100.0

    print(f"Coverage: {coverage:.3f}%")
    print(f"Uncovered pixels: {hole_count}")

    if hole_count:
        print(
            "WARNING: Some pixels are not covered. "
            "Check capture angles and FOV."
        )

    # --------------------------------------------------------
    # Normalize accumulated image in place
    # --------------------------------------------------------

    valid_weights = ~uncovered

    for channel in range(3):
        np.divide(
            accum[:, :, channel],
            weight_sum,
            out=accum[:, :, channel],
            where=valid_weights
        )

    np.clip(
        accum,
        0,
        255,
        out=accum
    )

    panorama = accum.astype(np.uint8)

    del accum
    del weight_sum

    # --------------------------------------------------------
    # Save output
    # --------------------------------------------------------

    output_path = Path(output_path)

    if not output_path.is_absolute():
        output_path = BASE_DIR / output_path

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    print("Saving panorama...")

    success = cv2.imwrite(
        str(output_path),
        panorama,
        [cv2.IMWRITE_PNG_COMPRESSION, 3]
    )

    if not success:
        raise RuntimeError(
            f"Failed to save panorama: {output_path}"
        )

    print("--------------------------------")
    print("Panorama completed successfully!")
    print(f"Output: {output_path.resolve()}")
    print(f"Resolution: {output_width}x{output_height}")
    print(f"Coverage: {coverage:.3f}%")
    print("--------------------------------")

    return output_path


# ============================================================
# Standalone execution
# ============================================================

def stitch_images():
    config_path = BASE_DIR / "config.json"
    views_path = BASE_DIR / "views.json"

    if not config_path.exists():
        raise FileNotFoundError(config_path)

    if not views_path.exists():
        raise FileNotFoundError(views_path)

    with open(
        config_path,
        "r",
        encoding="utf-8"
    ) as f:
        config = json.load(f)

    with open(
        views_path,
        "r",
        encoding="utf-8"
    ) as f:
        views = json.load(f)

    # Support both config key names
    fov_deg = config.get(
        "fov_deg",
        config.get("fov_y_deg")
    )

    if fov_deg is None:
        raise ValueError(
            "Please specify fov_deg in config.json"
        )

    output_path = config.get(
        "panorama_output",
        "panorama.png"
    )

    stitch_views(
        views=views,
        output_path=output_path,
        fov_deg=float(fov_deg)
    )

if __name__ == "__main__":
    stitch_images()