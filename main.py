import os
import subprocess
import json
import time
import asyncio
import requests
import edge_tts
import cloudinary
import cloudinary.uploader
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from google import genai
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

app = FastAPI(title="ClipAuto AI")

FFMPEG = r"C:\Users\sa44j\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
PYTHON_EXE = r"C:\Users\sa44j\AppData\Local\Python\pythoncore-3.15-64\python.exe"

BASE_DIR = r"C:\Users\sa44j\ClipAutoAI"
DOWNLOADS_DIR = os.path.join(BASE_DIR, "downloads")
SHORTS_DIR = os.path.join(BASE_DIR, "shorts")
CLIENT_SECRETS = os.path.join(BASE_DIR, "client_secrets.json")
TOKEN_FILE = os.path.join(BASE_DIR, "token.json")
HISTORY_FILE = os.path.join(BASE_DIR, "history.json")
os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(SHORTS_DIR, exist_ok=True)

PIXABAY_API_KEY = "59356068-94a946db5231cd313bd314161"

cloudinary.config(
    cloud_name="u4v24kvh",
    api_key="548347526117686",
    api_secret="toggHcfEtCWb9hB4O-umpvRj3fM"
)

FB_PAGE_ID = "1561416743714419"
IG_USER_ID = "17841432473525608"
META_ACCESS_TOKEN = "EAAjDEjwGAV0BTaWVlPGd0aZCcvV16wBbc2RBcNfs4aOZBtVNyGcwYQRCiPsCWBuMyDhmZCZCtZAIAiqMi8WU7XMM906ywPQUySErxbpzuGBZArBvoOPhOXRVdB9hwGFD8PjQjZCIOheFNLLHsPwtCSHOLGJ5BbZB0GHwGxV7MalUdQYNuxQKzpkF1ZAkV0udUWgK4nReFrrYcC0kCanXwauwlb13IFJ5Vwx6x68eRm6i7hZCgZD"

client = genai.Client()

class ShortRequest(BaseModel):
    topic: str
    duration: int = 15

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

def generate_ai_text(prompt: str) -> str:
    fallback_models = [
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen",
        "gemini-4-neon",
    ]
    last_err = None
    for model_name in fallback_models:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                return resp.text
            except Exception as e:
                err_str = str(e)
                last_err = e
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    break
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                time.sleep(3)
    return json.dumps({"error": str(last_err)})

async def generate_voiceover(text: str, output_audio: str):
    communicate = edge_tts.Communicate(text, "en-IN-NeerjaNeural", rate="+10%")
    await communicate.save(output_audio)

def get_youtube_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        from google.oauth2.credentials import Credentials
        creds = Credentials.from_authorized_user_file(TOKEN_FILE)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                CLIENT_SECRETS,
                scopes=[
                    "https://www.googleapis.com/auth/youtube.upload",
                    "https://www.googleapis.com/auth/youtube.readonly",
                    "https://www.googleapis.com/auth/youtube"
                ]
            )
            creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "w") as token:
            token.write(creds.to_json())

    return build("youtube", "v3", credentials=creds)

def upload_to_instagram_reels(video_url: str, caption: str) -> str:
    try:
        r = requests.post(
            f"https://graph.facebook.com/v27.0/{IG_USER_ID}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "access_token": META_ACCESS_TOKEN
            },
            timeout=30
        )
        res = r.json()
        if "id" not in res:
            return f"IG container failed: {res}"
        container_id = res["id"]

        for _ in range(30):
            status_r = requests.get(
                f"https://graph.facebook.com/v27.0/{container_id}",
                params={"fields": "status_code", "access_token": META_ACCESS_TOKEN},
                timeout=30
            )
            status = status_r.json().get("status_code")
            if status == "FINISHED":
                break
            elif status == "ERROR":
                return "IG processing error"
            time.sleep(5)

        pub_r = requests.post(
            f"https://graph.facebook.com/v27.0/{IG_USER_ID}/media_publish",
            data={
                "creation_id": container_id,
                "access_token": META_ACCESS_TOKEN
            },
            timeout=30
        )
        pub_res = pub_r.json()
        if "id" in pub_res:
            return f"Instagram posted: {pub_res['id']}"
        return f"IG publish failed: {pub_res}"
    except Exception as e:
        return f"IG error: {str(e)}"

