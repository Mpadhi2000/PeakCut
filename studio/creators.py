"""Creator workspaces. Each user has their own: users/<user>/creators/<id>/{videos,live,creator.json,log.jsonl}."""
import copy
import json
import re
import threading
import time
from pathlib import Path

from . import config, ctx, templates


def _root() -> Path:
    return config.user_dir(ctx.uid()) / "creators"

_lock = threading.RLock()

DEFAULTS = {"name": "", "channel": "", "style": "bounce", "layout": "blur", "captions": True, "min_len": 15, "max_len": 60,
            "max_clips": 6, "min_score": 80, "auto_watch": False, "buffer_min": 20, "live_per_hour": 4, "ai_every_min": 3, "ai_only_on_spike": True, "auto_jump_pct": 60,
            "decide_mode": "both", "must_clip_min": 0, "min_gap_min": 2,
            "game": "", "hook_text": "", "description_text": "",
            "trigger_words": "clip that, clip it",
            "autopost": False, "accounts": [], "post_min_score": 75, "post_gap_min": 45, "daily_cap": 6,
            "privacy": "public", "post_footer": "",
            "post_credit": False,     # name the streamer in every post: on for a new streamer (create), off for one made before this
            "channels": {},
            # buffered quality review: off by default. When on, a live recording is judged in batches, with pictures
            "live_review": False, "live_review_min": 10, "live_review_focus": "",
            "lang": "en",    # the language this creator speaks: picks the speech model, for live recordings too
            # the template new clips of this streamer are drawn with ("": the account's default template)
            "template": "",
            # where this streamer's facecam is in their stream (shares of the frame), found on the first clip with a
            # style that has a cam (cam_auto) or set by hand; cam_none: looked, there's no separate cam
            "cam": None, "cam_auto": False, "cam_none": False,
            # the captions' language for this streamer's clips ("": as spoken), and the quality videos are fetched in
            "cap_lang": "", "quality": 720}
PLATFORMS = ("youtube", "twitch", "kick")


def clean_hook(v) -> str:
    """The big text a person typed for their clips: one line, as they wrote it (links and @names stay), and short enough to sit in the box on the video."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in str(v or "")).split())[:60]


def clean_description(v) -> str:
    """The description a person typed for their clips: as they wrote it, line breaks included. Control characters go, and it is cut at 2000 characters."""
    nl, cr, tab = chr(10), chr(13), chr(9)
    lines = ("".join(ch if ch.isprintable() or ch == tab else " " for ch in line).rstrip()
             for line in str(v or "").replace(cr + nl, nl).replace(cr, nl).split(nl))
    return nl.join(lines).strip()[:2000]


def platform_key(url: str) -> str:
    from urllib.parse import urlparse
    h = (urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    return "youtube" if "youtube" in h or h == "youtu.be" else "twitch" if "twitch" in h else "kick" if "kick" in h else ""


# Pages of a channel, not the channel. Recording from one of them asks for an old video instead of the live stream:
# kick.com/<name>/videos was read as a single Kick video, Kick refused it, and auto-record failed 83 times in a row.
CHANNEL_PAGES = {"videos", "about", "clips", "streams", "live", "featured", "shorts", "schedule", "home",
                 "playlists", "community", "posts", "vods", "followers", "following"}


def channel_link(url: str) -> str:
    """The bare channel address for a link to any page of a Kick, Twitch or YouTube channel; anything else as is."""
    from urllib.parse import urlparse
    raw = str(url or "").strip()
    if not raw:
        return raw
    p = urlparse(raw if "://" in raw else "https://" + raw)
    host, parts = (p.hostname or "").lower(), [x for x in p.path.split("/") if x]
    if not parts:
        return raw
    page_only = len(parts) == 1 or (len(parts) == 2 and parts[1].lower() in CHANNEL_PAGES)
    if (host == "kick.com" or host.endswith(".kick.com")) and page_only and re.fullmatch(r"[\w\-]{2,40}", parts[0]) \
            and parts[0].lower() not in ("video", "videos", "categories", "category", "search", "browse", "following"):
        return "https://kick.com/" + parts[0]
    if host in ("twitch.tv", "www.twitch.tv", "m.twitch.tv") and page_only and re.fullmatch(r"\w{2,30}", parts[0]) \
            and parts[0].lower() not in ("videos", "directory", "search", "downloads", "p", "settings"):
        return "https://www.twitch.tv/" + parts[0]
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        if parts[0].startswith("@") and page_only:
            return "https://www.youtube.com/" + parts[0]
        if parts[0] in ("channel", "c", "user") and len(parts) >= 2 and (len(parts) == 2 or (len(parts) == 3 and parts[2].lower() in CHANNEL_PAGES)):
            return f"https://www.youtube.com/{parts[0]}/{parts[1]}"
    return raw


def _fix(c: dict) -> dict:
    """One channel per platform in `channels`; `channel` is the one to record from and is always one of them."""
    ch = {k: channel_link(v) for k, v in (c.get("channels") or {}).items() if k in PLATFORMS and v}
    if c.get("channel"):
        c["channel"] = channel_link(c["channel"])
    if c.get("channel") and platform_key(c["channel"]) and c["channel"] not in ch.values():
        ch.setdefault(platform_key(c["channel"]), c["channel"])
    c["channels"] = ch
    if not c.get("ai_every_min"):
        c["ai_every_min"] = DEFAULTS["ai_every_min"]   # "Auto" (0) is gone: jumps in loudness and chat are always checked
    # Each AI check is paid for with the owner's own key, so how often it asks and whether a clip is forced every so
    # often stay exactly as each person set them; nothing here turns extra checks on.
    if c.get("channel") not in ch.values():
        c["channel"] = next((ch[k] for k in PLATFORMS if k in ch), "")
    for k in ("campaigns", "campaigns_v", "campaign_keys", "campaign_use", "campaign_name", "campaign_url", "rate_per_1k"):
        c.pop(k, None)                     # kept by a PeakCut that had campaigns
    if ctx.uid_or_none() is None:          # read outside anyone's session: their templates can't be reached
        return c
    if not c.get("template_v"):
        # Streamers from before templates: the caption style and layout they had become a template (a ready-made
        # one when it matches), so their clips look the same as before. Bounce with the blurred fill is the default.
        if not c.get("template") and (c.get("style"), c.get("layout")) not in (("bounce", "blur"), (None, None)):
            c["template"] = templates.for_legacy(c.get("style"), c.get("layout"))
        c["template_v"] = 1
    return c


NUMERIC = {"live_review_min": (10, 15), "min_len": (5, 10800), "max_len": (10, 10800), "max_clips": (1, 50), "min_score": (0, 100), "buffer_min": (5, 120), "live_per_hour": (1, 60), "ai_every_min": (1, 30), "auto_jump_pct": (20, 300), "must_clip_min": (0, 240), "min_gap_min": (0, 60),
           "post_min_score": (0, 100), "post_gap_min": (5, 1440), "daily_cap": (1, 50)}


def root(cid) -> Path:
    if not re.fullmatch(r"[\w\-]{1,60}", cid or ""):
        raise ValueError("bad creator id")
    return _root() / cid


def settings_for(c: dict) -> dict:
    """The creator's settings with their template worked out now (as them)."""
    out = dict(c)
    out["template"], out["look"] = templates.pick(None, c)
    out["layout"] = out["look"]["layout"]
    return out


