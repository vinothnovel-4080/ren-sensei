"""Publish scheduled Ren Sensei reels to Instagram via the Graph API (same method as Puzzle Twister).

posts/schedule.json lists the posts. A post is published only when it is "approved": true, its
post_at time (IST) has come, and it is less than LATE_HOURS late. It is never posted twice: recent
posts on the account are checked for the same caption first.

Env:
  INSTAGRAM_ACCESS_TOKEN   long-lived token with instagram_basic + instagram_content_publish
  IG_USER_ID               Instagram account ID
  MEDIA_BASE_URL           public base URL of docs/ (GitHub Pages), e.g. https://<user>.github.io/ren-sensei
Usage:
  python tools/post_reel.py             # post whatever is due now
  python tools/post_reel.py --dry-run   # show what is scheduled + check the token; posts nothing
  python tools/post_reel.py --id sk02   # post one post now (still only if approved, never twice)
"""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
LATE_HOURS = 3


def token():
    return os.environ["INSTAGRAM_ACCESS_TOKEN"].strip().strip("'\"").strip()


def graph_base():
    t = token()
    if t.startswith("IG"):
        return "https://graph.instagram.com/v24.0"
    return os.environ.get("GRAPH_BASE") or "https://graph.facebook.com/v24.0"


def graph(method, path, **params):
    params["access_token"] = token()
    data = urllib.parse.urlencode(params).encode()
    url = f"{graph_base()}/{path}"
    req = urllib.request.Request(f"{url}?{data.decode()}") if method == "GET" else urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Graph API error {e.code}: {e.read().decode()[:400]}")


def reachable(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def load():
    return json.load(open(os.path.join(HERE, "posts", "schedule.json"), encoding="utf-8"))["posts"]


def when(p):
    return datetime.datetime.strptime(p["post_at"], "%Y-%m-%d %H:%M").replace(tzinfo=IST)


def urls(p):
    base = os.environ.get("MEDIA_BASE_URL", "<MEDIA_BASE_URL>").rstrip("/")
    return f"{base}/{p['video']}", f"{base}/{p['cover']}"


def already_posted(ig, caption):
    key = caption.strip()[:80]
    for m in graph("GET", f"{ig}/media", fields="caption,permalink", limit=20).get("data", []):
        if (m.get("caption") or "").strip()[:80] == key:
            return m.get("permalink") or "yes"
    return None


def publish(p):
    ig = os.environ["IG_USER_ID"].strip()
    video, cover = urls(p)
    if not reachable(video):
        raise SystemExit(f"Video not reachable yet: {video} (is GitHub Pages switched on?)")
    done = already_posted(ig, p["caption"])
    if done:
        print(f"Already posted: {done}")
        return
    extra = {"cover_url": cover} if reachable(cover) else {}
    c = graph("POST", f"{ig}/media", media_type="REELS", video_url=video, caption=p["caption"], share_to_feed="true", **extra)
    for _ in range(60):
        s = graph("GET", c["id"], fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise SystemExit(f"Instagram could not process the video: {s}")
        time.sleep(10)
    else:
        raise SystemExit("Timed out waiting for Instagram to process the video.")
    r = graph("POST", f"{ig}/media_publish", creation_id=c["id"])
    link = graph("GET", r["id"], fields="permalink").get("permalink")
    print(f"Published! {p['id']}  {link}")
    if p.get("first_comment"):
        try:
            graph("POST", f"{r['id']}/comments", message=p["first_comment"])
            print("First comment added (pin it in the app).")
        except SystemExit as e:
            print(f"Could not add the first comment (needs instagram_manage_comments): {e}")


def main():
    args = sys.argv[1:]
    posts = load()
    now = datetime.datetime.now(IST)
    if "--dry-run" in args:
        print(f"Now: {now:%Y-%m-%d %H:%M} IST")
        for p in posts:
            video, cover = urls(p)
            state = "due now" if when(p) <= now <= when(p) + datetime.timedelta(hours=LATE_HOURS) else ("past" if now > when(p) else "upcoming")
            print(f"\n[{p['id']}] {p['post_at']} IST  approved={p.get('approved')}  ({state})")
            print(f"Video: {video}  reachable={reachable(video)}")
            print(f"Cover: {cover}  reachable={reachable(cover)}")
            print("Caption:\n" + p["caption"])
        if os.environ.get("INSTAGRAM_ACCESS_TOKEN") and os.environ.get("IG_USER_ID"):
            acct = graph("GET", os.environ["IG_USER_ID"].strip(), fields="username")
            print(f"\nToken OK. Will post as @{acct.get('username')}")
        else:
            raise SystemExit("\nToken or IG_USER_ID not set: add both repository secrets.")
        bad = [p["id"] for p in posts if p.get("approved") and now <= when(p) + datetime.timedelta(hours=LATE_HOURS)
               and not reachable(urls(p)[0])]
        if bad:
            raise SystemExit(f"Video not reachable for {bad}: is GitHub Pages on?")
        return
    if "--id" in args:
        pid = args[args.index("--id") + 1].strip().lower()
        todo = [p for p in posts if p["id"].lower() == pid]
        if not todo:
            raise SystemExit(f"No post with id '{pid}'. Ids in posts/schedule.json: {[p['id'] for p in posts]}")
    else:
        todo = [p for p in posts if when(p) <= now <= when(p) + datetime.timedelta(hours=LATE_HOURS)]
    todo = [p for p in todo if p.get("approved")]
    if not todo:
        print(f"Nothing due at {now:%Y-%m-%d %H:%M} IST.")
        return
    if not (os.environ.get("INSTAGRAM_ACCESS_TOKEN") and os.environ.get("IG_USER_ID")):
        raise SystemExit(f"{[p['id'] for p in todo]} due, but the INSTAGRAM_ACCESS_TOKEN / IG_USER_ID repository secrets are missing.")
    for p in todo:
        publish(p)


if __name__ == "__main__":
    main()
