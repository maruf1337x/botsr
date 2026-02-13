from __future__ import annotations

import asyncio
import io
import json
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, Any, List, Optional, Tuple
from html import escape as h
from urllib.parse import urlparse, urlunparse

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Message
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from telegram.request import HTTPXRequest
from telegram.error import TimedOut, NetworkError, RetryAfter, BadRequest


# =========================
# CONFIG
# =========================

TOKEN = "8200530667:AAH7ICMJVIm6Iw5TLtCXthSRGQwvpsNMMDE"  # rotate in BotFather for production
TZ = ZoneInfo("Asia/Dhaka")
DATA_FILE = "reminder_data.json"
ADMIN_HANDLE = "@Hey_Zane"

# modes
MODE_NONE = ""
MODE_ADD = "add"
MODE_TW_FIX = "tw_fix"  # expects: text OR .txt document after selecting URL Fixer tool

# reminders
REMIND_LEADS_MIN = [10, 1]     # 10m + 1m before
REMINDER_DELETE_MIN = 30       # reminder message auto delete after 30m

# tool outputs (messages + files auto delete)
URL_TOOL_DELETE_MIN = 30

# remove flow paging
RM_NAMES_PER_PAGE = 18
RM_TIMES_PER_PAGE = 18

TIME12_RE = re.compile(r"^(0?[1-9]|1[0-2]):[0-5][0-9]\s?(AM|PM)$", re.IGNORECASE)
LINK_RE = re.compile(r"^(https?://\S+|t\.me/\S+)$", re.IGNORECASE)

# =========================
# "100 Likes" groups
# =========================
LIKES_100_GROUPS = [
    ("X Dice", "https://t.me/c/3023789467/4331/96758"),
    ("Twitter Engagement", "https://t.me/c/2938902189/143756/195605"),
    ("Greedy Mindshare", "https://t.me/c/3441613007/4051"),
    ("Ape", "https://t.me/c/2571831957/382632/989282"),
    ("Infofi Creators", "https://t.me/c/2883984715/42952/169050"),
    ("Engage Orbit", "https://t.me/c/3445459351/55971/65969"),
    ("IBS 24/7 Cabal", "https://t.me/c/3542935313/4/36069"),
    ("Web3Crew", "https://t.me/c/3350162311/6906/30742"),
    ("Vip group X", "https://t.me/c/3590838977/3/2299"),
    ("InsightBlitz", "https://t.me/c/3256969863/27696/71335"),
]

# =========================
# SESSION LINKS (used for clickable list + reminder button)
# =========================
GROUP_LINKS: Dict[str, List[Dict[str, str]]] = {
    # new defaults
    "session yapper": [{"label": "Open group", "url": "https://t.me/c/2607430359/6356/125133"}],
    "kinway": [{"label": "Open group", "url": "https://t.me/c/3203540611/64/142407"}],
    "x dice": [{"label": "Open group", "url": "https://t.me/c/3023789467/1355/97780"}],
    "insightblitz": [{"label": "Open group", "url": "https://t.me/c/3256969863/3/71614"}],
    "alpha x": [{"label": "Open group", "url": "https://t.me/c/2721494085/8/84770"}],
    # Legendary Tribes link not provided (kept empty)

    # older sessions
    "xtrraction": [{"label": "Open group", "url": "https://t.me/c/3258317522/17298"}],
    "hyper liquid secret": [{"label": "Open group", "url": "https://t.me/Hyperliquitscret/5870"}],
    "x engagement & baki": [
        {"label": "Baki", "url": "https://t.me/c/2768791143/28"},
        {"label": "X Engagement", "url": "https://t.me/c/3303393664/3541/52586"},
    ],
    "twitter engagement": [{"label": "Open group", "url": "https://t.me/c/2938902189/5/188687"}],
    "onur": [{"label": "Open group", "url": "https://t.me/c/2852172588/14/92031"}],
}

NAME_ALIASES: Dict[str, str] = {
    # new defaults aliases
    "kinway": "kinway",
    "kin way": "kinway",
    "x dice mega": "x dice",
    "x dice": "x dice",
    "insightblitz jepo": "insightblitz",
    "insightblitz": "insightblitz",
    "session yapper": "session yapper",
    "alpha x": "alpha x",
    "legendary tribes": "legendary tribes",

    # older aliases
    "twitter": "twitter engagement",
    "twitter engagement": "twitter engagement",
    "xtrtraction": "xtrraction",
    "x engagement": "x engagement & baki",
    "baki": "x engagement & baki",
}

