import os
import re
import requests

API_KEY = os.environ.get("ABYSS_API_KEY")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID")
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID")

STATE_FILE = "last_video.txt"

def get_last_posted_id():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return f.read().strip()
    return ""

def save_last_posted_id(video_id):
    with open(STATE_FILE, "w") as f:
        f.write(video_id)

def clean_movie_name(raw_name):
    
    name = os.path.splitext(raw_name)[0]
    
    name = name.replace(".", " ").replace("_", " ")
    
    match = re.search(r'^(.*?)\b(19\d{2}|20\d{2})\b', name)
    if match:
        title = match.group(1)
        year = match.group(2)
        
        title = re.sub(r'[\(\[\-\–]+$', '', title).strip()
        
        title = re.sub(r'\s+', ' ', title)
        
        return f"{title} ({year})"
    
    return re.sub(r'\s+', ' ', name).strip()

def main():
    url = f"https://api.abyss.to/v1/resources?key={API_KEY}&type=files&maxResults=5&orderBy=createdAt:desc"
    response = requests.get(url)
    
    if response.status_code != 200:
        print(f"API Error: {response.status_code} - {response.text}")
        return

    data = response.json()
    items = data.get("items", [])

    if not items:
        print("No videos found in the account.")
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
        print("No new videos uploaded.")
        return

    added_movies = []
    tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    for video in reversed(new_videos):
        vid_id = video.get("id")
        raw_name = video.get("name", "")
        
        movie_name = clean_movie_name(raw_name)

        message = f"Movie Name: {movie_name}\nVideo ID: {vid_id}"
        
        tg_res = requests.post(tg_url, json={
            "chat_id": CHANNEL_ID,
            "text": message
        })

        if tg_res.status_code == 200:
            print(f"Successfully posted to channel: {movie_name} ({vid_id})")
            save_last_posted_id(vid_id)
            added_movies.append(movie_name)
        else:
            print(f"Telegram Channel Error: {tg_res.text}")
            break

    if added_movies and ADMIN_CHAT_ID:
        movie_list_text = "\n".join([f"• {m}" for m in added_movies])
        notify_msg = f"✅ These movies have been added to the stream bot:\n\n{movie_list_text}"
        
        admin_res = requests.post(tg_url, json={
            "chat_id": ADMIN_CHAT_ID,
            "text": notify_msg
        })
        
        if admin_res.status_code == 200:
            print("Notification sent to admin successfully.")
        else:
            print(f"Admin Notification Error: {admin_res.text}")

if __name__ == "__main__":
    main()
