# ウインドウ情報を取得 WPF移植用に
import pywinctl as pwc

def get_window() -> list[pwc.Window]:
    windows = [w for w in pwc.getAllWindows() if w.title]
    return windows

if __name__ == "__main__":
    print(get_window())
