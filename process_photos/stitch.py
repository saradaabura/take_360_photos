
"""複数視点の透視投影スクリーンショットから正距円筒図法（360度パノラマ）画像を生成するモジュール。"""

import json
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np


# ============================================================
# 設定・定数
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

# フェザーブレンディングを開始する正規化画像座標（0.0=中心, 1.0=端）
FEATHER_START = 0.65

# メモリ使用量を抑えるため、パノラマを水平方向の帯（タイル）単位で処理する行数
TILE_ROWS = 128


# ============================================================
# Luanti の視野角（FOV）計算
# ============================================================

def calculate_luanti_fov(
    fov_deg: float,
    width: int,
    height: int,
) -> tuple[float, float]:
    """Luanti 5.18.1 の FOV 計算式を再現し、実際の水平・垂直 FOV（ラジアン）を返す。

    ゲーム内の設定 FOV は、スクリーンショットのアスペクト比に応じて補正される。
    """
    if not math.isfinite(fov_deg) or not 1.0 <= fov_deg <= 160.0:
        raise ValueError("FOV は 1〜160 度の範囲で指定してください。")

    aspect = width / height

    # Luanti 内部のアスペクト比補正（16:10 = 1.6 を基準に 1.0〜1.4 倍へクランプ）
    correction = max(1.0, min(1.4, math.sqrt(1.6 / aspect)))

    fov_y = math.radians(fov_deg * correction)
    fov_x = 2.0 * math.atan(aspect * math.tan(fov_y / 2.0))

    return fov_x, fov_y


# ============================================================
# パノラマ出力解像度の自動計算
# ============================================================

def calculate_max_resolution(
    width: int,
    height: int,
    fov_x: float,
    fov_y: float,
) -> tuple[int, int]:
    """入力画像の光軸付近の角分解能から、最適な正距円筒図法解像度（2:1）を算出する。"""
    step_x = 2.0 * math.atan(math.tan(fov_x / 2.0) / width)
    step_y = 2.0 * math.atan(math.tan(fov_y / 2.0) / height)

    # より粗い軸の角分解能を基準にして過大なアップサンプリングを防ぐ
    angular_step = max(step_x, step_y)

    output_height = max(2, math.floor(math.pi / angular_step))
    output_width = output_height * 2

    return output_width, output_height


# ============================================================
# 入力データの検証・パス解決
# ============================================================

def resolve_image_path(value: Any, index: int) -> Path:
    """視点エントリの画像パスを解決し、実在するファイルの絶対パスを返す。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"視点 {index} の画像パスが不正です: {value!r}")

    if value.strip().lower() == "none":
        raise ValueError(
            f"視点 {index} の画像パスが None です。views.json を再生成してください。"
        )

    path = Path(value)
    if not path.is_absolute():
        for candidate in (BASE_DIR / path, Path.cwd() / path):
            if candidate.is_file():
                return candidate.resolve()

    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"視点 {index} の画像が見つかりません: {resolved}")

    return resolved


def validate_views(views: Any) -> list[dict[str, Any]]:
    """views.json 等から読み込んだ視点リストを検証し、正規化したリストを返す。"""
    if not isinstance(views, list) or not views:
        raise ValueError("入力となる視点データ（views）が空または不正です。")

    validated: list[dict[str, Any]] = []
    for index, view in enumerate(views, start=1):
        if not isinstance(view, dict):
            raise ValueError(f"視点エントリ {index} が辞書形式ではありません。")

        if "yaw" not in view or "pitch" not in view:
            raise ValueError(f"視点 {index} に yaw または pitch が不足しています。")

        yaw = float(view["yaw"])
        pitch = float(view["pitch"])

        if not math.isfinite(yaw) or not math.isfinite(pitch):
            raise ValueError(f"視点 {index} の角度が有限値ではありません。")

        if not -90.0 <= pitch <= 90.0:
            raise ValueError(f"視点 {index} の pitch が範囲外です（-90〜90）: {pitch}")

        path = resolve_image_path(view.get("path"), index)
        validated.append({
            "path": path,
            "yaw": yaw,
            "pitch": pitch,
        })

    return validated


def inspect_input_resolution(views: list[dict[str, Any]]) -> tuple[int, int]:
    """全入力画像を順に読み込み、すべて同じ解像度であることを検証して (幅, 高さ) を返す。"""
    image_size: tuple[int, int] | None = None

    for view in views:
        image = cv2.imread(str(view["path"]), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"画像を読み込めません: {view['path']}")

        h, w = image.shape[:2]
        if image_size is None:
            image_size = (w, h)
        elif (w, h) != image_size:
            raise ValueError(f"入力画像の解像度が一致しません: {view['path']} ({w}x{h})")

        del image

    assert image_size is not None
    return image_size


# ============================================================
# カメラ座標系の計算
# ============================================================

def calculate_camera_vectors(
    yaw_deg: float,
    pitch_deg: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Luanti の座標規約に基づき、カメラの forward / right / up 単位ベクトルを算出する。

    Luanti の角度仕様:
        Yaw:   0=+Z, 90=-X, 180=-Z, 270=+X
        Pitch: 負=上向き, 0=水平, 正=下向き
    """
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)

    forward = np.array([
        -math.sin(yaw) * math.cos(pitch),
        -math.sin(pitch),
        math.cos(yaw) * math.cos(pitch),
    ], dtype=np.float32)

    right = np.array([
        math.cos(yaw),
        0.0,
        math.sin(yaw),
    ], dtype=np.float32)

    up = np.cross(forward, right)
    return forward, right, up


