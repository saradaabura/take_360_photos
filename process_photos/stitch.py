
import cv2
import numpy as np
import math

from pathlib import Path


# ============================================================
# Panorama settings
# ============================================================

OUTPUT_WIDTH = 2048
OUTPUT_HEIGHT = 1024

# Feather blending
FEATHER_START = 0.65


# ============================================================
# Luanti FOV calculation
# ============================================================

def calculate_luanti_fov(fov_deg, width, height):
    """
    Calculate actual horizontal and vertical FOV.

    Reproduces Luanti 5.18.1 camera.cpp behavior.

    fov_deg:
        Value of the client's fov setting.

    width, height:
        Screenshot dimensions.
    """

    if not (1.0 <= fov_deg <= 160.0):
        raise ValueError("FOV must be between 1 and 160 degrees")

    if width <= 0 or height <= 0:
        raise ValueError("Invalid image dimensions")

    aspect = width / height

    correction = math.sqrt(1.6 / aspect)
    correction = max(1.0, min(1.4, correction))

    fov_y = math.radians(fov_deg * correction)

    fov_x = 2.0 * math.atan(
        aspect * math.tan(fov_y / 2.0)
    )

    return fov_x, fov_y


# ============================================================
# Camera coordinate calculation
# ============================================================

def calculate_camera_vectors(yaw_deg, pitch_deg):
    """
    Calculate camera forward, right and up vectors.

    Yaw:
        0   = +Z
        90  = -X
        180 = -Z
        270 = +X

    Pitch:
        Negative = Up
        Zero     = Horizontal
        Positive = Down

    Angles are specified in degrees.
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
# Panorama blending
# ============================================================

def calculate_blend_weight(nx, ny, valid):
    """
    Calculate feather blending weights.

    The image center receives full weight.
    The image borders gradually fade out.
    """

    edge = np.maximum(
        np.abs(nx),
        np.abs(ny)
    )

    t = np.clip(
        (1.0 - edge) / (1.0 - FEATHER_START),
        0.0,
        1.0
    )

    # Smoothstep
    weight = t * t * (3.0 - 2.0 * t)

    weight *= valid.astype(np.float32)

    return weight


# ============================================================
# Main stitching function
# ============================================================

def stitch_views(
    views,
    output_path,
    fov_deg,
    output_width=OUTPUT_WIDTH,
    output_height=OUTPUT_HEIGHT
):
    """
    Convert perspective screenshots into an
    equirectangular panorama.

    views:
        [
            {
                "path": "screenshots/image.png",
                "yaw": 0,
                "pitch": 0
            },
            ...
        ]

    output_path:
        Output PNG path.

    fov_deg:
        Luanti client's configured FOV value.
        This function does not change the game FOV.
    """

    if not views:
        raise ValueError("No input images")

    if output_width <= 0 or output_height <= 0:
        raise ValueError("Invalid output dimensions")

    if output_width != output_height * 2:
        raise ValueError("Equirectangular output must have a 2:1 ratio")

    print("Initializing panorama stitching...")
    print(f"Input images: {len(views)}")

    # --------------------------------------------------------
    # Load first image
    # --------------------------------------------------------

    first_path = Path(views[0]["path"])

    first_image = cv2.imread(
        str(first_path),
        cv2.IMREAD_COLOR
    )

    if first_image is None:
        raise FileNotFoundError(first_path)

    image_h, image_w = first_image.shape[:2]

    print(f"Input resolution: {image_w}x{image_h}")

    # --------------------------------------------------------
    # Calculate actual Luanti FOV
    # --------------------------------------------------------

    fov_x, fov_y = calculate_luanti_fov(
        float(fov_deg),
        image_w,
        image_h
    )

    print(f"Configured FOV: {fov_deg:.2f} degrees")
    print(f"Actual horizontal FOV: {math.degrees(fov_x):.2f} degrees")
    print(f"Actual vertical FOV: {math.degrees(fov_y):.2f} degrees")

    tan_x = math.tan(fov_x / 2.0)
    tan_y = math.tan(fov_y / 2.0)

    # --------------------------------------------------------
    # Generate equirectangular pixel directions
    # --------------------------------------------------------

    print("Generating panorama coordinates...")

    longitude = (
        -math.pi
        + (np.arange(output_width, dtype=np.float32) + 0.5)
        * (2.0 * math.pi / output_width)
    )

    latitude = (
        math.pi / 2.0
        - (np.arange(output_height, dtype=np.float32) + 0.5)
        * (math.pi / output_height)
    )

    longitude, latitude = np.meshgrid(
        longitude,
        latitude
    )

    # World-space ray directions
    dx = -np.sin(longitude) * np.cos(latitude)
    dy = np.sin(latitude)
    dz = np.cos(longitude) * np.cos(latitude)

    # --------------------------------------------------------
    # Accumulation buffers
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
    # Process each screenshot
    # --------------------------------------------------------

    for index, view in enumerate(views, start=1):

        image_path = Path(view["path"])

        yaw = float(view["yaw"])
        pitch = float(view["pitch"])

        if not math.isfinite(yaw) or not math.isfinite(pitch):
            raise ValueError(f"Invalid camera angles: {view}")

        if not -90.0 <= pitch <= 90.0:
            raise ValueError(f"Invalid pitch: {pitch}")

        image = cv2.imread(
            str(image_path),
            cv2.IMREAD_COLOR
        )

        if image is None:
            raise FileNotFoundError(image_path)

        if image.shape[:2] != (image_h, image_w):
            raise ValueError(
                f"Image resolution mismatch: {image_path}"
            )

        print(
            f"[{index}/{len(views)}] "
            f"Yaw={yaw}, Pitch={pitch}"
        )

        # ----------------------------------------------------
        # Camera orientation
        # ----------------------------------------------------

        forward, right, up = calculate_camera_vectors(
            yaw,
            pitch
        )

        # ----------------------------------------------------
        # Transform world rays into camera coordinates
        # ----------------------------------------------------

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

        # ----------------------------------------------------
        # Perspective projection
        # ----------------------------------------------------

        valid_front = cz > 1e-6

        safe_z = np.where(
            valid_front,
            cz,
            1.0
        )

        nx = (cx / safe_z) / tan_x
        ny = (cy / safe_z) / tan_y

        valid = (
            valid_front
            & (np.abs(nx) <= 1.0)
            & (np.abs(ny) <= 1.0)
        )

        # ----------------------------------------------------
        # Convert to source image coordinates
        # ----------------------------------------------------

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

        # ----------------------------------------------------
        # Sample source image
        # ----------------------------------------------------

        sampled = cv2.remap(
            image,
            map_x,
            map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0)
        )

        # ----------------------------------------------------
        # Feather blending
        # ----------------------------------------------------

        weight = calculate_blend_weight(
            nx,
            ny,
            valid
        )

        accum += (
            sampled.astype(np.float32)
            * weight[..., None]
        )

        weight_sum += weight

        # Release temporary image
        del image
        del sampled
        del forward
        del right
        del up

    # --------------------------------------------------------
    # Normalize accumulated image
    # --------------------------------------------------------

    print("Blending images...")

    panorama = accum / np.maximum(
        weight_sum[..., None],
        1e-6
    )

    # --------------------------------------------------------
    # Check coverage
    # --------------------------------------------------------

    holes = weight_sum < 1e-6
    hole_count = int(np.count_nonzero(holes))

    total_pixels = output_width * output_height

    coverage = (
        1.0 - hole_count / total_pixels
    ) * 100.0

    print(f"Coverage: {coverage:.2f}%")
    print(f"Uncovered pixels: {hole_count}")

    if hole_count:
        print(
            "WARNING: Some panorama pixels are not covered "
            "by any screenshot."
        )

    # --------------------------------------------------------
    # Convert to uint8
    # --------------------------------------------------------

    panorama = np.clip(
        panorama,
        0,
        255
    ).astype(np.uint8)

    # --------------------------------------------------------
    # Save result
    # --------------------------------------------------------

    output_path = Path(output_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    success = cv2.imwrite(
        str(output_path),
        panorama
    )

    if not success:
        raise RuntimeError(
            f"Failed to save panorama: {output_path}"
        )

    print("--------------------------------")
    print("Panorama stitching completed.")
    print(f"Output: {output_path.resolve()}")
    print(f"Resolution: {output_width}x{output_height}")
    print("--------------------------------")

    return output_path


# ============================================================
# Standalone execution
# ============================================================

if __name__ == "__main__":

    import json

    base_dir = Path(__file__).resolve().parent

    config_path = base_dir / "config.json"
    views_path = base_dir / "views.json"

    if not config_path.exists():
        raise FileNotFoundError(config_path)

    if not views_path.exists():
        raise FileNotFoundError(views_path)

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    with open(views_path, "r", encoding="utf-8") as f:
        views = json.load(f)

    fov_deg = float(config["fov_deg"])

    output_path = (
        base_dir
        / config.get("panorama_output", "panorama.png")
    )

    if Path(config.get("panorama_output", "panorama.png")).is_absolute():
        output_path = Path(config["panorama_output"])

    stitch_views(
        views=views,
        output_path=output_path,
        fov_deg=fov_deg
    )
