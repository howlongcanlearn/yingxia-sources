#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
91porna 映匣源 (type=3 Python spider, 去品牌版)
================================================================
数据源: 91porna.com 全站板块 (视频/日本AV/黑料吃瓜/短视频/动漫/
        AI短剧/精选合集/小说), 分类与解析逻辑沿用原 TVBox 插件。
取数:   宿主 net.req 优先 (cookie jar + CF solver, 正文在 content,
        cookie:True), urllib 兜底; 播放接口为站点自己的
        /api/videos/<id>/playback 与 /api/posts/<id>/playback。
播放:   m3u8 一律走映匣本机 localProxy 重写下发 (清单/变体/key/
        分片都在手机上取, 并补站点 CDN 认证头); 原插件自起的
        自起监听服务的本地小代理已移除 (映匣 iOS 运行时起不
        了监听服务), 小说阅读页同样改走
        localProxy 返回 HTML。
中转审计: 无作者中转/共享 token/账号凭据, 全部直连站点与站点
        CDN; 唯一硬编码是站点 CDN 的固定认证头 DEFAULT_CDN,
        仅在播放接口未返回 cdn 字段时兜底 (接口返回时优先用
        接口给的)。无品牌/水印标记 (原文件本就没有)。
失败:   一律诚实空列表/可见 msg, 不回落站点首页冒充播放地址。
安装:   仓库 py/ 下 type=3 独立源 (标题不带番号, 不进
        py/18/jav/, 不参与 JavDB 按番号聚合)。