def _clean(data: dict) -> dict:
    out = {}
    for k in DEFAULTS:
        if k == "captions":
            if k in data:
                if not isinstance(data[k], bool):
                    raise ValueError("Captions must be on or off.")
                out[k] = data[k]
            continue
        if k not in data or (data[k] is None and k != "cam"):     # a cam can be cleared
            continue
        v = data[k]
        if k in NUMERIC:
            lo, hi = NUMERIC[k]
            v = max(lo, min(hi, int(float(v))))
        elif k in ("auto_watch", "autopost", "ai_only_on_spike", "live_review", "post_credit"):
            v = bool(v)
        elif k == "channels":
            v = {p: channel_link(str(u).strip()[:300]) for p, u in (v.items() if isinstance(v, dict) else []) if p in PLATFORMS and str(u).strip()}
        elif k == "channel":
            v = channel_link(str(v).strip()[:300])
        elif k == "accounts":
            v = [str(x) for x in v][:20] if isinstance(v, list) else []
        elif k == "hook_text":
            v = clean_hook(v)
        elif k == "description_text":
            v = clean_description(v)
        elif k == "decide_mode":
            v = v if v in ("both", "either") else "both"
        elif k == "privacy":
            v = v if v in ("public", "unlisted", "private") else "public"
        elif k == "lang":
            from . import fetch_model
            v = v if fetch_model.known(v) else "en"
        elif k == "cam":
            from . import facecam
            v = facecam.clean(v)
        elif k in ("cam_auto", "cam_none"):
            v = bool(v)
        elif k == "cap_lang":
            from . import brain
            v = v if v in brain.CAP_LANGS else ""
        elif k == "quality":
            v = 1080 if str(v) == "1080" else 720
        elif k == "template":
            v = str(v)[:12]
            if v and not templates.get(v):
                raise ValueError("That style isn't there any more. Pick another one.")
        else:
            v = str(v).strip()[:300]
        out[k] = v
    return out


_mem: dict = {}   # user -> {creator id: creator}. The files stay the truth; this saves re-reading them on every page check.