def upload_to_facebook_reels(video_url: str, description: str) -> str:
    try:
        r = requests.post(
            f"https://graph.facebook.com/v27.0/{FB_PAGE_ID}/video_reels",
            data={
                "upload_phase": "start",
                "access_token": META_ACCESS_TOKEN
            },
            timeout=30
        )
        res = r.json()
        if "video_id" not in res:
            return f"FB start failed: {res}"
        video_id = res["video_id"]
        upload_url = res.get("upload_url")

        if not upload_url:
            return f"FB upload_url nahi mila: {res}"

        vid_resp = requests.get(video_url, timeout=120)
        vid_bytes = vid_resp.content

        upload_r = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {META_ACCESS_TOKEN}",
                "offset": "0",
                "file_size": str(len(vid_bytes)),
                "Content-Type": "application/octet-stream"
            },
            data=vid_bytes,
            timeout=120
        )

        if upload_r.status_code != 200:
            return f"FB upload failed: {upload_r.text}"

        pub_r = requests.post(
            f"https://graph.facebook.com/v27.0/{FB_PAGE_ID}/video_reels",
            data={
                "upload_phase": "finish",
                "video_id": video_id,
                "video_state": "PUBLISHED",
                "description": description,
                "access_token": META_ACCESS_TOKEN
            },
            timeout=30
        )
        return f"Facebook Reel posted: {pub_r.json()}"
    except Exception as e:
        return f"FB error: {str(e)}"

@app.get("/")
def serve_dashboard():
    dashboard_path = os.path.join(BASE_DIR, "dashboard.html")
    if os.path.exists(dashboard_path):
        return FileResponse(dashboard_path)
    index_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "ClipAuto AI backend running."}

