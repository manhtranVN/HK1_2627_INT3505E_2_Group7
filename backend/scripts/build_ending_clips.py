"""Build optimized WebP storyboards, film stills, and playable MP4 ending clips."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageOps

REPO_ROOT = Path(__file__).resolve().parents[2]
STORYBOARDS_DIR = REPO_ROOT / "frontend" / "public" / "storyboards"
VIDEOS_DIR = REPO_ROOT / "static" / "videos"
ENDINGS_DIR = VIDEOS_DIR / "endings"

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()


def _run_ffmpeg(args: list[str]) -> None:
    cmd = [FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr.strip()}")


def _save_webp_16x9(src_path: Path, dst_path: Path, size: tuple[int, int] = (960, 540), quality: int = 84) -> None:
    with Image.open(src_path) as img:
        rgb = img.convert("RGB")
        fitted = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        fitted.save(dst_path, format="WEBP", quality=quality, method=6)


def _extract_still_webp(video_path: Path, timestamp: str, dst_path: Path, size: tuple[int, int] = (640, 360)) -> None:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_png = Path(tmp.name)
    try:
        _run_ffmpeg(
            [
                "-ss",
                timestamp,
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-vf",
                f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,crop={size[0]}:{size[1]},setsar=1",
                str(tmp_png),
            ]
        )
        _save_webp_16x9(tmp_png, dst_path, size=size, quality=84)
    finally:
        if tmp_png.exists():
            tmp_png.unlink()


def _build_sintel_tone_clip(storyboard_webp: Path, dst_mp4: Path) -> None:
    sintel_mp4 = VIDEOS_DIR / "sintel-sample.mp4"
    dst_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_png = Path(tmp.name)
    try:
        with Image.open(storyboard_webp) as img:
            fitted = ImageOps.fit(img.convert("RGB"), (960, 540), method=Image.Resampling.LANCZOS)
            fitted.save(tmp_png, format="PNG")

        xfade_graph = (
            "[0:v]trim=0:3.0,scale=640:360:force_original_aspect_ratio=increase,"
            "crop=640:360,setsar=1,fps=24,format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[v0];"
            "[1:v]zoompan=z='min(zoom+0.0012,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            "d=125:s=640x360:fps=24,setsar=1,format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[v1];"
            "[v0][v1]xfade=transition=fade:duration=0.8:offset=2.2,fade=t=out:st=6.6:d=0.8[vout];"
            "[0:a]atrim=0:7.4,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.4,afade=t=out:st=5.8:d=1.6[aout]"
        )
        try:
            _run_ffmpeg(
                [
                    "-ss",
                    "00:10:44",
                    "-i",
                    str(sintel_mp4),
                    "-loop",
                    "1",
                    "-i",
                    str(tmp_png),
                    "-filter_complex",
                    xfade_graph,
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-t",
                    "7.4",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "24",
                    "-preset",
                    "medium",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-movflags",
                    "+faststart",
                    str(dst_mp4),
                ]
            )
        except RuntimeError:
            concat_graph = (
                "[0:v]trim=0:3.0,scale=640:360:force_original_aspect_ratio=increase,"
                "crop=640:360,setsar=1,fps=24,format=yuv420p,fade=t=out:st=2.5:d=0.5,setpts=PTS-STARTPTS[v0];"
                "[1:v]zoompan=z='min(zoom+0.0012,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                "d=108:s=640x360:fps=24,setsar=1,format=yuv420p,fade=t=in:st=0:d=0.5,fade=t=out:st=3.7:d=0.8,setpts=PTS-STARTPTS[v1];"
                "[v0][v1]concat=n=2:v=1:a=0[vout];"
                "[0:a]atrim=0:7.5,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.4,afade=t=out:st=5.9:d=1.6[aout]"
            )
            _run_ffmpeg(
                [
                    "-ss",
                    "00:10:44",
                    "-i",
                    str(sintel_mp4),
                    "-loop",
                    "1",
                    "-i",
                    str(tmp_png),
                    "-filter_complex",
                    concat_graph,
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-t",
                    "7.5",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "24",
                    "-preset",
                    "medium",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-movflags",
                    "+faststart",
                    str(dst_mp4),
                ]
            )
    finally:
        if tmp_png.exists():
            tmp_png.unlink()


def _build_simple_ending_clip(src_mp4: Path, start: str, duration: float, dst_mp4: Path) -> None:
    dst_mp4.parent.mkdir(parents=True, exist_ok=True)
    fade_out_v = max(0.0, duration - 0.8)
    fade_out_a = max(0.0, duration - 1.2)
    _run_ffmpeg(
        [
            "-ss",
            start,
            "-t",
            str(duration),
            "-i",
            str(src_mp4),
            "-vf",
            (
                f"scale=640:360:force_original_aspect_ratio=increase,crop=640:360,setsar=1,"
                f"fps=24,format=yuv420p,fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_v:.2f}:d=0.8"
            ),
            "-af",
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_a:.2f}:d=1.2",
            "-c:v",
            "libx264",
            "-crf",
            "24",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-movflags",
            "+faststart",
            str(dst_mp4),
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build alternate ending storyboards and MP4 clips.")
    parser.add_argument("--happy", type=Path, required=True)
    parser.add_argument("--twist", type=Path, required=True)
    parser.add_argument("--tragic", type=Path, required=True)
    parser.add_argument("--open", type=Path, required=True)
    args = parser.parse_args()

    tone_sources = {
        "happy": args.happy,
        "twist": args.twist,
        "tragic": args.tragic,
        "open": args.open,
    }

    STORYBOARDS_DIR.mkdir(parents=True, exist_ok=True)
    ENDINGS_DIR.mkdir(parents=True, exist_ok=True)

    for tone, src in tone_sources.items():
        if not src.is_file():
            raise FileNotFoundError(f"Missing artwork for tone '{tone}': {src}")
        webp_dst = STORYBOARDS_DIR / f"sintel-2010-{tone}.webp"
        _save_webp_16x9(src, webp_dst, size=(960, 540), quality=84)
        print(f"Saved storyboard: {webp_dst.relative_to(REPO_ROOT)} ({webp_dst.stat().st_size} bytes)")

    still_specs = [
        (VIDEOS_DIR / "sintel-sample.mp4", "00:08:10", STORYBOARDS_DIR / "sintel-2010-s1.webp"),
        (VIDEOS_DIR / "sintel-sample.mp4", "00:10:45", STORYBOARDS_DIR / "sintel-2010-s2.webp"),
        (VIDEOS_DIR / "big-buck-bunny-sample.mp4", "00:00:07", STORYBOARDS_DIR / "big-buck-bunny-2008-s1.webp"),
        (VIDEOS_DIR / "big-buck-bunny-sample.mp4", "00:00:17", STORYBOARDS_DIR / "big-buck-bunny-2008-s2.webp"),
        (VIDEOS_DIR / "big-buck-bunny-sample.mp4", "00:00:27", STORYBOARDS_DIR / "big-buck-bunny-2008-s3.webp"),
        (VIDEOS_DIR / "tears-of-steel-sample.mp4", "00:00:04", STORYBOARDS_DIR / "tears-of-steel-2012-s1.webp"),
        (VIDEOS_DIR / "tears-of-steel-sample.mp4", "00:00:12", STORYBOARDS_DIR / "tears-of-steel-2012-s2.webp"),
        (VIDEOS_DIR / "tears-of-steel-sample.mp4", "00:00:20", STORYBOARDS_DIR / "tears-of-steel-2012-s3.webp"),
    ]
    for src_vid, ts, dst_webp in still_specs:
        _extract_still_webp(src_vid, ts, dst_webp, size=(640, 360))
        print(f"Saved film still: {dst_webp.relative_to(REPO_ROOT)} ({dst_webp.stat().st_size} bytes)")

    for tone in ("happy", "twist", "tragic", "open"):
        webp_src = STORYBOARDS_DIR / f"sintel-2010-{tone}.webp"
        clip_dst = ENDINGS_DIR / f"sintel-2010-{tone}.mp4"
        _build_sintel_tone_clip(webp_src, clip_dst)
        print(f"Built clip: {clip_dst.relative_to(REPO_ROOT)} ({clip_dst.stat().st_size} bytes)")

    other_clips = [
        (VIDEOS_DIR / "big-buck-bunny-sample.mp4", "00:00:26", 6.0, ENDINGS_DIR / "big-buck-bunny-2008-ending.mp4"),
        (VIDEOS_DIR / "tears-of-steel-sample.mp4", "00:00:18", 6.0, ENDINGS_DIR / "tears-of-steel-2012-ending.mp4"),
    ]
    for src_vid, start, dur, dst_mp4 in other_clips:
        _build_simple_ending_clip(src_vid, start, dur, dst_mp4)
        print(f"Built clip: {dst_mp4.relative_to(REPO_ROOT)} ({dst_mp4.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
