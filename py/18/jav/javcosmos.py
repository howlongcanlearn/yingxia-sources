# javcosmos 映匣 Python 源 (公开前端重写, 未解密 .yxpy)
# 站: https://javcosmos.com (中文默认路径无语言前缀, 首页 /zh-CN)
# 范围/事实:
# - 匿名可浏览作品/女优/片商 (隐私说明); 条款明示登录后才能在作品页串流。
# - LTX 免费无限 (会员页), 新 LTX 会员抢先 7 天; LTX 多为 HEVC(H.265)。
# - 本源只解析公开 SSR 页面 (work-card / 详情页) 与页面内明示的播放地址/API;
#   匿名拿不到串流地址时如实给出「需登录播放」占位集, 点播返回可见错误, 不兜底 Trailer。
# - 自有账号: ext 填 {"cookie": "..."} (ji 本人在 secret Gist ext 里填, 勿入公开仓/聊天);
#   有 cookie 时详情/播放 API 请求带上它, 仍无地址则如实报错。
# - 部分网络/IP 会先命中站方 Turnstile 浏览验证 (/_browse/verify): 走宿主 net.req
#   (cookie jar + CF solver) 完成验证后重试; 助手侧数据中心 IP 下除首页外多被拦,
#   设备结果为准。相关推荐卡片不做剧集, 避免播错片。
import base64
import html as html_mod
import json
import re
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://javcosmos.com"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 "
      "Mobile/15E148 Safari/604.1")
TIMEOUT_MS = 20000
CODE_RE = re.compile(r"\b([A-Z]{2,10})-?0*(\d{2,7})\b", re.I)

CLASSES = [
    ("zones/ltx", "LTX 专区"),
    ("works", "全部作品"),
    ("recent", "最近更新"),
    ("discover", "发现"),
]