@app.post("/create-short")
def create_short(req: ShortRequest):
    ts = str(int(time.time()))
    input_file = os.path.join(DOWNLOADS_DIR, f"stock_{ts}.mp4")
    output_file = os.path.join(SHORTS_DIR, f"short_{ts}.mp4")
    voice_file = os.path.join(DOWNLOADS_DIR, f"voice_{ts}.mp3")

    search_url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={req.topic}&per_page=5"
    r = requests.get(search_url, timeout=30)
    if r.status_code != 200:
        raise HTTPException(status_code=500, detail=f"Pixabay search failed: {r.text}")

    data = r.json()
    videos = data.get("hits", [])
    if not videos:
        raise HTTPException(status_code=500, detail="Koi video nahi mili is topic par")

    video = videos[0]
    video_files = video.get("videos", {})
    download_url = None
    for quality in ["large", "medium", "small"]:
        if video_files.get(quality, {}).get("url"):
            download_url = video_files[quality]["url"]
            break

    if not download_url:
        raise HTTPException(status_code=500, detail="Download URL nahi mila")

    vid_r = requests.get(download_url, timeout=120, stream=True)
    with open(input_file, "wb") as f:
        for chunk in vid_r.iter_content(chunk_size=8192):
            f.write(chunk)

    prompt = f"""Generate a viral YouTube Shorts content for a short clip about: {req.topic}.
Return ONLY valid JSON with these keys:
- "title": viral title (max 80 chars)
- "description": engaging description with hashtags
- "tags": array of 5 hashtags without #
- "voiceover": a short, catchy 15-second Hinglish voiceover script (max 30 words) that starts with a STRONG HOOK in the first 2 seconds (use curiosity gap, contrarian, or how-to hook — NOT "Hello" or "Welcome"). End with a soft call-to-action like "Follow for more food shorts!".
Do not add markdown formatting or extra text."""

    ai_text = generate_ai_text(prompt)

    try:
        ai_json = json.loads(ai_text)
        title = ai_json.get("title", f"Amazing {req.topic} Short #shorts")
        description = ai_json.get("description", f"Check out this {req.topic} short video!")
        tags = ai_json.get("tags", ai_json.get("hashtags", [req.topic]))
        if isinstance(tags, list):
            tags = [str(t).lstrip("#") for t in tags]
        voice_script = ai_json.get("voiceover", f"Check out this amazing {req.topic} video!")
    except Exception:
        title = f"Amazing {req.topic} Short #shorts"
        description = f"Check out this {req.topic} short video!"
        tags = [req.topic]
        voice_script = f"Check out this amazing {req.topic} video!"

    try:
        asyncio.run(generate_voiceover(voice_script, voice_file))
    except Exception:
        voice_file = None

    if voice_file and os.path.exists(voice_file):
        cmd_ff = [
            FFMPEG, "-y",
            "-stream_loop", "-1", "-i", input_file,
            "-i", voice_file,
            "-t", str(req.duration),
            "-vf", "crop=ih*9/16:ih,scale=1080:1920",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-c:a", "aac",
            "-shortest",
            output_file
        ]
    else:
        cmd_ff = [
            FFMPEG, "-y",
            "-stream_loop", "-1", "-i", input_file,
            "-t", str(req.duration),
            "-vf", "crop=ih*9/16:ih,scale=1080:1920",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-c:a", "aac",
            output_file
        ]

    ff = subprocess.run(cmd_ff, capture_output=True, text=True)
    if ff.returncode != 0:
        raise HTTPException(status_code=500, detail=f"FFmpeg failed: {ff.stderr}")

    cloudinary_url = None
    try:
        upload_result = cloudinary.uploader.upload(
            output_file,
            resource_type="video",
            folder="clipauto"
        )
        cloudinary_url = upload_result.get("secure_url")
    except Exception:
        cloudinary_url = None

    video_id = None
    try:
        youtube = get_youtube_service()
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": tags,
                "categoryId": "22"
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False
            }
        }
        media = MediaFileUpload(output_file, chunksize=-1, resumable=True, mimetype="video/mp4")
        insert_request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media
        )
        response = insert_request.execute()
        video_id = response.get("id")
        youtube_status = f"https://www.youtube.com/watch?v={video_id}"
    except Exception as e:
        youtube_status = f"Upload failed: {str(e)}"

    ig_status = "Skipped (no public URL)"
    fb_status = "Skipped (no public URL)"
    if cloudinary_url:
        caption = f"{title}\n\n{description}"
        ig_status = upload_to_instagram_reels(cloudinary_url, caption)
        fb_status = upload_to_facebook_reels(cloudinary_url, caption)

    history = load_history()
    history.append({
        "timestamp": int(time.time()),
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "topic": req.topic,
        "duration": req.duration,
        "title": title,
        "description": description,
        "tags": tags,
        "voiceover_script": voice_script,
        "video_id": video_id,
        "youtube_url": youtube_status,
        "instagram_status": ig_status,
        "facebook_status": fb_status,
        "cloudinary_url": cloudinary_url,
        "views": None,
        "likes": None,
        "comments": None,
        "analyzed": False
    })
    save_history(history)

    return {
        "status": "ok",
        "short_path": output_file,
        "voiceover_script": voice_script,
        "ai_output": ai_text,
        "cloudinary_url": cloudinary_url,
        "youtube_upload": youtube_status,
        "instagram_upload": ig_status,
        "facebook_upload": fb_status
    }