def _mine() -> dict:
    u = ctx.uid()
    got = _mem.get(u)
    if got is None:
        got = {}
        for f in sorted(_root().glob("*/creator.json")):
            try:
                c = _fix({**DEFAULTS, **json.loads(f.read_text(encoding="utf-8"))})
                got[c.get("id") or f.parent.name] = c
            except Exception:  # noqa: BLE001
                pass
        with _lock:
            got = _mem.setdefault(u, got)
    return got


def forget(uid: str):
    """Files were changed from outside this module (old data moved in): read them again next time."""
    _mem.pop(uid, None)
    ctx.bump(uid)


def all_creators() -> list:
    return [copy.deepcopy(c) for c in list(_mine().values())]


def get(cid):
    if not cid or not re.fullmatch(r"[\w\-]{1,60}", str(cid)):
        return None
    c = _mine().get(str(cid))
    return copy.deepcopy(c) if c else None


def _write(c):
    with _lock:
        d = root(c["id"])
        for sub in ("videos", "live"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        tmp = d / "creator.json.tmp"
        tmp.write_text(json.dumps(c, indent=1), encoding="utf-8")
        tmp.replace(d / "creator.json")
        _mine()[c["id"]] = copy.deepcopy(c)
    ctx.bump()


def create(data: dict) -> dict:
    c = _fix({**DEFAULTS, "must_clip_v": 1, "post_credit": True, **_clean(data)})     # new: whatever was picked, Off included, stands
    if not c["name"]:
        raise ValueError("Give the creator a name.")
    slug = re.sub(r"[^a-z0-9]+", "-", c["name"].lower()).strip("-")[:40] or "creator"
    cid, n = slug, 2
    while root(cid).exists():
        cid, n = f"{slug}-{n}", n + 1
    c.update(id=cid, created=time.time())
    _write(c)
    log(cid, f"Workspace created for {c['name']}")
    return c


def update(cid, data: dict) -> dict:
    c = get(cid)
    if not c:
        raise KeyError(cid)
    new = _clean(data)
    if "channels" in new and "channel" not in new and c["channel"] not in new["channels"].values():
        c["channel"] = ""  # the recording channel was removed: fall back to another one
    if "channel" in new and new["channel"] and "channels" not in new:
        new["channels"] = {**c["channels"], platform_key(new["channel"]): new["channel"]}
    c.update(new)
    _fix(c)
    if c["min_len"] >= c["max_len"]:
        raise ValueError("Shortest clip must be shorter than longest clip.")
    _write(c)
    return c


def set_profiles(cid, profiles: dict, extra: dict = None):
    """Each channel's public profile and live state, written by profiles.refresh. `profile` is the recording
    channel's one, used for the creator's picture."""
    with _lock:
        c = get(cid)
        if not c:
            return
        before = json.dumps([c.get("profiles"), {k: c.get(k) for k in (extra or {})}], sort_keys=True, default=str)
        c["profiles"] = {k: v for k, v in profiles.items() if k in c["channels"]}
        main = platform_key(c["channel"]) if c["channel"] else ""
        c["profile"] = c["profiles"].get(main) or next(iter(c["profiles"].values()), {})
        c.update(extra or {})
        same = re.sub(r'"live_at": [\d.]+', "", before) == re.sub(
            r'"live_at": [\d.]+', "", json.dumps([c["profiles"], {k: c.get(k) for k in (extra or {})}], sort_keys=True, default=str))
        if same:       # only "checked just now" moved on: remember it, but there is nothing new to save or show
            _mine()[c["id"]] = copy.deepcopy(c)
            return
        _write(c)


def log(cid, msg: str):
    if not cid or ctx.uid_or_none() is None or not root(cid).exists():
        return
    path = root(cid) / "log.jsonl"
    with _lock:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "msg": msg}) + "\n")
        try:
            if path.stat().st_size > LOG_MAX_BYTES:         # a stream that runs for weeks must not grow this for ever
                keep = path.read_text(encoding="utf-8", errors="ignore").splitlines()[-LOG_KEEP_LINES:]
                path.write_text("\n".join(keep) + "\n", encoding="utf-8")
        except OSError:
            pass
    ctx.bump()


LOG_MAX_BYTES, LOG_KEEP_LINES, LOG_TAIL_BYTES = 1_000_000, 500, 64 * 1024


def read_log(cid, n=40) -> list:
    """The newest n lines, newest first. Only the end of the file is read: the page asks for this all the time."""
    f = root(cid) / "log.jsonl"
    try:
        size = f.stat().st_size
        with f.open("rb") as h:
            h.seek(max(0, size - LOG_TAIL_BYTES))
            raw = h.read()
    except OSError:
        return []
    lines = raw.decode("utf-8", errors="ignore").splitlines()
    if size > LOG_TAIL_BYTES:
        lines = lines[1:]                                   # the first one starts in the middle of a line
    out = []
    for x in reversed(lines[-n:]):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out
