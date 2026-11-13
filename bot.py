import os
import requests

API_KEY = os.environ.get("ABYSS_API_KEY")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID")

STATE_FILE = "last_video.txt"

def get_last_posted_id():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return f.read().strip()
    return ""

def save_last_posted_id(video_id):
    with open(STATE_FILE, "w") as f:
        f.write(video_id)

def main():
    url = f"https://api.abyss.to/v1/resources?key={API_KEY}&type=files&maxResults=5&orderBy=createdAt:desc"
    response = requests.get(url)
    
    if response.status_code != 200:
        print(f"API Error: {response.status_code} - {response.text}")
        return

    data = response.json()
    items = data.get("items", [])

    if not items:
        print("වීඩියෝ කිසිවක් හමු නොවීය.")
        return

    last_posted_id = get_last_posted_id()
    new_videos = []

    for item in items:
        if item.get("isDir") is False:
            vid_id = item.get("id")
            if vid_id == last_posted_id:
                break
            new_videos.append(item)

    if not new_videos:
        print("අලුත් වීඩියෝ කිසිවක් අප්ලෝඩ් කර නොමැත.")
        return

    for video in reversed(new_videos):
        vid_id = video.get("id")
        raw_name = video.get("name", "")
        
        movie_name = os.path.splitext(raw_name)[0]

        message = f"Movie Name: {movie_name}\nVideo ID: {vid_id}"
        
        tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        tg_res = requests.post(tg_url, json={
            "chat_id": CHANNEL_ID,
            "text": message
        })

        if tg_res.status_code == 200:
            print(f"සාර්ථකව යවන ලදී: {movie_name} ({vid_id})")
            save_last_posted_id(vid_id)
        else:
            print(f"Telegram Error: {tg_res.text}")
            break

if __name__ == "__main__":
    main()