@app.post("/auto-improve-titles")
def auto_improve_titles():
    """Har uploaded video ka title AI se improve karo aur YouTube par update karo"""
    history = load_history()
    if not history:
        raise HTTPException(status_code=400, detail="Koi history nahi hai")

    youtube = get_youtube_service()
    results = []

    for item in history:
        vid = item.get("video_id")
        if not vid:
            continue

        old_title = item.get("title", "")
        topic = item.get("topic", "")

        prompt = f"""Purane title ko improve karo. Video topic: {topic}. Purana title: {old_title}
Return ONLY JSON: {{"new_title": "naya viral title (max 70 chars, strong hook, #shorts include)"}}
No markdown, no extra text."""

        ai_text = generate_ai_text(prompt)
        try:
            new_title = json.loads(ai_text).get("new_title", old_title)
        except Exception:
            new_title = old_title

        if new_title and new_title != old_title:
            try:
                youtube.videos().update(
                    part="snippet",
                    body={
                        "id": vid,
                        "snippet": {
                            "title": new_title[:100],
                            "description": item.get("description", "")[:5000],
                            "tags": item.get("tags", []),
                            "categoryId": "22"
                        }
                    }
                ).execute()
                item["title"] = new_title
                results.append({"video_id": vid, "old": old_title, "new": new_title, "status": "updated"})
            except Exception as e:
                results.append({"video_id": vid, "error": str(e)})

    save_history(history)
    return {"status": "ok", "results": results}

@app.get("/analytics")
def get_analytics():
    history = load_history()
    if not history:
        return {"videos": [], "summary": {}}

    youtube = None
    try:
        youtube = get_youtube_service()
    except Exception:
        pass

    updated = []
    for item in history:
        vid = item.get("video_id")
        if youtube and vid:
            try:
                resp = youtube.videos().list(
                    part="statistics,snippet",
                    id=vid
                ).execute()
                if resp.get("items"):
                    stats = resp["items"][0].get("statistics", {})
                    item["views"] = int(stats.get("viewCount", 0))
                    item["likes"] = int(stats.get("likeCount", 0))
                    item["comments"] = int(stats.get("commentCount", 0))
            except Exception:
                pass
        updated.append(item)

    save_history(updated)

    total_views = sum((v.get("views") or 0) for v in updated)
    total_likes = sum((v.get("likes") or 0) for v in updated)
    total_comments = sum((v.get("comments") or 0) for v in updated)

    best = max(updated, key=lambda x: x.get("views") or 0) if updated else None
    worst = min(updated, key=lambda x: x.get("views") or 0) if updated else None

    return {
        "videos": updated,
        "summary": {
            "total_videos": len(updated),
            "total_views": total_views,
            "total_likes": total_likes,
            "total_comments": total_comments,
            "best_video": best,
            "worst_video": worst
        }
    }

@app.post("/analyze-viral")
def analyze_viral():
    history = load_history()
    if not history:
        raise HTTPException(status_code=400, detail="Koi history nahi hai")

    data_str = json.dumps([
        {
            "title": v.get("title"),
            "topic": v.get("topic"),
            "views": v.get("views"),
            "likes": v.get("likes"),
            "comments": v.get("comments"),
            "voiceover_script": v.get("voiceover_script"),
            "date": v.get("date")
        }
        for v in history
    ], ensure_ascii=False, indent=2)

    prompt = f"""You are a YouTube Shorts growth expert. Analyze these videos and give insights in Hinglish.

VIDEOS DATA:
{data_str}

Return ONLY valid JSON with these keys:
- "best_video": {{"title": "...", "why": "..."}} — sabse zyada views wali video aur kyun viral hui
- "worst_video": {{"title": "...", "why": "..."}} — sabse kam views wali video aur kyun viral nahi hui
- "patterns": ["pattern1", "pattern2", ...] — common patterns jo viral videos mein hain
- "mistakes": ["mistake1", "mistake2", ...] — galtiyan jo kam views wali videos mein hain
- "next_video_tips": ["tip1", "tip2", ...] — agli video ke liye specific tips taaki viral ho
- "winning_topics": ["topic1", "topic2", ...] — topics jinpar zyada views aaye

Do not add markdown formatting or extra text."""

    ai_text = generate_ai_text(prompt)

    for v in history:
        v["analyzed"] = True
    save_history(history)

    return {
        "status": "ok",
        "analysis": ai_text
    }

@app.post("/optimize-viral")
def optimize_viral(payload: dict):
    prompt = f"""Analyze this low-performing video and suggest better title, description, hashtags and A/B test ideas.
Return ONLY valid JSON. Video info: {json.dumps(payload)}"""

    ai_text = generate_ai_text(prompt)
    return {"status": "ok", "suggestions": ai_text}