# =========================
# DEFAULT SCHEDULE (BDT)
# now includes: old defaults + new defaults (everything stays)
# =========================
DEFAULT_SCHEDULE: List[Dict[str, Any]] = [
    # --- OLD DEFAULTS (from your big schedule) ---
    {"time": "06:00", "name": "Xtrraction", "part": "morning", "link": ""},
    {"time": "08:00", "name": "Xtrraction", "part": "morning", "link": ""},
    {"time": "10:00", "name": "Xtrraction", "part": "morning", "link": ""},
    {"time": "11:00", "name": "Hyper Liquid Secret", "part": "morning", "link": ""},
    {"time": "11:30", "name": "X Engagement & Baki", "part": "morning", "link": ""},

    {"time": "12:00", "name": "Xtrraction", "part": "afternoon", "link": ""},
    {"time": "14:00", "name": "Twitter Engagement", "part": "afternoon", "link": ""},
    {"time": "14:00", "name": "Hyper Liquid Secret", "part": "afternoon", "link": ""},
    {"time": "14:00", "name": "Xtrraction", "part": "afternoon", "link": ""},
    {"time": "15:00", "name": "Onur", "part": "afternoon", "link": ""},
    {"time": "15:30", "name": "X Engagement & Baki", "part": "afternoon", "link": ""},
    {"time": "16:00", "name": "Xtrraction", "part": "afternoon", "link": ""},
    {"time": "17:00", "name": "Hyper Liquid Secret", "part": "afternoon", "link": ""},
    {"time": "18:00", "name": "Twitter Engagement", "part": "afternoon", "link": ""},
    {"time": "18:00", "name": "Xtrraction", "part": "afternoon", "link": ""},
    {"time": "19:30", "name": "X Engagement & Baki", "part": "night", "link": ""},
    {"time": "19:30", "name": "Onur", "part": "night", "link": ""},

    {"time": "20:00", "name": "Hyper Liquid Secret", "part": "night", "link": ""},
    {"time": "20:00", "name": "Xtrraction", "part": "night", "link": ""},
    {"time": "22:00", "name": "Twitter Engagement", "part": "night", "link": ""},
    {"time": "22:00", "name": "Xtrraction", "part": "night", "link": ""},
    {"time": "23:00", "name": "Hyper Liquid Secret", "part": "night", "link": ""},
    {"time": "00:00", "name": "X Engagement & Baki", "part": "night", "link": ""},
    {"time": "00:00", "name": "Onur", "part": "night", "link": ""},
    {"time": "00:00", "name": "Xtrraction", "part": "night", "link": ""},
    {"time": "02:00", "name": "Twitter Engagement", "part": "night", "link": ""},
    {"time": "02:00", "name": "Xtrraction", "part": "night", "link": ""},
    {"time": "04:00", "name": "Xtrraction", "part": "night", "link": ""},

    # --- NEW DEFAULTS (your latest added sessions) ---
    {"time": "11:00", "name": "KinWay", "part": "morning", "link": ""},
    {"time": "00:00", "name": "Session Yapper", "part": "night", "link": ""},
    {"time": "12:30", "name": "Alpha X", "part": "afternoon", "link": ""},
    {"time": "00:30", "name": "Legendary Tribes", "part": "night", "link": ""},
    {"time": "13:00", "name": "InsightBlitz Jepo", "part": "afternoon", "link": ""},
    {"time": "13:00", "name": "X Dice Mega", "part": "afternoon", "link": ""},
    {"time": "15:00", "name": "KinWay", "part": "afternoon", "link": ""},
    {"time": "16:00", "name": "InsightBlitz Jepo", "part": "afternoon", "link": ""},
    {"time": "17:00", "name": "Session Yapper", "part": "afternoon", "link": ""},
    {"time": "17:00", "name": "Legendary Tribes", "part": "afternoon", "link": ""},
    {"time": "17:30", "name": "Alpha X", "part": "afternoon", "link": ""},
    {"time": "18:00", "name": "X Dice Mega", "part": "afternoon", "link": ""},
    {"time": "19:00", "name": "InsightBlitz Jepo", "part": "night", "link": ""},
    {"time": "19:00", "name": "KinWay", "part": "night", "link": ""},
    {"time": "21:00", "name": "Session Yapper", "part": "night", "link": ""},
    {"time": "21:00", "name": "Legendary Tribes", "part": "night", "link": ""},
    {"time": "22:00", "name": "InsightBlitz Jepo", "part": "night", "link": ""},
    {"time": "22:30", "name": "Alpha X", "part": "night", "link": ""},
    {"time": "23:00", "name": "X Dice Mega", "part": "night", "link": ""},
    {"time": "00:00", "name": "KinWay", "part": "night", "link": ""},
    {"time": "01:00", "name": "Session Yapper", "part": "night", "link": ""},
    {"time": "01:00", "name": "Legendary Tribes", "part": "night", "link": ""},
]

users: Dict[int, Dict[str, Any]] = {}
sent: set[tuple] = set()  # (date_str, uid, time24, name, lead_min)


