from pathlib import Path
import time
import pyautogui
import json

with open("config.json") as f:
    config = json.load(f)
SCREENSHOT_DIR = Path(config["screenshot_dir"])

def capture_screenshot(timeout=3):
    before = {
        p.name for p in SCREENSHOT_DIR.glob("*.png")
    }

    pyautogui.press("f12")

    deadline = time.time() + timeout

    while time.time() < deadline:
        images = [
            p for p in SCREENSHOT_DIR.glob("*.png")
            if p.name not in before
        ]

        if images:
            image = max(images, key=lambda p: p.stat().st_mtime)

            size1 = image.stat().st_size
            time.sleep(0.2)

            if image.exists() and image.stat().st_size == size1:
                return image

        time.sleep(0.05)

    raise TimeoutError("Screenshot was not saved")