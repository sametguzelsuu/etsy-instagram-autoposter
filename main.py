import os
import json
import time
import random
import requests
from google import genai

ETSY_API_KEY = os.environ["ETSY_API_KEY"].strip()
ETSY_SHOP_ID = os.environ["ETSY_SHOP_ID"].strip()
ETSY_REFRESH_TOKEN = os.environ.get("ETSY_REFRESH_TOKEN", "").strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
IG_ACCOUNT_ID = os.environ["IG_ACCOUNT_ID"].strip()
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()

HISTORY_FILE = "posted_history.json"
GRAPH_API_VERSION = "v21.0"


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


def refresh_etsy_token():
    if not ETSY_REFRESH_TOKEN:
        return None
    url = "https://api.etsy.com/v3/public/oauth/token"
    payload = {
        "grant_type": "refresh_token",
        "client_id": ETSY_API_KEY.split(":")[0],
        "refresh_token": ETSY_REFRESH_TOKEN,
    }
    resp = requests.post(url, data=payload, timeout=30)
    if resp.status_code == 200:
        print("Etsy access token başarıyla yenilendi.")
        return resp.json().get("access_token")
    print(f"Etsy token yenileme uyarısı: {resp.status_code} - {resp.text}")
    return None


def get_active_listings(access_token=None):
    headers = {"x-api-key": ETSY_API_KEY}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
        url = f"https://openapi.etsy.com/v3/application/shops/{ETSY_SHOP_ID}/listings"
    else:
        url = f"https://openapi.etsy.com/v3/application/shops/{ETSY_SHOP_ID}/listings/active"

    listings = []
    offset = 0
    limit = 100

    while True:
        params = {"limit": limit, "offset": offset, "includes": "Images"}
        if access_token:
            params["state"] = "active"

        resp = requests.get(url, headers=headers, params=params, timeout=30)
        if resp.status_code != 200:
            raise RuntimeError(f"Etsy API Hatası: {resp.status_code} - {resp.text}")

        results = resp.json().get("results", [])
        listings.extend(results)

        if not access_token or len(results) < limit:
            break
        offset += limit

    return listings


def generate_instagram_caption(title, description, tags):
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
You are a social media manager for the Etsy shop 'HappyGiftStoreBS' (selling editable Canva templates, printable invitations, party games, and digital gifts).
Write an engaging, high-converting English Instagram post caption for this product.

Product Title: {title}
Tags: {', '.join(tags[:15])}
Description snippet: {description[:500]}

Rules:
1. Start with a catchy hook + relevant emoji on the first line.
2. Highlight key benefits (Instant digital download, Easy to edit in Canva, Print at home or local print shop) using clean line breaks and emojis instead of bullet points.
3. Include a clear Call-To-Action telling users: Comment LINK below and I'll send the direct Etsy link straight to your DMs (or check the link in bio @HappyGiftStoreBS).
4. Do NOT put raw URLs in the caption (links aren't clickable on Instagram).
5. End with a blank line followed by 15-20 relevant, high-reach + niche Instagram hashtags.
6. Keep total length under 1,800 characters. Output ONLY the caption text.
"""
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    return response.text.strip()


def publish_to_instagram(image_url, caption):
    create_url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{IG_ACCOUNT_ID}/media"
    create_resp = requests.post(
        create_url,
        data={"image_url": image_url, "caption": caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    create_data = create_resp.json()
    if "id" not in create_data:
        raise RuntimeError(f"Instagram Medya Konteyneri Hatası: {create_data}")

    creation_id = create_data["id"]
    print(f"Medya konteyneri oluşturuldu: {creation_id}")
    time.sleep(8)

    publish_url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{IG_ACCOUNT_ID}/media_publish"
    publish_resp = requests.post(
        publish_url,
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    publish_data = publish_resp.json()
    if "id" not in publish_data:
        raise RuntimeError(f"Instagram Yayınlama Hatası: {publish_data}")

    return publish_data["id"]


def main():
    history = load_history()
    posted_ids = set(history["posted_listing_ids"])

    access_token = refresh_etsy_token()
    listings = get_active_listings(access_token)
    print(f"Toplam aktif Etsy ürünü: {len(listings)}")

    unposted = [item for item in listings if item["listing_id"] not in posted_ids]
    if not unposted:
        print("Tüm ürünler paylaşıldı, liste sıfırlanıyor...")
        posted_ids.clear()
        unposted = listings

    chosen = random.choice(unposted)
    listing_id = chosen["listing_id"]
    title = chosen.get("title", "")
    description = chosen.get("description", "")
    tags = chosen.get("tags", [])
    etsy_url = f"https://www.etsy.com/listing/{listing_id}"

    images = chosen.get("images", [])
    if not images:
        raise RuntimeError(f"Ürün görseli bulunamadı: {listing_id}")

    image_url = images[0].get("url_fullxfull") or images[0].get("url_570xN")
    print(f"Seçilen ürün [{listing_id}]: {title}")

    caption = generate_instagram_caption(title, description, tags)
    print("Açıklama üretildi, Instagram'a gönderiliyor...")

    media_id = publish_to_instagram(image_url, caption)
    print(f"Başarıyla Instagram'da yayınlandı! Media ID: {media_id}")

    posted_ids.add(listing_id)
    history["posted_listing_ids"] = list(posted_ids)
    history["media_map"][str(media_id)] = {
        "listing_id": listing_id,
        "title": title,
        "url": etsy_url,
    }
    save_history(history)


if __name__ == "__main__":
    main()