# =========================
# NETWORK SAFETY / RETRIES
# =========================

async def safe_api_call(coro_fn, *args, **kwargs):
    delay = 1
    for _ in range(6):
        try:
            return await coro_fn(*args, **kwargs)
        except RetryAfter as e:
            await asyncio.sleep(float(getattr(e, "retry_after", 2.0)))
        except (TimedOut, NetworkError):
            await asyncio.sleep(delay)
            delay = min(delay * 2, 10)
        except BadRequest as e:
            if "Message is not modified" in str(e):
                return None
            raise
    return None

async def safe_answer(q):
    try:
        await safe_api_call(q.answer)
    except BadRequest:
        return

async def safe_edit(q, **kwargs):
    try:
        return await safe_api_call(q.edit_message_text, **kwargs)
    except BadRequest as e:
        if "Query is too old" in str(e) or "query id is invalid" in str(e):
            return None
        raise

async def safe_send_text(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    *,
    parse_mode: Optional[str] = None,
    reply_markup=None,
    disable_web_page_preview: bool = True,
    auto_delete_min: Optional[int] = None,
) -> Optional[Message]:
    msg = await safe_api_call(
        context.bot.send_message,
        chat_id=chat_id,
        text=text,
        parse_mode=parse_mode,
        reply_markup=reply_markup,
        disable_web_page_preview=disable_web_page_preview,
    )
    if msg and auto_delete_min:
        schedule_autodelete(context, chat_id, msg.message_id, auto_delete_min)
    return msg

async def safe_send_doc(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    file_bytes: bytes,
    filename: str,
    caption: Optional[str] = None,
    auto_delete_min: Optional[int] = None,
) -> Optional[Message]:
    bio = io.BytesIO(file_bytes)
    bio.name = filename
    msg = await safe_api_call(
        context.bot.send_document,
        chat_id=chat_id,
        document=bio,
        caption=caption,
    )
    if msg and auto_delete_min:
        schedule_autodelete(context, chat_id, msg.message_id, auto_delete_min)
    return msg

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    print("ERROR:", context.error)


# =========================
# AUTO DELETE
# =========================

def schedule_autodelete(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_id: int, minutes: int):
    if context.job_queue is None:
        return
    context.job_queue.run_once(
        delete_message_job,
        when=timedelta(minutes=minutes),
        data={"chat_id": chat_id, "message_id": message_id},
        name=f"del:{chat_id}:{message_id}",
    )

async def delete_message_job(context: ContextTypes.DEFAULT_TYPE):
    data = context.job.data or {}
    chat_id = data.get("chat_id")
    message_id = data.get("message_id")
    if not chat_id or not message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
    except BadRequest:
        return
    except Exception:
        return


# =========================
# STORAGE
# =========================

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump({"users": users}, f, ensure_ascii=False, indent=2)

def load_data():
    global users
    if not os.path.exists(DATA_FILE):
        users = {}
        return
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        u = data.get("users", {}) or {}
        users = {int(k): v for k, v in u.items()}
    except Exception:
        users = {}

def ensure_user(uid: int):
    if uid not in users:
        users[uid] = {"enabled": False, "schedule": [dict(x) for x in DEFAULT_SCHEDULE], "mode": MODE_NONE}
        save_data()


# =========================
# TIME / SCHEDULE HELPERS
# =========================

def now_bdt() -> datetime:
    return datetime.now(TZ)

def time12_to_24(t12: str) -> str:
    dt = datetime.strptime(t12.strip().upper(), "%I:%M %p")
    return dt.strftime("%H:%M")

def time24_to_12(t24: str) -> str:
    dt = datetime.strptime(t24, "%H:%M")
    return dt.strftime("%I:%M %p")

def hm_to_dt(base: datetime, hm24: str) -> datetime:
    h_, m_ = map(int, hm24.split(":"))
    return base.replace(hour=h_, minute=m_, second=0, microsecond=0)

def normalize_link(link: str) -> str:
    link = (link or "").strip()
    if not link:
        return ""
    if link.lower().startswith("t.me/"):
        return "https://" + link
    return link

def canonical_name(name: str) -> str:
    key = (name or "").strip().lower()
    return NAME_ALIASES.get(key, key)

