"""Pin the iPhone app icon asset (BITB-447): size, no alpha channel, wired into Contents.json."""

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONSET = ROOT / "ios/App/VoxQuieta/Assets.xcassets/AppIcon.appiconset"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
COLOR_TYPE_RGB = 2  # 6 would be RGBA; App Store Connect rejects an icon with an alpha channel


def _ihdr(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()
    assert data[:8] == PNG_SIGNATURE, f"{path} is not a PNG"
    width, height = struct.unpack(">II", data[16:24])
    return width, height, data[25]


def test_contents_json_points_at_the_1024_icon() -> None:
    contents = json.loads((ICONSET / "Contents.json").read_text())
    names = [image["filename"] for image in contents["images"]]
    assert names == ["AppIcon-1024.png"]
    assert contents["images"][0]["size"] == "1024x1024"


def test_icon_is_1024_square_without_alpha() -> None:
    width, height, color_type = _ihdr(ICONSET / "AppIcon-1024.png")
    assert (width, height) == (1024, 1024)
    assert color_type == COLOR_TYPE_RGB


def test_icon_artwork_is_the_android_app_icon() -> None:
    # Same artwork as the Android launcher icon: the web app icon is the Play Store icon byte for byte.
    web = ROOT / "frontend/public/app-icon.png"
    store = ROOT / "android/play_store_assets/ic_launcher_store_512.png"
    assert web.read_bytes() == store.read_bytes()
    # The iOS file is that artwork scaled up, so it must not be the old flat design's tiny file size.
    assert (ICONSET / "AppIcon-1024.png").stat().st_size > 200_000
