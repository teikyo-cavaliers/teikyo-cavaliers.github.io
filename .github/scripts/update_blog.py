"""部のアメブロの RSS から最新記事を読み取り、data/blog.json を更新する。

使い方: python update_blog.py [blog.json のパス]
"""
import email.utils
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET

BLOG_ID = "teikyo-boys-lax"
FEED = f"https://rssblog.ameba.jp/{BLOG_ID}/rss20.xml"
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/blog.json"
COUNT = 5


def main():
    req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0 (cavaliers-site blog updater)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        root = ET.fromstring(r.read())

    posts = []
    for item in root.iter("item"):
        url = (item.findtext("link") or "").strip()
        if f"ameblo.jp/{BLOG_ID}/entry-" not in url:  # 広告など部の記事以外は除く
            continue
        d = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
        posts.append({"title": (item.findtext("title") or "").strip(), "url": url, "date": d.strftime("%Y-%m-%d"), "_t": d})
    if not posts:
        raise SystemExit("RSS から記事が1件も読み取れませんでした。blog.json は変更しません。")
    posts.sort(key=lambda p: p["_t"], reverse=True)
    posts = [{k: v for k, v in p.items() if k != "_t"} for p in posts[:COUNT]]

    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f).get("posts")
    except (OSError, ValueError):
        old = None
    if old == posts:
        print("ブログに新しい記事はありません。")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"posts": posts}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"最新記事を更新しました: {posts[0]['date']} {posts[0]['title']}")


if __name__ == "__main__":
    main()