# ============================================================
# フェザーブレンディング
# ============================================================

def calculate_blend_weight(
    nx: np.ndarray,
    ny: np.ndarray,
    valid: np.ndarray,
) -> np.ndarray:
    """画像の端に向かって滑らかに減衰するブレンド重み（Smoothstep）を計算する。"""
    edge = np.maximum(np.abs(nx), np.abs(ny))
    t = np.clip((1.0 - edge) / (1.0 - FEATHER_START), 0.0, 1.0)

    # Smoothstep 補間: 3t^2 - 2t^3
    weight = t * t * (3.0 - 2.0 * t)
    weight *= valid.astype(np.float32)

    return weight


# ============================================================
# パノラマ合成（逆投影・タイル処理・正規化）
# ============================================================

def _project_and_accumulate_view(
    image: np.ndarray,
    yaw: float,
    pitch: float,
    tan_x: float,
    tan_y: float,
    sin_lon: np.ndarray,
    cos_lon: np.ndarray,
    accum: np.ndarray,
    weight_sum: np.ndarray,
) -> None:
    """1枚の視点画像を正距円筒図法バッファへ水平タイル単位で逆投影し、重み付き加算する。"""
    image_h, image_w = image.shape[:2]
    output_height, output_width = weight_sum.shape

    forward, right, up = calculate_camera_vectors(yaw, pitch)

    for y0 in range(0, output_height, TILE_ROWS):
        y1 = min(y0 + TILE_ROWS, output_height)

        # タイル内の各行に対応する緯度（上端=+pi/2, 下端=-pi/2）
        latitude = (
            math.pi / 2.0
            - (np.arange(y0, y1, dtype=np.float32) + 0.5) * (math.pi / output_height)
        )
        sin_lat = np.sin(latitude)[:, None]
        cos_lat = np.cos(latitude)[:, None]

        # 正距円筒図法の各ピクセルに対応するワールド空間の視線ベクトル (dx, dy, dz)
        dx = -sin_lon[None, :] * cos_lat
        dy = np.broadcast_to(sin_lat, (y1 - y0, output_width))
        dz = cos_lon[None, :] * cos_lat

        # カメラ座標系への射影（cx: 右方向, cy: 上方向, cz: 奥行き方向）
        cx = dx * right[0] + dy * right[1] + dz * right[2]
        cy = dx * up[0] + dy * up[1] + dz * up[2]
        cz = dx * forward[0] + dy * forward[1] + dz * forward[2]

        # カメラ前方のピクセルのみ有効とし、ゼロ除算を防ぐ
        valid_front = cz > 1e-6
        safe_z = np.where(valid_front, cz, 1.0)

        # 透視投影による正規化画像座標 [-1, 1]
        nx = (cx / safe_z) / tan_x
        ny = (cy / safe_z) / tan_y
        valid = valid_front & (np.abs(nx) <= 1.0) & (np.abs(ny) <= 1.0)

        # 元画像のピクセル座標へ変換（画像上端が ny=+1.0 に対応）
        map_x = ((nx + 1.0) * 0.5 * (image_w - 1)).astype(np.float32)
        map_y = ((1.0 - ny) * 0.5 * (image_h - 1)).astype(np.float32)

        sampled = cv2.remap(
            image,
            map_x,
            map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )

        # フェザーブレンディング重みを掛けて蓄積バッファへ加算
        weight = calculate_blend_weight(nx, ny, valid)
        accum[y0:y1] += sampled.astype(np.float32) * weight[..., None]
        weight_sum[y0:y1] += weight


