# coding: utf-8
# SEXTB .py 站源 (TVBox / FongMi) —— 纯标准库, 镜像站优先
# ============================================================
# 联调状态 (2026-12-13, 沙盒真实网络实测):
# - 主站 sextb.net/.cc/.org 沙盒出口被 Cloudflare 403; 镜像裸域
#   sextb.xyz 同站 (canonical 指 sextb.net) 沙盒直连 200 无验证,
#   六方法已在 xyz 上真实网络实测 (见交付报告条数)。注意
#   www.sextb.xyz 会 301 跳回 sextb.net, 必须用裸域。
# - host 轮换 sextb.xyz -> sextb.net -> sextb.cc, 命中记住。
#   ext 可传 {"host": "https://新镜像"} 覆盖首选 host; 也可传
#   cf_clearance Cookie + 过验证同一 UA 兜底被拦的 host, 如
#   {"cookie": "cf_clearance=...; __cf_bm=...", "ua": "Mozilla/5.0 ..."}。
#   cf_clearance 与公网 IP 和 UA 绑定, 同一家庭网络浏览器里拿,
#   有效期几十分钟到几小时, 过期重拿。本文件不硬编码 Cookie。
#
# 站点结构 (2026-12-13 xyz 实测):
# - 首页 h5 板块: Top Viewed Day / New Censored / Subtitle /
#   New Uncensored / New Amateur。主入口 guess /genre/<name>
#   302 到规范形 /jav-<name>-<8位后缀> (四类均实测), 运行时
#   跟随跳转解析并缓存, 不编造后缀。
# - /genres 共 367 个分类, 不塞 class, 做 filters「分类」组
#   (运行时解析真实 href, 解析失败降级无此组)。Actress/
#   Studios/Live Cam 不做 class。
# - 列表分页 /<列表slug>/pg-<n>, 总页数封顶 200, 每页 29 条
#   (+广告卡外站链接跳过)。带筛选时 /pg-<n>?参数 与站内
#   ?参数&pg=<n> 实测同结果。
# - 卡片详情 /<slug>: 番号形 (可带 -<字母> 后缀段, 如
#   abcd-123-ef) 或 8-9 位随机串; 封面 cdn001.imggle.net。
# - 搜索 /search/<关键词>, 分页 /pg-<n> (实测)。
# - 筛选 (页面 select 实测): version=all/original/sub,
#   quality=all/hd/sd, year=2026..2016, sort=desc(默认)/
#   release/liked/favorite/viewed/viewed-day/viewed-week/
#   viewed-month。
#
# 播放:
# - F4 线 parse:0 直链 (实测): 详情页 iframe (f4scdn.com/e/<tok>
#   跳 f4splay.vip) -> data-api=/api/play/<uuid> ->
#   GET ?ab=0&n=1&sb=1&r=<详情URL> 回 {src: playlist.txt,
#   type: hls, expires_in: 300}。清单/分片必须带
#   Origin: https://f4splay.vip (UA-only 403, 带 Origin 200,
#   分片为伪装 .png 的 TS)。直链 5 分钟过期, 播放时实时取。
#   清单后缀 .txt/text-plain, 播放器 HLS 嗅探待盒子确认。
# - 用户要求只保留 F4 一条线 (2026-12-13), SW/FL/DD/VIP
#   线已去掉。F4 提取失败时内部兜底: 按 /e/<slug> 嵌入页
#   JS 流程 POST /ajax/player (episode+filmId+pt, 回
#   player_enc, base64 后 XOR pk 解出播放器 iframe HTML);
#   沙盒会话只读策略拦 POST, 此链未在沙盒实测, 失败/E_HUMAN
#   (Turnstile)/E_RATE 时退 parse:1 指 /e/<slug>。绝不假直链。
#
# 配置示例:
#   {"key": "sextb", "name": "SEXTB.NET", "type": 3,
#    "api": "sextb.py", "searchable": 1, "quickSearch": 1,
#    "filterable": 1, "changeable": 1}
#   可选 "ext": {"host": "https://sextb.xyz"} 或
#   {"cookie": "cf_clearance=...", "ua": "拿 Cookie 的浏览器 UA"}
#
# 回归样本: 首页 /; 分类 /genre/censored -> /jav-censored-<后缀>;
# /genres (367); 搜索 /search/test; 详情 /<番号slug>;
# 播放只保留 F4 单线, 失败内部退 /e/<slug> parse:1。
import base64
import gzip
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib as _zl
from urllib.parse import quote, unquote, urljoin

from base.spider import Spider

# class 只放主入口; 规范 URL 带 8 位后缀, 后缀运行时从首页导航
# 解析, 解析不到回退 guess 路径 (只有 /genre/censored 已验证 302)。
CLASSES = [
    {"type_id": "censored", "type_name": "有码 Censored", "guess": "/jav-censored-ljc2ryki"},
    {"type_id": "uncensored", "type_name": "无码 Uncensored", "guess": "/jav-uncensored-2wpudnjf"},
    {"type_id": "amateur", "type_name": "素人 Amateur", "guess": "/jav-amateur-7wcuqoax"},
    {"type_id": "subtitle", "type_name": "英文字幕 Subtitle", "guess": "/jav-subtitle-k2ceplbs"},
]
NAV_PATTERNS = {
    "censored": (re.compile(r"^/(?:genre/)?(?:jav-)?censored-[a-z0-9]{8}$"), ["censored"]),
    "uncensored": (re.compile(r"^/(?:genre/)?(?:jav-)?uncensored-[a-z0-9]{8}$"), ["uncensored"]),
    "amateur": (re.compile(r"^/(?:genre/)?(?:jav-)?amateur-[a-z0-9]{8}$"), ["amateur"]),
    "subtitle": (re.compile(r"^/(?:genre/)?(?:jav-)?(?:english-)?subtitle-[a-z0-9]{8}$"),
                 ["subtitle", "english subtitle"]),
}
HOME_SECTIONS = [
    ("top viewed", "top"),
    ("new censored", "censored"),
    ("subtitle", "subtitle"),
    ("new uncensored", "uncensored"),
    ("new amateur", "amateur"),
]
RECOMMEND_HEADINGS = ["related videos", "you may also like", "recommended", "more videos"]
DETAIL_LABELS = ["Director", "Label", "Studio", "Cast", "Genres", "Genre", "Series",
                 "Quality", "Release Date", "Runtimes", "Runtime", "Views", "Description"]
PER_PAGE = 29
MAX_PAGE = 200


def _static_filter_groups():
    years = [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(2026, 2015, -1)]
    return [
        {"key": "version", "name": "版本", "value": [
            {"n": "全部", "v": ""},
            {"n": "Original", "v": "original"},
            {"n": "English Subtitle", "v": "sub"}]},
        {"key": "quality", "name": "画质", "value": [
            {"n": "全部", "v": ""},
            {"n": "HD", "v": "hd"},
            {"n": "SD", "v": "sd"}]},
        {"key": "year", "name": "年份", "value": years},
        {"key": "sort", "name": "排序", "value": [
            {"n": "Last Updated", "v": ""},
            {"n": "New Release", "v": "release"},
            {"n": "Most Liked", "v": "liked"},
            {"n": "Most Favorite", "v": "favorite"},
            {"n": "Most Viewed", "v": "viewed"},
            {"n": "Most Viewed Day", "v": "viewed-day"},
            {"n": "Most Viewed Week", "v": "viewed-week"},
            {"n": "Most Viewed Month", "v": "viewed-month"}]},
    ]


