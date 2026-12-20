import json
import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

creds = Credentials(
    token=None,
    refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
    token_uri="https://oauth2.googleapis.com/token",
    client_id=os.environ["YOUTUBE_CLIENT_ID"],
    client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
)

youtube = build("youtube", "v3", credentials=creds)
meta = json.load(open("build/meta.json", encoding="utf-8"))

body = {
    "snippet": {
        "title": meta["title"],
        "description": "Pilot upload from Autonomous Story Studio",
        "categoryId": "24",
    },
    "status": {"privacyStatus": "unlisted"},
}

media = MediaFileUpload("build/short.mp4", mimetype="video/mp4", resumable=True)
res = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
vid = res["id"]
print("Uploaded video ID:", vid)

reg_path = "state/published_registry.json"
reg = json.load(open(reg_path, encoding="utf-8"))
reg["uploaded_ids"].append(vid)
json.dump(reg, open(reg_path, "w", encoding="utf-8"), indent=2)

ckpt_path = "state/checkpoint.json"
ckpt = json.load(open(ckpt_path, encoding="utf-8"))
ckpt["last_episode"] = ckpt.get("last_episode", 0) + 1
json.dump(ckpt, open(ckpt_path, "w", encoding="utf-8"), indent=2)
