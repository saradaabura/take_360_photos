# take_360_photos

[English](README.md) | [日本語](README.ja.md)

**Luanti**（旧 Minetest）のゲーム内から多視点スクリーンショットを自動撮影し、正距円筒図法（Equirectangular）の 360 度パノラマ画像へ合成するツールセットです。

![サンプルパノラマ画像](panorama.png)

## 概要

このリポジトリは以下の 2 つのコンポーネントで構成されています。

1. **`take_360_photos/`（Luanti 用 Mod）**
   プレイヤーのカメラの向き（Yaw / Pitch）をチャットコマンドで指定・保存・復元する機能を提供します。
2. **`process_photos/`（Python スクリプト群）**
   Luanti ウィンドウの自動リサイズ、UI 非表示化、24 方向のスクリーンショット自動撮影（`main.py`）、および Luanti の FOV 計算式に対応した正距円筒図法パノラマ合成（`stitch.py`）を行います。

## 主な機能

- **360 度スクリーンショット自動撮影（`main.py`）**
  - `Luanti` ウィンドウを検出し、前面化および指定サイズへのリサイズを行います。
  - HUD（`F1`）とチャット等（`F2`）を自動で非表示にして撮影し、終了時（エラー発生時を含む）に元の表示へ戻します。
  - Yaw `0°`〜`315°`（`45°` 刻みの 8 方向） × Pitch `-60°`, `0°`, `60°`（3 段）の **計 24 枚** を自動撮影します。
  - 撮影した画像パスと角度のメタデータを `process_photos/views.json` に保存し、続けてパノラマ合成を実行します。
- **正距円筒図法パノラマ合成（`stitch.py`）**
  - Luanti 5.18.1 のアスペクト比補正を含む FOV 計算式を再現しています。
  - 入力画像の解像度と実効 FOV から、最適な `2:1` の出力パノラマ解像度を自動算出します。
  - 水平タイル単位（`TILE_ROWS = 128`）の逆投影によりメモリ消費を抑えつつ、Smoothstep によるフェザーブレンディング（`FEATHER_START = 0.65`）で継ぎ目を滑らかに合成します。
  - パノラマ全体のカバレッジ率（%）と未カバーピクセル数を出力します。
- **Luanti Mod コマンド（`take_360_photos`）**
  - `/set_facing <yaw_deg> <pitch_deg>` — カメラの向きを度数法（deg）で設定します。
  - `/save_facing` — 現在のカメラの向きを保存します。
  - `/load_facing` — 保存したカメラの向きを復元し、保存データをクリアします。

## 動作環境

- **Luanti**（Luanti 5.18.1 の FOV 計算式を想定）
- **Windows**（`main.py` の自動キー操作に `pydirectinput` を使用しているため。`stitch.py` 単体はクロスプラットフォームで動作します）
- **Python 3.10 以上**
- 必要な Python パッケージ:
  - `pydirectinput`
  - `pyperclip`
  - `pywinctl`
  - `opencv-python`
  - `numpy`

## セットアップ

### 1. リポジトリのクローン

```bash
git clone https://github.com/saradaabura/take_360_photos.git
cd take_360_photos
```

### 2. Luanti Mod の導入

`take_360_photos/` フォルダを Luanti の `mods/` ディレクトリにコピーし、ワールド設定で `take_360_photos` Mod を有効化してください。

> **注意:** Mod のチャットコマンドを使用するには、プレイヤーに `interact` 権限が必要です。

### 3. Python 依存パッケージのインストール

```bash
pip install pydirectinput pyperclip pywinctl opencv-python numpy
```

### 4. `config.json` の設定

`process_photos/config.json.example` を `process_photos/config.json` としてコピーし、環境に合わせて編集してください。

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

| キー | 説明 |
| --- | --- |
| `screenshot_dir` | Luanti で `F12` を押したときにスクリーンショットが保存されるディレクトリパス。 |
| `fov_deg` | Luanti クライアントで設定している視野角（FOV・度、`1.0`〜`160.0`）。 |
| `panorama_output` | 出力するパノラマ PNG ファイルのパス（相対パスの場合は `process_photos/` 基準）。 |
| `window_size` | 撮影前に Luanti ウィンドウをリサイズする幅（`width`）と高さ（`height`）。 |

## 使い方

### 自動撮影からパノラマ生成まで一括実行する

1. Luanti を起動し、`take_360_photos` Mod を有効にしたワールドに入ります。
2. 360 度パノラマを撮影したい地点へ移動します。
3. `process_photos/` ディレクトリで `main.py` を実行します。

```bash
cd process_photos
python main.py
```

4. 撮影中はマウスやキーボードを操作しないでください。24 枚の撮影が完了すると、自動的に `stitch.py` が実行され、パノラマ画像が生成されます。

### 既存のスクリーンショットから再合成のみ行う

すでに `process_photos/views.json` と `process_photos/config.json` が揃っている場合は、結合処理だけを単体で実行できます。

```bash
cd process_photos
python stitch.py
```

### Mod チャットコマンド一覧

すべてのコマンドで `interact` 権限が必要です。

- `/set_facing <yaw_deg> <pitch_deg>` — カメラの向きを度数法で指定します（内部でラジアンに変換して適用されます）。
- `/save_facing` — 現在のカメラの向きを一時保存します。
- `/load_facing` — 保存したカメラの向きを復元します。

## ディレクトリ構成

```text
take_360_photos/
├── LICENSE.txt
├── README.md
├── README.ja.md
├── panorama.png                  # サンプル出力パノラマ画像
├── process_photos/
│   ├── config.json.example       # 設定ファイルのテンプレート
│   ├── main.py                   # 自動撮影・結合のエントリーポイント
│   └── stitch.py                 # 正距円筒図法パノラマ合成モジュール
└── take_360_photos/              # Luanti 用 Mod
    ├── init.lua
    └── mod.conf
```

## ライセンス

このプロジェクトは MIT License のもとで公開されています。詳細は [LICENSE.txt](LICENSE.txt) をご覧ください。
