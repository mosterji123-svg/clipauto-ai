import time
import random
import requests
from datetime import datetime, timedelta

# ============ CONFIG ============
API_URL = "http://127.0.0.1:8000"
TOPICS = [
    "street food", "cheese burger", "spicy ramen", "chocolate cake",
    "pizza", "ice cream", "sushi", "biryani", "paneer tikka", "momos",
    "cold coffee", "milkshake", "pasta", "sandwich", "french fries",
    "chole bhature", "dosa", "burger", "paneer", "noodles",
]

# India peak hours (IST) — 3 videos/day
POST_TIMES = ["08:00", "13:00", "20:00"]
# ================================

def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def wait_until(target_time_str):
    """Agle target time tak wait karo"""
    now = datetime.now()
    h, m = map(int, target_time_str.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    wait_seconds = (target - now).total_seconds()
    log(f"Waiting {int(wait_seconds)} seconds until {target.strftime('%Y-%m-%d %H:%M')}")
    time.sleep(wait_seconds)

def create_short():
    topic = random.choice(TOPICS)
    log(f"Creating Short for topic: {topic}")
    try:
        r = requests.post(
            f"{API_URL}/create-short",
            json={"topic": topic, "duration": 18},
            timeout=900
        )
        data = r.json()
        log(f"Status: {data.get('status')}")
        log(f"YouTube: {data.get('youtube_upload')}")
        log(f"Instagram: {data.get('instagram_upload')}")
        log(f"Facebook: {data.get('facebook_upload')}")
    except Exception as e:
        log(f"Error creating short: {str(e)}")

def improve_titles():
    log("Running auto title improvement...")
    try:
        r = requests.post(f"{API_URL}/auto-improve-titles", timeout=300)
        log(f"Titles improved: {r.json()}")
    except Exception as e:
        log(f"Error improving titles: {str(e)}")

def run_analytics():
    log("Fetching analytics...")
    try:
        r = requests.get(f"{API_URL}/analytics", timeout=120)
        data = r.json()
        summary = data.get("summary", {})
        log(f"Total videos: {summary.get('total_videos')}, Views: {summary.get('total_views')}")
    except Exception as e:
        log(f"Error analytics: {str(e)}")

def run_ai_analysis():
    log("Running AI viral analysis...")
    try:
        r = requests.post(f"{API_URL}/analyze-viral", timeout=300)
        data = r.json()
        log(f"Analysis: {data.get('analysis', '')[:300]}")
    except Exception as e:
        log(f"Error analysis: {str(e)}")

def main():
    log("=== ClipAuto AI Auto Runner Started ===")
    log("Schedule: 3 videos/day at " + ", ".join(POST_TIMES))

    # Main loop
    while True:
        try:
            now = datetime.now().strftime("%H:%M")

            # Video posting slots
            if now in POST_TIMES:
                create_short()
                time.sleep(120)  # same slot ko dubara trigger na kare

            # Roz ek baar (9:00 AM) — titles improve + analytics
            if now == "09:00":
                improve_titles()
                run_analytics()
                time.sleep(120)

            # Roz ek baar (9:30 AM) — AI analysis
            if now == "09:30":
                run_ai_analysis()
                time.sleep(120)

            time.sleep(60)  # har minute check karo

        except Exception as e:
            log(f"Main loop error: {str(e)}")
            time.sleep(60)

if __name__ == "__main__":
    main()