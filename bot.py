import os
import re
import json
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_KEY = os.environ.get("ABYSS_API_KEY")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
POST_CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID")
QUEUE_CHANNEL_ID = os.environ.get("QUEUE_CHANNEL_ID")

STATE_FILE = "state.json"

session = requests.Session()
retry_strategy = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("https://", adapter)
session.mount("http://", adapter)

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"last_update_id": 0, "last_posted_video_id": "", "msg_to_abyss_id": {}}

def save_state(state):
    if len(state["msg_to_abyss_id"]) > 100:
        keys = list(state["msg_to_abyss_id"].keys())[-100:]
        state["msg_to_abyss_id"] = {k: state["msg_to_abyss_id"][k] for k in keys}
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

def extract_drive_id(text):
    patterns = [
        r'/file/d/([a-zA-Z0-9_-]+)',
        r'id=([a-zA-Z0-9_-]+)',
        r'/d/([a-zA-Z0-9_-]+)'
    ]
    for p in patterns:
        match = re.search(p, text)
        if match:
            return match.group(1)
    return None

def detect_language(filename):
    fname = filename.lower()
    if any(k in fname for k in ["sinhala", "sin", "_si", ".si", "-si"]):
        return "Sinhala"
    return "English"

def clean_movie_name(raw_name):
    name = os.path.splitext(raw_name)[0]
    name = name.replace(".", " ").replace("_", " ")
    match = re.search(r'^(.*?)\b(19\d{2}|20\d{2})\b', name)
    if match:
        title = re.sub(r'[\(\[\-\–]+$', '', match.group(1)).strip()
        title = re.sub(r'\s+', ' ', title)
        return f"{title} ({match.group(2)})"
    return re.sub(r'\s+', ' ', name).strip()

def process_queue_channel(state):
    if not QUEUE_CHANNEL_ID:
        print("QUEUE_CHANNEL_ID සෙට් කර නොමැත!")
        return

    session.get(f"https://api.telegram.org/bot{BOT_TOKEN}/deleteWebhook", timeout=10)

    offset = state.get("last_update_id", 0)
    tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates?offset={offset + 1}"
    
    try:
        res = session.get(tg_url, timeout=15).json()
    except Exception as e:
        print("Telegram getUpdates Connection Error:", e)
        return

    if not res.get("ok"):
        print("Telegram getUpdates Error:", res)
        return

    updates = res.get("result", [])
    print(f"ලැබුණු මුළු Telegram updates ගණන: {len(updates)}")

    headers = {"Authorization": f"Bearer {API_KEY}"}

    for upd in updates:
        state["last_update_id"] = upd["update_id"]
        post = upd.get("channel_post") or upd.get("message")
        if not post:
            continue

        chat_id = str(post.get("chat", {}).get("id", ""))
        print(f"මැසේජ් එකක් ආවා Chat ID: {chat_id} (අපේ Queue ID: {QUEUE_CHANNEL_ID})")

        if chat_id != str(QUEUE_CHANNEL_ID).strip():
            continue

        msg_id = str(post.get("message_id"))
        text = post.get("text") or post.get("caption") or ""

        # 1. Google Drive ලින්ක් එකක් දාලා තියෙනවා නම්
        if "drive.google.com" in text:
            drive_id = extract_drive_id(text)
            print(f"Drive Link හමුවුණා! Drive ID: {drive_id}")
            if drive_id:
                abyss_url = f"https://api.abyss.to/v1/remote/drive/{drive_id}"
                abyss_headers = {
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json"
                }
                r = session.post(abyss_url, headers=abyss_headers, timeout=20)
                print(f"Abyss Remote Status Code: {r.status_code}")
                print(f"Abyss Remote Full Response: {r.text}")
                
                if r.status_code in [200, 201]:
                    abyss_data = r.json()
                    abyss_vid_id = abyss_data.get("id")
                    if abyss_vid_id:
                        state["msg_to_abyss_id"][msg_id] = abyss_vid_id
                        session.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={
                            "chat_id": QUEUE_CHANNEL_ID,
                            "reply_to_message_id": int(msg_id),
                            "text": f"✅ Added to Abyss!\nAbyss ID: `{abyss_vid_id}`",
                            "parse_mode": "Markdown"
                        }, timeout=15)

        # 2. Subtitle ෆයිල් එකක් Reply කරලා තියෙනවා නම්
        elif "document" in post and "reply_to_message" in post:
            replied_msg_id = str(post["reply_to_message"].get("message_id"))
            abyss_vid_id = state["msg_to_abyss_id"].get(replied_msg_id)
            print(f"Subtitle Reply හමුවුණා! Replied Msg: {replied_msg_id}, Abyss ID: {abyss_vid_id}")

            if abyss_vid_id:
                doc = post["document"]
                file_name = doc.get("file_name", "subtitle.srt")
                file_id = doc.get("file_id")

                file_info = session.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={file_id}", timeout=15).json()
                if file_info.get("ok"):
                    file_path = file_info["result"]["file_path"]
                    sub_bytes = session.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}", timeout=20).content
                    
                    lang = detect_language(file_name)
                    sub_url = f"https://api.abyss.to/v1/upload/subtitles/{abyss_vid_id}?language={lang}&filename={file_name}"
                    sub_headers = {
                        "Authorization": f"Bearer {API_KEY}",
                        "Content-Type": "application/octet-stream"
                    }
                    
                    sub_res = session.put(sub_url, headers=sub_headers, data=sub_bytes, timeout=20)
                    print(f"Subtitle Upload Response ({sub_res.status_code}): {sub_res.text}")
                    if sub_res.status_code in [200, 201]:
                        session.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={
                            "chat_id": QUEUE_CHANNEL_ID,
                            "reply_to_message_id": int(msg_id),
                            "text": f"💬 {lang} Subtitle Added!"
                        }, timeout=15)

def check_and_post_ready_videos(state):
    url = f"https://api.abyss.to/v1/resources?key={API_KEY}&type=files&maxResults=5&orderBy=createdAt:desc"
    try:
        response = session.get(url, timeout=15)
    except Exception as e:
        print("Abyss API Connection Error:", e)
        return

    if response.status_code != 200:
        return

    items = response.json().get("items", [])
    last_posted_id = state.get("last_posted_video_id", "")
    new_videos = []

    for item in items:
        if item.get("isDir") is False:
            vid_id = item.get("id")
            if vid_id == last_posted_id:
                break
            new_videos.append(item)

    for video in reversed(new_videos):
        vid_id = video.get("id")
        movie_name = clean_movie_name(video.get("name", ""))
        message = f"Movie Name: {movie_name}\nVideo ID: {vid_id}"
        
        try:
            tg_res = session.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={
                "chat_id": POST_CHANNEL_ID,
                "text": message
            }, timeout=15)

            if tg_res.status_code == 200:
                print(f"පෝස්ට් කරන ලදී: {movie_name} ({vid_id})")
                state["last_posted_video_id"] = vid_id
                time.sleep(1)
        except Exception as e:
            print("Telegram Send Error:", e)
            break

def main():
    state = load_state()
    process_queue_channel(state)
    check_and_post_ready_videos(state)
    save_state(state)

if __name__ == "__main__":
    main()