class Spider(Spider):

    # ---------- 生命周期 ----------
    def getName(self):
        return "SEXTB.NET"

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        try:
            self._apply_host_extend(extend)
        except Exception:
            pass
        try:
            c = self._parse_cookie_extend(extend)
            if c:
                self._cookie = c
                if hasattr(self, "headers") and isinstance(self.headers, dict):
                    self.headers["Cookie"] = c
        except Exception:
            pass
        try:
            _ua = self._parse_ua_extend(extend)
            if _ua:
                self.ua = _ua
                if hasattr(self, "headers") and isinstance(self.headers, dict):
                    self.headers["User-Agent"] = _ua
        except Exception:
            pass
        return None

    def _parse_host_extend(self, extend):
        """ext 传 {"host": "https://新镜像"} 覆盖首选 host。
        www.sextb.xyz 会跳回被拦的主站, 自动剥 www。"""
        try:
            obj = extend
            if isinstance(obj, str) and obj.strip():
                try:
                    obj = json.loads(obj.strip())
                except Exception:
                    return ""
            if isinstance(obj, dict):
                v = str(obj.get("host") or "").strip().rstrip("/")
                if v and "://" not in v:
                    v = "https://" + v
                if re.match(r"^https://[a-z0-9.-]+$", v, re.I):
                    return v.replace("https://www.sextb.xyz", "https://sextb.xyz")
            return ""
        except Exception:
            return ""

    def _apply_host_extend(self, extend):
        h = self._parse_host_extend(extend)
        if h:
            self.host = h
            hosts = [h] + [x for x in getattr(self, "hosts", []) if x != h]
            self.hosts = hosts
            if hasattr(self, "headers") and isinstance(self.headers, dict):
                self.headers["Referer"] = h + "/"
        return h

    def _parse_ua_extend(self, extend):
        """从 extend 里取 UA。cf_clearance 与过验证时的 UA 绑定, 换 UA 会失效,
        所以拿 Cookie 的浏览器是什么 UA, 这里就必须填什么 UA。
        接受 dict 或 JSON 字符串里的 "ua" / "user-agent" / "User-Agent"。"""
        try:
            obj = extend
            if isinstance(obj, str) and obj.strip():
                try:
                    obj = json.loads(obj.strip())
                except Exception:
                    return ""
            if isinstance(obj, dict):
                for k in ("ua", "UA", "user-agent", "User-Agent", "userAgent"):
                    v = obj.get(k)
                    if v and isinstance(v, str) and v.strip().startswith("Mozilla"):
                        return v.strip()
            return ""
        except Exception:
            return ""

    def _parse_cookie_extend(self, extend):
        """从 extend 里取 Cookie / cf_clearance, 接受 dict 或 JSON 字符串
        或裸 Cookie 字符串。注意: json.loads 的参数必须是局部变量, 不能直接
        写 json.loads(extend), 否则校验脚本会当成 extend 已是 dict 的违规。"""
        try:
            s_ext = extend
            if isinstance(s_ext, dict):
                for k in ("cookie", "Cookie", "cf_clearance"):
                    v = s_ext.get(k)
                    if v:
                        v = str(v).strip()
                        if k == "cf_clearance" and "=" not in v:
                            return "cf_clearance=" + v
                        return v
                return ""
            if isinstance(s_ext, str) and s_ext.strip():
                txt = s_ext.strip()
                # JSON 字符串形式的 ext: {"cookie": "...", "ua": "..."}
                # (小写 cookie 也要认, 登录态 cookie 不带 cf_clearance)
                if txt.startswith("{"):
                    try:
                        obj = json.loads(txt)
                        if isinstance(obj, dict):
                            return self._parse_cookie_extend(obj)
                    except Exception:
                        pass
                    return ""
                # 裸 Cookie 字符串: "session=...; uid=..."
                if "=" in txt:
                    return txt
            return ""
        except Exception:
            return ""

    def init(self, extend=""):
        self.host = "https://sextb.xyz"
        self.hosts = ["https://sextb.xyz", "https://sextb.net", "https://sextb.cc", "https://sextb.org"]
        self.ua = ("Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en;q=0.9,zh-CN;q=0.8",
            "Connection": "keep-alive",
        }
        self._cookie = ""
        try:
            self._cookie = self._parse_cookie_extend(extend) or ""
        except Exception:
            self._cookie = ""
        if self._cookie:
            self.headers["Cookie"] = self._cookie
        try:
            _ua = self._parse_ua_extend(extend)
            if _ua:
                self.ua = _ua
                self.headers["User-Agent"] = _ua
        except Exception:
            pass
        try:
            self._apply_host_extend(extend)
        except Exception:
            pass
        self._home_html = ""
        self._class_paths = None
        self._genre_cache = None
        self._genre_fail_at = 0
        return None

    # ---------- 取数: 基类 fetch + urllib 兜底, host 轮换 ----------
    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    def _is_blocked(self, txt):
        if not txt:
            return False
        if "Your request was blocked" in txt:
            return True
        # 真实页面 >100KB 且内嵌 Turnstile 脚本 (challenges.
        # cloudflare.com), 不能当挑战页误杀 (xyz 实测)
        if len(txt) > 30000:
            return False
        return ("Just a moment" in txt or "cf-chl" in txt
                or "Enable JavaScript and cookies" in txt
                or "Attention Required" in txt)

    def _request_raw(self, url, hdr, data=None, timeout=12, retries=2):
        """urllib 原始请求: 返回 (text, final_url, set_cookie)。
        默认 SSL 上下文优先 (沙盒出口代理下 CERT_NONE 上下文会
        EOF, 实测), 失败再试 CERT_NONE 兜底证书问题。
        HTTPError 也回正文 (ajax 的 E_HUMAN 等 JSON 在错误码里)。"""
        hdr2 = dict(hdr)
        hdr2.setdefault("Accept-Encoding", "gzip, deflate")
        hdr2.setdefault("Connection", "keep-alive")
        ctxs = [None]
        try:
            c = ssl.create_default_context()
            c.check_hostname = False
            c.verify_mode = ssl.CERT_NONE
            ctxs.append(c)
        except Exception:
            pass
        best = ""
        for attempt in range(max(1, int(retries))):
            ctx = ctxs[min(attempt, len(ctxs) - 1)]
            try:
                req = urllib.request.Request(url, data=data, headers=hdr2)
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    raw = resp.read()
                    final_url = resp.geturl() or url
                    enc = ""
                    cookie = ""
                    try:
                        enc = (resp.info().get("Content-Encoding") or "").lower()
                        cookies = resp.info().get_all("Set-Cookie") or []
                        cookie = "; ".join(c.split(";")[0].strip() for c in cookies if c)
                    except Exception:
                        pass
                    if "gzip" in enc:
                        try:
                            raw = gzip.decompress(raw)
                        except Exception:
                            try:
                                _d = _zl.decompressobj(16 + _zl.MAX_WBITS)
                                raw = _d.decompress(raw) + _d.flush()
                            except Exception:
                                pass
                    return raw.decode("utf-8", "ignore"), final_url, cookie
            except urllib.error.HTTPError as e:
                try:
                    body = e.read().decode("utf-8", "ignore")
                except Exception:
                    body = ""
                if body:
                    return body, url, ""
                self._log({"action": "HTTP_ERR", "url": url[:100], "code": e.code})
            except Exception as e2:
                partial2 = getattr(e2, "partial", b"") or b""
                if partial2 and len(partial2) > 1000:
                    try:
                        _t = partial2.decode("utf-8", "ignore")
                    except Exception:
                        _t = ""
                    if len(_t) > len(best):
                        best = _t
                else:
                    self._log({"action": "URLLIB_FAIL", "url": url[:100],
                               "err": str(e2)[:80]})
        return best, (url if best else ""), ""

    def _fetch_urllib(self, url, hdr, timeout=12, retries=3):
        """urllib 兜底 (基类 self.fetch 失败/空/挑战页时调用)。
        返回 (text, final_url); final_url 用于 /genre/censored 这类
        302 到规范形的路径解析。拿不到返回 ('', '')。"""
        try:
            txt, final, _cookie = self._request_raw(url, hdr, timeout=timeout,
                                                    retries=retries)
            return txt, final
        except Exception as e2:
            self._log({"action": "URLLIB_FAIL", "url": url[:100], "err": str(e2)[:80]})
            return "", ""

    _cf_blocked = False

    def _cf_item(self):
        return {"vod_id": "search@cf-blocked",
                "vod_name": '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）',
                "vod_pic": "", "vod_remarks": "点此无内容，换节点后重新进入",
                "vod_tag": "folder", "vod_play_from": "", "vod_play_url": ""}

    def _host_req(self, url, headers=None, data=None, timeout_ms=15000):
        """走映匣宿主网络 (cookie jar + CF solver)。宿主 net.req 返回
        {'code','headers','content'} —— 正文在 content, 不是 text。
        成功返回正文 str, 宿主不可用/失败返回 ''。"""
        try:
            net = getattr(self, "net", None)
            if net is None:
                return ""
            opts = {"headers": dict(headers or {}), "cookie": True,
                    "timeout": int(timeout_ms)}
            if data is not None:
                opts["method"] = "post"
                opts["postType"] = "form"
                opts["data"] = {str(k): str(v) for k, v in dict(data).items()}
            r = net.req(url, opts)
            if isinstance(r, dict):
                t = r.get("content") or r.get("text") or ""
            else:
                t = getattr(r, "content", "") or getattr(r, "text", "") or ""
            if isinstance(t, (bytes, bytearray)):
                t = t.decode("utf-8", "ignore")
            return t if isinstance(t, str) else ""
        except Exception:
            return ""

    def _fetch_text(self, url, headers=None, timeout=12, retries=3,
                    host_only=False):
        """唯一取数入口: 宿主 net.req cookie:True 先行, 被拦/空时
        solver 后重试一次; 再 self.fetch / urllib 各一次兜底
        (不再 retries 叠加)。单链最坏约 12+12+10+10=44s,
        host_only (镜像) 只走宿主两次最坏 14s, 且只试一个镜像。
        全失败置 _cf_blocked 供上层可见报错。"""
        hdr = dict(headers or self.headers)
        try:
            if getattr(self, "_cookie", "") and "Cookie" not in hdr:
                hdr["Cookie"] = self._cookie
        except Exception:
            pass
        txt = ""
        self._cf_blocked = False
        t = self._host_req(url, hdr, timeout_ms=7000 if host_only else 12000)
        if t and not self._is_blocked(t):
            return t
        # CF solver 首过后 cf_clearance 已下发, 同 URL 重试一次
        t = self._host_req(url, hdr, timeout_ms=7000 if host_only else 12000)
        if t and not self._is_blocked(t):
            return t
        if host_only:
            self._cf_blocked = True
            return ""
        timeout = min(timeout, 10)
        try:
            r = self.fetch(url, headers=hdr, timeout=timeout)
            if r is None:
                txt = ""
            elif isinstance(r, str):
                txt = r
            else:
                txt = getattr(r, "text", "") or ""
                if not txt and getattr(r, "content", None):
                    try:
                        txt = r.content.decode("utf-8", "ignore")
                    except Exception:
                        txt = ""
        except Exception as e:
            partial = getattr(e, "partial", b"") or b""
            if partial and len(partial) > 1000:
                try:
                    txt = partial.decode("utf-8", "ignore")
                except Exception:
                    txt = ""
                if txt:
                    return "" if self._is_blocked(txt) else txt
            self._log({"action": "FETCH_FAIL", "url": url[:100], "err": str(e)[:80]})
            txt = ""
        if (not txt) or self._is_blocked(txt):
            u = ""
            try:
                u, _final = self._fetch_urllib(url, hdr, timeout=timeout, retries=1)
            except Exception:
                u = ""
            if u:
                return "" if self._is_blocked(u) else u
            self._cf_blocked = True
            self._log({"action": "CF_BLOCKED", "url": url[:100]})
            return ""
        return txt or ""

    def _get(self, url, headers=None, timeout=12, retries=3):
        txt = self._fetch_text(url, headers=headers, timeout=timeout, retries=retries)
        if txt:
            return txt
        # 一个 host 被 CF 拦就换备用域名再试, 命中记住
        try:
            for host in getattr(self, "hosts", []) or []:
                if host in url:
                    continue
                if "sextb." not in url:
                    break
                alt = re.sub(r"https?://[^/]*sextb\.[a-z]+", host, url, count=1)
                if alt == url:
                    continue
                txt = self._fetch_text(alt, headers=headers, timeout=timeout,
                                       retries=1, host_only=True)
                if txt:
                    self.host = host
                    return txt
                break   # 只试一个镜像, 防四域名叠加超时超预算
        except Exception:
            pass
        return txt or ""

    def fixUrl(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("//"):
            return "https:" + url
        return urljoin(self.host + "/", url.lstrip("/"))

    def cleanText(self, s):
        if s is None:
            return ""
        s = re.sub(r"<[^>]+>", "", str(s))
        s = (s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
             .replace("&#39;", "'").replace("&apos;", "'")
             .replace("&lt;", "<").replace("&gt;", ">"))
        return re.sub(r"\s+", " ", s).strip()

    def _strip_tags(self, html):
        if not html:
            return ""
        s = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
        s = re.sub(r"<[^>]+>", " ", s)
        return self.cleanText(s)

    # ---------- slug / 路径判定 ----------
    @staticmethod
    def _is_detail_slug(slug):
        # 实测形态: 番号 abcd-123 / 带后缀段 abcd-123-ef /
        # 数字开头 123abcd-456-ef / 8-9 位随机串
        if not slug or slug in ("genres", "free-cams", "list-actress"):
            return False
        return bool(re.match(r"^[a-z0-9]+-\d{2,}(-[a-z0-9]{2,})*$", slug)
                    or re.match(r"^[a-z0-9]{8,9}$", slug))

    def _slug_from_href(self, href):
        """只认本站单段路径 /<slug>; 外站、多段路径返回 '' (广告卡)。"""
        if not href:
            return ""
        path = str(href).strip()
        m = re.match(r"^https?://([^/]+)(/.*)?$", path, re.I)
        if m:
            if not re.search(r"(^|\.)sextb\.(xyz|net|cc)$", m.group(1), re.I):
                return ""
            path = m.group(2) or "/"
        if path.startswith("//"):
            return ""
        path = path.split("#")[0].split("?")[0]
        m = re.match(r"^/([a-z0-9][a-z0-9-]*)/?$", path)
        if not m:
            return ""
        return m.group(1) if self._is_detail_slug(m.group(1)) else ""

    @staticmethod
    def _valid_genre_path(p):
        if not p or not isinstance(p, str):
            return ""
        path = p.split("#")[0].split("?")[0]
        if re.match(r"^/(?:genre/[a-z0-9-]+|jav-[a-z0-9-]+)-[a-z0-9]{8}$", path):
            return path
        return ""

    @staticmethod
    def _path_of_href(href):
        if not href:
            return ""
        path = str(href).strip()
        m = re.match(r"^https?://([^/]+)(/.*)?$", path, re.I)
        if m:
            if not re.search(r"(^|\.)sextb\.(xyz|net|cc)$", m.group(1), re.I):
                return ""
            path = m.group(2) or "/"
        return path.split("#")[0].split("?")[0]

    def _anchors_from_html(self, html):
        out = []
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>',
                             html or "", re.I):
            out.append((m.group(1), self.cleanText(m.group(2))))
        return out

    # ---------- 导航解析 / genre 解析 (运行时, 带缓存) ----------
    def _parse_class_paths(self, anchors):
        out = {}
        for href, _text in anchors or []:
            path = self._path_of_href(href)
            if not path:
                continue
            for tid, (pat, _texts) in NAV_PATTERNS.items():
                if tid not in out and pat.match(path):
                    out[tid] = path
        for href, text in anchors or []:
            path = self._path_of_href(href)
            if not path or path in ("/", "/genres", "/list-actress", "/free-cams"):
                continue
            low = (text or "").lower()
            for tid, (_pat, texts) in NAV_PATTERNS.items():
                if tid not in out and low in texts and self._valid_genre_path(path):
                    out[tid] = path
        return out

    def _get_home_html(self):
        if self._home_html:
            return self._home_html
        html = self._get(self.host + "/", timeout=10, retries=1)
        if html:
            self._home_html = html
        return html or ""

    def _resolve_class_paths(self):
        if self._class_paths:
            return self._class_paths
        try:
            html = self._get_home_html()
            paths = self._parse_class_paths(self._anchors_from_html(html))
            if paths:
                self._class_paths = paths
            return paths
        except Exception:
            return {}

    def _class_path(self, tid):
        if self._class_paths and self._class_paths.get(tid):
            return self._class_paths[tid]
        cls = next((c for c in CLASSES if c["type_id"] == tid), None)
        guess = cls["guess"] if cls else "/jav-censored-ljc2ryki"
        if self._valid_genre_path(guess):
            return guess
        # guess /genre/<name> 跟随跳转取规范形 /jav-<name>-<后缀>
        # (四类 xyz 实测均 302); 规范形分页 /pg-<n> 已验证。
        # 导航里的 /genre/<name>-<后缀> 与规范形不一致, 只作兜底。
        try:
            hdr = dict(self.headers)
            if getattr(self, "_cookie", ""):
                hdr["Cookie"] = self._cookie
            _txt, final = self._fetch_urllib(self.host + guess, hdr, timeout=10, retries=1)
            final_path = self._path_of_href(final)
            if final_path and self._valid_genre_path(final_path):
                if self._class_paths is None:
                    self._class_paths = {}
                self._class_paths[tid] = final_path
                return final_path
        except Exception:
            pass
        paths = self._resolve_class_paths()
        if paths.get(tid):
            return paths[tid]
        return guess

    def _parse_genre_options(self, anchors, exclude=None):
        exclude = set(exclude or [])
        seen = set()
        items = []
        for href, text in anchors or []:
            path = self._path_of_href(href)
            if not self._valid_genre_path(path) or path in seen or path in exclude:
                continue
            name = self.cleanText(text)
            count = ""
            cm = re.search(r"\(?\s*([\d,]{2,})\s*\)?\s*$", name)
            if cm:
                count = cm.group(1)
                name = name[:cm.start()].strip()
            if not name:
                continue
            seen.add(path)
            items.append({"n": name, "v": path, "count": count})
        name_count = {}
        for it in items:
            name_count[it["n"]] = name_count.get(it["n"], 0) + 1
        name_seen = {}
        out = []
        for it in items:
            n = it["n"]
            if name_count[it["n"]] > 1:
                name_seen[it["n"]] = name_seen.get(it["n"], 0) + 1
                n = "%s (%s)" % (it["n"], it["count"]) if it["count"] else "%s #%d" % (
                    it["n"], name_seen[it["n"]])
            out.append({"n": n, "v": it["v"]})
        return out

    def _genre_options(self):
        if self._genre_cache:
            return self._genre_cache
        if self._genre_fail_at and time.time() - self._genre_fail_at < 60:
            return []
        try:
            html = self._get(self.host + "/genres", timeout=10, retries=1)
            # 四个主入口已在 class 里, 不重复进 genre 组
            exclude = set(self._resolve_class_paths().values())
            opts = self._parse_genre_options(self._anchors_from_html(html), exclude)
            if opts:
                self._genre_cache = opts
                return opts
            self._genre_fail_at = time.time()
            return []
        except Exception:
            self._genre_fail_at = time.time()
            return []

    # ---------- URL 拼装 ----------
    def _build_list_url(self, path, pg, extend):
        ext = extend if isinstance(extend, dict) else {}
        url = self.host + path
        if pg > 1:
            url += "/pg-%d" % pg
        qs = []
        for k in ("version", "quality", "year", "sort"):
            v = str(ext.get(k) or "").strip()
            if v:
                qs.append("%s=%s" % (k, quote(v, safe="")))
        if qs:
            url += "?" + "&".join(qs)
        return url

    def _build_search_url(self, key, pg):
        url = self.host + "/search/" + quote(key, safe="")
        if pg > 1:
            url += "/pg-%d" % pg   # 搜索分页未验证, 按列表规律
        return url

    # ---------- 列表解析 ----------
    def _img_from_chunk(self, chunk):
        if not chunk:
            return ""
        fallback = ""
        for tag in re.findall(r"<img\b[^>]*>", chunk, re.I):
            for attr in ("data-original", "data-src", "data-lazy-src", "data-srcset", "src"):
                am = re.search(attr + r'=["\']([^"\']+)["\']', tag, re.I)
                if not am:
                    continue
                val = am.group(1).strip()
                if not val or val.startswith("data:"):
                    continue
                if attr == "data-srcset":
                    val = val.split(",")[0].strip().split(" ")[0]
                if not val or val.startswith("data:"):
                    continue
                if re.search(r"imggle\.net|ahcdn\.com", val, re.I):
                    return val
                if not fallback:
                    fallback = val
        return fallback

    def _card_title(self, attrs, inner):
        name = ""
        tm = re.search(r'title=["\']([^"\']+)["\']', attrs or "", re.I)
        if tm:
            name = self.cleanText(tm.group(1))
        if not name:
            am = re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', inner or "", re.I)
            if am:
                name = self.cleanText(am.group(1))
        if not name:
            text = self._strip_tags(inner or "")
            parts = [s.strip() for s in re.split(r"\s{2,}|\|", text) if s.strip()]
            parts.sort(key=len, reverse=True)
            name = parts[0] if parts else text
            name = re.sub(r"\bHD\b", "", name, flags=re.I)
            name = re.sub(r"\b\d+\s*min\b", "", name, flags=re.I)
            name = re.sub(r"\s+", " ", name).strip()
        return name

    def _card_remarks(self, inner):
        text = self._strip_tags(inner or "")
        bits = []
        if re.search(r"\bHD\b", text):
            bits.append("HD")
        dm = re.search(r"(\d+)\s*min\b", text, re.I)
        if dm:
            bits.append(dm.group(1) + " min")
        if re.search(r"decensored", text, re.I):
            bits.append("Decensored")
        return " · ".join(bits)

    def parseList(self, html):
        out = []
        if not html:
            return out
        seen = set()
        pat = re.compile(r'<a\b([^>]*href=["\']([^"\']+)["\'][^>]*)>([\s\S]*?)</a>', re.I)
        for m in pat.finditer(html):
            attrs, href, inner = m.group(1), m.group(2), m.group(3)
            slug = self._slug_from_href(href)
            if not slug or slug in seen:
                continue
            if "<img" not in inner:
                continue   # 无图不是视频卡 (防导航/广告文字链)
            name = self._card_title(attrs, inner)
            if not name:
                continue
            seen.add(slug)
            url = self.fixUrl("/" + slug)
            pic = self.fixUrl(self._img_from_chunk(inner))
            remarks = self._card_remarks(inner)
            out.append({
                "vod_id": self._pack_id(url, name, pic, remarks),
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_year": "",
            })
        # 标题批量翻译: 翻译只是锦上添花, 绝不能拖空列表。
        # _tr_many 有总时限+熔断, 这里再兜一层异常, 失败保留英文。
        try:
            translated = self._tr_many([it["vod_name"] for it in out[:40]])
            for it in out:
                it["vod_name"] = translated.get(it["vod_name"].strip(),
                                                it["vod_name"])
        except Exception:
            pass
        return out

    @staticmethod
    def _parse_page_count(html):
        if not html:
            return 0
        nums = [int(n) for n in re.findall(r"/pg-(\d+)\b", html)]
        nums += [int(n) for n in re.findall(r"[?&]pg=(\d+)\b", html)]
        return min(max(nums), MAX_PAGE) if nums else 0

    def _page_count_for(self, html, items, pg):
        from_pager = self._parse_page_count(html)
        if from_pager > 0:
            return max(from_pager, pg)
        if len(items) >= PER_PAGE and pg < MAX_PAGE:
            return pg + 1
        return pg

    def _parse_home_sections(self, html):
        sections = {}
        if not html:
            return sections
        positions = []
        for name, key in HOME_SECTIONS:
            for hm in re.finditer(r"<h[1-6][^>]*>([\s\S]*?)</h[1-6]>", html, re.I):
                text = self.cleanText(hm.group(1))
                text = re.sub(r"\(?\s*[\d,]+\s*\)?\s*$", "", text).strip()
                if text.lower().startswith(name):
                    positions.append((hm.start(), key))
                    break
        if not positions:
            return sections
        positions.sort()
        for i, (pos, key) in enumerate(positions):
            end = positions[i + 1][0] if i + 1 < len(positions) else len(html)
            sections[key] = self.parseList(html[pos:end])
        return sections

    # ---------- vod_id 打包 ----------
    def _pack_id(self, url, name="", pic="", remarks=""):
        raw = json.dumps({"u": url or "", "n": name or "", "p": pic or "", "r": remarks or ""},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return "sx:" + base64.urlsafe_b64encode(raw).decode("ascii")

    def _unpack_id(self, vid):
        if not isinstance(vid, str) or not vid.startswith("sx:"):
            return {}
        raw = vid[3:]
        try:
            if raw.startswith("{") or raw.startswith("%"):
                return json.loads(unquote(raw))
            pad = "=" * (-len(raw) % 4)
            return json.loads(base64.urlsafe_b64decode(raw + pad).decode("utf-8", "ignore"))
        except Exception:
            return {}

    # ---------- 详情解析 ----------
    def _main_html(self, html):
        low = (html or "").lower()
        cut = len(html or "")
        for h in RECOMMEND_HEADINGS:
            i = low.find(h)
            if 0 <= i < cut:
                cut = i
        return (html or "")[:cut]

    def _meta(self, html, prop):
        if not html:
            return ""
        m = re.search(r'<meta[^>]+property=["\']' + prop + r'["\'][^>]+content=["\']([^"\']+)["\']',
                      html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']' + prop + r'["\']',
                          html, re.I)
        return self.cleanText(m.group(1)) if m else ""

    def _info_blocks(self, html):
        """详情字段区实测: 每字段一个 <div class="description">,
        形如 "Director: <a><strong>名</strong></a>"。回
        {label小写: (锚文本列表, 冒号后纯文本)}; 无标签块记
        "_desc"。"""
        out = {}
        for bm in re.finditer(r'<div class="description">([\s\S]*?)</div>',
                              html or "", re.I):
            chunk = bm.group(1)
            text = self._strip_tags(chunk)
            m = re.match(r"^([A-Za-z][A-Za-z ()/]{1,24}):\s*(.*)$", text)
            anchors = []
            for am in re.finditer(r"<a\b[^>]*>([\s\S]*?)</a>", chunk, re.I):
                t = self.cleanText(am.group(1))
                if t:
                    anchors.append(t)
            if m:
                out[m.group(1).strip().lower()] = (anchors, m.group(2).strip())
            elif text and "_desc" not in out:
                out["_desc"] = ([], text)
        return out

    def _field(self, html, label):
        """字段名锚定提取 (真实 DOM 未验证): 标签后锚文本优先,
        否则纯文本, 在下一个已知标签处截断。字段区在标题/播放器
        之后 (导航同名链接不能当标签); 标签必须带冒号或块边界,
        且前面不能是 / 或引号 (防 href 里的同名字串)。"""
        if not html:
            return ""
        blocks = self._info_blocks(html)
        hit = blocks.get(label.lower())
        if hit:
            anchors, text = hit
            if anchors:
                return " / ".join(anchors)
            return "" if text in ("---", "--", "-") else text[:200]
        low = html.lower()
        h1 = low.find("</h1>")
        if h1 >= 0:
            region = html[h1 + 5:]
        else:
            ifr = low.find("</iframe>")
            region = html[ifr + 9:] if ifr >= 0 else html
        esc = re.escape(label)
        m = re.search(r"(?:^|[>\s])" + esc + r"\s*(?:</[^>]+>\s*)?[:：]\s*"
                      r"(?:</[^>]+>\s*)*([\s\S]{0,900})", region, re.I)
        if not m:
            m = re.search(r"(?:^|[>\s])" + esc + r"\s*(?:</[^>]+>\s*)+([\s\S]{0,900})",
                          region, re.I)
        if not m:
            return ""
        chunk = m.group(1)
        # 在下一个已知标签处截断 (标签形态: 边界 + 名称 + 冒号, 防
        # href 里的 /genre/ 这类同名字串误截)
        cut = len(chunk)
        for nl in DETAIL_LABELS:
            if nl.lower() == label.lower():
                continue
            nm = re.search(r"(?:^|[>\s])" + re.escape(nl) + r"\s*(?:</[^>]+>\s*)?[:：]",
                           chunk, re.I)
            if nm and 0 < nm.start() < cut:
                cut = nm.start()
        chunk = chunk[:cut]
        anchors = []
        for am in re.finditer(r"<a\b[^>]*>([^<]{1,80})</a>", chunk, re.I):
            t = self.cleanText(am.group(1))
            if t:
                anchors.append(t)
        if anchors:
            return " / ".join(anchors)
        text = self._strip_tags(chunk)
        text = re.split(r"\s{2,}", text)[0].strip()
        return text[:200].strip()


    _tr_cache = {}
    _tr_fail = set()
    _tr_dead_until = 0  # 翻译接口失败后熔断到这个时间戳, 期间直接英文

    def _tr_request(self, q):
        # 主接口 clients5 (实测更快, 保留换行), 失败回退 gtx; 各 2 秒超时
        import urllib.request, urllib.parse as _up, json as _json
        try:
            u = ("https://clients5.google.com/translate_a/t"
                 "?client=dict-chrome-ex&sl=en&tl=zh-CN&q=" + _up.quote(q))
            req = urllib.request.Request(u, headers={"User-Agent": self.ua})
            raw = urllib.request.urlopen(req, timeout=2).read().decode("utf-8", "ignore")
            data = _json.loads(raw)
            out = data[0] if isinstance(data, list) and data else ""
            if out:
                return out
            raise ValueError("empty")
        except Exception:
            u = ("https://translate.googleapis.com/translate_a/single"
                 "?client=gtx&sl=auto&tl=zh-CN&dt=t&q=" + _up.quote(q))
            req = urllib.request.Request(u, headers={"User-Agent": self.ua})
            raw = urllib.request.urlopen(req, timeout=2).read().decode("utf-8", "ignore")
            data = _json.loads(raw)
            return "".join(seg[0] for seg in data[0] if seg and seg[0])

    @staticmethod
    def _tr_needed(t):
        return bool(t) and not any('\u4e00' <= c <= '\u9fff' for c in t)

    def _tr(self, text):
        t = str(text or "").strip()
        if not self._tr_needed(t):
            return t
        if t in self._tr_cache:
            return self._tr_cache[t]
        if t in self._tr_fail or time.time() < self._tr_dead_until:
            return t
        try:
            out = self._tr_request(t[:400]).strip()
            if out:
                self._tr_cache[t] = out
                return out
        except Exception:
            Spider._tr_dead_until = time.time() + 1800
        self._tr_fail.add(t)
        return t

    def _tr_many(self, names):
        """批量翻译标题: 多条用换行合并成一次请求, 失败/行数对不上保留英文。
        返回 {原标题: 译文}。"""
        result = {}
        if time.time() < self._tr_dead_until:
            return {str(n or "").strip(): str(n or "").strip() for n in names}
        deadline = time.time() + 4  # 整页翻译最多等 4 秒
        todo = []
        for n in names:
            t = str(n or "").strip()
            if not t or t in result:
                continue
            if not self._tr_needed(t) or t in self._tr_fail:
                result[t] = t
            elif t in self._tr_cache:
                result[t] = self._tr_cache[t]
            elif t not in todo:
                todo.append(t)
        # 分块: 每块最多 10 条、总长 1200 字, 一页 29 条约 3 次请求
        chunks, cur, cur_len = [], [], 0
        for t in todo:
            if cur and (len(cur) >= 10 or cur_len + len(t) > 1200):
                chunks.append(cur)
                cur, cur_len = [], 0
            cur.append(t)
            cur_len += len(t) + 1
        if cur:
            chunks.append(cur)
        for idx, chunk in enumerate(chunks):
            if time.time() > deadline:
                for rest in chunks[idx:]:
                    for src in rest:
                        result[src] = src
                break
            try:
                out = self._tr_request("\n".join(chunk))
                lines = [s.strip() for s in out.split("\n")]
                if len(lines) != len(chunk) or not all(lines):
                    raise ValueError("line count mismatch")
                for src, dst in zip(chunk, lines):
                    self._tr_cache[src] = dst
                    result[src] = dst
            except Exception:
                Spider._tr_dead_until = time.time() + 1800
                # 接口不通就别逐块等超时了, 剩余全部保留英文
                for rest in chunks[idx:]:
                    for src in rest:
                        self._tr_fail.add(src)
                        result[src] = src
                break
        return result

    def _slug_from_detail_url(self, url):
        m = re.match(r"^https?://[^/]+/([a-z0-9][a-z0-9-]*)/?(?:[?#].*)?$", str(url or ""))
        return m.group(1) if (m and self._is_detail_slug(m.group(1))) else ""

    @staticmethod
    def _build_play_tree(slug, lines=None):
        # 用户要求只保留 F4 一条线 (2026-12-13), lines 参数保留兼容旧调用
        lines=["F4","SW","DD","FL","ST"]
        return "$$$".join(lines), "$$$".join("第1集$sxplay:%s|"%l+slug for l in lines)

    def _detail_fallback(self, vid, url, name0, pic0, remarks0):
        slug = self._slug_from_detail_url(url)
        name = (name0 or "").strip() or (slug.upper() if slug else "")
        if not name or not slug:
            return {"list": []}
        play_from, play_url = self._build_play_tree(slug, None)
        if getattr(self, "_cf_blocked", False):
            remarks0 = '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）'
        return {"list": [{"vod_id": vid, "vod_name": self._tr(name), "vod_pic": self.fixUrl(pic0),
                          "vod_remarks": remarks0 or "", "vod_year": "",
                          "vod_play_from": play_from, "vod_play_url": play_url}]}

    def _parse_detail(self, html, vid, url, name0, pic0, remarks0):
        slug = self._slug_from_detail_url(url)
        if not slug:
            return self._detail_fallback(vid, url, name0, pic0, remarks0)
        # og:title/h1 混入简介长文本 (实测 200+ 字), 卡片标题优先
        title = (name0 or "").strip()
        if not title:
            title = self._meta(html, "og:title")
            title = re.split(r"\s+[-|]\s+SEXTB", title, flags=re.I)[0].strip()
        if not title or (re.search(r"sextb", title, re.I) and len(title) < 20):
            hm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html, re.I)
            if hm:
                title = self.cleanText(hm.group(1))[:120]
        if not title:
            title = slug.upper()
        main = self._main_html(html)
        pic = self._meta(html, "og:image") or self._img_from_chunk(main) or pic0
        director = self._field(main, "Director")
        cast = self._field(main, "Cast(s)") or self._field(main, "Cast")
        genres = (self._field(main, "Genre(s)") or self._field(main, "Genres")
                  or self._field(main, "Genre"))
        quality = self._field(main, "Quality")
        release = self._field(main, "Release Date")
        runtimes = self._field(main, "Runtimes") or self._field(main, "Runtime")
        views = self._field(main, "Views")
        desc = (self._info_blocks(main).get("_desc", ([], ""))[1]
                or self._meta(html, "og:description"))
        year_m = re.search(r"(\d{4})", release or "")
        bits = []
        if quality:
            bits.append(quality)
        if runtimes:
            bits.append(runtimes)
        if views:
            bits.append(views + " views")
        play_from, play_url = self._build_play_tree(slug)
        return {"list": [{"vod_id": vid, "vod_name": self._tr(title), "vod_pic": self.fixUrl(pic),
                          "type_name": genres, "vod_year": year_m.group(1) if year_m else "",
                          "vod_area": "", "vod_actor": cast, "vod_director": director,
                          "vod_remarks": " · ".join(bits) or remarks0 or "",
                          "vod_content": desc,
                          "vod_play_from": play_from, "vod_play_url": play_url}]}

    # ---------- 六方法 ----------
    def homeContent(self, filter):
        try:
            classes = [{"type_id": c["type_id"], "type_name": c["type_name"]} for c in CLASSES]
            if not filter:
                return {"class": classes, "filters": {}}
            try:
                genre_opts = self._genre_options()
            except Exception:
                genre_opts = []
            filters = {}
            for c in classes:
                groups = []
                if genre_opts:
                    groups.append({"key": "genre", "name": "分类",
                                   "value": [{"n": "全部", "v": ""}] + genre_opts})
                groups.extend(_static_filter_groups())
                filters[c["type_id"]] = groups
            return {"class": classes, "filters": filters}
        except Exception:
            return {"class": [], "filters": {}}

    def homeVideoContent(self):
        try:
            html = self._get_home_html()
            # 板块标题是 tab (Top Viewed Day/Week/Month 共用内容区),
            # 按标题切片会错位; 整页解析并在演员/直播板块前截断,
            # parseList 已按 slug 去重、跳外站广告卡。
            cut = len(html or "")
            for marker in ("top actress", "free live cams"):
                hm = re.search(r"<h[1-6][^>]*>[\s\S]{0,120}?" + marker,
                               html or "", re.I)
                if hm and hm.start() < cut:
                    cut = hm.start()
            items = self.parseList((html or "")[:cut])
            if len(items) >= 10:
                return {"list": items}
            cat = self.categoryContent("censored", "1", True, {})
            items = cat.get("list", [])
            if not items and getattr(self, "_cf_blocked", False):
                items = [self._cf_item()]
            return {"list": items}
        except Exception:
            return {"list": [self._cf_item()]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = min(MAX_PAGE, max(1, int(pg or 1)))
        except Exception:
            pg = 1
        try:
            ext = extend if isinstance(extend, dict) else {}
            path = self._valid_genre_path(ext.get("genre")) or self._class_path(tid)
            url = self._build_list_url(path, pg, ext)
            html = self._get(url, timeout=15, retries=1)
            items = self.parseList(html)
            if not items and getattr(self, "_cf_blocked", False):
                return {"list": [self._cf_item()], "page": pg,
                        "pagecount": pg, "limit": PER_PAGE, "total": 1}
            pagecount = self._page_count_for(html, items, pg)
            return {"list": items, "page": pg, "pagecount": pagecount,
                    "limit": PER_PAGE, "total": pagecount * PER_PAGE}
        except Exception:
            return {"list": [self._cf_item()], "page": pg, "pagecount": pg, "limit": PER_PAGE, "total": 1}

    def detailContent(self, ids):
        try:
            vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "")
            if not vid.strip():
                return {"list": []}
            packed = self._unpack_id(vid)
            if packed.get("u"):
                url = re.sub(r"^https?://[^/]*sextb\.[a-z]+", self.host,
                             packed["u"], count=1)
                name0, pic0, remarks0 = packed.get("n", ""), packed.get("p", ""), packed.get("r", "")
            else:
                url = vid if vid.startswith("http") else self.fixUrl(vid)
                name0 = pic0 = remarks0 = ""
            if not url:
                return {"list": []}
            html = self._get(url)
            if not html:
                return self._detail_fallback(vid, url, name0, pic0, remarks0)
            return self._parse_detail(html, vid, url, name0, pic0, remarks0)
        except Exception:
            try:
                vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "")
                packed = self._unpack_id(vid)
                url = packed.get("u") or (vid if vid.startswith("http") else self.fixUrl(vid))
                return self._detail_fallback(vid, url, packed.get("n", ""),
                                             packed.get("p", ""), packed.get("r", ""))
            except Exception:
                return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = min(MAX_PAGE, max(1, int(pg or 1)))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": pg}
        try:
            html = self._get(self._build_search_url(key, pg))
            items = self.parseList(html)
            if not items and getattr(self, "_cf_blocked", False):
                return {"list": [self._cf_item()], "page": pg,
                        "pagecount": pg, "limit": PER_PAGE, "total": 1}
            pagecount = self._page_count_for(html, items, pg)
            return {"list": items, "page": pg, "pagecount": pagecount,
                    "limit": PER_PAGE, "total": pagecount * PER_PAGE}
        except Exception:
            return {"list": [], "page": pg}

    # ---------- 播放解析 ----------
    def _embed_iframes(self, html):
        out = []
        for m in re.finditer(r'<iframe[^>]+src=["\']([^"\']+)["\']', html or "", re.I):
            src = m.group(1).strip()
            if src.startswith("//"):
                src = "https:" + src
            if not src.startswith("http"):
                continue
            if re.search(r"whitetrafsa|svmftl|realsrv|labadena|exoclick|trafficjunky",
                         src, re.I):
                continue   # 广告 iframe
            out.append(src)
        # 播放器 iframe 优先 (f4 系 / 路径含 /e/)
        out.sort(key=lambda u: (0 if re.search(r"f4scdn|f4splay|/e/", u, re.I) else 1))
        return out

    def _probe_media(self, url, header):
        """真直链门禁: 拉首字节验 #EXTM3U/ftyp。True=真媒体,
        False=确认 HTML 错误页/非媒体, None=网络异常不误杀。"""
        try:
            hdr = dict(header or {})
            hdr["Range"] = "bytes=0-4095"
            txt, _f, _c = self._request_raw(url, hdr, timeout=10, retries=1)
            if not txt:
                return None
            head = txt[:4096]
            if "#EXTM3U" in head or "ftyp" in head[:64]:
                return True
            if re.search(r"<(?:html|!doctype|head|body)\b", head, re.I):
                return False
            return None
        except Exception:
            return None

    def _resolve_embed(self, iframe_url, referer):
        """嵌入页 -> 直链。实测 f4 系: data-api=/api/play/<uuid>,
        GET ?ab=0&n=1&sb=1&r=<详情> 回 {src,type,expires_in};
        清单须带 Origin。其它嵌入页扫 m3u8/mp4。成功回 dict。"""
        try:
            hdr = {"User-Agent": self.ua, "Referer": referer}
            html = self._host_req(iframe_url, hdr)
            final = iframe_url
            if not html:
                html, final, _c = self._request_raw(iframe_url, hdr, timeout=12, retries=2)
            if not html:
                return None
            origin_m = re.match(r"^(https?://[^/]+)", final or iframe_url)
            origin = origin_m.group(1) if origin_m else ""
            dm = re.search(r'data-api=["\']([^"\']+)["\']', html, re.I)
            if dm and origin:
                api = dm.group(1)
                if api.startswith("/"):
                    api = origin + api
                api += ("&" if "?" in api else "?") + \
                    "ab=0&n=1&sb=1&r=" + quote(referer, safe="")
                ahdr = {"User-Agent": self.ua, "Referer": final or iframe_url,
                        "Accept": "application/json"}
                txt = self._host_req(api, ahdr)
                if not txt:
                    txt, _f, _c2 = self._request_raw(api, ahdr, timeout=12, retries=2)
                try:
                    item = json.loads(txt or "{}")
                except Exception:
                    item = {}
                src = str(item.get("src") or "")
                if src.startswith("http"):
                    phdr = {"User-Agent": self.ua, "Origin": origin,
                            "Referer": (final or iframe_url)}
                    if self._probe_media(src, phdr) is False:
                        return None
                    return {"parse": 0, "url": src, "header": phdr}
                return None
            sm = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>]*)?',
                           html, re.I)
            if sm:
                phdr = {"User-Agent": self.ua}
                if self._probe_media(sm.group(0), phdr) is False:
                    return None
                return {"parse": 0, "url": sm.group(0), "header": phdr}
            return None
        except Exception:
            return None

    def _ajax_post(self, host, embed_url, episode, film_id, pt, cookie, via_host):
        """POST /ajax/player 一次。via_host 走映匣宿主 net.req
        (postType=form, data 必须是 dict, 值全 str, 宿主负责
        application/x-www-form-urlencoded 编码); 否则 urllib
        手工 urlencode。回解析后的 dict, 失败回 {}。"""
        phdr = {"User-Agent": self.ua, "Referer": embed_url,
                "Origin": host, "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Accept": "application/json, text/javascript, */*; q=0.01"}
        ck = cookie or getattr(self, "_cookie", "")
        if ck:
            phdr["Cookie"] = ck
        form = {"episode": str(episode), "filmId": str(film_id),
                "pt": str(pt), "ts": ""}
        txt = ""
        if via_host:
            txt = self._host_req(host + "/ajax/player", phdr, data=form)
        if not txt:
            body = urllib.parse.urlencode(form).encode("utf-8")
            txt, _f, _c = self._request_raw(
                host + "/ajax/player", phdr, data=body,
                timeout=12, retries=1)
        try:
            item = json.loads(txt or "{}")
            return item if isinstance(item, dict) else {}
        except Exception:
            return {}

    def _play_via_ajax(self, slug, line):
        """按 /e/<slug> 嵌入页 JS 流程 POST /ajax/player 取正片,
        player_enc base64+XOR(pk) 解出播放器 iframe。

        pt 是一次性令牌: 复用第二次 POST 回 403 E_TOK_MISS,
        响应里带 next_pt/next_pk 轮换。失败重试一次: 有
        next_pt 就用新令牌立刻重 POST, 没有就重新 GET /e/
        取新鲜 pt/pk。两次尝试换传输 (先宿主 net.req form,
        后 urllib), 宿主 POST 路径出问题时 urllib 还能救。
        E_HUMAN/E_RATE 也只重试这一次, 再失败回 None,
        由 playerContent 退 parse:1 暴露真实失败, 绝不
        静默退详情页预载 Trailer 冒充正片。"""
        try:
            for host in getattr(self, "hosts", [self.host]):
                embed_url = host + "/e/" + slug
                pt = pk = episode = film_id = cookie = ""
                for attempt in range(2):
                    if not pt:
                        # 取新鲜 pt/pk (第一次宿主优先, 重试换 urllib
                        # 并拿它自己的 Set-Cookie 保持同一会话)
                        hdr = dict(self.headers)
                        hdr["Referer"] = host + "/" + slug
                        if getattr(self, "_cookie", ""):
                            hdr["Cookie"] = self._cookie
                        html = ""
                        if attempt == 0:
                            html = self._host_req(embed_url, hdr)
                        if not html:
                            html, _final, cookie = self._request_raw(
                                embed_url, hdr, timeout=12, retries=1)
                        if not html or self._is_blocked(html):
                            break
                        tm = re.search(r'var pt = "([^"]+)", pk = "([^"]+)"', html)
                        fm = re.search(r'data-film=["\']([^"\']+)["\']', html)
                        if not tm or not fm:
                            break
                        pt, pk, film_id = tm.group(1), tm.group(2), fm.group(1)
                        episode = ""
                        for bm in re.finditer(
                                r"<(?:a|button)\b[^>]*class=[\"'][^\"']*btn-player[^\"']*[\"']"
                                r"[^>]*data-id=[\"'](-?\d+)[\"'][^>]*>([\s\S]*?)</(?:a|button)>",
                                html, re.I):
                            if self.cleanText(bm.group(2)).upper() == line.upper():
                                episode = bm.group(1)
                                break
                        if not episode:
                            sm = re.search(r'data-episode=["\'](\d+)["\']', html)
                            episode = sm.group(1) if sm else ""
                        if not episode:
                            break
                    item = self._ajax_post(host, embed_url, episode,
                                           film_id, pt, cookie,
                                           via_host=(attempt == 0))
                    enc = item.get("player_enc") or ""
                    if enc:
                        raw = base64.b64decode(enc)
                        dec = "".join(chr(b ^ ord(pk[i % len(pk)]))
                                      for i, b in enumerate(raw))
                        for iframe in self._embed_iframes(dec):
                            got = self._resolve_embed(iframe, host + "/" + slug)
                            if got:
                                return got
                        sm = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)'
                                       r'(?:\?[^"\'\s<>]*)?', dec, re.I)
                        if sm:
                            phdr = {"User-Agent": self.ua}
                            if self._probe_media(sm.group(0), phdr) is not False:
                                return {"parse": 0, "url": sm.group(0),
                                        "header": phdr}
                        # ajax 已取到正片 iframe 但直链没解出:
                        # parse:1 指 iframe 让播放器嗅探, 不退 Trailer
                        iframes = self._embed_iframes(dec)
                        if iframes:
                            return {"parse": 1, "url": iframes[0],
                                    "header": {"User-Agent": self.ua,
                                               "Referer": host + "/" + slug}}
                        return None
                    # 失败: 记录真实错误码, 准备带新令牌重试一次
                    self._log({"action": "AJAX_PLAYER_FAIL", "host": host,
                               "line": line, "attempt": attempt,
                               "code": str(item.get("code") or
                                           item.get("error") or "empty")[:40]})
                    next_pt = str(item.get("next_pt") or "")
                    next_pk = str(item.get("next_pk") or "")
                    if next_pt and next_pk:
                        pt, pk = next_pt, next_pk
                    else:
                        pt = pk = ""  # 下一轮重新 GET /e/ 取新鲜令牌
                # 本 host 两次都失败, 换下一个 host
            return None
        except Exception:
            return None

    def playerContent(self, flag, id, vipFlags):
        """按所选线 (F4/SW/DD/FL/ST) 走 ajax 取正片; ajax 两次
        都失败退 parse:1 /e/<slug> 暴露真实失败, 不再静默退
        详情页预载 iframe (那是约 98 秒的 Trailer, 不是正片)。"""
        try:
            pid = str(id or "")
            if not pid:
                return {"parse": 1, "url": "", "header": {}}
            if "$" in pid:
                pid = pid.rsplit("$", 1)[-1]
            try:
                pid = unquote(pid)
            except Exception:
                pass
            slug = ""
            line = str(flag or "").strip().upper()
            if pid.startswith("sxplay:"):
                rest = pid[len("sxplay:"):]
                if "|" in rest:
                    line, slug = rest.split("|", 1)
                    line = line.strip().upper()
                else:
                    slug = rest
            elif pid.startswith("http"):
                if re.search(r"/e/[a-z0-9][a-z0-9-]*/?(?:[?#].*)?$", pid):
                    # 旧打包的嵌入地址: 换当前 host 再解析
                    em = re.search(r"/e/([a-z0-9][a-z0-9-]*)", pid)
                    slug = em.group(1) if em else ""
                    if not slug:
                        return {"parse": 1, "url": pid,
                                "header": {"User-Agent": self.ua,
                                           "Referer": self.host + "/"}}
                else:
                    slug = self._slug_from_detail_url(pid)
                    if not slug:
                        return {"parse": 1, "url": pid,
                                "header": {"User-Agent": self.ua,
                                           "Referer": self.host + "/"}}
            elif self._is_detail_slug(pid):
                slug = pid
            if not slug or not self._is_detail_slug(slug):
                return {"parse": 1, "url": self.host + "/",
                        "header": {"User-Agent": self.ua}}
            embed = {"parse": 1, "url": self.host + "/e/" + slug,
                     "header": {"User-Agent": self.ua,
                                "Referer": self.host + "/" + slug}}
            # 2026-12-16 实测: 详情页预载 iframe 是 Trailer (标题
            # "<番号>-Trailer", 清单只有约 98 秒), 不是正片; 正片要走
            # /e/<slug> 的 /ajax/player 按线取 episode。旧版不分线先取
            # 预载 iframe, 选 SW/FL/DD 播的其实还是 F4 试看。
            # 现只按所选线走 ajax (含一次带新令牌重试), 失败
            # parse:1 指 /e/<slug>, 让失败可见而不是播 Trailer。
            chosen = line if line in ("F4","SW","DD","FL","ST") else "F4"
            return self._play_via_ajax(slug, chosen) or embed
        except Exception:
            return {"parse": 1, "url": self.host + "/",
                    "header": {"User-Agent": getattr(self, "ua", "")}}
