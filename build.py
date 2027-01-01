#!/usr/bin/env python3
"""静态站生成器 (UE Digest · L1/L2/L3 强信息分级版):
  · 首页 index.html = 今日概览 (今日 UE 日报 + 今日每日精选，默认全收起 L1 速扫 + L2 按需展开 + L3 近期往期)
  · editions/*.html = 往期合刊; direction/*.html = 三个方向页; archive.html = 全部往期归档
  · UE 日报: 读取 data/issues/*.json, 生成 issues/index.html、issues/*.html、feed.xml
  · 每日精选: 读取 data/picks/*.json, 生成 picks/index.html、picks/YYYY-MM-DD.html、picks/feed.xml
  · 订阅源: feeds/index.html、feeds/feed.xml; 搜索: search.html、search-index.json、ids.json
仅依赖 Python 3 标准库。用法: python3 build.py
"""
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent
ISSUES_DIR = ROOT / "data" / "issues"
OUT_ISSUES = ROOT / "issues"
PICKS_DIR = ROOT / "data" / "picks"
OUT_PICKS = ROOT / "picks"
FEEDS_DIR = ROOT / "data" / "feeds"
FEEDS_STORE = FEEDS_DIR / "entries.json"
OUT_FEEDS = ROOT / "feeds"
OUT_EDITIONS = ROOT / "editions"
OUT_DIRS = ROOT / "direction"

CATEGORIES = ["效率", "工具", "前沿"]
TOPICS = ["渲染", "HLOD", "移动端"]
TZ = timezone(timedelta(hours=8))
REQUIRED_ITEM = ["title", "url", "source", "published", "ue_version", "summary", "try_points", "topics"]
REQUIRED_PICK = ["title", "url", "source", "published", "category", "summary", "why_useful"]
FEED_TOPICS_DEFAULT = ["图形渲染", "游戏开发", "AI 工具"]
WEEKDAYS = "一二三四五六日"
SEC_NAMES = {"ue": "UE 日报", "picks": "每日精选", "feeds": "订阅源"}
DIRECTIONS = [("rendering", "图形渲染"), ("game", "游戏开发"), ("ai", "AI 工具")]
DIR_NAMES = [n for _, n in DIRECTIONS]
DIR_SUB = {
    "图形渲染": "渲染管线、光照、HLOD、WebGPU 与图形技术",
    "游戏开发": "引擎架构、Web 游戏、性能与移动端实战",
    "AI 工具": "AI 编码代理、模型发布与工程效率工具",
}
LATEST = ""

CHEV_SVG = (
    '<svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M4 6l4 4 4-4"/></svg>'
)
BRAND_MARK = (
    '<svg class="brand-mark" viewBox="0 0 24 24" aria-hidden="true">'
    '<rect width="24" height="24" rx="6" fill="var(--accent)"/>'
    '<path d="M6.5 8h11M6.5 12h7.5M6.5 16h10" stroke="var(--accent-fg)" stroke-width="2" stroke-linecap="round"/>'
    '</svg>'
)
SUN_ICON = (
    '<svg class="icon-sun" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="10" cy="10" r="3.5"/>'
    '<path d="M10 2.5v1.8M10 15.7v1.8M2.5 10h1.8M15.7 10h1.8M4.7 4.7l1.3 1.3M14 14l1.3 1.3M15.3 4.7L14 6M6 14l-1.3 1.3"/></svg>'
)
MOON_ICON = (
    '<svg class="icon-moon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M16.5 12.2A6.8 6.8 0 0 1 7.8 3.5a6.8 6.8 0 1 0 8.7 8.7Z"/></svg>'
)

_SEC4_NAMES = ["解决什么问题", "应用场景", "技术要点", "怎么工作的"]
_SEC4_RE = re.compile(r"【(解决什么问题|应用场景|技术要点|怎么工作的)】")
_WEB_GAME_RE = re.compile(
    r"(webgpu|webgl|three\.js|babylon\.js|网页游戏|web\s*游戏|浏览器\s*3d|html5\s*canvas|foundplay|phaser|playcanvas|ocean-wasm)",
    re.I,
)
_BULLET_RE = re.compile(r"^(?:[-•*]\s+|\d+\.\s+|\d+[）)、]\s*)(.*)$")
_NOTE_RE = re.compile(r"^(注|说明)[：:]")
_KW = {
    "图形渲染": ["渲染", "着色", "光追", "光线追踪", "全局光照", "光照", "纹理", "材质", "网格", "高斯泼溅", "高斯", "图形",
                "render", "shader", "gpu$", "ray trac", "path trac", "nanite", "lumen", "hlod", "gaussian", "splat", "vulkan",
                "directx", "dx12$", "graphics", "raster", "lod$", "mesh", "texture", "lighting", "draw call", "post-process", "rtx"],
    "游戏开发": ["游戏", "引擎", "玩家", "关卡", "移动端", "手游", "主机", "game", "unity", "unreal", "godot", "ue5$", "gameplay",
                "steam", "engine", "mobile", "android", "ios$", "epic"],
    "AI 工具": ["ai$", "agent", "代理", "大模型", "模型", "提示词", "编码", "编程", "llm$", "claude", "gpt", "codex", "copilot",
               "cursor", "mcp$", "openai", "anthropic", "gemini", "prompt", "coding", "worktree", "machine learning", "hugging"],
}


def _kw_rx(words):
    parts = []
    for w in words:
        exact = w.endswith("$")
        w = w.rstrip("$")
        if re.fullmatch(r"[a-z0-9 \-]+", w):
            parts.append(r"(?<![a-z0-9])" + re.escape(w) + (r"(?![a-z0-9])" if exact else ""))
        else:
            parts.append(re.escape(w))
    return re.compile("|".join(parts))


_KW_RX = {n: _kw_rx(ws) for n, ws in _KW.items()}


def esc(s):
    return html.escape(str(s), quote=True)


def norm_url(u):
    """用于跨天去重的 URL 规范化: 小写 host、去 fragment/utm_*/末尾斜杠。"""
    p = urlsplit(u.strip())
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    path = p.path.rstrip("/") or "/"
    return f"{p.netloc.lower().removeprefix('www.')}{path}" + (("?" + urlencode(q)) if q else "")


def item_id(url):
    return hashlib.sha1(norm_url(url).encode()).hexdigest()[:12]


