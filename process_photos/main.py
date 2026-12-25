"""Luanti の画面を自動操作して 360 度パノラマ用のスクリーンショットを撮影し、結合するスクリプト。"""

import json
import time
from pathlib import Path
from typing import Any

import pydirectinput
import pyperclip
import pywinctl as pwc

import stitch


# ============================================================
# 定数・設定
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
VIEWS_PATH = BASE_DIR / "views.json"

TARGET_WINDOW_NAME = "Luanti"

# 撮影するカメラ角度（度）
YAW_ANGLES = range(0, 360, 45)
PITCH_ANGLES = (-60, 0, 60)

# 各種操作の待機時間・タイムアウト（秒）
SCREENSHOT_TIMEOUT_SEC = 3.0
SCREENSHOT_POLL_INTERVAL_SEC = 0.05
FILE_WRITE_STABLE_WAIT_SEC = 0.2
CONSOLE_OPEN_WAIT_SEC = 0.1
AFTER_FACING_WAIT_SEC = 0.1
CAPTURE_MODE_WAIT_SEC = 2.0
WINDOW_ACTIVATE_WAIT_SEC = 0.3
WINDOW_RESIZE_WAIT_SEC = 1.0


# ============================================================
# 設定読み込み・ウィンドウ操作
# ============================================================