"""
import re
import json
import gzip
import zlib
import html as htmlmod
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

SITE = "https://91porna.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# ---------------- 全站板块（站点导航一个不落） ----------------
# (tid, 中文名, 路径, 分页方式 q=?page=  p=/page/N/  d=/N  f=/page/N  n=不分页)
SECTIONS = [
    ("v_play",        "91视频·综合热门",     "/comic/index/video?category=play", "q"),
    ("v_hot",         "91视频·本月热门榜",   "/comic/index/video?category=now_month_hot", "q"),
    ("v_orig",        "91视频·国产原创",     "/comic/index/video?category=original", "q"),
    ("v_new",         "91视频·最新更新",     "/comic/index/video?category=new_update", "q"),

    ("hl_rec",        "黑料吃瓜·推荐",       "/黑料吃瓜/推荐", "q"),
    ("hl_today",      "黑料吃瓜·今日最新",   "/黑料吃瓜/今日吃瓜/最新", "q"),
    ("hl_school",     "黑料吃瓜·学生校园",   "/黑料吃瓜/学生校园/推荐", "q"),
    ("hl_star",       "黑料吃瓜·明星黑料",   "/黑料吃瓜/明星黑料/推荐", "q"),
    ("hl_net",        "黑料吃瓜·网红黑料",   "/黑料吃瓜/网红黑料/推荐", "q"),
    ("hl_match",      "黑料吃瓜·每日大赛",   "/黑料吃瓜/每日大赛/推荐", "q"),
    ("hl_people",     "黑料吃瓜·名人合集",   "/黑料吃瓜/名人合集/推荐", "q"),

    ("s_all",         "91短视频·全部",       "/melonshort", "d"),
    ("s_amateur",     "91短视频·素人自拍",   "/melonshort/amateur", "d"),
    ("s_hunjian",     "91短视频·高燃混剪",   "/melonshort/hunjian", "d"),
    ("s_fancha",      "91短视频·反差系列",   "/melonshort/fancha", "d"),
    ("s_wanghong",    "91短视频·网红达人",   "/melonshort/wanghong", "d"),
    ("s_mingxing",    "91短视频·明星大瓜",   "/melonshort/mingxing", "d"),
    ("s_zipai",       "91短视频·原创自拍",   "/melonshort/zipai", "d"),

    ("av_all",        "日本AV·全部",         "/comic/index/av", "n"),
    ("av_m1",         "日本AV·多P群交",      "/comic/av/relvideo?model=1&type=theme&order=week", "q"),
    ("av_m12",        "日本AV·无码解放",     "/comic/av/relvideo?model=12&type=theme&order=week", "q"),
    ("av_m5",         "日本AV·中文字幕",     "/comic/av/relvideo?model=5&type=theme&order=week", "q"),
    ("av_m6",         "日本AV·制服诱惑",     "/comic/av/relvideo?model=6&type=theme&order=week", "q"),
    ("av_m107",       "日本AV·黑人专区",     "/comic/av/relvideo?model=107&type=tag&order=week", "q"),
    ("av_m7",         "日本AV·SM调教",       "/comic/av/relvideo?model=7&type=theme&order=week", "q"),
    ("av_actors",     "AV女优·人气榜",       "/comic/av/actors?order=hot", "q"),

    ("anime_all",     "91动漫·全部",         "/anime/", "p"),
    ("anime_adult",   "91动漫·成人动漫",     "/anime/chengren/", "p"),
    ("anime_jp",      "91动漫·日本动漫",     "/anime/riben/", "p"),
    ("anime_cn",      "91动漫·国产动漫",     "/anime/guochan/", "p"),
    ("anime_3d",      "91动漫·3D动漫",       "/anime/3d/", "p"),
    ("anime_doujin",  "91动漫·同人动漫",     "/anime/tongren/", "p"),

    ("ai_all",        "AI短剧·全部",         "/ai", "f"),
    ("ai_duanju",     "AI短剧·成人短剧",     "/ai/chengren-duanju", "f"),
    ("ai_manju",      "AI短剧·成人漫剧",     "/ai/chengren-manju", "f"),
    ("ai_mogai",      "AI短剧·AI魔改",       "/ai/ai-mogai", "f"),

    ("set_all",       "精选合集·最新",       "/moviesets", "q"),
    ("set_rank",      "精选合集·排行榜",     "/moviesets/rank", "q"),
    ("set_cat",       "精选合集·分类",       "/moviesets/category", "q"),
    ("set_people",    "精选合集·人物",       "/moviesets/people", "q"),
    ("set_brand",     "精选合集·品牌",       "/moviesets/brand", "q"),

    ("novel_all",     "色情小说·全部",       "/novels/new", "n"),
    ("novel_dushi",   "小说·都市激情",       "/novels/dushi-jiqing/new", "n"),
    ("novel_xy",      "小说·校园之恋",       "/novels/xiaoyuan-zhilian/new", "n"),
    ("novel_renqi",   "小说·人妻熟女",       "/novels/renqi-shunv/new", "n"),
    ("novel_luanlun", "小说·家庭乱伦",       "/novels/jiating-luanlun/new", "n"),
    ("novel_jingyan", "小说·经验故事",       "/novels/jingyan-gushi/new", "n"),
    ("novel_zhenshi", "小说·真实体验",       "/novels/zhenshi-tiyan/new", "n"),
    ("novel_lieqi",   "小说·猎奇另类",       "/novels/lieqi-linglei/new", "n"),
    ("novel_duanpian", "小说·短篇笑话",      "/novels/duanpian-xiaohua/new", "n"),
    ("novel_wuxia",   "小说·古典武侠",       "/novels/gudian-wuxia/new", "n"),
    ("novel_boke",    "小说·91博客",         "/novels/91-boke/new", "n"),
]

SEC_MAP = dict((t, (n, p, k)) for t, n, p, k in SECTIONS)

# 站点 CDN 的固定认证头（播放接口没返回 cdn 时才用这套; 非作者
# 中转/token, 是站点前端公开下发的 CDN 头）
DEFAULT_CDN = {"app": "065", "authKey": "x-cdn-auth",
               "authValue": "4aae16c3b20ec822f87518504478bb35"}

ITEM_RE = re.compile(
    r'href="(/comic/index/(?:detail|avdetail)\?video_key=[A-Za-z0-9]+'
    r'|/melonshort/video/\d+'
    r'|/heiliao-chigua/\d+'
    r'|/novels/\d+'
    r'|/moviesets/[A-Za-z0-9_\-/]+'
    r'|/ai/\d+-[A-Za-z0-9_\-]+)"'
)

# 合集板块自身的导航页，不是片子
SET_NAV = {"/moviesets", "/moviesets/rank", "/moviesets/category",
           "/moviesets/people", "/moviesets/brand"}


def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|h\d|li|div)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = htmlmod.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u3000", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


def _ep_name(s, fallback):
    # 集名里的 $ # 会破坏 vod_play_url 格式
    s = re.sub(r"[$#\r\n]+", " ", (s or "")).strip()
    return (s[:40] or fallback)


class Spider(BaseSpider):
    def __init__(self):
        if hasattr(BaseSpider, "__init__"):
            try:
                super().__init__()
            except Exception:
                pass
        self.cfg = {}
        self.base = SITE
        self._vcache = {}

    # ---------------- 基础 ----------------
    def getName(self):
        return "91porna"

    def init(self, extend=""):
        ext = {}
        if extend:
            try:
                ext = json.loads(extend) if isinstance(extend, str) else (extend or {})
            except Exception:
                ext = {"base": str(extend).strip()}
        self.cfg = ext or {}
        b = (self.cfg.get("base") or "").strip()
        if b:
            if not b.startswith("http"):
                b = "https://" + b
            self.base = b.rstrip("/")
        else:
            self.base = SITE
        return None

    def isVideoFormat(self, url):
        return bool(url) and bool(re.search(r"\.(m3u8|mp4)(\?|$)", url, re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ---------------- 网络: 宿主 net.req 优先, urllib 兜底 ----------------
    def _headers(self, ref=None, extra=None):
        h = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": ref or (self.base + "/"),
        }
        if extra:
            h.update(extra)
        return h

    @staticmethod
    def _maybe_decompress(raw):
        if raw[:2] == b"\x1f\x8b":
            try:
                return gzip.decompress(raw)
            except Exception:
                return raw
        return raw

    def _req_bytes(self, url, ref=None, extra=None, method="GET",
                   payload=None, timeout_ms=30000):
        """返回 (code, bytes)。宿主 net.req (cookie:True, buffer=3
        正文在 content) 优先; 宿主无响应/报错时 urllib 同头兜底
        一次。HTTP 错误码原样返回, 不伪装成功。"""
        try:
            url = urllib.parse.quote(url, safe=":/?&=#%+")
        except Exception:
            pass
        headers = self._headers(ref, extra)
        last = (0, b"")
        net = getattr(self, "net", None)
        if net is not None:
            try:
                opts = {"headers": headers, "cookie": True,
                        "timeout": timeout_ms, "buffer": 3}
                if method != "GET":
                    opts["method"] = method
                    opts["data"] = payload or {}
                    opts["postType"] = "json"
                r = net.req(url, opts)
                if isinstance(r, dict):
                    code = int(r.get("code") or 0)
                    body = r.get("content") or b""
                    if isinstance(body, str):
                        body = body.encode("latin1", "ignore")
                    body = self._maybe_decompress(body)
                    if 200 <= code < 400 and body:
                        return code, body
                    last = (code, body)
                    if code and code not in (401, 403):
                        return last
            except Exception:
                pass
        # urllib 兜底 (无宿主/宿主失败时同为本机出口)
        try:
            h = dict(headers)
            h["Accept-Encoding"] = "gzip, deflate"
            data = None
            if method != "GET":
                data = json.dumps(payload or {}).encode("utf-8")
                h["Content-Type"] = "application/json"
                h["X-Requested-With"] = "XMLHttpRequest"
            req = urllib.request.Request(url, data=data, headers=h,
                                         method=method)
            with urllib.request.urlopen(req, timeout=timeout_ms // 1000) as r:
                raw = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
                if enc == "gzip":
                    raw = self._maybe_decompress(raw)
                elif enc == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except Exception:
                        try:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        except Exception:
                            pass
                if raw:
                    return r.getcode() or 200, raw
                last = (r.getcode() or 200, raw)
        except Exception:
            pass
        return last

    def _get(self, url, ref=None, extra=None):
        code, body = self._req_bytes(url, ref=ref, extra=extra)
        if 200 <= code < 400 and body:
            return body.decode("utf-8", "ignore")
        return ""

    def _post_json(self, url, payload=None, ref=None):
        code, body = self._req_bytes(url, ref=ref, method="POST",
                                     payload=payload or {},
                                     timeout_ms=20000)
        if 200 <= code < 400 and body:
            try:
                return json.loads(body.decode("utf-8", "ignore"))
            except Exception:
                return {}
        return {}

    # ---------------- localProxy 本机转流 ----------------
    # 同 SupJav/JavFuz 约定: getProxyUrl() + type/url 参数, 映匣
    # 宿主把 loopback /proxy 占位重绑到本会话真实端口。CDN 认证
    # 头随参数透传 (ak/av/app), 清单/变体/key/分片都带头在本机
    # 取; 失败回 502 暴露, 不喂假数据。

    def _proxy_url(self, kind, real_url, cdn=None, nid=""):
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ""
        if not base:
            base = "http://127.0.0.1:9978/proxy?do=py"
        sep = "&" if "?" in base else "?"
        u = base + sep + "type=%s" % kind
        if real_url:
            u += "&url=" + urllib.parse.quote(real_url, safe="")
        if nid:
            u += "&nid=" + urllib.parse.quote(str(nid), safe="")
        cdn = cdn or {}
        if cdn.get("authKey") and cdn.get("authValue"):
            u += "&ak=" + urllib.parse.quote(str(cdn["authKey"]), safe="")
            u += "&av=" + urllib.parse.quote(str(cdn["authValue"]), safe="")
            if cdn.get("app"):
                u += "&app=" + urllib.parse.quote(str(cdn["app"]), safe="")
        if kind == "m3u8":
            u += "&format=.m3u8"
        return u

    @staticmethod
    def _cdn_headers(cdn):
        extra = {}
        cdn = cdn or {}
        if cdn.get("authKey") and cdn.get("authValue"):
            extra[str(cdn["authKey"])] = str(cdn["authValue"])
            if cdn.get("app"):
                extra["x-cdn-app"] = str(cdn["app"])
        return extra

    def _rewrite_m3u8(self, text, base_url, cdn):
        out = []
        for line in text.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith("#"):
                def _sub(m, _s=s):
                    absu = urllib.parse.urljoin(base_url, m.group(1))
                    if re.search(r"\.m3u8(\?|$)", absu, re.I):
                        kind = "m3u8"
                    elif _s.startswith("#EXT-X-KEY"):
                        kind = "key"
                    else:
                        kind = "ts"
                    return 'URI="%s"' % self._proxy_url(kind, absu, cdn)
                out.append(re.sub(r'URI="([^"]+)"', _sub, s))
                continue
            absu = urllib.parse.urljoin(base_url, s)
            kind = "m3u8" if re.search(r"\.m3u8(\?|$)", absu, re.I) else "ts"
            out.append(self._proxy_url(kind, absu, cdn))
        return "\n".join(out) + "\n"

    def localProxy(self, param):
        try:
            p = param if isinstance(param, dict) else {}
            kind = str(p.get("type") or "")
            if kind == "novel":
                nid = str(p.get("nid") or "")
                if not nid:
                    return [404, "text/plain", b"novel id missing"]
                page = self._render_novel(nid)
                if not page:
                    return [502, "text/plain; charset=utf-8",
                            "小说正文拉取失败".encode("utf-8")]
                return [200, "text/html; charset=utf-8",
                        page.encode("utf-8")]
            url = str(p.get("url") or "")
            if kind not in ("m3u8", "ts", "key") or not url.startswith(
                    ("http://", "https://")):
                return [404, "text/plain", b""]
            cdn = {}
            if p.get("ak") and p.get("av"):
                cdn = {"authKey": str(p["ak"]), "authValue": str(p["av"]),
                       "app": str(p.get("app") or "")}
            code, body = self._req_bytes(
                url, ref=self.base + "/",
                extra=self._cdn_headers(cdn), timeout_ms=20000)
            if not (200 <= code < 400) or not body:
                return [502, "text/plain",
                        ("upstream %s failed: %s"
                         % (kind, code or "no response")).encode()]
            if kind == "key":
                return [200, "application/octet-stream", body]
            head = body[:1024].lstrip(b"\xef\xbb\xbf \t\r\n")
            if head.startswith(b"#EXTM3U"):
                text = body.decode("utf-8", "ignore")
                return [200, "application/vnd.apple.mpegurl",
                        self._rewrite_m3u8(text, url, cdn).encode("utf-8")]
            if kind == "m3u8":
                return [502, "text/plain",
                        b"upstream playlist is not m3u8"]
            if len(body) > 8 and body[4:8] == b"ftyp":
                mime = "video/mp4"
            elif body[0:1] == b"\x47":
                mime = "video/mp2t"
            else:
                mime = "application/octet-stream"
            return [200, mime, body]
        except Exception as e:
            return [500, "text/plain",
                    str(e)[:200].encode("utf-8", "ignore")]

    # ---------------- 列表解析 ----------------
    def _items(self, h):
        # 顶部「热门搜索」区块里的链接不是片子，先切掉
        h = re.sub(r'<div class="search-history__hot">[\s\S]*?</ul>\s*</div>', "", h)
        h = re.sub(r'<ul class="search-history__hot-list">[\s\S]*?</ul>', "", h)
        pos = [(m.start(), m.group(1)) for m in ITEM_RE.finditer(h)]
        out = []
        seen = set()
        for i, (p, link) in enumerate(pos):
            if link in seen or link.rstrip("/") in SET_NAV:
                continue
            seen.add(link)
            end = pos[i + 1][0] if i + 1 < len(pos) else p + 2600
            seg = h[p:end]

            name = ""
            for pat in (r'<h2[^>]*>(.*?)</h2>', r'<h3[^>]*>(.*?)</h3>',
                        r'<a[^>]+title="([^"]{3,})"', r'<img[^>]+alt="([^"]{3,})"'):
                m = re.search(pat, seg, re.S)
                if m:
                    name = _clean(m.group(1))
                    if len(name) >= 2:
                        break
            if not name or len(name) < 2:
                continue

            pic = ""
            m = re.search(r'data-src="(https?://[^"]+)"', seg)
            if not m:
                m = re.search(r'src="(https?://[^"]+\.(?:jpe?g|png|webp)[^"]*)"', seg, re.I)
            if m:
                pic = htmlmod.unescape(m.group(1))

            dur = re.search(r'badge-duration[^>]*>([^<]+)<', seg)
            if link.startswith("/comic/index/avdetail"):
                vid, rem = "k:avdetail:" + link.split("video_key=")[1], "AV"
            elif link.startswith("/comic/index/detail"):
                vid, rem = "k:detail:" + link.split("video_key=")[1], "视频"
            elif link.startswith("/melonshort/video/"):
                vid, rem = "m:" + link.rstrip("/").split("/")[-1], "短视频"
            elif link.startswith("/heiliao-chigua/"):
                vid, rem = "p:" + link.rstrip("/").split("/")[-1], "吃瓜"
            elif link.startswith("/ai/"):
                vid, rem = "d:" + link[len("/ai/"):].strip("/"), "AI短剧"
            elif link.startswith("/moviesets/"):
                vid, rem = "c:" + link[len("/moviesets/"):].strip("/"), "合集"
            else:
                vid, rem = "n:" + link.rstrip("/").split("/")[-1], "小说"
            if dur:
                rem = dur.group(1).strip() or rem

            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": rem})
        return out

    def _actors(self, h):
        out, seen = [], set()
        for m in re.finditer(
            r'"url":"[^"]*?/comic/av/relvideo\?model=(\d+)&(?:amp;)?type=actors[^"]*"'
            r',"item":\{"@type":"[^"]*","@id":"[^"]*","url":"[^"]*","name":"([^"]+)"', h):
            model, name = m.group(1), _clean(m.group(2))
            if not name or model in seen:
                continue
            seen.add(model)
            out.append({"vod_id": "a:" + model, "vod_name": name,
                        "vod_pic": "", "vod_remarks": "女优"})
        return out

    # ---------------- 首页 ----------------
    def homeContent(self, filter):
        cls = [{"type_id": t, "type_name": n} for t, n, _p, _k in SECTIONS]
        return {"class": cls, "filters": {}, "list": []}

    def homeVideoContent(self):
        h = self._get(self.base + SECTIONS[0][2])
        if not h:
            return {"list": [], "msg": "首页拉取失败"}
        return {"list": self._items(h)[:30]}

    # ---------------- 分类 ----------------
    def _list_url(self, tid, pg):
        pg = max(1, int(pg or 1))
        if tid in SEC_MAP:
            name, path, kind = SEC_MAP[tid]
        else:
            name, path, kind = tid, tid if str(tid).startswith("/") else "/" + str(tid), "q"
        url = self.base + path
        if pg <= 1:
            return url, kind
        if kind == "q":
            return url + ("&" if "?" in url else "?") + "page=%d" % pg, kind
        if kind == "p":
            if not url.endswith("/"):
                url += "/"
            return url + "page/%d/" % pg, kind
        if kind == "d":
            return url.rstrip("/") + "/%d" % pg, kind
        if kind == "f":
            return url.rstrip("/") + "/page/%d" % pg, kind
        return url, "n"

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        url, kind = self._list_url(tid, pg)
        if kind == "n" and pg > 1:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0,
                    "total": 0}
        h = self._get(url)
        if not h:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0,
                    "total": 0, "msg": "分类页拉取失败"}
        lst = self._actors(h) if tid == "av_actors" else self._items(h)
        pagecount = pg + 1 if lst else pg
        return {"list": lst, "page": pg, "pagecount": pagecount,
                "limit": len(lst) or 30, "total": len(lst)}

    # ---------------- 详情 ----------------
    def _meta(self, h):
        title = ""
        m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', h)
        if m:
            title = _clean(m.group(1))
        if not title:
            m = re.search(r"<title>(.*?)</title>", h, re.S)
            if m:
                title = _clean(m.group(1))
                title = re.split(r"\s*[-|]\s*91", title)[0].strip()
        pic = ""
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', h)
        if m:
            pic = htmlmod.unescape(m.group(1))
        desc = ""
        m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', h)
        if m:
            desc = _clean(m.group(1))[:500]
        return title, pic, desc

    def _video_key_page(self, kind, key):
        path = "/comic/index/%s?video_key=%s" % (kind, key)
        return path, self._get(self.base + path)

    def _playback_video(self, video_id, ref):
        """返回 (m3u8, cdn)；接口无流时 ('', cdn)。接口偶发空
        响应 (实测 check 首跑无流、重跑即好), 无流时重试一次。"""
        cdn = DEFAULT_CDN
        for _ in range(2):
            d = self._post_json(
                "%s/api/videos/%s/playback" % (self.base, video_id), {}, ref)
            data = d.get("data") or {}
            cdn = data.get("cdn") or DEFAULT_CDN
            streams = data.get("streams") or {}
            u = (streams.get("main") or streams.get("hevc") or "").strip()
            if u:
                return u, cdn
        return "", cdn

    def _playback_post(self, post_id, ref):
        """返回 ([url...], cdn)。无视频时重试一次 (同上)。"""
        cdn = DEFAULT_CDN
        for _ in range(2):
            d = self._post_json(
                "%s/api/posts/%s/playback" % (self.base, post_id), {}, ref)
            data = d.get("data") or {}
            cdn = data.get("cdn") or DEFAULT_CDN
            urls = [(v.get("url") or "").strip()
                    for v in (data.get("videos") or []) if v.get("url")]
            if urls:
                return urls, cdn
        return [], cdn

    def detailContent(self, ids):
        raw = str(ids[0]).strip() if ids else ""
        try:
            if raw.startswith("k:"):
                return self._detail_video(raw)
            if raw.startswith("p:"):
                return self._detail_post(raw)
            if raw.startswith("m:"):
                return self._detail_melon(raw)
            if raw.startswith("c:"):
                return self._detail_set(raw)
            if raw.startswith("d:"):
                return self._detail_drama(raw)
            if raw.startswith("n:"):
                return self._detail_novel(raw)
            if raw.startswith("a:"):
                return self._detail_actor(raw)
            return {"list": [], "msg": "未知 id: %s" % raw[:40]}
        except Exception as e:
            return {"list": [], "msg": "详情失败: %s" % str(e)[:120]}

    def _detail_video(self, raw):
        _, kind, key = raw.split(":", 2)
        path, h = self._video_key_page(kind, key)
        if not h:
            return {"list": [], "msg": "详情页拉取失败"}
        title, pic, desc = self._meta(h)

        post = re.search(r'data-playback-post="(\d+)"', h)
        if post:
            return self._detail_post("p:" + post.group(1), title, pic, desc)

        m = re.search(r"let videoId\s*=\s*['\"](\d+)['\"]", h)
        if not m:
            return {"list": [], "msg": "详情页无 videoId"}
        self._vcache[raw] = m.group(1)

        if not pic:
            m2 = re.search(r'data-src="(https?://[^"]+)"', h)
            pic = m2.group(1) if m2 else ""
        vod = {
            "vod_id": raw, "vod_name": title or ("91视频 " + key),
            "vod_pic": pic,
            "type_name": "91视频", "vod_year": "", "vod_area": "日本/国产",
            "vod_remarks": "直连", "vod_actor": "", "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "正片$" + raw,
        }
        return {"list": [vod]}

    def _detail_post(self, raw, title=None, pic=None, desc=None):
        _, pid = raw.split(":", 1)
        path = "/heiliao-chigua/" + pid
        if not title:
            h = self._get(self.base + path)
            if not h:
                return {"list": [], "msg": "详情页拉取失败"}
            title, pic, desc = self._meta(h)
            m = re.search(r'data-playback-post="(\d+)"', h)
            if m:
                pid = m.group(1)
        urls, _cdn = self._playback_post(pid, self.base + path)
        if not urls:
            return {"list": [], "msg": "播放接口无视频"}
        eps = []
        for i, _u in enumerate(urls):
            nm = "正片" if len(urls) == 1 else "第%d段" % (i + 1)
            eps.append("%s$pp:%s:%d" % (nm, pid, i))
        vod = {
            "vod_id": "p:" + pid, "vod_name": title or ("黑料 " + pid),
            "vod_pic": pic or "",
            "type_name": "黑料吃瓜", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "%d段" % len(urls), "vod_actor": "",
            "vod_director": "",
            "vod_content": desc or (title or ""),
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _melon_url(self, h):
        # 优先取页面 data-url 里带 auth_key 的直链（不需要额外认证头）
        m = re.search(r'data-url="(https?://[^"]+?\.m3u8[^"]*)"', h)
        if m:
            return htmlmod.unescape(m.group(1)).replace("&amp;", "&")
        m = re.search(r'(https?://[^\s"\'<>]+?\.m3u8\?auth_key=[^\s"\'<>]*)', h)
        if m:
            return htmlmod.unescape(m.group(1))
        m = re.search(r'"contentUrl"\s*:\s*"([^"]+?\.m3u8[^"]*)"', h)
        if m:
            return m.group(1).replace("\\/", "/")
        m = re.search(r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)', h)
        return m.group(1) if m else ""

    def _detail_melon(self, raw):
        _, mid = raw.split(":", 1)
        h = self._get("%s/melonshort/video/%s" % (self.base, mid))
        if not h:
            return {"list": [], "msg": "详情页拉取失败"}
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*-\s*91短视频.*$", "", title).strip() if title else ("短视频 " + mid)
        if not self._melon_url(h):
            return {"list": [], "msg": "详情页无播放地址"}
        _au = re.search(r'"author"\s*:\s*\{[^}]*"name"\s*:\s*"([^"]*)"', h)
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or "",
            "type_name": "91短视频", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "直连", "vod_actor": _clean(_au.group(1)) if _au else "",
            "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "正片$" + raw,
        }
        return {"list": [vod]}

    @staticmethod
    def _eps_from_items(lst):
        # 合集/女优页里混有子合集(c:)/女优(a:)导航项, 不是可播集,
        # 过滤掉, 免得点进去只能报错
        eps = []
        for v in lst:
            if v["vod_id"].startswith(("c:", "a:")):
                continue
            eps.append("%s$%s" % (
                _ep_name(v["vod_name"], "第%d部" % (len(eps) + 1)),
                v["vod_id"]))
        return eps

    def _detail_set(self, raw):
        _, path = raw.split(":", 1)
        h = self._get("%s/moviesets/%s" % (self.base, path))
        if not h:
            return {"list": [], "msg": "合集页拉取失败"}
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*[-_]\s*91.*$", "", title).strip() if title else ("合集 " + path)
        lst = self._items(h)
        eps = self._eps_from_items(lst)
        if not eps:
            return {"list": [], "msg": "合集内无可播放影片"}
        vod = {
            "vod_id": raw, "vod_name": title,
            "vod_pic": pic or (lst[0]["vod_pic"] if lst else ""),
            "type_name": "精选合集", "vod_year": "", "vod_area": "日本/国产",
            "vod_remarks": "%d部" % len(eps), "vod_actor": "",
            "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    @staticmethod
    def _drama_playlist_from(h):
        m = re.search(r'"playlist"\s*:\s*(\[[\s\S]*?\])\s*,\s*"', h)
        if not m:
            m = re.search(r'"playlist"\s*:\s*(\[[\s\S]*?\])\s*\}', h)
        if not m:
            return []
        try:
            arr = json.loads(m.group(1))
        except Exception:
            return []
        out = []
        for it in arr:
            title = (it.get("title") or "").strip() or ("第%s集" % it.get("ep"))
            play = (it.get("play") or "").strip()
            ep = it.get("ep")
            if play:
                out.append((title, ep, play))
        return out

    def _drama_playlist(self, key):
        h = self._get("%s/ai/%s/episode-1" % (self.base, key))
        return self._drama_playlist_from(h) if h else []

    def _detail_drama(self, raw):
        _, key = raw.split(":", 1)
        h = self._get("%s/ai/%s/episode-1" % (self.base, key))
        if not h:
            return {"list": [], "msg": "详情页拉取失败"}
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*第\s*\d+\s*集.*$", "", title).strip() if title else ("AI短剧 " + key)
        title = re.sub(r"\s*-\s*AI.*$", "", title).strip() or title
        pl = self._drama_playlist_from(h)
        if not pl:
            return {"list": [], "msg": "详情页无剧集列表"}
        eps = ["%s$de:%s:%s" % (_ep_name(t, "第%s集" % ep), key, ep)
               for t, ep, _u in pl]
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or "",
            "type_name": "AI短剧", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "%d集" % len(pl), "vod_actor": "",
            "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _novel_paras(self, h):
        body = h
        i = body.find("novel-read")
        if i < 0:
            i = body.find("<p>")
        if i > 0:
            body = body[i:]
        j = body.find("Copyright")
        if j > 0:
            body = body[:j]
        paras = []
        for m in re.finditer(r"<p[^>]*>(.*?)</p>", body, re.S):
            t = _clean(m.group(1))
            t = re.sub(r"https?://\S+", "", t).strip()
            if len(t) >= 6:
                paras.append(t)
        return paras

    def _detail_novel(self, raw):
        _, nid = raw.split(":", 1)
        h = self._get("%s/novels/%s" % (self.base, nid))
        if not h:
            return {"list": [], "msg": "小说页拉取失败"}
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*-\s*.*$", "", title) if title else ("小说 " + nid)
        paras = self._novel_paras(h)
        # 正文直接进详情简介, 点「开始阅读」走 localProxy 阅读页
        content = "\n\n".join(paras)[:30000] if paras else (desc or title)
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or "",
            "type_name": "色情小说", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "全文%d段" % len(paras) if paras else "无正文",
            "vod_actor": "", "vod_director": "",
            "vod_content": content,
            "vod_play_from": "91porna",
            "vod_play_url": "开始阅读$" + raw,
        }
        return {"list": [vod]}

    def _detail_actor(self, raw):
        _, model = raw.split(":", 1)
        name = "女优"
        path = "/comic/av/relvideo?model=%s&type=actors&order=week" % model
        h = self._get(self.base + path)
        if not h:
            return {"list": [], "msg": "女优页拉取失败"}
        title, pic, desc = self._meta(h)
        if title:
            name = re.split(r"\s*[-|]\s*", title)[0].strip() or name
            name = re.sub(r"(AV作品|作品免费|免费在线观看).*$", "",
                          name).strip() or name
        lst = self._items(h)
        eps = self._eps_from_items(lst)
        if not eps:
            return {"list": [], "msg": "该女优无作品列表"}
        vod = {
            "vod_id": raw, "vod_name": name,
            "vod_pic": pic or (lst[0]["vod_pic"] if lst else ""),
            "type_name": "AV女优", "vod_year": "", "vod_area": "日本",
            "vod_remarks": "%d部" % len(eps), "vod_actor": name,
            "vod_director": "",
            "vod_content": desc or ("%s 的作品" % name),
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    # ---------------- 播放 ----------------
    @staticmethod
    def _fail(msg):
        return {"parse": 0, "playUrl": "", "url": "", "header": {},
                "msg": msg}

    def playerContent(self, flag, id, vipFlags):
        pid = str(id or "").strip()
        if not pid:
            return self._fail("播放参数为空")
        try:
            if pid.startswith("pp:"):
                _, post_id, idx = (pid.split(":") + ["0"])[:3]
                urls, cdn = self._playback_post(post_id, self.base + "/")
                if not urls:
                    return self._fail("播放接口无视频")
                u = urls[min(int(idx or 0), len(urls) - 1)]
                return self._wrap(u, cdn)
            if pid.startswith("de:"):
                _, key, ep = (pid.split(":") + ["1"])[:3]
                pl = self._drama_playlist(key)
                for t, e, u in pl:
                    if str(e) == str(ep):
                        return self._wrap(u, DEFAULT_CDN)
                return self._fail("未找到第%s集" % ep)
            if pid.startswith("m:"):
                _, mid = pid.split(":", 1)
                h = self._get("%s/melonshort/video/%s" % (self.base, mid))
                u = self._melon_url(h) if h else ""
                if u:
                    return self._wrap(u, DEFAULT_CDN)
                return self._fail("短视频页无播放地址")
            if pid.startswith("n:"):
                _, nid = pid.split(":", 1)
                return {"parse": 1, "playUrl": "", "jxs": "",
                        "url": self._proxy_url("novel", "", nid=nid),
                        "header": {}}
            if pid.startswith("k:"):
                _, kind, key = pid.split(":", 2)
                vid = self._vcache.get(pid)
                if not vid:
                    path, h = self._video_key_page(kind, key)
                    if not h:
                        return self._fail("详情页拉取失败")
                    m = re.search(r"let videoId\s*=\s*['\"](\d+)['\"]", h)
                    if m:
                        vid = m.group(1)
                        self._vcache[pid] = vid
                    post = re.search(r'data-playback-post="(\d+)"', h)
                    if not vid and post:
                        urls, cdn = self._playback_post(
                            post.group(1), self.base + path)
                        if urls:
                            return self._wrap(urls[0], cdn)
                        return self._fail("播放接口无视频")
                if not vid:
                    return self._fail("详情页无 videoId")
                u, cdn = self._playback_video(vid, self.base + "/")
                if u:
                    return self._wrap(u, cdn)
                return self._fail("播放接口无流")
            if pid.startswith(("c:", "d:", "a:", "p:")):
                # 合集/短剧/女优/吃瓜的集 id 本应是子条目 id;
                # 直接点到容器时诚实报错, 不猜第一集
                return self._fail("请从详情里选具体一集")
            if pid.startswith("http"):
                return self._wrap(pid, DEFAULT_CDN)
        except Exception as e:
            return self._fail("播放失败: %s" % str(e)[:120])
        return self._fail("未知播放 id: %s" % pid[:40])

    def _wrap(self, url, cdn=None):
        """m3u8 包 localProxy 补 CDN 认证头; mp4 等直链带 header。"""
        if not url:
            return self._fail("播放地址为空")
        cdn = cdn or DEFAULT_CDN
        if re.search(r"\.m3u8(\?|$)", url, re.I):
            return {"parse": 0, "playUrl": "",
                    "url": self._proxy_url("m3u8", url, cdn),
                    "header": {}}
        hdr = {"User-Agent": UA, "Referer": self.base + "/"}
        hdr.update(self._cdn_headers(cdn))
        return {"parse": 0, "playUrl": "", "url": url, "header": hdr}

    def _render_novel(self, nid):
        css = """
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
        body{background:#111;color:#ddd;font:17px/1.9 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
             margin:0;padding:16px 18px 80px;max-width:860px}
        h1{font-size:20px;color:#fff;line-height:1.5;border-bottom:1px solid #333;padding-bottom:12px}
        .meta{color:#777;font-size:13px;margin:8px 0 18px}
        p{margin:0 0 14px;text-indent:2em}
        </style>"""
        h = self._get("%s/novels/%s" % (self.base, nid))
        if not h:
            return ""
        title, _pic, _d = self._meta(h)
        title = re.sub(r"\s*-\s*.*$", "", title) if title else ("小说 " + nid)
        paras = self._novel_paras(h)
        if not paras:
            return ("<html><head><meta charset='utf-8'>%s</head><body>"
                    "<h1>%s</h1><p>这篇没有正文。</p></body></html>"
                    % (css, htmlmod.escape(title)))
        out = ["<html><head><meta charset='utf-8'>%s</head><body>" % css,
               "<h1>%s</h1>" % htmlmod.escape(title),
               "<div class='meta'>共 %d 段 · 91porna</div>" % len(paras)]
        for t in paras:
            out.append("<p>%s</p>" % htmlmod.escape(t))
        out.append("</body></html>")
        return "".join(out)

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        key = (key or "").strip()
        if not key:
            return {"list": []}
        pg = int(pg or 1)
        url = "%s/comic/index/search?keyword=%s" % (
            self.base, urllib.parse.quote(key))
        if pg > 1:
            url += "&page=%d" % pg
        h = self._get(url)
        if not h:
            return {"list": [], "msg": "搜索页拉取失败"}
        return {"list": self._items(h)}