def sorted_schedule(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    return sorted(cfg["schedule"], key=lambda x: (int(x["time"][:2]), int(x["time"][3:]), x["name"].lower()))

def group_schedule(cfg: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    groups = {"morning": [], "afternoon": [], "night": []}
    for item in sorted_schedule(cfg):
        groups.get(item.get("part", "night"), groups["night"]).append(item)
    return groups

def get_links_for_item(item: Dict[str, Any]) -> List[Dict[str, str]]:
    custom = normalize_link(item.get("link", ""))
    if custom:
        return [{"label": "Open group", "url": custom}]
    return GROUP_LINKS.get(canonical_name(item.get("name", "")), [])

def join_buttons(item: Dict[str, Any]) -> Optional[InlineKeyboardMarkup]:
    links = get_links_for_item(item)
    if not links:
        return None
    rows = [[InlineKeyboardButton(l["label"], url=l["url"])] for l in links]
    return InlineKeyboardMarkup(rows)

def primary_link_for_item(item: Dict[str, Any]) -> str:
    links = get_links_for_item(item)
    return links[0]["url"] if links else ""

def parse_add_line(line: str) -> Optional[Dict[str, Any]]:
    parts = line.strip().split()
    if len(parts) < 3:
        return None

    t12 = " ".join(parts[:2])
    if not TIME12_RE.match(t12):
        return None

    link = ""
    if len(parts) >= 4 and LINK_RE.match(parts[-1]):
        link = normalize_link(parts[-1])
        name_parts = parts[2:-1]
    else:
        name_parts = parts[2:]

    name = " ".join(name_parts).strip()
    if not name:
        return None

    t24 = time12_to_24(t12)
    h_ = int(t24[:2])
    part = "morning" if 5 <= h_ < 12 else "afternoon" if 12 <= h_ < 19 else "night"
    return {"time": t24, "name": name, "part": part, "link": link}

def list_line_html(item: Dict[str, Any]) -> List[str]:
    when12 = time24_to_12(item["time"])
    name = item["name"]
    links = get_links_for_item(item)

    if not links:
        return [f"• <b>{h(when12)}</b> — {h(name)}"]

    lines: List[str] = []
    # show session name clickable for EACH link (so all are binded)
    for l in links:
        clickable = f'<a href="{h(l["url"])}">{h(name)}</a>'
        lines.append(f"• <b>{h(when12)}</b> — {clickable}")
    return lines


# =========================
# REMOVE FLOW (NAME -> TIMES)
# =========================

def build_name_index(cfg: Dict[str, Any]) -> List[Tuple[str, str]]:
    items = sorted_schedule(cfg)
    seen: Dict[str, str] = {}
    for it in items:
        key = canonical_name(it["name"])
        if key not in seen:
            seen[key] = it["name"]
    return [(seen[k], k) for k in sorted(seen.keys())]

def build_times_for_name(cfg: Dict[str, Any], canon_key: str) -> List[int]:
    items = sorted_schedule(cfg)
    return [i for i, it in enumerate(items) if canonical_name(it["name"]) == canon_key]

def kb_remove_names(context: ContextTypes.DEFAULT_TYPE, cfg: Dict[str, Any], page: int) -> InlineKeyboardMarkup:
    names = build_name_index(cfg)
    context.user_data["rm_names"] = names

    total = len(names)
    if total == 0:
        return InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="schedule")]])

    pages = (total + RM_NAMES_PER_PAGE - 1) // RM_NAMES_PER_PAGE
    page = max(0, min(page, pages - 1))
    start = page * RM_NAMES_PER_PAGE
    end = min(start + RM_NAMES_PER_PAGE, total)

    rows: List[List[InlineKeyboardButton]] = []
    for i in range(start, end):
        display, _canon = names[i]
        rows.append([InlineKeyboardButton(display, callback_data=f"rm_name:{i}")])

    if pages > 1:
        nav: List[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("Prev", callback_data=f"rm_names_page:{page-1}"))
        nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data="noop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton("Next", callback_data=f"rm_names_page:{page+1}"))
        rows.append(nav)

    rows.append([InlineKeyboardButton("Back", callback_data="schedule")])
    return InlineKeyboardMarkup(rows)

def kb_remove_times(context: ContextTypes.DEFAULT_TYPE, cfg: Dict[str, Any], canon_key: str, page: int) -> InlineKeyboardMarkup:
    items = sorted_schedule(cfg)
    idxs = build_times_for_name(cfg, canon_key)

    context.user_data["rm_items_sorted"] = items
    context.user_data["rm_times_idxs"] = idxs
    context.user_data["rm_selected_canon"] = canon_key

    total = len(idxs)
    if total == 0:
        return InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="rm_open")]])

    pages = (total + RM_TIMES_PER_PAGE - 1) // RM_TIMES_PER_PAGE
    page = max(0, min(page, pages - 1))
    start = page * RM_TIMES_PER_PAGE
    end = min(start + RM_TIMES_PER_PAGE, total)

    rows: List[List[InlineKeyboardButton]] = []
    for j in range(start, end):
        sorted_idx = idxs[j]
        it = items[sorted_idx]
        rows.append([InlineKeyboardButton(time24_to_12(it["time"]), callback_data=f"rm_time:{j}")])

    if pages > 1:
        nav: List[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("Prev", callback_data=f"rm_times_page:{page-1}"))
        nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data="noop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton("Next", callback_data=f"rm_times_page:{page+1}"))
        rows.append(nav)

    rows.append([InlineKeyboardButton("Back", callback_data="rm_open")])
    return InlineKeyboardMarkup(rows)


