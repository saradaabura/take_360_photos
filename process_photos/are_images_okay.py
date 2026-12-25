import cv2
from pathlib import Path

folder = Path(
    r"C:\Users\unkoman\Desktop\luanti-5.18.1-win64\screenshots"
)

for path in sorted(folder.glob("*.png")):
    image = cv2.imread(str(path))
    if image is not None:
        h, w = image.shape[:2]
        print(f"{path.name}: {w} x {h}")