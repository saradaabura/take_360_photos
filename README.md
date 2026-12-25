# take_360_photos

[English](README.md) | [日本語](README.ja.md)

A toolset for automatically capturing multi-angle screenshots in **Luanti** (formerly Minetest) and stitching them into an equirectangular 360-degree panorama image.

![Sample Panorama](panorama.png)

## Overview

This repository consists of two components:

1. **`take_360_photos/` (Luanti Mod)**
   Provides chat commands to precisely control, save, and restore the player camera's yaw and pitch angles.
2. **`process_photos/` (Python Scripts)**
   Automates window resizing, UI hiding, 24-direction screenshot capture (`main.py`), and equirectangular panorama stitching with Luanti's FOV model (`stitch.py`).

## Features

- **Automated 360° Capture (`main.py`)**
  - Detects, activates, and resizes the Luanti window to the configured dimensions.
  - Temporarily hides the HUD (`F1`) and chat/overlays (`F2`), and restores them automatically when finished (even if an error occurs).
  - Captures **24 screenshots** across 8 yaw angles (`0°` to `315°` in `45°` steps) and 3 pitch angles (`-60°`, `0°`, `60°`).
  - Records screenshot paths and camera angles to `process_photos/views.json`, then invokes the stitcher.
- **Equirectangular Stitching (`stitch.py`)**
  - Reproduces Luanti 5.18.1's FOV aspect-ratio correction formula.
  - Automatically calculates optimal `2:1` equirectangular output resolution based on input image resolution and effective FOV.
  - Uses tile-based inverse projection (`TILE_ROWS = 128`) to keep memory usage low and smoothstep feather blending (`FEATHER_START = 0.65`) for seamless transitions.
  - Reports panorama coverage percentage and uncovered pixel count.
- **Luanti Mod Commands (`take_360_photos`)**
  - `/set_facing <yaw_deg> <pitch_deg>` — Sets camera yaw and pitch in degrees.
  - `/save_facing` — Saves the current camera orientation.
  - `/load_facing` — Restores the saved camera orientation and clears it.

## Requirements

- **Luanti** (tested against Luanti 5.18.1's FOV calculation)
- **Windows** (required by `pydirectinput` for automated keyboard input in `main.py`; `stitch.py` itself is cross-platform)
- **Python 3.10+**
- Python packages:
  - `pydirectinput`
  - `pyperclip`
  - `pywinctl`
  - `opencv-python`
  - `numpy`

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/saradaabura/take_360_photos.git
cd take_360_photos
```

### 2. Install the Luanti Mod

Copy the `take_360_photos/` directory into your Luanti `mods/` directory, then enable the `take_360_photos` mod in your world configuration.

> **Note:** The player must have the `interact` privilege to use the mod's chat commands.

### 3. Install Python dependencies

```bash
pip install pydirectinput pyperclip pywinctl opencv-python numpy
```

### 4. Configure `config.json`

Copy `process_photos/config.json.example` to `process_photos/config.json` and edit it for your environment:

```json
{
    "screenshot_dir": "C:/path/to/luanti/screenshots",
    "fov_deg": 72.0,
    "panorama_output": "panorama.png",
    "window_size": {
        "width": 1920,
        "height": 1080
    }
}
```

| Key | Description |
| --- | --- |
| `screenshot_dir` | Path to the directory where Luanti saves screenshots (`F12`). |
| `fov_deg` | FOV setting configured in your Luanti client in degrees (`1.0`–`160.0`). |
| `panorama_output` | Output PNG path (relative paths are resolved from `process_photos/`). |
| `window_size` | Target `width` and `height` to resize the Luanti window before capturing. |

## Usage

### Capture and Stitch Automatically

1. Launch Luanti and join a world with the `take_360_photos` mod enabled.
2. Move to the spot where you want to take the 360° panorama.
3. Run `main.py` from the `process_photos/` directory:

```bash
cd process_photos
python main.py
```

4. Do not touch the mouse or keyboard while capturing is in progress. Once all 24 screenshots are taken, `stitch.py` will automatically generate the panorama image.

### Stitch Existing Screenshots Only

If you already have `process_photos/views.json` and `process_photos/config.json`, you can re-run only the stitching step:

```bash
cd process_photos
python stitch.py
```

### Mod Chat Commands Reference

All commands require the `interact` privilege:

- `/set_facing <yaw_deg> <pitch_deg>` — Sets the player's look direction in degrees (converted internally to radians).
- `/save_facing` — Saves the player's current yaw and pitch.
- `/load_facing` — Restores the previously saved yaw and pitch.

## Directory Structure

```text
take_360_photos/
├── LICENSE.txt
├── README.md
├── README.ja.md
├── panorama.png                  # Sample output panorama
├── process_photos/
│   ├── config.json.example       # Example configuration file
│   ├── main.py                   # Automated capture & stitch entry point
│   └── stitch.py                 # Equirectangular panorama stitcher
└── take_360_photos/              # Luanti mod
    ├── init.lua
    └── mod.conf
```

## License

This project is licensed under the MIT License — see [LICENSE.txt](LICENSE.txt) for details.