# =========================
# TWITTER/X URL FIXER TOOL
# =========================

TW_EXTRACT_RE = re.compile(
    r"(https?://[^\s]+|x\.com/[^\s]+|twitter\.com/[^\s]+|mobile\.twitter\.com/[^\s]+)",
    re.IGNORECASE,
)

def _strip_trailing_punct(u: str) -> str:
    while u and u[-1] in [")", "]", "}", ",", ".", ";", "!", "?", "\"", "'"]:
        u = u[:-1]
    return u

def normalize_twitter_url(raw: str) -> Optional[str]:
    u = _strip_trailing_punct(raw.strip())

    if u.lower().startswith(("x.com/", "twitter.com/", "mobile.twitter.com/")):
        u = "https://" + u
    if u.lower().startswith("http://"):
        u = "https://" + u[len("http://"):]

    try:
        p = urlparse(u)
    except Exception:
        return None

    host = (p.netloc or "").lower()
    if host in ("twitter.com", "mobile.twitter.com"):
        host = "x.com"
    if host != "x.com":
        return None

    path = re.sub(r"/+", "/", p.path or "")

    m = re.search(r"^/([^/]+)/status/(\d+)", path)
    if m:
        user, tid = m.group(1), m.group(2)
        clean_path = f"/{user}/status/{tid}"
    else:
        clean_path = path.rstrip("/")

    return urlunparse(("https", host, clean_path, "", "", ""))

def clean_twitter_urls_from_text(text: str) -> Tuple[List[str], int, int]:
    found = TW_EXTRACT_RE.findall(text or "")
    total_found = 0
    out: List[str] = []
    seen = set()
    dup = 0

    for raw in found:
        nu = normalize_twitter_url(raw)
        if not nu:
            continue
        total_found += 1
        k = nu.lower()
        if k in seen:
            dup += 1
            continue
        seen.add(k)
        out.append(nu)

    return out, dup, total_found

async def read_document_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> Optional[str]:
    doc = update.message.document if update.message else None
    if not doc:
        return None

    filename = (doc.file_name or "").lower()
    mime = (doc.mime_type or "").lower()
    if not (filename.endswith(".txt") or mime.startswith("text/")):
        return None

    tg_file = await context.bot.get_file(doc.file_id)

    data: Optional[bytes] = None
    try:
        data = await tg_file.download_as_bytearray()
    except Exception:
        try:
            buf = io.BytesIO()
            await tg_file.download_to_memory(out=buf)
            data = buf.getvalue()
        except Exception:
            return None

    try:
        return data.decode("utf-8", errors="replace")
    except Exception:
        return None

async def run_url_fix_and_respond(context: ContextTypes.DEFAULT_TYPE, uid: int, payload: str, source_label: str):
    urls, dup, total_found = clean_twitter_urls_from_text(payload)

    if not urls:
        await safe_send_text(
            context,
            chat_id=uid,
            text="No Twitter/X URLs found.",
            auto_delete_min=URL_TOOL_DELETE_MIN,
        )
        return

    content = "\n".join(urls) + "\n"
    caption = f"URL Fixer Result • Clean: {len(urls)} • Duplicates removed: {dup}"
    await safe_send_doc(
        context,
        chat_id=uid,
        file_bytes=content.encode("utf-8"),
        filename="twitter_urls_clean.txt",
        caption=caption,
        auto_delete_min=URL_TOOL_DELETE_MIN,
    )

    summary = (
        "<b>URL Fixer</b>\n"
        f"Source: <b>{h(source_label)}</b>\n"
        f"Detected URLs: <b>{total_found}</b>\n"
        f"Clean output: <b>{len(urls)}</b>\n"
        f"Duplicates removed: <b>{dup}</b>\n\n"
        "Output file: <code>twitter_urls_clean.txt</code>\n"
        "Note: tool messages auto-delete in 30 minutes."
    )
    await safe_send_text(
        context,
        chat_id=uid,
        text=summary,
        parse_mode=ParseMode.HTML,
        auto_delete_min=URL_TOOL_DELETE_MIN,
        disable_web_page_preview=True,
    )


# =========================
# UI
# =========================

def welcome_text(uid: int) -> str:
    cfg = users[uid]
    status = "ON" if cfg["enabled"] else "OFF"
    return (
        "<b>Session Reminder</b>\n"
        "Timezone: <b>Bangladesh (Asia/Dhaka)</b>\n\n"
        f"Status: <b>{status}</b>\n"
        "Notifications per session:\n"
        "• 10 minutes before\n"
        "• 1 minute before\n\n"
        "<b>Admin</b>: " + h(ADMIN_HANDLE)
    )