# ───────────── 数据校验与加载 (供 add_issue.py / add_pick.py 调用，保持接口稳定) ─────────────
def validate(data, name=""):
    errs = []
    d = data.get("date")
    if not isinstance(d, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        errs.append("date 必须是 YYYY-MM-DD")
    else:
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            errs.append("date 不是有效日期")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        errs.append("items 必须是非空数组")
        return errs
    for i, it in enumerate(items, 1):
        p = f"items[{i}]"
        if not isinstance(it, dict):
            errs.append(f"{p} 必须是对象")
            continue
        for k in REQUIRED_ITEM:
            if k not in it:
                errs.append(f"{p} 缺少字段 {k}")
        for k in ("title", "url", "source", "published", "ue_version", "summary"):
            if k in it and (not isinstance(it[k], str) or not it[k].strip()):
                errs.append(f"{p}.{k} 必须是非空字符串")
        if isinstance(it.get("url"), str) and not re.match(r"https?://", it["url"]):
            errs.append(f"{p}.url 必须以 http(s):// 开头")
        tp = it.get("try_points")
        if "try_points" in it and (not isinstance(tp, list) or not all(isinstance(x, str) for x in tp)):
            errs.append(f"{p}.try_points 必须是字符串数组")
        to = it.get("topics")
        if "topics" in it:
            if not isinstance(to, list) or not to:
                errs.append(f"{p}.topics 必须是非空数组")
            else:
                bad = [t for t in to if t not in TOPICS]
                if bad:
                    errs.append(f"{p}.topics 含非法值 {bad},可选 {TOPICS}")
    return errs


def load_issues():
    issues = []
    for f in sorted(ISSUES_DIR.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        errs = validate(data, f.name)
        if not errs and f.stem != data["date"]:
            errs.append(f"文件名 {f.name} 与 date {data['date']} 不一致")
        if errs:
            sys.exit(f"[错误] {f.name}:\n  - " + "\n  - ".join(errs))
        issues.append(data)
    issues.sort(key=lambda x: x["date"], reverse=True)
    return issues


def validate_picks(data):
    errs = []
    d = data.get("date")
    if not isinstance(d, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        errs.append("date 必须是 YYYY-MM-DD")
    else:
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            errs.append("date 不是有效日期")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        errs.append("items 必须是非空数组")
        return errs
    seen = {}
    for i, it in enumerate(items, 1):
        p = f"items[{i}]"
        if not isinstance(it, dict):
            errs.append(f"{p} 必须是对象")
            continue
        for k in REQUIRED_PICK:
            if k not in it:
                errs.append(f"{p} 缺少字段 {k}")
        for k in REQUIRED_PICK + ["try_it"]:
            if k in it and (not isinstance(it[k], str) or not it[k].strip()):
                errs.append(f"{p}.{k} 必须是非空字符串" + ("(try_it 可整体省略)" if k == "try_it" else ""))
        if isinstance(it.get("url"), str):
            if not re.match(r"https?://", it["url"]):
                errs.append(f"{p}.url 必须以 http(s):// 开头")
            else:
                n = norm_url(it["url"])
                if n in seen:
                    errs.append(f"{p}.url 与 items[{seen[n]}] 重复")
                seen[n] = i
        if "direction" in it and it["direction"] not in ("图形渲染", "游戏开发", "AI 工具"):
            errs.append(f"{p}.direction 非法值 {it['direction']!r},可选 图形渲染 / 游戏开发 / AI 工具(可省略,省略时自动判定)")
        if "category" in it and it["category"] not in CATEGORIES:
            errs.append(f"{p}.category 非法值 {it['category']!r},可选 {CATEGORIES}")
        extra = set(it) - set(REQUIRED_PICK) - {"try_it", "direction"}
        if extra:
            errs.append(f"{p} 含未知字段 {sorted(extra)}")
    return errs


def load_picks():
    days = []
    if PICKS_DIR.exists():
        for f in sorted(PICKS_DIR.glob("*.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            errs = validate_picks(data)
            if not errs and f.stem != data["date"]:
                errs.append(f"文件名 {f.name} 与 date {data['date']} 不一致")
            if errs:
                sys.exit(f"[错误] picks/{f.name}:\n  - " + "\n  - ".join(errs))
            days.append(data)
    days.sort(key=lambda x: x["date"], reverse=True)
    return days


def find_duplicates(data, days):
    seen = {}
    for day in days:
        if day["date"] == data.get("date"):
            continue
        for it in day["items"]:
            seen.setdefault(norm_url(it["url"]), day["date"])
    return [
        (it["title"], it["url"], seen[norm_url(it["url"])])
        for it in data["items"] if norm_url(it["url"]) in seen
    ]


def find_cross_duplicates(data, kind, own_dir, other_dir):
    """拒绝新增内容重复使用另一栏目的链接; UE 日报同时检查本栏目及同期内的重复。"""
    own_path = own_dir / f'{data["date"]}.json'
    previous = set()
    if own_path.exists():
        old = json.loads(own_path.read_text(encoding="utf-8"))
        previous = {norm_url(it["url"]) for it in old.get("items", []) if isinstance(it, dict) and isinstance(it.get("url"), str)}
    seen = {}
    sources = [(other_dir, "UE 日报" if kind == "picks" else "每日精选")]
    if kind == "issues":
        sources.insert(0, (own_dir, "UE 日报"))
    for directory, label in sources:
        if not directory.exists():
            continue
        for f in sorted(directory.glob("*.json")):
            if directory == own_dir and f == own_path:
                continue
            day = json.loads(f.read_text(encoding="utf-8"))
            for it in day.get("items", []):
                seen.setdefault(norm_url(it["url"]), f'{day["date"]} {label}')
    duplicates = []
    internal = set()
    for it in data["items"]:
        n = norm_url(it["url"])
        if kind == "issues" and n in internal:
            duplicates.append((it["title"], it["url"], "本期"))
        elif n in seen and n not in previous:
            duplicates.append((it["title"], it["url"], seen[n]))
        internal.add(n)
    return duplicates


def direction_of(it, kind):
    ex = it.get("direction")
    if ex in DIR_NAMES:
        return ex
    title = it.get("title", "").lower()
    body = " ".join([it.get("summary", ""), it.get("why_useful", ""), " ".join(it.get("try_points", [])), it.get("try_it", "")]).lower()
    score = {n: 3 * len(set(rx.findall(title))) + len(set(rx.findall(body))) for n, rx in _KW_RX.items()}
    if kind == "ue":
        score["游戏开发"] = 0
        tp = set(it.get("topics", []))
        if tp & {"渲染", "HLOD"}:
            score["图形渲染"] += 3
        else:
            score["游戏开发"] += 3
    elif kind == "picks":
        if it.get("category") in ("效率", "工具"):
            score["AI 工具"] += 1
    best = max(DIR_NAMES, key=lambda n: (score[n], -DIR_NAMES.index(n)))
    return best if score[best] > 0 else "AI 工具"


def feed_topics(cfg=None):
    try:
        fc = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))
        return [g["topic"] for g in fc["groups"]]
    except Exception:
        return FEED_TOPICS_DEFAULT


def zh_date(date):
    dt = datetime.strptime(date, "%Y-%m-%d")
    return f"{dt.year} 年 {dt.month} 月 {dt.day} 日 · 周{WEEKDAYS[dt.weekday()]}"


def short_weekday(date):
    return f"周{WEEKDAYS[datetime.strptime(date, '%Y-%m-%d').weekday()]}"


def short_source(src):
    s = re.sub(r"[（(][^）)]{3,}[）)]", "", str(src or "")).strip()
    return s or str(src or "")


def short_date(s):
    m = re.search(r"(\d{4})-(\d{2}-\d{2})", str(s or ""))
    return m.group(2) if m else str(s or "")[:10]


# ───────────── 结构化摘要解析 & 一句话核心提取 ─────────────
def inline_fmt(s):
    BT = chr(96)
    return re.sub(BT + "([^" + BT + "\n]+)" + BT, r"<code>\1</code>", esc(s))


def format_bullet(text):
    BT = chr(96)
    m = re.match(r"^([^。：:\n]{2,76})：(.*)$", text)
    if m and m.group(1).count(BT) % 2 == 0 and m.group(2).strip():
        return f"<strong>{inline_fmt(m.group(1))}</strong>：{inline_fmt(m.group(2).strip())}"
    return inline_fmt(text)


def parse_structured(summary):
    s = str(summary or "").strip()
    if not s:
        return {"structured": False, "parts": {}, "raw": [], "note": ""}
    if not any(f"【{k}】" in s for k in _SEC4_NAMES):
        paras = [p.strip() for p in re.split(r"\n\s*\n", s) if p.strip()]
        note = ""
        if len(paras) > 1 and _NOTE_RE.match(paras[-1]):
            note = paras.pop()
        return {"structured": False, "parts": {}, "raw": paras, "note": note}
    matches = list(_SEC4_RE.finditer(s))
    parts = {}
    order = []
    for idx, m in enumerate(matches):
        key = m.group(1)
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(s)
        parts[key] = s[m.end():end].strip()
        order.append(key)
    note = ""
    if order:
        last_k = order[-1]
        paras = [p.strip() for p in re.split(r"\n\s*\n", parts[last_k]) if p.strip()]
        if len(paras) > 1 and _NOTE_RE.match(paras[-1]):
            note = paras.pop()
            parts[last_k] = "\n\n".join(paras)
    return {"structured": True, "parts": parts, "raw": [], "note": note}


def extract_oneliner(summary, why=""):
    w = re.sub(r"【[^】]+】", "", str(why or "")).strip()
    if w:
        return re.sub(r"\s+", " ", w)
    parsed = parse_structured(summary)
    src = parsed["parts"].get("解决什么问题") if parsed["structured"] else str(summary or "")
    src = re.sub(r"\s+", " ", re.sub(r"【[^】]+】", "", src or "")).strip()
    if not src:
        return "(没有摘要，点击“原文”查看)"
    m = re.match(r"^(.{12,130}?[。！？])", src)
    if m:
        return m.group(1).strip()
    return (src[:118].rstrip("，、；,;: ") + "…") if len(src) > 120 else src


def build_detail_html(c):
    blocks = []
    meta_html = "".join(f"<span>{esc(lbl)}：<b>{esc(val)}</b></span>" for lbl, val in c["meta_pairs"] if val)
    if meta_html:
        blocks.append(f'<div class="detail-meta">{meta_html}</div>')

    parsed = parse_structured(c["summary"])
    if parsed["structured"]:
        ps = parsed["parts"]
        grid = []
        if ps.get("解决什么问题"):
            txt = inline_fmt(ps["解决什么问题"]).replace("\n", "<br>")
            grid.append(f'<div class="d-box"><div class="d-label">解决什么问题</div><p>{txt}</p></div>')
        if ps.get("应用场景"):
            txt = inline_fmt(ps["应用场景"]).replace("\n", "<br>")
            grid.append(f'<div class="d-box"><div class="d-label">应用场景</div><p>{txt}</p></div>')
        if grid:
            blocks.append(f'<div class="d-grid">{"".join(grid)}</div>')
        if ps.get("技术要点"):
            lines = [ln.strip() for ln in ps["技术要点"].splitlines() if ln.strip()]
            intros, bullets, in_list = [], [], False
            for ln in lines:
                bm = _BULLET_RE.match(ln)
                if bm:
                    in_list = True
                    bullets.append(bm.group(1).strip())
                elif in_list and bullets:
                    bullets[-1] += " " + ln
                else:
                    intros.append(ln)
            parts = ['<div class="d-block"><div class="d-block-title">技术要点</div>']
            for x in intros:
                parts.append(f'<p class="d-intro">{inline_fmt(x)}</p>')
            if bullets:
                parts.append('<ul class="d-list">' + "".join(f"<li>{format_bullet(b)}</li>" for b in bullets) + "</ul>")
            parts.append("</div>")
            blocks.append("".join(parts))
        if ps.get("怎么工作的"):
            wps = [x.strip() for x in re.split(r"\n\s*\n", ps["怎么工作的"]) if x.strip()]
            body = "".join(f'<p class="d-prose">{inline_fmt(x).replace(chr(10), "<br>")}</p>' for x in wps)
            blocks.append(f'<div class="d-block"><div class="d-block-title">怎么工作的</div>{body}</div>')
    elif parsed["raw"]:
        body = "".join(f'<p class="d-prose">{inline_fmt(x).replace(chr(10), "<br>")}</p>' for x in parsed["raw"])
        blocks.append(f'<div class="d-block">{body}</div>')
        if c.get("why"):
            blocks.append(f'<div class="d-try"><h4>为什么有用</h4><p>{inline_fmt(c["why"])}</p></div>')

    if c.get("try_it"):
        blocks.append(f'<div class="d-try"><h4>值得试</h4><p>{inline_fmt(c["try_it"])}</p></div>')
    if c.get("try_points"):
        lis = "".join(f"<li>{inline_fmt(t)}</li>" for t in c["try_points"])
        blocks.append(f'<div class="d-try"><h4>值得试的点</h4><ul>{lis}</ul></div>')
    if parsed["note"]:
        blocks.append(f'<div class="d-note">{inline_fmt(parsed["note"])}</div>')

    return "".join(blocks)


def is_web_game(title, source, topics):
    hay = " ".join([title or "", source or "", " ".join(topics or [])])
    return bool(_WEB_GAME_RE.search(hay))


def item_tags(sec, topics, direction, title, source):
    tags = []
    if sec == "ue":
        tags.append("ue-render")
    if "移动端" in topics:
        tags.append("mobile")
    if "HLOD" in topics:
        tags.append("hlod")
    if is_web_game(title, source, topics):
        tags.append("web-game")
    if direction == "图形渲染":
        tags.append("render")
    if direction == "游戏开发":
        tags.append("game")
    if direction == "AI 工具":
        tags.append("ai")
    return tags


def primary_tags_html(c, show_sec=False):
    tags = []
    if "HLOD" in c["topics"]:
        tags.append(("HLOD", "t-hlod"))
    elif "web-game" in c["tags"]:
        tags.append(("Web 游戏", "t-web"))
    elif c["sec"] == "ue":
        tags.append(("UE 渲染", "t-ue"))
    elif c["dir"] == "图形渲染":
        tags.append(("图形渲染", "t-render"))
    elif c["dir"] == "AI 工具":
        tags.append(("AI 工具", "t-ai"))
    else:
        tags.append((c["dir"], "t-game"))
    if "移动端" in c["topics"] and tags[0][0] != "移动端":
        tags.append(("移动端", "t-mob"))
    if show_sec:
        tags.append((SEC_NAMES.get(c["sec"], c["sec"]), "t-sec"))
    return "".join(f'<span class="tag {cls}">{esc(lbl)}</span>' for lbl, cls in tags)


# ───────────── 统一条目数据构造 ─────────────
def c_ue(it, date, seq):
    d = direction_of(it, "ue")
    tags = item_tags("ue", it["topics"], d, it["title"], it["source"])
    return dict(
        id=item_id(it["url"]), sec="ue", topics=it["topics"], tags=tags, dir=d,
        date=date, key=f"{date}|{99 - seq:02d}",
        title=it["title"], url=it["url"], source=it["source"], pub=it["published"],
        summary=it["summary"], why="", try_it="", try_points=it["try_points"],
        oneliner=extract_oneliner(it["summary"]),
        meta_pairs=[("来源", it["source"]), ("发布", it["published"]), ("适用版本", it["ue_version"]), ("收录", date)],
        plain_more=" ".join([it["ue_version"]] + it["try_points"]),
        seclabel="UE 日报", page=f"issues/{date}.html", comments=None,
    )


def c_pick(it, date, seq):
    d = direction_of(it, "picks")
    topics = [it["category"]]
    tags = item_tags("picks", topics, d, it["title"], it["source"])
    return dict(
        id=item_id(it["url"]), sec="picks", topics=topics, tags=tags, dir=d,
        date=date, key=f"{date}|{99 - seq:02d}",
        title=it["title"], url=it["url"], source=it["source"], pub=it["published"],
        summary=it["summary"], why=it["why_useful"], try_it=it.get("try_it", ""), try_points=[],
        oneliner=extract_oneliner(it["summary"], it["why_useful"]),
        meta_pairs=[("来源", it["source"]), ("发布", it["published"]), ("分类", it["category"]), ("方向", d), ("收录", date)],
        plain_more=it["why_useful"] + " " + it.get("try_it", ""),
        seclabel=f'每日精选 · {it["category"]}', page=f"picks/{date}.html", comments=None,
    )


def c_feed(e, ftopics):
    day = e["date"][:10]
    pub = e["date"][:16].replace("T", " ")
    d = e["topic"] if e["topic"] in DIR_NAMES else direction_of({"title": e["title"], "summary": e.get("summary", "")}, "feeds")
    tags = item_tags("feeds", [e["topic"]], d, e["title"], e["source"])
    return dict(
        id=item_id(e["link"]), sec="feeds", topics=[e["topic"]], tags=tags, dir=d,
        date=day, key=e["date"],
        title=e["title"], url=e["link"], source=e["source"], pub=pub,
        summary=e["summary"] or "", why="", try_it="", try_points=[],
        oneliner=extract_oneliner(e["summary"] or ""),
        meta_pairs=[("来源", e["source"]), ("发布", pub), ("主题", e["topic"])],
        plain_more="",
        seclabel=f'订阅源 · {e["source"]}', page="feeds/index.html", comments=e.get("comments"),
    )


def entry_row(c, prefix="", show_sec=False, show_year_date=False):
    search_blob = " ".join([
        c["title"], c["source"], c["summary"], " ".join(c["topics"]),
        c["dir"], c["date"], c.get("plain_more", ""),
    ]).lower()
    attrs = (
        f'id="a-{c["id"]}" data-id="{c["id"]}" data-sec="{c["sec"]}" '
        f'data-topics="{esc("|".join(c["topics"]))}" data-tags="{esc("|".join(c["tags"]))}" '
        f'data-dir="{esc(c["dir"])}" data-date="{c["date"]}" data-key="{esc(c["key"])}" '
        f'data-source="{esc(c["source"])}" data-text="{esc(search_blob)}"'
    )
    pub_disp = c["pub"][:10] if show_year_date else short_date(c["pub"] or c["date"])
    com_btn = f'<a class="btn sm orig" href="{esc(c["comments"])}" target="_blank" rel="noopener noreferrer">评论 ↗</a>' if c.get("comments") else ""
    perm = f'<a class="btn sm permalink" href="{prefix}{c["page"]}#a-{c["id"]}">所在期页</a>' if c.get("page") and c["sec"] != "feeds" else ""
    detail_html = build_detail_html(c)
    is_dup_lead = (not c.get("why")) and parse_structured(c["summary"])["structured"]
    cls = "item entry dup-lead" if is_dup_lead else "item entry"
    return (
        f'<article class="{cls}" {attrs}>'
        f'<div class="entry-row">'
          f'<div class="entry-main">'
            f'<div class="entry-meta">'
              f'<span class="unread-dot" aria-hidden="true"></span>'
              f'{primary_tags_html(c, show_sec=show_sec)}'
              f'<span class="meta-sep">·</span>'
              f'<span class="meta-src" title="{esc(c["source"])}">{esc(short_source(c["source"]))}</span>'
              f'<span class="meta-sep">·</span>'
              f'<span class="meta-date">{esc(pub_disp)}</span>'
            f'</div>'
            f'<h3 class="entry-title">{esc(c["title"])}</h3>'
            f'<p class="entry-oneliner">{esc(c["oneliner"])}</p>'
          f'</div>'
          f'<div class="entry-actions">'
            f'<button type="button" class="act-tog" aria-expanded="false"><span class="tog-lbl">展开详情</span>{CHEV_SVG}</button>'
            f'<a class="act-ext orig" href="{esc(c["url"])}" target="_blank" rel="noopener noreferrer">原文 ↗</a>'
            f'<button type="button" class="star" aria-pressed="false" aria-label="收藏" title="收藏 (s)">☆</button>'
          f'</div>'
        f'</div>'
        f'<div class="entry-detail-wrap"><div class="entry-detail-clip"><div class="entry-detail">'
          f'{detail_html}'
          f'<div class="detail-foot">'
            f'<a class="btn primary sm orig" href="{esc(c["url"])}" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>'
            f'{com_btn}{perm}'
            f'<button type="button" class="btn sm rd" aria-pressed="false">标记已读</button>'
            f'<span class="sp"></span>'
            f'<button type="button" class="btn ghost sm act-close" aria-expanded="true">收起详情 ⌃</button>'
          f'</div>'
        f'</div></div></div>'
        f'</article>'
    )


def filter_pills_html(items):
    defs = [
        ("all", "全部"),
        ("ue-render", "UE 渲染"),
        ("mobile", "移动端"),
        ("hlod", "HLOD"),
        ("web-game", "Web 游戏"),
        ("render", "图形渲染"),
        ("ai", "AI 工具"),
    ]
    pills = []
    for key, label in defs:
        cnt = len(items) if key == "all" else sum(1 for c in items if key in c["tags"])
        if key != "all" and cnt == 0:
            continue
        cls = "pill active" if key == "all" else "pill"
        pills.append(f'<button type="button" class="{cls}" data-tag="{key}">{esc(label)} <span class="cnt">{cnt}</span></button>')
    return (
        '<div class="filter-bar">'
        f'<div class="pills" id="pillf" role="group" aria-label="分类筛选">{"".join(pills)}</div>'
        '<div class="filter-right">'
          '<button type="button" id="toggle-all" class="btn sm" aria-expanded="false">全部展开</button>'
          '<button type="button" id="markall" class="btn ghost sm">全部已读</button>'
        '</div></div>'
    )


# ───────────── 页面外壳 (Unified Navigation & Chrome) ─────────────
def page(title, body, prefix, cfg, desc="", section="home", kind="list"):
    desc = desc or cfg.get("site_description", "")
    tabs = [
        ("home", "今日概览", f"{prefix}index.html", ""),
        ("ue", "UE 日报", f"{prefix}issues/index.html", '<span class="nav-badge" data-badge="ue" hidden></span>'),
        ("picks", "每日精选", f"{prefix}picks/index.html", '<span class="nav-badge" data-badge="picks" hidden></span>'),
        ("archive", "归档", f"{prefix}archive.html", ""),
        ("feeds", "订阅源", f"{prefix}feeds/index.html", '<span class="nav-badge" data-badge="feeds" hidden></span>'),
        ("search", "搜索", f"{prefix}search.html", '<span class="nav-badge star" data-badge="star" hidden></span>'),
    ]
    nav_html = "".join(
        f'<a href="{href}"{" class=\"cur\" aria-current=\"page\"" if key == section else ""}>{label}{badge}</a>'
        for key, label, href, badge in tabs
    )
    foot = (
        f'<div class="foot-row">'
          f'<span>UE Digest · 每日更新 · 图形渲染 / 游戏开发 / Web 游戏 / AI 工具</span>'
          f'<span class="flinks">RSS：<a href="{prefix}feed.xml">UE 日报</a><a href="{prefix}picks/feed.xml">每日精选</a><a href="{prefix}feeds/feed.xml">订阅源</a></span>'
        f'</div>'
        f'<div class="foot-row">'
          f'<span class="flinks">方向浏览：<a href="{prefix}direction/rendering.html">图形渲染</a>'
          f'<a href="{prefix}direction/game.html">游戏开发</a><a href="{prefix}direction/ai.html">AI 工具</a></span>'
          f'<span>j/k 移动 · e 展开 · o 原文 · s 收藏 · m 已读</span>'
        f'</div>'
    )
    return f"""<!DOCTYPE html>
<html lang="{esc(cfg['language'])}" data-theme="light" data-ui="hierarchy-v2">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="ui-version" content="hierarchy-v2">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="alternate" type="application/rss+xml" title="{esc(cfg["site_title"])}" href="{prefix}feed.xml">
<link rel="alternate" type="application/rss+xml" title="{esc(cfg.get("picks_title", "每日精选"))}" href="{prefix}picks/feed.xml">
<link rel="alternate" type="application/rss+xml" title="{esc(cfg.get("feeds_title", "订阅源"))}" href="{prefix}feeds/feed.xml">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27%3E%3Crect width=%2724%27 height=%2724%27 rx=%276%27 fill=%27%23145946%27/%3E%3Cpath d=%27M6.5 8h11M6.5 12h7.5M6.5 16h10%27 stroke=%27%23fff%27 stroke-width=%272%27 stroke-linecap=%27round%27/%3E%3C/svg%3E">
<link rel="stylesheet" href="{prefix}assets/style.css">
<script>try{{var t=localStorage.getItem('theme');if(t==='dark'||t==='light')document.documentElement.dataset.theme=t;}}catch(e){{}}</script>
</head>
<body data-root="{prefix}" data-kind="{kind}" data-section="{section}">
<header class="topbar">
  <div class="wrap topbar-in">
    <a class="brand" href="{prefix}index.html">{BRAND_MARK}<span class="brand-text"><strong>UE Digest</strong><span>每日信号</span></span></a>
    <nav class="nav" aria-label="主导航">{nav_html}</nav>
    <div class="topbar-r">
      <button id="theme" class="theme-btn" type="button" aria-label="切换明暗主题" title="切换明暗主题">{MOON_ICON}{SUN_ICON}</button>
    </div>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">{foot}</footer>
<div id="toast" class="toast" role="status" aria-live="polite" hidden></div>
<script src="{prefix}assets/app.js"></script>
</body>
</html>
"""


def data_row():
    return (
        '<div class="row">'
        '<button type="button" id="export" class="btn sm">导出已读与收藏</button>'
        '<button type="button" id="import" class="btn sm">合并导入</button>'
        '<button type="button" id="importreplace" class="btn sm">覆盖导入</button>'
        '<input type="file" id="file" accept="application/json,.json" hidden>'
        '</div>'
    )


def data_panel():
    return (
        f'<details class="adv datapanel"><summary>阅读数据备份：导出 / 导入已读与收藏</summary>'
        f'<div class="advbody">{data_row()}</div></details>'
    )


def tools_html(*, kind, topics=(), sec_filter=False, sources=(), placeholder="搜索关键词：标题、摘要、命令、版本…", topic_groups=None):
    counter = (
        '<span id="counter" class="counter">未读 <b id="unread">0</b> / 共 <b id="total">0</b></span>'
        '<span class="sp"></span>'
        '<button type="button" id="toggle-all" class="btn sm" aria-expanded="false">全部展开</button>'
        '<button type="button" id="markall" class="btn ghost sm">全部已读</button>'
    )
    if kind == "day":
        return f'<div class="filter-bar"><div class="head-meta" style="margin:0"><span id="counter" class="counter">未读 <b id="unread">0</b> / 共 <b id="total">0</b></span></div><div class="filter-right"><button type="button" id="toggle-all" class="btn sm" aria-expanded="false">全部展开</button><button type="button" id="markall" class="btn ghost sm">全部已读</button></div></div>'
    topic_btns = ""
    if topic_groups:
        for label, ts in topic_groups:
            topic_btns += f'<span class="glabel">{esc(label)}</span>' + "".join(
                f'<button type="button" class="f" data-topic="{esc(t)}">{esc(t)}</button>' for t in ts
            )
    else:
        topic_btns = "".join(f'<button type="button" class="f" data-topic="{esc(t)}">{esc(t)}</button>' for t in topics)
    sec_btns = ""
    if sec_filter:
        sec_btns = (
            '<div class="filters" id="secf" role="group" aria-label="栏目筛选">'
            '<button type="button" class="f active" data-sec="">全部栏目</button>'
            + "".join(f'<button type="button" class="f" data-sec="{k}">{v}</button>' for k, v in SEC_NAMES.items())
            + "</div>"
        )
    dir_btns = (
        '<div class="filters" id="dirf" role="group" aria-label="方向筛选">'
        '<button type="button" class="f active" data-dir="">全部方向</button>'
        + "".join(f'<button type="button" class="f" data-dir="{n}">{n}</button>' for n in DIR_NAMES)
        + "</div>"
    )
    src_sel = ""
    if sources:
        src_sel = (
            '<label>来源 <select id="src"><option value="">全部来源</option>'
            + "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in sources)
            + "</select></label>"
        )
    return (
        '<div class="tools-panel" id="tools">'
        f'<div class="search-row"><input id="q" type="search" placeholder="{esc(placeholder)}" aria-label="搜索"></div>'
        '<div class="filters-stack">'
        f'{sec_btns}{dir_btns}'
        f'<div class="filters" id="topicf" role="group" aria-label="主题筛选"><button type="button" class="f active" data-topic="">全部主题</button>{topic_btns}</div>'
        '<div class="filters" id="statusf" role="group" aria-label="状态筛选"><button type="button" class="f active" data-st="">全部</button>'
        '<button type="button" class="f" data-st="unread">只看未读</button><button type="button" class="f" data-st="star">★ 已收藏</button></div>'
        '</div>'
        f'<div class="tools-bar">{counter}</div>'
        '<details class="adv"><summary>日期、排序与数据备份</summary><div class="advbody">'
        '<div class="row"><label>起始日期 <input type="date" id="from"></label><label>截止日期 <input type="date" id="to"></label>'
        f'<label>排序 <select id="sort"><option value="new">最新优先</option><option value="old">最早优先</option></select></label>{src_sel}'
        '<button type="button" id="resetf" class="btn sm">清除筛选</button></div>'
        f'{data_row()}</div></details>'
        '<p id="status" class="status-line" aria-live="polite"></p>'
        '</div>'
    )


def history_row_html(e, prefix=""):
    preview_titles = [c["title"] for c in e["items"][:3]]
    preview = " · ".join(t[:52] + ("…" if len(t) > 52 else "") for t in preview_titles)
    counts = []
    if e["n_ue"]:
        counts.append(f'<a class="count-chip" href="{prefix}issues/{e["date"]}.html">日报 {e["n_ue"]}</a>')
    if e["n_picks"]:
        counts.append(f'<a class="count-chip" href="{prefix}picks/{e["date"]}.html">精选 {e["n_picks"]}</a>')
    return (
        f'<li class="hist-row">'
        f'<a class="hist-date" href="{prefix}editions/{e["date"]}.html">{e["date"]}<span>{short_weekday(e["date"])}</span></a>'
        f'<div class="hist-counts">{"".join(counts)}</div>'
        f'<a class="hist-preview" href="{prefix}editions/{e["date"]}.html" title="{esc(" / ".join(c["title"] for c in e["items"]))}">{esc(preview)}</a>'
        f'<a class="hist-arrow" href="{prefix}editions/{e["date"]}.html" aria-label="打开 {e["date"]}">›</a>'
        f'</li>'
    )


# ───────────── 首页 / 合刊页 (L1 → L2 → L3) ─────────────
def build_editions_data(issues, days):
    picks_by = {d["date"]: d["items"] for d in days}
    ue_by = {i["date"]: i["items"] for i in issues}
    eds = {}
    for date in sorted(set(picks_by) | set(ue_by), reverse=True):
        ue_cards = [c_ue(it, date, n) for n, it in enumerate(ue_by.get(date, []))]
        pick_cards = [c_pick(it, date, n) for n, it in enumerate(picks_by.get(date, []))]
        items = ue_cards + pick_cards
        eds[date] = dict(date=date, ue=ue_cards, picks=pick_cards, items=items, n_ue=len(ue_cards), n_picks=len(pick_cards))
    return eds


def overview_page(ed, ordered, idx, cfg, is_home):
    prefix = "" if is_home else "../"
    date = ed["date"]
    total = len(ed["items"])
    eyebrow = f'<div class="eyebrow-date"><span class="dot" aria-hidden="true"></span><span>{zh_date(date)}</span></div>'
    title_text = "今日概览" if is_home else f"{date} 合订概览"
    stat_parts = []
    if ed["n_ue"]:
        stat_parts.append(f'<span>UE 日报 <b>{ed["n_ue"]}</b> 条</span>')
    if ed["n_picks"]:
        stat_parts.append(f'<span>每日精选 <b>{ed["n_picks"]}</b> 条</span>')
    stat_parts.append(f'<span id="counter">未读 <b id="unread" class="accent-num">{total}</b> / <b id="total">{total}</b></span>')
    sep = '<span class="sep">·</span>'
    head = (
        f'<header class="page-head">'
        f'<div class="head-top"><div>{eyebrow}<h1 class="page-title">{title_text}</h1>'
        f'<p class="head-meta">{sep.join(stat_parts)}</p></div></div>'
        f'</header>'
    )
    filters = filter_pills_html(ed["items"])

    sections = []
    if ed["ue"]:
        ue_rows = "".join(entry_row(c, prefix=prefix) for c in ed["ue"])
        sections.append(
            f'<section class="digest-section" data-filterable="1">'
            f'<div class="sec-head">'
              f'<div class="sec-title-wrap"><h2 class="sec-title">{"今日 UE 渲染日报" if is_home else "UE 渲染日报"}</h2>'
              f'<span class="sec-count">{ed["n_ue"]} 条</span></div>'
              f'<a class="sec-link" href="{prefix}issues/{date}.html">独立期页 ›</a>'
            f'</div>'
            f'<div class="entry-group">{ue_rows}</div>'
            f'</section>'
        )
    if ed["picks"]:
        pk_rows = "".join(entry_row(c, prefix=prefix) for c in ed["picks"])
        sections.append(
            f'<section class="digest-section" data-filterable="1">'
            f'<div class="sec-head">'
              f'<div class="sec-title-wrap"><h2 class="sec-title">{"今日每日精选" if is_home else "每日精选"}</h2>'
              f'<span class="sec-count">{ed["n_picks"]} 条</span></div>'
              f'<a class="sec-link" href="{prefix}picks/{date}.html">独立期页 ›</a>'
            f'</div>'
            f'<div class="entry-group">{pk_rows}</div>'
            f'</section>'
        )

    empty_filter = '<p id="filter-empty" class="empty" hidden>当前筛选标签下没有条目。</p>'

    extra = ""
    if is_home and len(ordered) > 1:
        recent = ordered[1:11]
        rows = "".join(history_row_html(e, prefix=prefix) for e in recent)
        extra = (
            f'<section class="history-section">'
            f'<div class="sec-head">'
              f'<div class="sec-title-wrap"><h2 class="sec-title">近期往期</h2>'
              f'<span class="sec-count">共 {len(ordered)} 期</span></div>'
              f'<a class="sec-link" href="{prefix}archive.html">全部归档 ›</a>'
            f'</div>'
            f'<ul class="hist-list">{rows}</ul>'
            f'<div class="hist-more">'
              f'<span>点击任意条目行可展开完整技术要点与工作原理</span>'
              f'<a href="{prefix}archive.html">查看全部 {len(ordered)} 期归档 →</a>'
            f'</div>'
            f'</section>'
        )
    elif not is_home:
        older = ordered[idx + 1] if idx + 1 < len(ordered) else None
        newer = ordered[idx - 1] if idx > 0 else None
        extra = (
            '<nav class="pager">'
            + (f'<a href="{older["date"]}.html">← 上一期 {older["date"]}</a>' if older else "<span></span>")
            + (f'<a href="{newer["date"]}.html">下一期 {newer["date"]} →</a>' if newer else "<span></span>")
            + "</nav>"
        )

    body = head + filters + "".join(sections) + empty_filter + extra + data_panel()
    page_title = f'UE Digest · {date}' if is_home else f'{date} 合订版 · UE Digest'
    desc = f"{date}：" + "、".join(c["title"] for c in ed["items"][:3])
    return page(page_title, body, prefix, cfg, desc=desc, section="home" if is_home else "archive", kind="overview")


def build_editions(eds, cfg):
    ordered = [eds[d] for d in sorted(eds, reverse=True)]
    OUT_EDITIONS.mkdir(exist_ok=True)
    keep = {f"{e['date']}.html" for e in ordered}
    for old in OUT_EDITIONS.glob("*.html"):
        if old.name not in keep:
            old.unlink()
    for i, e in enumerate(ordered):
        (OUT_EDITIONS / f'{e["date"]}.html').write_text(overview_page(e, ordered, i, cfg, False), encoding="utf-8")
    if ordered:
        (ROOT / "index.html").write_text(overview_page(ordered[0], ordered, 0, cfg, True), encoding="utf-8")
    print(f"已生成: 首页(最新一期) + {len(ordered)} 个往期页 → index.html, editions/*.html")
    return ordered


# ───────────── 方向页 ─────────────
def build_directions(ordered, entries, cfg):
    OUT_DIRS.mkdir(exist_ok=True)
    ft = feed_topics(cfg)
    fcs = [c_feed(e, ft) for e in entries]
    for slug, name in DIRECTIONS:
        items = [c for e in ordered for c in e["items"] if c["dir"] == name][:30]
        feeds = [c for c in fcs if c["dir"] == name][:12]
        head = (
            f'<header class="page-head compact">'
            f'<p class="crumb"><a href="../index.html">← 返回今日概览</a></p>'
            f'<h1 class="page-title">{esc(name)}</h1>'
            f'<p class="head-lead">{esc(DIR_SUB[name])}</p>'
            f'<p class="head-meta"><span>精选 <b>{len(items)}</b> 条</span>'
            + (f'<span class="sep">·</span><span>订阅源 <b>{len(feeds)}</b> 条</span>' if feeds else "")
            + f'<span class="sep">·</span><span id="counter">未读 <b id="unread" class="accent-num">0</b> / <b id="total">{len(items) + len(feeds)}</b></span></p>'
            f'</header>'
        )
        bar = (
            '<div class="filter-bar"><div class="pills">'
            f'<a class="btn sm" href="../search.html?dir={name}">在全站搜索「{name}」</a>'
            '</div><div class="filter-right">'
            '<button type="button" id="toggle-all" class="btn sm" aria-expanded="false">全部展开</button>'
            '<button type="button" id="markall" class="btn ghost sm">全部已读</button>'
            '</div></div>'
        )
        parts = []
        if items:
            rows = "".join(entry_row(c, prefix="../", show_sec=True, show_year_date=True) for c in items)
            parts.append(
                f'<section class="digest-section"><div class="sec-head">'
                f'<div class="sec-title-wrap"><h2 class="sec-title">近期精选条目</h2><span class="sec-count">{len(items)} 条</span></div></div>'
                f'<div class="entry-group">{rows}</div></section>'
            )
        if feeds:
            frows = "".join(entry_row(c, prefix="../", show_sec=True, show_year_date=True) for c in feeds)
            parts.append(
                f'<section class="digest-section"><div class="sec-head">'
                f'<div class="sec-title-wrap"><h2 class="sec-title">订阅源动态</h2><span class="sec-count">{len(feeds)} 条</span></div>'
                f'<a class="sec-link" href="../feeds/index.html?topic={name}">查看全部 ›</a></div>'
                f'<div class="entry-group">{frows}</div></section>'
            )
        if not parts:
            parts.append(f'<p class="empty">近期还没有「{esc(name)}」方向的条目。</p>')
        body = head + bar + "".join(parts) + data_panel()
        (OUT_DIRS / f"{slug}.html").write_text(
            page(f"{name} · UE Digest", body, "../", cfg, desc=DIR_SUB[name], section="home", kind="overview"),
            encoding="utf-8",
        )
    print(f"已生成: 方向页 {len(DIRECTIONS)} 个 → direction/*.html")


# ───────────── 归档总览页 ─────────────
def build_archive(ordered, cfg):
    rows = "".join(history_row_html(e, prefix="") for e in ordered)
    body = (
        f'<header class="page-head compact">'
        f'<h1 class="page-title">全部往期</h1>'
        f'<p class="head-lead">共 {len(ordered)} 期。每行汇总当天 UE 日报与每日精选条目数，点击进入合订页速扫。</p>'
        f'</header>'
        '<div class="arch-toolbar">'
          '<a class="btn primary" href="issues/index.html">UE 日报列表</a>'
          '<a class="btn" href="picks/index.html">每日精选列表</a>'
          '<a class="btn" href="feeds/index.html">订阅源</a>'
          '<a class="btn" href="search.html">全站搜索 / 收藏</a>'
        '</div>'
        f'<ul class="hist-list">{rows}</ul>'
        f'{data_panel()}'
    )
    (ROOT / "archive.html").write_text(
        page("全部往期 · UE Digest", body, "", cfg, section="archive", kind="list"),
        encoding="utf-8",
    )
    print("已生成: archive.html")


# ───────────── UE 日报 / 每日精选 归档与单期页 ─────────────
def grouped_section(date, cards, heading_html, count):
    return (
        f'<section class="digest-section" data-date="{date}">'
        f'<div class="sec-head"><div class="sec-title-wrap"><h2 class="sec-title">{heading_html}</h2>'
        f'<span class="sec-count">{count} 条</span></div></div>'
        f'<div class="entry-group">{"".join(cards)}</div>'
        f'</section>'
    )


def build_index(issues, cfg):
    total = sum(len(i["items"]) for i in issues)
    secs = [
        grouped_section(
            iss["date"],
            [entry_row(c_ue(it, iss["date"], n), prefix="../") for n, it in enumerate(iss["items"])],
            f'<a href="{iss["date"]}.html">{iss["date"]} {short_weekday(iss["date"])}</a>',
            len(iss["items"]),
        )
        for iss in issues
    ]
    body = (
        f'<header class="page-head compact">'
        f'<h1 class="page-title">{esc(cfg["site_title"])}</h1>'
        f'<p class="head-lead">{esc(cfg["site_description"])}。共 {len(issues)} 期 / {total} 条，默认收起速扫，点击展开详情。</p>'
        f'</header>'
        + tools_html(kind="list", topics=TOPICS, placeholder="搜索关键词：标题、摘要、命令、版本…")
        + f'<div id="list">{"".join(secs)}</div><p id="empty" class="empty" hidden>没有匹配的内容。</p>'
    )
    return page(f'{cfg["site_title"]} · UE Digest', body, "../", cfg, section="ue", kind="list")


def build_issue(iss, idx, issues, cfg):
    older = issues[idx + 1] if idx + 1 < len(issues) else None
    newer = issues[idx - 1] if idx > 0 else None
    nav = (
        '<nav class="pager">'
        + (f'<a href="{older["date"]}.html">← 上一期 {older["date"]}</a>' if older else "<span></span>")
        + (f'<a href="{newer["date"]}.html">下一期 {newer["date"]} →</a>' if newer else "<span></span>")
        + "</nav>"
    )
    cards = "".join(entry_row(c_ue(it, iss["date"], n), prefix="../") for n, it in enumerate(iss["items"]))
    body = (
        f'<header class="page-head compact">'
        f'<p class="crumb"><a href="index.html">← 全部 UE 日报</a><span>·</span><a href="../editions/{iss["date"]}.html">本日合订页</a></p>'
        f'<h1 class="page-title">UE 日报 · {iss["date"]}</h1>'
        f'<p class="head-meta"><span>{zh_date(iss["date"])}</span><span class="sep">·</span><span>本期 <b>{len(iss["items"])}</b> 条</span></p>'
        f'</header>'
        + tools_html(kind="day")
        + f'<section class="digest-section" id="list"><div class="entry-group">{cards}</div></section>'
        + nav + data_panel()
    )
    return page(f'UE 日报 {iss["date"]} · UE Digest', body, "../", cfg, section="ue", kind="day")


def build_picks_index(days, cfg):
    total = sum(len(d["items"]) for d in days)
    secs = [
        grouped_section(
            d["date"],
            [entry_row(c_pick(it, d["date"], n), prefix="../") for n, it in enumerate(d["items"])],
            f'<a href="{d["date"]}.html">{d["date"]} {short_weekday(d["date"])}</a>',
            len(d["items"]),
        )
        for d in days
    ]
    body = (
        f'<header class="page-head compact">'
        f'<h1 class="page-title">{esc(cfg.get("picks_title", "每日精选"))}</h1>'
        f'<p class="head-lead">{esc(cfg.get("picks_description", ""))}。共 {len(days)} 天 / {total} 条，默认收起速扫。</p>'
        f'</header>'
        + tools_html(kind="list", topics=CATEGORIES, placeholder="搜索关键词：标题、摘要、来源…")
        + f'<div id="list">{"".join(secs)}</div><p id="empty" class="empty" hidden>没有匹配的内容。</p>'
    )
    return page(f'{cfg.get("picks_title", "每日精选")} · UE Digest', body, "../", cfg, section="picks", kind="list")


def build_pick_day(d, idx, days, cfg):
    older = days[idx + 1] if idx + 1 < len(days) else None
    newer = days[idx - 1] if idx > 0 else None
    nav = (
        '<nav class="pager">'
        + (f'<a href="{older["date"]}.html">← 前一天 {older["date"]}</a>' if older else "<span></span>")
        + (f'<a href="{newer["date"]}.html">后一天 {newer["date"]} →</a>' if newer else "<span></span>")
        + "</nav>"
    )
    cards = "".join(entry_row(c_pick(it, d["date"], n), prefix="../") for n, it in enumerate(d["items"]))
    body = (
        f'<header class="page-head compact">'
        f'<p class="crumb"><a href="index.html">← 全部精选</a><span>·</span><a href="../editions/{d["date"]}.html">本日合订页</a></p>'
        f'<h1 class="page-title">每日精选 · {d["date"]}</h1>'
        f'<p class="head-meta"><span>{zh_date(d["date"])}</span><span class="sep">·</span><span>今日 <b>{len(d["items"])}</b> 条</span></p>'
        f'</header>'
        + tools_html(kind="day")
        + f'<section class="digest-section" id="list"><div class="entry-group">{cards}</div></section>'
        + nav + data_panel()
    )
    return page(f'每日精选 {d["date"]} · UE Digest', body, "../", cfg, section="picks", kind="day")


# ───────────── 订阅源 ─────────────
def load_feed_store():
    if FEEDS_STORE.exists():
        return json.loads(FEEDS_STORE.read_text(encoding="utf-8"))
    return {"updated": None, "status": {}, "entries": []}


def clean_entries(store):
    out = []
    for e in store.get("entries", []):
        if all(isinstance(e.get(k), str) and e[k] for k in ("title", "link", "date", "source", "topic")) and re.match(r"https?://", e["link"]):
            e = dict(e)
            e["summary"] = e.get("summary") or ""
            out.append(e)
    out.sort(key=lambda e: e["date"], reverse=True)
    return out


def build_feeds_page(store, entries, cfg):
    ft = feed_topics(cfg)
    days = {}
    for e in entries:
        days.setdefault(e["date"][:10], []).append(e)
    secs = [
        grouped_section(
            d,
            [entry_row(c_feed(e, ft), prefix="../") for e in days[d]],
            f"{d} {short_weekday(d)}",
            len(days[d]),
        )
        for d in sorted(days, reverse=True)
    ]
    upd = store.get("updated")
    st = store.get("status", {})
    rows = "".join(
        f'<li class="{"ok" if v.get("ok") else "bad"}"><b>{esc(n)}</b> ({esc(v.get("topic", ""))}) '
        + ("✓ 正常" + (f"，新增 {v.get('last_new', 0)} 条" if v.get("ok") else "") if v.get("ok") else f"✗ 失败：{esc(v.get('error', ''))}")
        + f' <span class="mute">检查于 {esc((v.get("checked") or "")[:16].replace("T", " "))}</span></li>'
        for n, v in st.items()
    )
    status = f'<details class="feedstatus"><summary>订阅源状态 ({sum(1 for v in st.values() if v.get("ok"))}/{len(st)} 正常)</summary><ul>{rows}</ul></details>' if st else ""
    sources = sorted({e["source"] for e in entries})
    lead = (
        f'聚合 {len(st) or len(sources)} 个外部订阅源，保留约 {store.get("keep_days", 30)} 天，共 {len(entries)} 条；'
        f'更新于 {esc((upd or "尚未抓取")[:16].replace("T", " "))}。'
    )
    body = (
        f'<header class="page-head compact">'
        f'<h1 class="page-title">{esc(cfg.get("feeds_title", "订阅源"))}</h1>'
        f'<p class="head-lead">{lead}</p>'
        f'</header>'
        + status
        + tools_html(kind="list", topics=ft, sources=sources, placeholder="搜索标题、摘要、来源…")
        + f'<div id="list">{"".join(secs)}</div>'
        + f'<p id="empty" class="empty" hidden>{"没有匹配的内容。" if entries else "还没有抓取数据，运行 ./refresh_feeds.sh。"}</p>'
    )
    return page(f'{cfg.get("feeds_title", "订阅源")} · UE Digest', body, "../", cfg, section="feeds", kind="list")


# ───────────── RSS 生成 (保持 100% 兼容) ─────────────
def build_feed(issues, cfg):
    base = cfg["base_url"].rstrip("/") + "/"
    now = format_datetime(datetime.now(TZ))
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
        f'<title>{esc(cfg["site_title"])}</title><link>{esc(base)}</link>',
        f'<description>{esc(cfg["site_description"])}</description><language>{esc(cfg["language"])}</language>',
        f'<lastBuildDate>{now}</lastBuildDate>',
        f'<atom:link href="{esc(base)}feed.xml" rel="self" type="application/rss+xml"/>',
    ]
    for iss in issues[:30]:
        d = datetime.strptime(iss["date"], "%Y-%m-%d").replace(hour=8, minute=42, tzinfo=TZ)
        link = f'{base}issues/{iss["date"]}.html'
        lis = "".join(
            f'<li><a href="{esc(it["url"])}">{esc(it["title"])}</a>({esc(it["source"])} · {esc(it["ue_version"])})<br>{esc(it["summary"])}</li>'
            for it in iss["items"]
        )
        out.append(
            f'<item><title>第 {iss["date"]} 期({len(iss["items"])} 条)</title><link>{esc(link)}</link>'
            f'<guid isPermaLink="true">{esc(link)}</guid><pubDate>{format_datetime(d)}</pubDate>'
            f'<description>{esc("<ul>" + lis + "</ul>")}</description></item>'
        )
    out.append("</channel></rss>")
    return "\n".join(out) + "\n"


def build_picks_feed(days, cfg):
    base = cfg["base_url"].rstrip("/") + "/picks/"
    title = cfg.get("picks_title", "每日精选")
    now = format_datetime(datetime.now(TZ))
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
        f'<title>{esc(title)}</title><link>{esc(base)}</link>',
        f'<description>{esc(cfg.get("picks_description", ""))}</description><language>{esc(cfg["language"])}</language>',
        f'<lastBuildDate>{now}</lastBuildDate>',
        f'<atom:link href="{esc(base)}feed.xml" rel="self" type="application/rss+xml"/>',
    ]
    for d in days[:60]:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").replace(hour=9, minute=0, tzinfo=TZ)
        link = f'{base}{d["date"]}.html'
        lis = "".join(
            f'<li>[{esc(it["category"])}] <a href="{esc(it["url"])}">{esc(it["title"])}</a>({esc(it["source"])})<br>'
            f'{esc(it["summary"])}<br>为什么有用:{esc(it["why_useful"])}</li>'
            for it in d["items"]
        )
        out.append(
            f'<item><title>每日精选 {d["date"]}({len(d["items"])} 条)</title><link>{esc(link)}</link>'
            f'<guid isPermaLink="true">{esc(link)}</guid><pubDate>{format_datetime(dt)}</pubDate>'
            f'<description>{esc("<ul>" + lis + "</ul>")}</description></item>'
        )
    out.append("</channel></rss>")
    return "\n".join(out) + "\n"


def build_feeds_rss(entries, cfg):
    base = cfg["base_url"].rstrip("/") + "/feeds/"
    title = cfg.get("feeds_title", "订阅源")
    now = format_datetime(datetime.now(TZ))
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
        f'<title>{esc(title)}</title><link>{esc(base)}</link>',
        f'<description>{esc(cfg.get("feeds_description", ""))}</description><language>en</language>',
        f'<lastBuildDate>{now}</lastBuildDate>',
        f'<atom:link href="{esc(base)}feed.xml" rel="self" type="application/rss+xml"/>',
    ]
    for e in entries[:100]:
        dt = format_datetime(datetime.fromisoformat(e["date"]))
        out.append(
            f'<item><title>{esc(e["title"])}</title><link>{esc(e["link"])}</link>'
            f'<guid isPermaLink="true">{esc(e["link"])}</guid><pubDate>{dt}</pubDate>'
            f'<category>{esc(e["topic"])}</category><source url="{esc(base)}feed.xml">{esc(e["source"])}</source>'
            f'<description>{esc(e["summary"])}</description></item>'
        )
    out.append("</channel></rss>")
    return "\n".join(out) + "\n"


