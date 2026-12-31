# ウインドウ情報を取得 WPF移植用に
import pywinctl as pwc

def get_all_titles() -> list[str]:
    # 空のタイトル（""）を除外してリストで返す
    titles = [title for title in pwc.getAllTitles() if title]
    return titles

if __name__ == "__main__":
    window_titles = get_all_titles()
    print(window_titles)
