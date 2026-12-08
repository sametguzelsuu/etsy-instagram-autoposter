import os
import json
import requests

IG_ACCOUNT_ID = os.environ["IG_ACCOUNT_ID"].strip()
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()

HISTORY_FILE = "posted_history.json"
GRAPH_API_VERSION = "v21.0"
TRIGGER_KEYWORDS = ("link", "url", "info", "price", "where", "etsy")


def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
            data.setdefault("posted_listing_ids", [])
            data.setdefault("media_map", {})
            data.setdefault("replied_comment_ids", [])
            return data
    return {"posted_listing_ids": [], "media_map": {}, "replied_comment_ids": []}


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)


def get_comments(media_id):
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{media_id}/comments"
    params = {
        "fields": "id,text,username,timestamp",
        "limit": 100,
        "access_token": IG_ACCESS_TOKEN,
    }
    resp = requests.get(url, params=params, timeout=30)
    if resp.status_code != 200:
        print(f"Yorum çekme uyarısı [{media_id}]: {resp.status_code} - {resp.text}")
        return []
    return resp.json().get("data", [])


def send_private_reply(comment_id, product_title, product_url):
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{IG_ACCOUNT_ID}/messages"
    dm_text = (
        f"Hi there! 👋 Here is the direct Etsy link for this item:\n\n"
        f"✨ {product_title[:90]}\n"
        f"🔗 {product_url}\n\n"
        f"Instant digital download — let me know if you have any questions! 💌"
    )
    payload = {
        "recipient": {"comment_id": comment_id},
        "message": {"text": dm_text},
    }
    resp = requests.post(
        url,
        params={"access_token": IG_ACCESS_TOKEN},
        json=payload,
        timeout=30,
    )
    if resp.status_code == 200:
        return True
    print(f"DM gönderim uyarısı [{comment_id}]: {resp.status_code} - {resp.text}")
    return False


def reply_public_comment(comment_id):
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{comment_id}/replies"
    payload = {
        "message": "Just sent the direct link to your DMs! 💌✨",
        "access_token": IG_ACCESS_TOKEN,
    }
    requests.post(url, data=payload, timeout=30)


def main():
    history = load_history()
    media_map = history.get("media_map", {})
    replied_list = history.get("replied_comment_ids", [])
    replied_set = set(replied_list)

    if not media_map:
        print("Henüz eşleştirilmiş gönderi bulunmuyor.")
        return

    recent_media_ids = list(media_map.keys())[-15:]
    new_replies = 0

    for media_id in recent_media_ids:
        product = media_map[media_id]
        comments = get_comments(media_id)

        for comment in comments:
            cid = str(comment.get("id", ""))
            text = (comment.get("text") or "").lower()
            username = comment.get("username", "")

            if not cid or cid in replied_set:
                continue

            if any(word in text for word in TRIGGER_KEYWORDS):
                print(f"Eşleşen yorum bulundu (@{username}) -> Ürün: {product['title'][:40]}")
                sent = send_private_reply(cid, product["title"], product["url"])
                if sent:
                    reply_public_comment(cid)
                    replied_set.add(cid)
                    replied_list.append(cid)
                    new_replies += 1
                    print(f"@{username} kullanıcısına doğru ürün linki DM olarak gönderildi!")

    if new_replies > 0:
        history["replied_comment_ids"] = replied_list[-500:]
        save_history(history)
    print(f"Yorum taraması tamamlandı. Gönderilen yeni DM: {new_replies}")


if __name__ == "__main__":
    main()