def _normalize_and_report_coverage(
    accum: np.ndarray,
    weight_sum: np.ndarray,
) -> tuple[np.ndarray, float]:
    """蓄積バッファを重みで正規化して uint8 画像に変換し、カバレッジ率（%）を返す。"""
    output_height, output_width = weight_sum.shape
    uncovered = weight_sum <= 1e-6
    hole_count = int(np.count_nonzero(uncovered))
    total_pixels = output_width * output_height
    coverage = (1.0 - hole_count / total_pixels) * 100.0

    print(f"カバレッジ: {coverage:.3f}%")
    print(f"未カバーピクセル数: {hole_count}")
    if hole_count:
        print("警告: カバーされていない領域があります。撮影角度や FOV を確認してください。")

    # メモリ節約のため in-place で重み除算・クリッピングを実行
    valid_weights = ~uncovered
    for channel in range(3):
        np.divide(
            accum[:, :, channel],
            weight_sum,
            out=accum[:, :, channel],
            where=valid_weights,
        )

    np.clip(accum, 0, 255, out=accum)
    return accum.astype(np.uint8), coverage


def _save_panorama(panorama: np.ndarray, output_path: str | Path) -> Path:
    """生成したパノラマ画像を PNG 形式で保存し、保存先パスを返す。"""
    dest = Path(output_path)
    if not dest.is_absolute():
        dest = BASE_DIR / dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    print("パノラマ画像を保存中...")

    success = cv2.imwrite(
        str(dest),
        panorama,
        [cv2.IMWRITE_PNG_COMPRESSION, 3],
    )
    if not success:
        raise RuntimeError(f"パノラマ画像の保存に失敗しました: {dest}")

    return dest


def stitch_views(
    views: list[dict[str, Any]],
    output_path: str | Path,
    fov_deg: float,
) -> Path:
    """複数の透視投影画像から自動解像度の正距円筒図法パノラマを生成する。

    Args:
        views: `path`, `yaw`, `pitch` を含む辞書リスト。
        output_path: 出力先の PNG ファイルパス。
        fov_deg: Luanti クライアントで設定されている FOV（度）。

    Returns:
        保存されたパノラマ画像の Path。
    """
    print("パノラマ結合を初期化中...")

    # 1. 入力データと解像度の検証
    validated_views = validate_views(views)
    print(f"入力画像数: {len(validated_views)}")

    image_w, image_h = inspect_input_resolution(validated_views)
    print(f"入力解像度: {image_w}x{image_h}")

    # 2. 実際の FOV と出力パノラマ解像度の算出
    fov_x, fov_y = calculate_luanti_fov(float(fov_deg), image_w, image_h)
    print(f"設定 FOV: {fov_deg:.2f} 度")
    print(f"実効水平 FOV: {math.degrees(fov_x):.3f} 度")
    print(f"実効垂直 FOV: {math.degrees(fov_y):.3f} 度")

    output_width, output_height = calculate_max_resolution(image_w, image_h, fov_x, fov_y)
    print("--------------------------------")
    print("自動計算されたパノラマ解像度")
    print(f"幅:   {output_width}")
    print(f"高さ: {output_height}")
    print("--------------------------------")

    tan_x = math.tan(fov_x / 2.0)
    tan_y = math.tan(fov_y / 2.0)

    # 3. 蓄積バッファと経度テーブルの確保
    accum = np.zeros((output_height, output_width, 3), dtype=np.float32)
    weight_sum = np.zeros((output_height, output_width), dtype=np.float32)

    longitude = (
        -math.pi
        + (np.arange(output_width, dtype=np.float32) + 0.5) * (2.0 * math.pi / output_width)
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