def build_picks(cfg):
    days = load_picks()
    OUT_PICKS.mkdir(exist_ok=True)
    keep = {"index.html"} | {f'{d["date"]}.html' for d in days}
    for old in OUT_PICKS.glob("*.html"):
        if old.name not in keep:
            old.unlink()
    (OUT_PICKS / "index.html").write_text(build_picks_index(days, cfg), encoding="utf-8")
    for n, d in enumerate(days):
        (OUT_PICKS / f'{d["date"]}.html').write_text(build_pick_day(d, n, days, cfg), encoding="utf-8")
    (OUT_PICKS / "feed.xml").write_text(build_picks_feed(days, cfg), encoding="utf-8")
    for d in days:
        for title, url, first in find_duplicates(d, [x for x in days if x["date"] < d["date"]]):
            print(f"[警告] {d['date']} 的《{title}》与 {first} 重复:{url}")
    print(f"已生成: 每日精选 {len(days)} 天, {sum(len(d['items']) for d in days)} 条 → picks/index.html, picks/*.html, picks/feed.xml")


def build_feeds(cfg, store, entries):
    OUT_FEEDS.mkdir(exist_ok=True)
    (OUT_FEEDS / "index.html").write_text(build_feeds_page(store, entries, cfg), encoding="utf-8")
    (OUT_FEEDS / "feed.xml").write_text(build_feeds_rss(entries, cfg), encoding="utf-8")
    print(f"已生成: 订阅源 {len(entries)} 条 → feeds/index.html, feeds/feed.xml")