def kb_home(uid: int) -> InlineKeyboardMarkup:
    cfg = users[uid]
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"Toggle: {'ON' if cfg['enabled'] else 'OFF'}", callback_data="toggle"),
            InlineKeyboardButton("Schedule", callback_data="schedule"),
        ],
        [
            InlineKeyboardButton("Tools", callback_data="tools"),
            InlineKeyboardButton("Help", callback_data="help"),
        ],
    ])

def kb_schedule() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("List", callback_data="list"),
            InlineKeyboardButton("Add", callback_data="go_add"),
            InlineKeyboardButton("Remove", callback_data="rm_open"),
        ],
        [
            InlineKeyboardButton("Reset default", callback_data="reset_default"),
            InlineKeyboardButton("Clear all", callback_data="clear_all"),
        ],
        [InlineKeyboardButton("Back", callback_data="back_home")],
    ])

def kb_tools() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("URL Fixer (Twitter/X)", callback_data="tool_tw_fix")],
        [InlineKeyboardButton("100 Likes", callback_data="tool_100likes")],
        [InlineKeyboardButton("Back", callback_data="back_home")],
    ])

def kb_100likes() -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for name, url in LIKES_100_GROUPS:
        rows.append([InlineKeyboardButton(name, url=url)])
    rows.append([InlineKeyboardButton("Back", callback_data="tools")])
    return InlineKeyboardMarkup(rows)

def help_text() -> str:
    return (
        "<b>Help</b>\n\n"
        "<b>Reminders</b>\n"
        "Enable: Toggle → ON\n"
        "Each session sends two reminders: 10 minutes and 1 minute before.\n"
        "Reminder messages auto-delete after 30 minutes.\n\n"
        "<b>Schedule</b>\n"
        "Schedule → List / Add / Remove\n\n"
        "<b>Add format</b>\n"
        "<code>02:00 PM Session Name</code>\n"
        "Optional link:\n"
        "<code>02:00 PM Session Name https://t.me/yourgroup</code>\n\n"
        "<b>Tools</b>\n"
        "• URL Fixer: Tools → URL Fixer, then send a .txt file or paste text.\n"
        "• 100 Likes: opens your engagement groups.\n\n"
        "Tool messages auto-delete in 30 minutes."
    )


# =========================
# COMMANDS
# =========================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    uid = update.effective_user.id
    ensure_user(uid)
    users[uid]["mode"] = MODE_NONE
    save_data()

    await safe_send_text(
        context,
        chat_id=uid,
        text=welcome_text(uid),
        reply_markup=kb_home(uid),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )

async def cmd_urlfixc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    uid = update.effective_user.id
    ensure_user(uid)

    users[uid]["mode"] = MODE_TW_FIX
    save_data()

    await safe_send_text(
        context,
        chat_id=uid,
        text=(
            "<b>URL Fixer (Twitter/X)</b>\n"
            "Send a <b>.txt</b> file with URLs (recommended), or paste text.\n"
            "I will clean links, remove duplicates, and return a cleaned .txt file.\n\n"
            "Tool messages auto-delete in 30 minutes."
        ),
        parse_mode=ParseMode.HTML,
        auto_delete_min=URL_TOOL_DELETE_MIN,
        disable_web_page_preview=True,
    )


