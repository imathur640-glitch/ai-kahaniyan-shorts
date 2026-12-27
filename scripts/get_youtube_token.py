"""One-time helper to generate YOUTUBE_REFRESH_TOKEN for Direct YouTube API v3 uploads."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("Install dependencies first: pip install -r requirements.txt")
        return 1

    secret_file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("client_secret.json")
    if not secret_file.exists():
        print(f"Missing {secret_file}. Download OAuth Desktop Client JSON from Google Cloud Console.")
        return 1

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), scopes=scopes)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

    raw = json.loads(secret_file.read_text(encoding="utf-8"))
    info = raw.get("installed") or raw.get("web") or {}

    print("\n=== Save these 3 values in GitHub Repo Settings -> Secrets -> Actions ===")
    print(f"YOUTUBE_CLIENT_ID={info.get('client_id', '')}")
    print(f"YOUTUBE_CLIENT_SECRET={info.get('client_secret', '')}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token or ''}")
    print("======================================================================\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