# ───────────── 全站搜索索引与页面 ─────────────
def build_search_index(issues, days, entries, cfg):
    ft = feed_topics(cfg)
    items = []
    for iss in issues:
        for n, it in enumerate(iss["items"]):
            items.append(dict(
                id=item_id(it["url"]), sec="ue", title=it["title"], url=it["url"], source=it["source"],
                pub=it["published"], date=iss["date"], key=f'{iss["date"]}|{99 - n:02d}', topics=it["topics"],
                dir=direction_of(it, "ue"), tc=[TOPICS.index(t) for t in it["topics"]], summary=it["summary"],
                ver=it["ue_version"], tries=it["try_points"], page=f'issues/{iss["date"]}.html',
            ))
    for d in days:
        for n, it in enumerate(d["items"]):
            items.append(dict(
                id=item_id(it["url"]), sec="picks", title=it["title"], url=it["url"], source=it["source"],
                pub=it["published"], date=d["date"], key=f'{d["date"]}|{99 - n:02d}', topics=[it["category"]],
                dir=direction_of(it, "picks"), tc=[CATEGORIES.index(it["category"])], summary=it["summary"],
                why=it["why_useful"], **({"try": it["try_it"]} if it.get("try_it") else {}),
                page=f'picks/{d["date"]}.html',
            ))
    for e in entries:
        c = c_feed(e, ft)
        items.append(dict(
            id=c["id"], sec="feeds", title=e["title"], url=e["link"], source=e["source"],
            pub=e["date"][:16].replace("T", " "), date=e["date"][:10], key=e["date"], topics=[e["topic"]],
            dir=c["dir"], tc=[ft.index(e["topic"]) if e["topic"] in ft else 0], summary=e["summary"],
            **({"comments": e["comments"]} if e.get("comments") else {}), page="feeds/index.html",
        ))
    return {"generated": datetime.now(TZ).isoformat(timespec="minutes"), "secs": SEC_NAMES, "count": len(items), "items": items}