# =========================
# BUTTON HANDLER
# =========================

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await safe_answer(q)

    if q.message.chat.type != ChatType.PRIVATE:
        return

    uid = q.from_user.id
    ensure_user(uid)
    cfg = users[uid]
    data = q.data or ""

    if data == "noop":
        return

    if data == "back_home":
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text=welcome_text(uid),
            reply_markup=kb_home(uid),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "toggle":
        cfg["enabled"] = not cfg["enabled"]
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text=welcome_text(uid),
            reply_markup=kb_home(uid),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "schedule":
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text="<b>Schedule</b>\nChoose an action:",
            reply_markup=kb_schedule(),
            parse_mode=ParseMode.HTML,
        )
        return

    if data == "tools":
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text="<b>Tools</b>\nSelect a tool:",
            reply_markup=kb_tools(),
            parse_mode=ParseMode.HTML,
        )
        return

    if data == "tool_tw_fix":
        cfg["mode"] = MODE_TW_FIX
        save_data()
        await safe_edit(
            q,
            text=(
                "<b>URL Fixer (Twitter/X)</b>\n"
                "Send a <b>.txt</b> file with URLs (recommended), or paste text.\n\n"
                "Output:\n"
                "• cleaned links\n"
                "• duplicates removed\n"
                "• returned as a .txt file\n\n"
                "Tool messages auto-delete in 30 minutes."
            ),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="tools")]]),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "tool_100likes":
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text="<b>100 Likes Groups</b>\nTap a group to open:",
            reply_markup=kb_100likes(),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "help":
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(
            q,
            text=help_text(),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="back_home")]]),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "list":
        groups = group_schedule(cfg)

        def block(title: str, items: List[Dict[str, Any]]) -> str:
            if not items:
                return f"<b>{title}</b>\n• (none)\n"
            lines: List[str] = []
            for it in items:
                lines.extend(list_line_html(it))
            return f"<b>{title}</b>\n" + "\n".join(lines) + "\n"

        txt = (
            block("Morning", groups["morning"]) + "\n" +
            block("Afternoon", groups["afternoon"]) + "\n" +
            block("Night", groups["night"])
        )

        await safe_edit(
            q,
            text=txt,
            reply_markup=kb_schedule(),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    if data == "go_add":
        cfg["mode"] = MODE_ADD
        save_data()
        await safe_edit(
            q,
            text=(
                "<b>Add a session</b>\n"
                "Format:\n"
                "<code>02:00 PM Session Name</code>\n"
                "Optional link:\n"
                "<code>02:00 PM Session Name https://t.me/yourgroup</code>"
            ),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="schedule")]]),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    # ----- REMOVE FLOW -----
    if data == "rm_open":
        kb = kb_remove_names(context, cfg, page=0)
        await safe_edit(q, text="<b>Remove</b>\nSelect a session name:", reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    if data.startswith("rm_names_page:"):
        page = int(data.split(":", 1)[1])
        kb = kb_remove_names(context, cfg, page=page)
        await safe_edit(q, text="<b>Remove</b>\nSelect a session name:", reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    if data.startswith("rm_name:"):
        idx = int(data.split(":", 1)[1])
        names = context.user_data.get("rm_names") or []
        if not (0 <= idx < len(names)):
            await safe_edit(q, text="List expired. Open Remove again.", reply_markup=kb_schedule())
            return
        display, canon = names[idx]
        kb = kb_remove_times(context, cfg, canon_key=canon, page=0)
        await safe_edit(
            q,
            text=f"<b>Remove</b>\nSession: <b>{h(display)}</b>\nSelect a time to remove:",
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )
        return

    if data.startswith("rm_times_page:"):
        page = int(data.split(":", 1)[1])
        canon = context.user_data.get("rm_selected_canon", "")
        names = context.user_data.get("rm_names") or []
        display = next((d for d, c in names if c == canon), canon)
        kb = kb_remove_times(context, cfg, canon_key=canon, page=page)
        await safe_edit(
            q,
            text=f"<b>Remove</b>\nSession: <b>{h(display)}</b>\nSelect a time to remove:",
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )
        return

    if data.startswith("rm_time:"):
        pick = int(data.split(":", 1)[1])
        items_sorted: List[Dict[str, Any]] = context.user_data.get("rm_items_sorted") or []
        idxs: List[int] = context.user_data.get("rm_times_idxs") or []
        canon = context.user_data.get("rm_selected_canon", "")

        if not (0 <= pick < len(idxs)) or not items_sorted:
            await safe_edit(q, text="List expired. Open Remove again.", reply_markup=kb_schedule())
            return

        target = items_sorted[idxs[pick]]

        removed = False
        for i, it in enumerate(cfg["schedule"]):
            if (
                it.get("time") == target.get("time")
                and it.get("name") == target.get("name")
                and it.get("link", "") == target.get("link", "")
                and it.get("part") == target.get("part")
            ):
                cfg["schedule"].pop(i)
                removed = True
                break
        save_data()

        removed_label = f"{time24_to_12(target['time'])} — {target['name']}"
        if not removed:
            await safe_edit(q, text="Nothing removed (already changed). Open Remove again.", reply_markup=kb_schedule())
            return

        if len(build_times_for_name(cfg, canon)) == 0:
            kb = kb_remove_names(context, cfg, page=0)
            await safe_edit(
                q,
                text=f"Removed: <b>{h(removed_label)}</b>\n\nNo times left for this session.\nSelect another session name:",
                reply_markup=kb,
                parse_mode=ParseMode.HTML,
            )
            return

        names = context.user_data.get("rm_names") or []
        display = next((d for d, c in names if c == canon), canon)
        kb = kb_remove_times(context, cfg, canon_key=canon, page=0)
        await safe_edit(
            q,
            text=f"Removed: <b>{h(removed_label)}</b>\n\nSession: <b>{h(display)}</b>\nSelect another time to remove:",
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )
        return

    if data == "reset_default":
        cfg["schedule"] = [dict(x) for x in DEFAULT_SCHEDULE]
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(q, text="Default schedule restored (old + new).", reply_markup=kb_schedule())
        return

    if data == "clear_all":
        cfg["schedule"] = []
        cfg["enabled"] = False
        cfg["mode"] = MODE_NONE
        save_data()
        await safe_edit(q, text="All sessions cleared. Reminders are OFF.", reply_markup=kb_schedule())
        return


# =========================
# TEXT + DOCUMENT HANDLERS
# =========================

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    uid = update.effective_user.id
    ensure_user(uid)
    cfg = users[uid]
    msg = (update.message.text or "").strip()

    # URL Fixer tool (text input)
    if cfg.get("mode") == MODE_TW_FIX:
        cfg["mode"] = MODE_NONE
        save_data()
        await run_url_fix_and_respond(context, uid, msg, source_label="Text")
        schedule_autodelete(context, uid, update.message.message_id, URL_TOOL_DELETE_MIN)
        return

    # Add session mode
    if cfg.get("mode") == MODE_ADD:
        item = parse_add_line(msg)
        if not item:
            await safe_send_text(
                context,
                chat_id=uid,
                text=(
                    "Invalid format.\n"
                    "Example: 02:00 PM Session Name\n"
                    "With link: 02:00 PM Session Name https://t.me/yourgroup"
                ),
            )
            return

        cfg["schedule"].append(item)
        cfg["schedule"] = sorted_schedule(cfg)
        cfg["mode"] = MODE_NONE
        save_data()

        await safe_send_text(
            context,
            chat_id=uid,
            text=f"Added: {time24_to_12(item['time'])} — {item['name']}",
            reply_markup=kb_schedule(),
        )
        return

    await safe_send_text(context, chat_id=uid, text="Use /start to open the menu.")

async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    uid = update.effective_user.id
    ensure_user(uid)
    cfg = users[uid]

    if cfg.get("mode") != MODE_TW_FIX:
        await safe_send_text(context, chat_id=uid, text="Use Tools → URL Fixer first, then send your .txt file.")
        return

    text = await read_document_text(update, context)
    cfg["mode"] = MODE_NONE
    save_data()

    if text is None:
        await safe_send_text(
            context,
            chat_id=uid,
            text="Please send a valid .txt file (text/plain).",
            auto_delete_min=URL_TOOL_DELETE_MIN,
        )
        return

    source_name = update.message.document.file_name or "File"
    await run_url_fix_and_respond(context, uid, text, source_label=source_name)

    schedule_autodelete(context, uid, update.message.message_id, URL_TOOL_DELETE_MIN)


# =========================
# REMINDER ENGINE
# =========================

async def job_reminders(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now(TZ)

    for uid, cfg in list(users.items()):
        if not cfg.get("enabled"):
            continue

        schedule = cfg.get("schedule") or []
        if not schedule:
            continue

        for item in schedule:
            t24 = item["time"]
            name = item["name"]
            when12 = time24_to_12(t24)

            session_dt = hm_to_dt(now, t24)
            if session_dt < now - timedelta(hours=12):
                session_dt += timedelta(days=1)

            for lead in REMIND_LEADS_MIN:
                remind_dt = session_dt - timedelta(minutes=lead)
                key = (remind_dt.strftime("%Y-%m-%d"), uid, t24, name, lead)
                if key in sent:
                    continue

                if 0 <= (now - remind_dt).total_seconds() < 60:
                    left = "10 minutes remaining" if lead == 10 else "1 minute remaining"

                    plink = primary_link_for_item(item)
                    title = f'<a href="{h(plink)}">{h(name)}</a>' if plink else f"{h(name)}"

                    text = (
                        f"<b>{title}</b>\n"
                        f"Time: <b>{h(when12)}</b> (BDT)\n"
                        f"{h(left)}"
                    )

                    kb = join_buttons(item)

                    await safe_send_text(
                        context,
                        chat_id=uid,
                        text=text,
                        parse_mode=ParseMode.HTML,
                        reply_markup=kb,
                        auto_delete_min=REMINDER_DELETE_MIN,
                        disable_web_page_preview=True,
                    )

                    sent.add(key)
                    await asyncio.sleep(0.12)


# =========================
# MAIN
# =========================

def main():
    load_data()

    request = HTTPXRequest(
        connect_timeout=20,
        read_timeout=40,
        write_timeout=40,
        pool_timeout=40,
    )

    app = ApplicationBuilder().token(TOKEN).request(request).build()

    app.add_handler(CommandHandler(["start", "reminder"], cmd_start))
    app.add_handler(CommandHandler("urlfixc", cmd_urlfixc))  # optional shortcut
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.Document.ALL, on_document))  # for .txt uploads (URL Fixer)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(error_handler)

    if app.job_queue is None:
        raise RuntimeError('JobQueue missing. Install: pip install "python-telegram-bot[job-queue]==21.6"')

    app.job_queue.run_repeating(job_reminders, interval=20, first=5)
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