def _clean(raw):
    if raw is None:
        return ""
    text = re.sub(r"<!--.*?-->", "", str(raw), flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _norm_code(raw):
    m = CODE_RE.search(str(raw or "").upper())
    if not m:
        return ""
    return "%s-%s" % (m.group(1).upper(), m.group(2))


def _is_gated(text):
    if not text:
        return False
    return ("/_browse/verify" in text or "浏览验证" in text[:4000]
            or "browsing check" in text[:4000].lower()
            or "site-gate-try" in text[:6000])


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.cookie = ""

    def getName(self):
        return "javcosmos"

    def init(self, extend=""):
        ext = extend
        if isinstance(ext, str) and ext.strip():
            try:
                ext = json.loads(ext)
            except Exception:
                ext = {"cookie": ext.strip()}
        if isinstance(ext, dict):
            self.cookie = str(ext.get("cookie")
                              or ext.get("javcosmos_cookie") or "").strip()
        return None

    # ---------- fetch: host net.req first, urllib fallback ----------
    def _cookie_names(self):
        return [c.split("=")[0].strip() for c in self.cookie.split(";")
                if "=" in c]

    def _cookie_diag(self):
        names = self._cookie_names()
        missing = []
        if not any("auth-token" in n for n in names):
            missing.append("sb-...-auth-token")
        if any(n.endswith("auth-token.0") for n in names) and \
                not any(n.endswith("auth-token.1") for n in names):
            missing.append("auth-token.1分片")
        if not any("site-browse" in n for n in names):
            missing.append("__Host-site-browse")
        return names, missing

    def _bearer(self):
        # Supabase auth-token cookie: base64-<base64url JSON session>
        # (possibly .0/.1 chunks). Extract access_token for Authorization.
        parts = {}
        for c in self.cookie.split(";"):
            if "=" in c:
                k, v = c.split("=", 1)
                parts[k.strip()] = v.strip()
        vals = [parts[k] for k in sorted(parts) if "auth-token" in k]
        if not vals:
            return ""
        raw = "".join(vals)
        if raw.startswith("base64-"):
            raw = raw[7:]
        try:
            raw += "=" * (-len(raw) % 4)
            sess = json.loads(base64.urlsafe_b64decode(raw))
            return str(sess.get("access_token") or "")
        except Exception:
            return ""

    def _gate(self):
        # Evidenced site-gate flow: POST /_browse/gate x-site-gate:1 -> 204
        return self._fetch("/_browse/gate", method="POST",
                           extra_headers={"x-site-gate": "1"})

    def _headers(self, referer="", use_ext_cookie=True):
        h = {"User-Agent": UA,
             "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
             "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
             "Referer": referer or (HOST + "/zh-CN")}
        # Explicit Cookie may override Yingxia per-site cookie injection in
        # host net.req. Host-first requests omit it so per-site cookies apply;
        # ext cookie is tried as a second pass when present.
        if self.cookie and use_ext_cookie:
            h["Cookie"] = self.cookie
        return h

    def _fetch(self, url, referer="", method="GET", body=None,
               use_ext_cookie=False, extra_headers=None):
        if url.startswith("/"):
            url = HOST + url
        headers = self._headers(referer, use_ext_cookie=use_ext_cookie)
        if extra_headers:
            headers.update(extra_headers)
        net = getattr(self, "net", None)
        if net is not None:
            try:
                opts = {"headers": headers, "timeout": TIMEOUT_MS,
                        "cookie": True, "buffer": 3}
                if method != "GET":
                    opts["method"] = method
                if body is not None:
                    opts["data"] = body
                    headers["Content-Type"] = "application/json"
                resp = net.req(url, opts)
                raw = resp.get("content", b"")
                if isinstance(raw, str):
                    raw = raw.encode("utf-8", "ignore")
                return {"code": resp.get("code", 0) or 0,
                        "text": raw.decode("utf-8", "ignore"),
                        "err": str(resp.get("error") or "")}
            except Exception as e:
                last = str(e)
        else:
            last = "no host net"
        # urllib fallback (host net unavailable/error only)
        try:
            data = body.encode("utf-8") if isinstance(body, str) else body
            req = urllib.request.Request(url, headers=headers,
                                         data=data, method=method)
            with urllib.request.urlopen(req, timeout=20) as r:
                return {"code": r.status,
                        "text": r.read().decode("utf-8", "ignore"),
                        "err": ""}
        except Exception as e:
            code = getattr(e, "code", 0) or 0
            text = ""
            try:
                text = e.read().decode("utf-8", "ignore")
            except Exception:
                pass
            return {"code": code, "text": text,
                    "err": "%s; urllib: %s" % (last, e)}

    # ---------- cards ----------
    def _parse_cards(self, text):
        cards, seen = [], {}
        if not text or _is_gated(text):
            return cards
        for m in re.finditer(
                r'<a\b[^>]*class="[^"]*work-card[^"]*"[^>]*>.*?</a>',
                text, re.S | re.I):
            block = m.group(0)
            href_m = re.search(r'href="([^"]*/work/(\d+)(#ltx)?)"', block)
            if not href_m:
                continue
            wid, is_ltx = href_m.group(2), bool(href_m.group(3))
            cover_m = re.search(r'data-cover="([^"]*)"', block)
            if cover_m and "ltx" in cover_m.group(1).lower():
                is_ltx = True
            img_m = re.search(r'<img\b[^>]*>', block, re.I)
            pic, code = "", ""
            if img_m:
                src = re.search(r'\bsrc="([^"]+)"', img_m.group(0))
                if src:
                    pic = html_mod.unescape(src.group(1))
                alt = re.search(r'\balt="([^"]*)"', img_m.group(0))
                if alt:
                    code = _norm_code(html_mod.unescape(alt.group(1)))
            title_m = re.search(r"<h3\b[^>]*>(.*?)</h3>", block, re.S | re.I)
            title = _clean(title_m.group(1)) if title_m else ""
            if not code:
                code = _norm_code(title)
            plain = _clean(block)
            date_m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", plain)
            rating_m = re.search(r'aria-label="([\d.]+) / 10"', block)
            labels = []
            if is_ltx:
                labels.append("LTX")
            for lab in ("有资源", "中文字幕", "中字", "Resources available",
                        "Chinese subtitles"):
                if lab in plain:
                    labels.append("有资源" if lab.startswith("Resources")
                                  else "中文字幕" if "hinese" in lab else lab)
            playable = 'data-work-playable="true"' in block
            if playable and "有资源" not in labels:
                labels.append("有资源")
            remarks = " · ".join(dict.fromkeys(
                labels + ([date_m.group(1)] if date_m else [])
                + (["评分" + rating_m.group(1)] if rating_m else [])))
            name = (code + " " + title).strip() if code else title
            if not name:
                continue
            vod = {"vod_id": wid + ("#ltx" if is_ltx else ""),
                   "vod_name": name, "vod_pic": pic,
                   "vod_remarks": remarks,
                   "style": {"type": "rect", "ratio": 1.5}}
            if wid in seen:
                # keep the LTX-marked copy of the same work
                if is_ltx and "#ltx" not in seen[wid]["vod_id"]:
                    cards[cards.index(seen[wid])] = vod
                    seen[wid] = vod
                continue
            seen[wid] = vod
            cards.append(vod)
        return cards

    def _page(self, cards, pg, msg=""):
        out = {"list": cards, "page": pg,
               "pagecount": pg + 1 if cards else pg,
               "limit": len(cards) or 48, "total": len(cards)}
        if msg:
            out["msg"] = msg
        return out

    # ---------- home / category / search ----------
    def homeContent(self, filter):
        result = {"class": [{"type_id": t, "type_name": n}
                            for t, n in CLASSES]}
        if filter:
            result["filters"] = {}
        res = self._fetch("/zh-CN")
        cards = [c for c in self._parse_cards(res["text"])
                 if "LTX" in c["vod_remarks"]] or self._parse_cards(res["text"])
        result["list"] = cards[:24]
        return result

    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        path = "/" + str(tid or "works").strip().strip("/")
        url = path + (("?page=%d" % pg) if pg > 1 else "")
        res = self._fetch(url)
        if _is_gated(res["text"]):
            return self._page([], pg, "javcosmos 浏览验证未通过：请在映匣完成验证或换节点后重试")
        if res["code"] and not 200 <= res["code"] < 300:
            return self._page([], pg, "javcosmos HTTP %s" % res["code"])
        return self._page(self._parse_cards(res["text"]), pg)

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        keyword = str(key or "").strip()
        if not keyword:
            return self._page([], pg)
        url = "/search?q=" + urllib.parse.quote(keyword)
        if pg > 1:
            url += "&page=%d" % pg
        res = self._fetch(url)
        gated = _is_gated(res["text"])
        cards = [] if gated else self._parse_cards(res["text"])
        code = _norm_code(keyword)
        if code and pg == 1 and not any(
                _norm_code(c["vod_name"]) == code for c in cards):
            # 番号前缀页兜底查找 (同站公开页, 只取同前缀卡片, 精确番号置顶)
            prefix = code.split("-")[0]
            res2 = self._fetch("/code/" + urllib.parse.quote(prefix))
            if not _is_gated(res2["text"]):
                extra = [c for c in self._parse_cards(res2["text"])
                         if _norm_code(c["vod_name"]).startswith(prefix + "-")]
                have = {c["vod_id"].split("#")[0] for c in cards}
                cards += [c for c in extra
                          if c["vod_id"].split("#")[0] not in have]
        if code:
            # 番号搜索只回精确匹配: 站内搜索会带出同前缀一整页,
            # 全回会污染 JavDB 展开的候选与详情请求。
            exact = [c for c in cards if _norm_code(c["vod_name"]) == code]
            if exact:
                return self._page(exact, pg)
            if gated:
                return self._page([], pg, "javcosmos 浏览验证未通过：请在映匣完成验证或换节点后重试")
            return self._page([], pg, "javcosmos 未找到 %s（站内无此番号、无播放资源被隐藏，或搜索未收录）" % code)
        if gated and not cards:
            return self._page([], pg, "javcosmos 浏览验证未通过：请在映匣完成验证或换节点后重试")
        return self._page(cards, pg)

    # ---------- detail ----------
    def _detail(self, raw_id):
        raw = str(raw_id or "").strip()
        is_ltx_hint = raw.endswith("#ltx")
        wid = raw.split("#")[0] if re.fullmatch(r"\d+(#ltx)?", raw) else ""
        if not wid:
            # detail by 番号: resolve through search first
            found = self.searchContent(raw, False, "1").get("list", [])
            code = _norm_code(raw)
            exact = [c for c in found if _norm_code(c["vod_name"]) == code]
            if exact:
                return self._detail(exact[0]["vod_id"])
            return {"list": [], "msg": "javcosmos 未找到该番号"}
        url = HOST + "/work/" + wid + ("#ltx" if is_ltx_hint else "")
        res = self._fetch("/work/" + wid, referer=HOST + "/zh-CN")
        if self.cookie and (_is_gated(res["text"]) or
                            not re.search(r"\.(?:m3u8|mp4)\b|/api/[^\"' ]*(?:play|stream|playback)", res["text"], re.I)):
            res2 = self._fetch("/work/" + wid, referer=HOST + "/zh-CN",
                               use_ext_cookie=True)
            if res2["text"] and not _is_gated(res2["text"]):
                res = res2
        text = res["text"]
        if _is_gated(text):
            vod = {"vod_id": raw, "vod_name": "javcosmos 作品 " + wid,
                   "vod_pic": "", "vod_remarks": "浏览验证未通过",
                   "vod_content": "站方浏览验证 (Turnstile) 未通过，详情未返回。"
                                  "请在映匣完成验证或换节点后重试；不要把此占位当播放线。",
                   "vod_play_from": "javcosmos",
                   "vod_play_url": "浏览验证未通过$gate:" + wid,
                   "style": {"type": "rect", "ratio": 1.5}}
            return {"list": [vod]}
        if res["code"] and not 200 <= res["code"] < 300:
            return {"list": [], "msg": "javcosmos HTTP %s" % res["code"]}

        title_tag = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
        page_title = _clean(title_tag.group(1)) if title_tag else ""
        code = _norm_code(page_title)
        title = page_title
        title = re.sub(r"\s*[·|]\s*javcosmos\s*$", "", title, flags=re.I)
        if code and title.upper().startswith(code):
            title = title[len(code):].lstrip(" ·-")
        h1 = re.search(r"<h1\b[^>]*>(.*?)</h1>", text, re.S | re.I)
        if h1 and _clean(h1.group(1)):
            h1t = _clean(h1.group(1))
            if not code:
                code = _norm_code(h1t)
            if len(h1t) > len(title):
                title = re.sub(r"^%s\s*[·-]?\s*" % re.escape(code), "",
                               h1t, flags=re.I) if code else h1t
        og = re.search(r'property="og:image"[^>]*content="([^"]+)"', text) \
            or re.search(r'content="([^"]+)"[^>]*property="og:image"', text)
        pic = html_mod.unescape(og.group(1)) if og else ""
        if not pic:
            img = re.search(r'<img\b[^>]*alt="[^"]*封面"[^>]*>', text, re.I)
            if img:
                src = re.search(r'\bsrc="([^"]+)"', img.group(0))
                pic = html_mod.unescape(src.group(1)) if src else ""
        desc_m = re.search(r'name="description"[^>]*content="([^"]*)"', text)
        desc = _clean(desc_m.group(1)) if desc_m else ""

        def links(kind):
            out = []
            for m in re.finditer(
                    r'href="/(?:en/)?%s/(\d+)"[^>]*>(.*?)</a>' % kind,
                    text, re.S | re.I):
                name = _clean(m.group(2))
                if name and name not in out and len(name) < 60:
                    out.append(name)
            return out

        actresses = links("actress")[:12]
        directors = links("director")[:4]
        makers = (links("maker") + links("studio") + links("label"))[:4]
        series = links("series")[:4]
        genres = links("genre")[:16]
        date_m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", _clean(text))
        plays_m = re.search(r"([\d,]+)\s*(?:plays|次播放)", _clean(text), re.I)
        has_sub = ("中文字幕" in text or "Chinese subtitles" in text)
        has_resource = ("有资源" in text or "Resources available" in text
                        or 'data-work-playable="true"' in text)
        is_ltx = bool(is_ltx_hint or re.search(
            r"LTX\s*(?:专区|Dedicated|uncensored|无码|HEVC)|video_line_ltx"
            r"|#ltx|playbackEntry[^<]{0,40}ltx", text, re.I))

        # ---- play lines: only what the page explicitly carries ----
        episodes = []  # (rank, name, id)
        plain_urls = set()
        text = text.replace("\\u0026", "&").replace("\\u003d", "=")
        for m in re.finditer(
                r'https?:\\?/\\?/[^"\'\s<>\\]+\.(?:m3u8|mp4)'
                r'(?:\?[^"\'\s<>\\]*)?', text, re.I):
            u = html_mod.unescape(m.group(0).replace("\\/", "/"))
            if u in plain_urls:
                continue
            plain_urls.add(u)
            ctx = text[max(0, m.start() - 300):m.start() + 300].lower()
            if any(k in u.lower()
                   for k in ("trailer", "preview", "sample")):
                episodes.append((90, "预告", u))
            elif "ltx" in ctx or is_ltx:
                episodes.append((10, "LTX", u))
            else:
                episodes.append((30, "正片", u))
        for m in re.finditer(
                r'["\'](/api/[A-Za-z0-9/_.\-]*(?:play|stream|video|playback)'
                r'[A-Za-z0-9/_.\-?=&%]*)["\']',
                text, re.I):
            if len(m.group(1)) > 200:
                continue
            api = html_mod.unescape(m.group(1))
            ctx = text[max(0, m.start() - 300):m.start() + 300].lower()
            if "ltx" in ctx or is_ltx:
                episodes.append((20, "LTX", "api:" + api))
            else:
                episodes.append((40, "正片", "api:" + api))
        for m in re.finditer(r'magnet:\?xt=urn:btih:[A-Za-z0-9]+[^"\'\s<>]*',
                             text, re.I):
            ctx = text[max(0, m.start() - 300):m.start() + 300].lower()
            label = "磁力·LTX" if ("ltx" in ctx or is_ltx) else "磁力"
            episodes.append((60, label, html_mod.unescape(m.group(0))))
            if sum(1 for e in episodes if e[0] == 60) >= 3:
                break
        # dedupe by id, keep best rank
        best = {}
        for rank, name, eid in episodes:
            if eid not in best or rank < best[eid][0]:
                best[eid] = (rank, name, eid)
        episodes = sorted(best.values(), key=lambda e: e[0])

        real = [e for e in episodes if e[0] < 90]
        if not real:
            if is_ltx or has_resource:
                label = ("LTX·取流播放" if is_ltx else "取流播放")
                episodes = [(50, label,
                             "login:%s:%s:%s" % (wid, "ltx" if is_ltx else "std", code or "")),
                            (55, label + "·嗅探",
                             "sniff:%s:%s" % (wid, "ltx" if is_ltx else "std")),
                            (56, label + "·诊断",
                             "login:%s:%s:%s" % (wid, "ltx" if is_ltx else "std", code or ""))] \
                    + [e for e in episodes if e[0] >= 90]
            else:
                episodes = [(80, "暂无播放资源", "none:" + wid)]
        # unique episode names
        seen_names, ep_strs = {}, []
        for rank, name, eid in episodes:
            seen_names[name] = seen_names.get(name, 0) + 1
            disp = name if seen_names[name] == 1 else \
                "%s%d" % (name, seen_names[name])
            ep_strs.append("%s$%s" % (disp, eid))

        remarks = []
        if is_ltx:
            remarks.append("LTX")
        if has_resource:
            remarks.append("有资源")
        if has_sub:
            remarks.append("中文字幕")
        if date_m:
            remarks.append(date_m.group(1))
        if plays_m:
            remarks.append(plays_m.group(1) + "次播放")
        content = desc
        note = ("匿名可浏览，串流需登录（站方条款）；LTX 免费无限、"
                "新 LTX 会员抢先7天，多为 HEVC。")
        content = (content + "\n" + note).strip()
        vod = {"vod_id": wid + ("#ltx" if is_ltx else ""),
               "vod_name": (code + " " + title).strip() if code else title,
               "vod_pic": pic, "vod_remarks": " · ".join(remarks),
               "vod_year": date_m.group(1)[:4] if date_m else "",
               "vod_actor": ",".join(actresses),
               "vod_director": ",".join(directors),
               "vod_content": content,
               "vod_play_from": "javcosmos",
               "vod_play_url": "#".join(ep_strs),
               "style": {"type": "rect", "ratio": 1.5}}
        type_name = " / ".join([x for x in (makers + series)][:2] + genres[:6])
        if type_name:
            vod["type_name"] = type_name
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        out, msg = [], ""
        for i in ids:
            r = self._detail(i)
            if r.get("list"):
                out.extend(r["list"])
            else:
                msg = r.get("msg", "详情解析失败")
        if not out:
            return {"list": [], "msg": msg}
        return {"list": out}

    # ---------- player ----------
    def _play_headers(self, url):
        h = {"User-Agent": UA, "Referer": HOST + "/"}
        host = urllib.parse.urlparse(url).netloc.lower()
        if self.cookie and (host == "javcosmos.com"
                            or host.endswith(".javcosmos.com")):
            h["Cookie"] = self.cookie
        return h

    def _find_media_in_json(self, obj):
        if isinstance(obj, str):
            if re.search(r"\.(m3u8|mp4)(\?|$)", obj, re.I) \
                    and obj.startswith("http"):
                return obj
            return ""
        if isinstance(obj, dict):
            for k in ("url", "src", "stream", "stream_url", "playback_url",
                      "play_url", "hls", "m3u8", "file"):
                v = obj.get(k)
                if isinstance(v, str) and v.startswith("http"):
                    return v
            for v in obj.values():
                r = self._find_media_in_json(v)
                if r:
                    return r
        if isinstance(obj, list):
            for v in obj:
                r = self._find_media_in_json(v)
                if r:
                    return r
        return ""

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        if raw.startswith("http") and re.search(r"\.(m3u8|mp4)(\?|$)",
                                                raw, re.I):
            return {"parse": 0, "url": raw, "header": self._play_headers(raw)}
        if raw.startswith("api:"):
            api = raw[4:]
            res = self._fetch(api, referer=HOST + "/")
            if _is_gated(res["text"]):
                return {"parse": 0,
                        "msg": "javcosmos 浏览验证未通过：请在映匣完成验证或换节点后重试"}
            if res["code"] in (401, 403):
                return {"parse": 0,
                        "msg": "javcosmos 串流接口 HTTP %s：映匣按站 cookie/ext cookie 均未被站方认作登录，请确认 cookie 未过期" % res["code"]}
            media = ""
            try:
                media = self._find_media_in_json(json.loads(res["text"]))
            except Exception:
                m = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)'
                              r'(?:\?[^"\'\s<>]*)?', res["text"], re.I)
                media = m.group(0) if m else ""
            if media:
                return {"parse": 0, "url": media,
                        "header": self._play_headers(media)}
            return {"parse": 0,
                    "msg": "javcosmos 播放接口未返回地址 (HTTP %s)，未做兜底"
                           % (res["code"] or "?")}
        if raw.startswith("sniff:"):
            wid = raw.split(":")[1] if ":" in raw else ""
            # Browser plays free: stream loads in page JS. Yingxia sniff
            # (parse=1) opens detail in webview with per-site cookies and
            # intercepts m3u8/mp4.
            return {"parse": 1, "url": HOST + "/work/" + wid + ("#ltx" if raw.endswith(":ltx") else ""),
                    "header": {"User-Agent": UA, "Referer": HOST + "/zh-CN"}}
        if raw.startswith("login:"):
            # No ext-presence gate: Yingxia per-site cookies are injected by
            # host net.req (cookie:True) and are invisible to this script.
            # Always re-request detail host-first, then ext-cookie pass.
            parts = raw.split(":")
            wid = parts[1] if len(parts) > 1 else ""
            stages = []
            passes = [("映匣按站cookie", False, None)]
            if self.cookie:
                passes.append(("ext cookie", True, None))
                bearer = self._bearer()
                if bearer:
                    passes.append(("ext+Bearer", True,
                                   {"Authorization": "Bearer " + bearer}))
            for mode, use_ext, extra in passes:
                if use_ext and not self.cookie:
                    continue
                res = self._fetch("/work/" + wid, referer=HOST + "/zh-CN",
                                  use_ext_cookie=use_ext,
                                  extra_headers=extra)
                if _is_gated(res["text"]):
                    gate = self._gate()
                    stages.append("gate HTTP %s" % (gate["code"] or "?"))
                    if gate["code"] == 204:
                        res = self._fetch("/work/" + wid,
                                          referer=HOST + "/zh-CN",
                                          use_ext_cookie=use_ext,
                                          extra_headers=extra)
                stages.append("%s详情HTTP %s" % (mode, res["code"] or "?"))
                if _is_gated(res["text"]):
                    stages.append(mode + "命中浏览验证")
                    continue
                text = res["text"].replace("\\u0026", "&").replace("\\u002f", "/").replace("\\u002F", "/").replace("\\\\/", "/")
                marks = [m for m in ("登录后播放", "会员抢先", "开通会员", "playbackEntry", "video_line", "<video", "m3u8") if m in text]
                if marks:
                    stages.append(mode + "详情标记:" + ",".join(marks))
                media_m = re.search(
                    r'https?://[^"\'\s<>\\]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>\\]*)?',
                    text, re.I)
                if media_m and not any(k in media_m.group(0).lower()
                                       for k in ("trailer", "preview", "sample")):
                    return {"parse": 0, "url": html_mod.unescape(media_m.group(0)),
                            "header": self._play_headers(media_m.group(0))}
                api_m = re.search(
                    r'["\'](/api/[A-Za-z0-9/_.-]*(?:play|stream|video|playback)[A-Za-z0-9/_.-?=&%]*)["\']',
                    text, re.I)
                if api_m:
                    api_res = self._fetch(html_mod.unescape(api_m.group(1)),
                                          referer=HOST + "/work/" + wid,
                                          use_ext_cookie=use_ext)
                    stages.append("%s串流接口HTTP %s" % (mode, api_res["code"] or "?"))
                    media = ""
                    try:
                        media = self._find_media_in_json(json.loads(api_res["text"]))
                    except Exception:
                        mm = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>]*)?',
                                       api_res["text"], re.I)
                        media = mm.group(0) if mm else ""
                    if media:
                        return {"parse": 0, "url": media,
                                "header": self._play_headers(media)}
            # Capture-evidenced playback (ji browser 2026-12-25):
            # POST /api/video/prepare {workId,code}
            # POST /api/video/r2 {workId,code,codec,attempt,
            #   avcPolicyVersion,startupVersion} -> signed R2 mp4
            code = parts[3] if len(parts) > 3 else ""
            if not code:
                # resolve code from detail title
                for mode, use_ext, extra in passes[:1]:
                    rr = self._fetch("/work/" + wid, referer=HOST + "/zh-CN", use_ext_cookie=use_ext, extra_headers=extra)
                    code = _norm_code(rr["text"][:8000])
            for mode, use_ext, extra in passes:
                hdr = dict(extra or {}, **{"Content-Type": "application/json"})
                for wid_val in (int(wid) if wid.isdigit() else wid, wid):
                    prep = self._fetch("/api/video/prepare", referer=HOST + "/work/" + wid, method="POST",
                                       body=json.dumps({"workId": wid_val, "code": code}),
                                       use_ext_cookie=use_ext, extra_headers=hdr)
                    stages.append("%sprepare HTTP %s" % (mode, prep["code"] or "?"))
                    media = ""
                    try:
                        media = self._find_media_in_json(json.loads(prep["text"]))
                    except Exception:
                        pass
                    if media:
                        return {"parse": 0, "url": media, "header": self._play_headers(media)}
                    for codec in ("hevc", "avc", "h265", "h264"):
                        r2 = self._fetch("/api/video/r2", referer=HOST + "/work/" + wid, method="POST",
                                         body=json.dumps({"workId": wid_val, "code": code, "codec": codec,
                                                          "attempt": 1, "avcPolicyVersion": 1,
                                                          "startupVersion": 1}),
                                         use_ext_cookie=use_ext, extra_headers=hdr)
                        stages.append("%sr2/%s HTTP %s" % (mode, codec, r2["code"] or "?"))
                        try:
                            media = self._find_media_in_json(json.loads(r2["text"]))
                        except Exception:
                            mm = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>]*)?', r2["text"], re.I)
                            media = mm.group(0) if mm else ""
                        if media:
                            return {"parse": 0, "url": html_mod.unescape(media),
                                    "header": self._play_headers(media)}
                        if r2["code"] in (401, 403):
                            break
                    break
            # RSC payload fetch (Next.js): stream props may only be there
            for mode, use_ext, extra in passes:
                rsc = self._fetch("/work/" + wid + "?_rsc=1",
                                  referer=HOST + "/zh-CN",
                                  use_ext_cookie=use_ext,
                                  extra_headers=dict(extra or {}, RSC="1", **{"Next-Router-State-Tree": "%5B%22%22%2C%7B%7D%5D"}))
                stages.append("%sRSC HTTP %s" % (mode, rsc["code"] or "?"))
                t = rsc["text"].replace("\\u0026", "&").replace("\\u002f", "/").replace("\\u002F", "/").replace("\\\\/", "/")
                mm = re.search(r'https?://[^"\'\s<>\\]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>\\]*)?', t, re.I)
                if mm and not any(k in mm.group(0).lower() for k in ("trailer", "preview", "sample")):
                    return {"parse": 0, "url": html_mod.unescape(mm.group(0)),
                            "header": self._play_headers(mm.group(0))}
            names, missing = self._cookie_diag()
            stage = "；".join(stages)
            stage += "；ext cookie名:" + (",".join(names) if names else "无(走映匣按站cookie)")
            if names and missing:
                stage += "；ext缺:" + ",".join(missing)
            try:
                ent = self._fetch("/api/membership/entitlement",
                                  referer=HOST + "/")
                stage += "；entitlement(按站cookie) HTTP %s %s" % (
                    ent["code"] or "?", ent["text"][:160])
            except Exception as e:
                stage += "；entitlement检查失败 %s" % e
            return {"parse": 0,
                    "msg": "已通过宿主请求详情取流（映匣按站 cookie 由宿主注入），站方仍未返回串流地址。" + stage}
        if raw.startswith("gate:"):
            return {"parse": 0,
                    "msg": "javcosmos 浏览验证未通过：请在映匣完成 Turnstile 验证或换节点后重试"}
        if raw.startswith("none:"):
            return {"parse": 0, "msg": "javcosmos 该作品暂无播放资源"}
        if raw.startswith("magnet:"):
            return {"parse": 0,
                    "msg": "磁力线请经 JavDB 磁力→网盘线播放，映匣不直接播裸磁力"}
        return {"parse": 0, "msg": "无效的播放 ID"}

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv|avi|ts|mpd)(\?|$)",
                              str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def liveContent(self, url=""):
        return ""

    def destroy(self):
        self.cookie = ""
        return None