def build_search_page(cfg):
    ft = feed_topics(cfg)
    groups = [("UE 日报", TOPICS), ("每日精选", CATEGORIES), ("订阅源", ft)]
    body = (
        '<header class="page-head compact">'
        '<h1 class="page-title">搜索 / 收藏</h1>'
        '<p class="head-lead">跨 UE 日报、每日精选、订阅源统一搜索；命中 L2 详情内的关键词会自动展开。</p>'
        '</header>'
        + tools_html(kind="search", sec_filter=True, topic_groups=groups, placeholder="全文搜索：标题、摘要、来源、命令、版本…")
        + '<div id="list"></div><p id="empty" class="empty" hidden>没有匹配的内容。</p>'
          '<p class="center"><button type="button" id="more" class="btn" hidden>加载更多</button></p>'
    )
    return page("搜索 / 收藏 · UE Digest", body, "", cfg, section="search", kind="search")


def main():
    global LATEST
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    issues = load_issues()
    days = load_picks()
    LATEST = max([i["date"] for i in issues] + [d["date"] for d in days] or [""])
    OUT_ISSUES.mkdir(exist_ok=True)
    keep = {"index.html"} | {f'{i["date"]}.html' for i in issues}
    for old in OUT_ISSUES.glob("*.html"):
        if old.name not in keep:
            old.unlink()
    (OUT_ISSUES / "index.html").write_text(build_index(issues, cfg), encoding="utf-8")
    for n, iss in enumerate(issues):
        (OUT_ISSUES / f'{iss["date"]}.html').write_text(build_issue(iss, n, issues, cfg), encoding="utf-8")
    (ROOT / "feed.xml").write_text(build_feed(issues, cfg), encoding="utf-8")
    print(f"已生成: UE 日报 {len(issues)} 期, {sum(len(i['items']) for i in issues)} 条 → issues/index.html, issues/*.html, feed.xml")
    build_picks(cfg)
    store = load_feed_store()
    entries = clean_entries(store)
    build_feeds(cfg, store, entries)
    eds = build_editions_data(issues, days)
    ordered = build_editions(eds, cfg)
    build_directions(ordered, entries, cfg)
    build_archive(ordered, cfg)
    idx = build_search_index(issues, days, entries, cfg)
    (ROOT / "search-index.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ROOT / "ids.json").write_text(json.dumps({
        "ue": [i["id"] for i in idx["items"] if i["sec"] == "ue"],
        "picks": [i["id"] for i in idx["items"] if i["sec"] == "picks"],
        "feeds": [i["id"] for i in idx["items"] if i["sec"] == "feeds"],
    }, separators=(",", ":")), encoding="utf-8")
    (ROOT / "search.html").write_text(build_search_page(cfg), encoding="utf-8")
    print(f"已生成: search.html, search-index.json ({idx['count']} 条), ids.json")


if __name__ == "__main__":
    main()
