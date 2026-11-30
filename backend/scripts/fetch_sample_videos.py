from __future__ import annotations

import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VIDEOS_DIR = REPO_ROOT / "static" / "videos"

SAMPLE_SOURCES = {
    "big-buck-bunny-sample.mp4": "https://download.blender.org/peach/bigbuckbunny_movies/BigBuckBunny_320x180.mp4",
    "sintel-sample.mp4": "https://download.blender.org/durian/trailer/sintel_trailer-480p.mp4",
    "tears-of-steel-sample.mp4": "https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov",
}


def fetch_videos() -> None:
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, url in SAMPLE_SOURCES.items():
        dest = VIDEOS_DIR / filename
        print(f"Downloading {filename} from {url} ...")
        urllib.request.urlretrieve(url, dest)
        print(f"Saved {dest} - {dest.stat().st_size} bytes")


if __name__ == "__main__":
    fetch_videos()
