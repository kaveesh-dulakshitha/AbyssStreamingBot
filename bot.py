import os
import re
import requests

# GitHub Secrets වලින් තොරතුරු ලබා ගැනීම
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

def clean_movie_name(raw_name):
    # 1. අග ඇති .mp4, .mkv, .avi වැනි file extension ඉවත් කිරීම
    name = os.path.splitext(raw_name)[0]
    
    # 2. තිත් (.) සහ යටි ඉරි (_) වෙනුවට හිස්තැන් (spaces) යෙදීම
    name = name.replace(".", " ").replace("_", " ")
    
    # 3. වර්ෂය (1900 - 2099) සොයාගෙන එතැන් සිට අගට ඇති අනවශ්‍ය කොටස් ඉවත් කිරීම
    match = re.search(r'^(.*?)\b(19\d{2}|20\d{2})\b', name)
    if match:
        title = match.group(1)
        year = match.group(2)
        
        # නම අග තිබිය හැකි වරහන් හෝ ඉරි ඉවත් කිරීම
        title = re.sub(r'[\(\[\-\–]+$', '', title).strip()
        # අමතර හිස්තැන් තිබේ නම් තනි හිස්තැනක් බවට පත් කිරීම
        title = re.sub(r'\s+', ' ', title)
        
        return f"{title} ({year})"
    
    # වර්ෂයක් හමු නොවුණහොත් පිරිසිදු කළ නම පමණක් ලබා දීම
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
        
        # ෆිල්ම් එකේ නම සහ වර්ෂය පමණක් පිරිසිදුව ලබා ගැනීම
        movie_name = clean_movie_name(raw_name)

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
