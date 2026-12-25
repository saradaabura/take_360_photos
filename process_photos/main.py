from pathlib import Path
import pyperclip
import time
import pydirectinput
import pywinctl as pwc
import json

with open(r"config.json") as f:
    config = json.load(f)
SCREENSHOT_DIR = Path(config["screenshot_dir"])

def capture_screenshot(timeout=3):
    before = {
        p.name for p in SCREENSHOT_DIR.glob("*.png")
    }

    pydirectinput.press("f12")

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


def set_facing(yaw, pitch):
    command = f"/set_facing {yaw} {pitch}"
    print("down key f10")
    pydirectinput.keyDown("f10")
    time.sleep(0.05)
    pydirectinput.keyUp("f10")
    
    time.sleep(0.1)  # wait for the console to open
    pyperclip.copy(command)
    pydirectinput.keyDown("ctrl")
    pydirectinput.press("v")
    pydirectinput.keyUp("ctrl")
    pydirectinput.press("enter")
    pydirectinput.press("esc")  # close the console


def set_capture_mode():
    pydirectinput.press("esc")
    pydirectinput.press("f1")
    pydirectinput.press("f2")
    time.sleep(2)


def take_screenshot(yaw, pitch):
    set_facing(yaw, pitch)
    time.sleep(0.1)
    return capture_screenshot()


def resize_window(name, width, height):
    luanti = [
        w
        for w in pwc.getAllWindows()
        if w.title and name.lower() in w.title.lower()
    ]

    if not luanti:
        raise RuntimeError("Luanti window not found.")

    win = luanti[0]

    if win.isMinimized:
        win.restore()

    win.activate()
    time.sleep(0.3)

    win.resizeTo(width, height)
    time.sleep(1.0)

    print(
        f"Luanti window resized to "
        f"{width}x{height}"
    )


def capture_panorama():
    shots = []

    yaws = range(0, 360, 45)
    pitches = [-60, 0, 60]

    for pitch in pitches:
        for yaw in yaws:
            print(f"Capturing: Yaw={yaw}, Pitch={pitch}")

            image = take_screenshot(yaw, pitch)

            if image is None or not image.exists():
                raise RuntimeError(
                    f"Screenshot failed: Yaw={yaw}, Pitch={pitch}"
                )

            shots.append({
                "path": str(image.resolve()),
                "yaw": yaw,
                "pitch": pitch,
            })

    with open("views.json", "w", encoding="utf-8") as f:
        json.dump(shots, f, indent=2, ensure_ascii=False)

    print("All captures completed.")

    return shots


if __name__ == "__main__":
    print("1: Initializing...")

    window_size = config["window_size"]

    resize_window(
        "Luanti",
        window_size["width"],
        window_size["height"]
    )

    set_capture_mode()

    print("2: Start taking screenshots...")
    time.sleep(1)

    capture_panorama()

    pydirectinput.press("f1")
    pydirectinput.press("f2")
    
    import stitch
    stitch.stitch_images()