def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """設定ファイル（config.json）を読み込む。"""
    if not config_path.exists():
        raise FileNotFoundError(f"設定ファイルが見つかりません: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def resize_window(name: str, width: int, height: int) -> None:
    """指定タイトルを含むウィンドウを前面化し、指定サイズへリサイズする。"""
    windows = [
        w
        for w in pwc.getAllWindows()
        if w.title and name.lower() in w.title.lower()
    ]

    if not windows:
        raise RuntimeError(f"対象ウィンドウが見つかりません: {name}")

    win = windows[0]

    if win.isMinimized:
        win.restore()

    win.activate()
    time.sleep(WINDOW_ACTIVATE_WAIT_SEC)

    win.resizeTo(width, height)
    time.sleep(WINDOW_RESIZE_WAIT_SEC)

    print(f"{name} ウィンドウを {width}x{height} にリサイズしました。")


# ============================================================
# ゲーム内操作・スクリーンショット撮影
# ============================================================

def set_capture_mode() -> None:
    """撮影用に HUD・チャット表示などを非表示モードへ切り替える。"""
    pydirectinput.press("esc")
    pydirectinput.press("f1")  # HUD の表示切り替え
    pydirectinput.press("f2")  # チャット等の表示切り替え
    ## 姿勢保存しておく
    command = "/save_facing"
    # F10 でゲーム内コンソールを開く
    pydirectinput.keyDown("f10")
    time.sleep(0.05)
    pydirectinput.keyUp("f10")

    time.sleep(CONSOLE_OPEN_WAIT_SEC)

    # クリップボード経由でコマンドを貼り付けて実行
    pyperclip.copy(command)
    pydirectinput.keyDown("ctrl")
    pydirectinput.press("v")
    pydirectinput.keyUp("ctrl")
    pydirectinput.press("enter")
    pydirectinput.press("esc")  # コンソールを閉じる

    time.sleep(CAPTURE_MODE_WAIT_SEC)


def restore_ui_mode() -> None:
    """撮影後に HUD・チャット表示を元の状態に戻す。"""
    pydirectinput.press("f1")
    pydirectinput.press("f2")


def set_facing(yaw: float, pitch: float) -> None:
    """ゲーム内コマンド `/set_facing` を送信してカメラの向きを設定する。"""
    command = f"/set_facing {yaw} {pitch}"

    # F10 でゲーム内コンソールを開く
    pydirectinput.keyDown("f10")
    time.sleep(0.05)
    pydirectinput.keyUp("f10")

    time.sleep(CONSOLE_OPEN_WAIT_SEC)

    # クリップボード経由でコマンドを貼り付けて実行
    pyperclip.copy(command)
    pydirectinput.keyDown("ctrl")
    pydirectinput.press("v")
    pydirectinput.keyUp("ctrl")
    pydirectinput.press("enter")
    pydirectinput.press("esc")  # コンソールを閉じる


def capture_screenshot(
    screenshot_dir: Path,
    timeout: float = SCREENSHOT_TIMEOUT_SEC,
) -> Path:
    """F12 キーでスクリーンショットを撮影し、保存完了した画像ファイルのパスを返す。"""
    before = {p.name for p in screenshot_dir.glob("*.png")}

    pydirectinput.press("f12")

    deadline = time.time() + timeout
    while time.time() < deadline:
        new_images = [
            p for p in screenshot_dir.glob("*.png")
            if p.name not in before
        ]

        if new_images:
            # 複数検出された場合は最も新しいファイルを対象にする
            image = max(new_images, key=lambda p: p.stat().st_mtime)

            # ファイル書き込み完了を確認するため、少し待ってサイズ変化がないか確認
            size_before = image.stat().st_size
            time.sleep(FILE_WRITE_STABLE_WAIT_SEC)

            if image.exists() and image.stat().st_size == size_before:
                return image

        time.sleep(SCREENSHOT_POLL_INTERVAL_SEC)

    raise TimeoutError("タイムアウト: スクリーンショットが保存されませんでした。")


def take_screenshot(screenshot_dir: Path, yaw: float, pitch: float) -> Path:
    """カメラを指定角度に向けてスクリーンショットを1枚撮影する。"""
    set_facing(yaw, pitch)
    time.sleep(AFTER_FACING_WAIT_SEC)
    return capture_screenshot(screenshot_dir)


def load_facing():
    ## 姿勢の復元
    command = "/load_facing"
    # F10 でゲーム内コンソールを開く
    pydirectinput.keyDown("f10")
    time.sleep(0.05)
    pydirectinput.keyUp("f10")

    time.sleep(CONSOLE_OPEN_WAIT_SEC)

    # クリップボード経由でコマンドを貼り付けて実行
    pyperclip.copy(command)
    pydirectinput.keyDown("ctrl")
    pydirectinput.press("v")
    pydirectinput.keyUp("ctrl")
    pydirectinput.press("enter")
    pydirectinput.press("esc")  # コンソールを閉じる

# ============================================================
# パノラマ撮影シーケンス
# ============================================================

def capture_panorama(
    screenshot_dir: Path,
    views_path: Path = VIEWS_PATH,
) -> list[dict[str, Any]]:
    """全方向のスクリーンショットを順次撮影し、メタデータを views.json に保存する。"""
    shots: list[dict[str, Any]] = []

    for pitch in PITCH_ANGLES:
        for yaw in YAW_ANGLES:
            print(f"撮影中: Yaw={yaw}, Pitch={pitch}")

            image = take_screenshot(screenshot_dir, yaw, pitch)
            if image is None or not image.exists():
                raise RuntimeError(f"スクリーンショットの取得に失敗しました: Yaw={yaw}, Pitch={pitch}")

            shots.append({
                "path": str(image.resolve()),
                "yaw": yaw,
                "pitch": pitch,
            })

    with open(views_path, "w", encoding="utf-8") as f:
        json.dump(shots, f, indent=2, ensure_ascii=False)

    print("すべての撮影が完了しました。")
    print("姿勢を復元します。")
    load_facing()
    return shots


# ============================================================
# エントリーポイント
# ============================================================

def main() -> None:
    """初期化から撮影、パノラマ画像の生成までを一括実行する。"""
    print("1: 初期化中...")
    config = load_config()
    screenshot_dir = Path(config["screenshot_dir"])
    window_size = config["window_size"]

    resize_window(
        TARGET_WINDOW_NAME,
        int(window_size["width"]),
        int(window_size["height"]),
    )
    set_capture_mode()

    print("2: スクリーンショット撮影を開始します...")
    time.sleep(1.0)

    try:
        capture_panorama(screenshot_dir)
    finally:
        # 途中でエラーが起きても UI 表示を元に戻せるようにする
        restore_ui_mode()

    print("3: パノラマ画像を結合します...")
    stitch.stitch_images()


if __name__ == "__main__":
    main()
