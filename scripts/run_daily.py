"""Main orchestrator: generate daily Hindi AI Story Short and publish automatically."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from story_generator import get_next_story, record_story_history
from tts_engine import synthesize_scene_audio
from uploader import publish_short
from video_builder import (
    assemble_final_short,
    build_scene_clip,
    render_caption_overlay,
    render_scene_background,
    render_thumbnail,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Daily Hindi AI Stories YouTube Shorts Generator")
    parser.add_argument("--story-id", default=None, help="Specific story ID from data/stories.json")
    parser.add_argument("--output-dir", default=str(ROOT_DIR / "output"), help="Output directory")
    parser.add_argument("--dry-run", action="store_true", help="Render video without uploading")
    parser.add_argument("--no-record", action="store_true", help="Do not update data/history.json")
    parser.add_argument("--keep-temp", action="store_true", help="Keep intermediate scene files")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    show_title = os.getenv("SHOW_TITLE", "AI की कहानियाँ").strip() or "AI की कहानियाँ"
    channel_handle = os.getenv("CHANNEL_HANDLE", "@AIKahaniyan").strip() or "@AIKahaniyan"

    story, episode_num = get_next_story(args.story_id)
    print(f"[main] Episode {episode_num:02d} | {story['id']} | {story['title']}")

    scenes = story["scenes"]
    total_scenes = len(scenes)
    today_tag = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    base_name = f"ep{episode_num:02d}_{story['id']}_{today_tag}"

    work_dir = Path(tempfile.mkdtemp(prefix="ai_short_"))
    try:
        scene_clips: list[Path] = []
        total_duration = 0.0

        for idx, scene in enumerate(scenes):
            mood = scene.get("mood") or story.get("palette", "cyber_blue")
            badge = scene.get("badge", "AI कहानी")
            text = scene["text"].strip()

            print(f"[main] Scene {idx + 1}/{total_scenes} ({mood}): {text[:55]}...")
            audio_mp3 = work_dir / f"scene_{idx:02d}.mp3"
            dur = synthesize_scene_audio(text, audio_mp3)

            bg_png = work_dir / f"bg_{idx:02d}.png"
            ov_png = work_dir / f"ov_{idx:02d}.png"
            clip_mp4 = work_dir / f"clip_{idx:02d}.mp4"

            seed = (hash(story["id"]) & 0xFFFF) + idx * 137 + episode_num * 31
            render_scene_background(mood, seed=seed, out_path=bg_png)
            render_caption_overlay(
                text=text,
                badge=badge,
                mood=mood,
                episode_num=episode_num,
                scene_index=idx,
                total_scenes=total_scenes,
                show_title=show_title,
                channel_handle=channel_handle,
                out_path=ov_png,
            )

            pause = 0.35 if idx == total_scenes - 1 else 0.22
            clip_dur = build_scene_clip(
                bg_png=bg_png,
                overlay_png=ov_png,
                audio_mp3=audio_mp3,
                duration=dur,
                out_mp4=clip_mp4,
                zoom_in=(idx % 2 == 0),
                pause_after=pause,
            )
            scene_clips.append(clip_mp4)
            total_duration += clip_dur

        final_mp4 = out_dir / f"{base_name}.mp4"
        assemble_final_short(scene_clips, total_duration, final_mp4, work_dir)

        # Also copy to stable latest filename for GitHub Actions release / preview
        latest_mp4 = out_dir / "latest_short.mp4"
        shutil.copy2(final_mp4, latest_mp4)

        thumb_png = out_dir / f"{base_name}_cover.png"
        render_thumbnail(story, episode_num, show_title, thumb_png)

        metadata = {
            "id": story["id"],
            "episode": episode_num,
            "title": story["title"],
            "description": story.get("description", ""),
            "tags": story.get("tags", []),
            "duration_sec": round(total_duration, 2),
            "video_file": final_mp4.name,
            "cover_file": thumb_png.name,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        meta_path = out_dir / "metadata.json"
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

        size_mb = final_mp4.stat().st_size / (1024 * 1024)
        print(f"[main] Rendered {final_mp4} ({total_duration:.1f}s, {size_mb:.2f} MB)")

        upload_result = publish_short(final_mp4, metadata, dry_run=args.dry_run)
        metadata["upload"] = upload_result
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

        if not args.no_record and upload_result.get("status") in {"uploaded", "sent"}:
            record_story_history(story, upload_result, total_duration, episode_num)
            print("[main] Updated data/history.json")

        # Write simple output vars for GitHub Actions if present
        gh_out = os.getenv("GITHUB_OUTPUT")
        if gh_out:
            with open(gh_out, "a", encoding="utf-8") as f:
                f.write(f"video_path={final_mp4}\n")
                f.write(f"video_filename={final_mp4.name}\n")
                f.write(f"story_title={story['title']}\n")
                f.write(f"episode={episode_num}\n")
                f.write(f"duration_sec={total_duration:.1f}\n")

        return 0
    finally:
        if not args.keep_temp:
            shutil.rmtree(work_dir, ignore_errors=True)
        else:
            print(f"[main] Kept temp dir: {work_dir}")


if __name__ == "__main__":
    sys.exit(main())
