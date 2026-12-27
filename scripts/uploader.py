"""Upload finished Shorts via Direct YouTube Data API v3 OR Zapier Webhook."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

import requests


def _upload_to_temp_host(video_path: Path) -> str | None:
    """Fallback public MP4 upload for Zapier when PUBLIC_VIDEO_URL is not supplied."""
    try:
        with video_path.open("rb") as f:
            resp = requests.post(
                "https://tmpfiles.org/api/v1/upload",
                files={"file": (video_path.name, f, "video/mp4")},
                timeout=120,
            )
        resp.raise_for_status()
        raw_url = resp.json().get("data", {}).get("url", "")
        if raw_url and "tmpfiles.org/" in raw_url:
            # Convert view URL to direct download URL for Zapier
            return raw_url.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
    except Exception as exc:
        print(f"[uploader] Temp public upload failed: {exc}")
    return None


def upload_via_youtube_api(video_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    """Direct YouTube Data API v3 upload using OAuth refresh token (free, no Zapier limit)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    client_id = os.environ["YOUTUBE_CLIENT_ID"].strip()
    client_secret = os.environ["YOUTUBE_CLIENT_SECRET"].strip()
    refresh_token = os.environ["YOUTUBE_REFRESH_TOKEN"].strip()
    privacy_status = os.getenv("YOUTUBE_PRIVACY_STATUS", "public").strip() or "public"

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    creds.refresh(Request())

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    title = str(metadata["title"])[:100]
    description = str(metadata.get("description", "")).strip()
    tags = metadata.get("tags") or ["AI की कहानियां", "Shorts", "Hindi AI Story"]

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags[:15],
            "categoryId": "24",  # Entertainment
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=4 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    video_id = response["id"]
    video_url = f"https://youtube.com/shorts/{video_id}"
    print(f"[uploader] Uploaded directly to YouTube: {video_url}")
    return {
        "method": "youtube_api",
        "status": "uploaded",
        "video_id": video_id,
        "url": video_url,
        "privacy": privacy_status,
    }


def upload_via_zapier(video_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    """Send a public MP4 link + metadata to a Zapier Catch Hook webhook."""
    webhook_url = os.environ["ZAPIER_WEBHOOK_URL"].strip()
    public_url = os.getenv("PUBLIC_VIDEO_URL", "").strip()

    if not public_url:
        print("[uploader] PUBLIC_VIDEO_URL not set; uploading temporary public copy for Zapier...")
        public_url = _upload_to_temp_host(video_path) or ""

    if not public_url:
        raise RuntimeError(
            "Zapier needs a public video URL. Set PUBLIC_VIDEO_URL (e.g. from GitHub Release) "
            "or ensure temp file hosting is reachable."
        )

    payload = {
        "title": str(metadata["title"])[:100],
        "description": str(metadata.get("description", "")),
        "tags": ",".join(metadata.get("tags", [])),
        "video_url": public_url,
        "filename": video_path.name,
        "story_id": metadata.get("id", ""),
        "episode": metadata.get("episode", 1),
        "duration_sec": metadata.get("duration_sec", 0),
        "privacy_status": os.getenv("YOUTUBE_PRIVACY_STATUS", "public").strip() or "public",
        "category_id": "24",
        "made_for_kids": False,
        "published_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }

    resp = requests.post(webhook_url, json=payload, timeout=30)
    resp.raise_for_status()
    print(f"[uploader] Sent Short to Zapier webhook (HTTP {resp.status_code}).")
    return {
        "method": "zapier_webhook",
        "status": "sent",
        "http_status": resp.status_code,
        "video_url": public_url,
    }


def publish_short(video_path: Path, metadata: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    """Publish using configured UPLOAD_METHOD (auto | youtube | zapier | none)."""
    if dry_run:
        print("[uploader] Dry-run enabled; skipping upload.")
        return {"method": "none", "status": "dry_run", "file": str(video_path)}

    method = os.getenv("UPLOAD_METHOD", "auto").strip().lower() or "auto"
    has_youtube = all(
        os.getenv(k, "").strip()
        for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
    )
    has_zapier = bool(os.getenv("ZAPIER_WEBHOOK_URL", "").strip())

    if method == "none":
        print("[uploader] UPLOAD_METHOD=none; saved locally only.")
        return {"method": "none", "status": "saved_only", "file": str(video_path)}

    if method == "youtube" or (method == "auto" and has_youtube):
        return upload_via_youtube_api(video_path, metadata)

    if method == "zapier" or (method == "auto" and has_zapier):
        return upload_via_zapier(video_path, metadata)

    print(
        "[uploader] No YouTube API credentials or ZAPIER_WEBHOOK_URL configured yet. "
        "Video rendered and saved cleanly in output/."
    )
    return {"method": "none", "status": "awaiting_credentials", "file": str(video_path)}
