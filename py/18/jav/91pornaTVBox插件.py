# -*- coding: utf-8 -*-
# TVBox py 插件：91porna（91porna.com）
# 视频 / 日本AV / 黑料吃瓜 / 短视频 / 动漫 / AI短剧 / 合集 / 小说 全板块分流
# 取流走站点自己的播放接口，CDN 认证头由插件内置的本地小代理补上，任何播放器都能播
# 用法：TVBox -> 配置中心 -> 加一条 type=3 的源 -> api 指向本文件

import sys
import re
import json
import time
import gzip
import zlib
import base64
import socket
import random
import threading
import urllib.request
import urllib.parse
import html as htmlmod
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

SITE = "https://91porna.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# ---------------- 全站板块（站点导航一个不落） ----------------
# (tid, 中文名, 路径, 分页方式 q=?page=  p=/page/N/  n=不分页)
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
    ("novel_duanpian","小说·短篇笑话",       "/novels/duanpian-xiaohua/new", "n"),
    ("novel_wuxia",   "小说·古典武侠",       "/novels/gudian-wuxia/new", "n"),
    ("novel_boke",    "小说·91博客",         "/novels/91-boke/new", "n"),
]

SEC_MAP = dict((t, (n, p, k)) for t, n, p, k in SECTIONS)

# 站点 CDN 的固定认证头（播放接口没返回时用这套）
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


class Spider(BaseSpider):
    def __init__(self):
        self.cfg = {}
        self.base = SITE
        self._cdn = {}
        self._srv = None
        self._srv_port = 0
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
        try:
            if self._srv:
                self._srv.shutdown()
        except Exception:
            pass

    # ---------------- 网络 ----------------
    def _headers(self, ref=None, extra=None):
        h = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Referer": ref or (self.base + "/"),
            "Connection": "close",
        }
        if extra:
            h.update(extra)
        return h

    def _decode(self, raw, enc):
        enc = (enc or "").lower()
        if enc == "gzip":
            try:
                return gzip.decompress(raw)
            except Exception:
                return raw
        if enc == "deflate":
            try:
                return zlib.decompress(raw)
            except Exception:
                try:
                    return zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    return raw
        return raw

    def _get(self, url, ref=None, retry=3, timeout=20, binary=False, extra=None):
        try:
            url = urllib.parse.quote(url, safe=":/?&=#%+")
        except Exception:
            pass
        last = None
        for i in range(max(1, retry)):
            try:
                req = urllib.request.Request(url, headers=self._headers(ref, extra))
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = self._decode(r.read(), r.headers.get("Content-Encoding"))
                if binary:
                    return raw
                if not raw.strip():
                    last = Exception("empty")
                    time.sleep(0.5)
                    continue
                return raw.decode("utf-8", "ignore")
            except Exception as e:
                last = e
                time.sleep(0.6 + i * 0.5)
        if last:
            raise last
        return b"" if binary else ""

    def _post_json(self, url, payload=None, ref=None, retry=2, timeout=15):
        body = json.dumps(payload or {}).encode("utf-8")
        last = None
        for i in range(max(1, retry)):
            try:
                h = self._headers(ref)
                h["Content-Type"] = "application/json"
                h["X-Requested-With"] = "XMLHttpRequest"
                req = urllib.request.Request(url, data=body, headers=h, method="POST")
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = self._decode(r.read(), r.headers.get("Content-Encoding"))
                return json.loads(raw.decode("utf-8", "ignore"))
            except Exception as e:
                last = e
                time.sleep(0.5)
        if last:
            raise last
        return {}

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

            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": rem})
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
            out.append({"vod_id": "a:" + model, "vod_name": name, "vod_pic": "",
                        "vod_remarks": "女优"})
        return out

    # ---------------- 首页 ----------------
    def homeContent(self, filter):
        cls = [{"type_id": t, "type_name": n} for t, n, _p, _k in SECTIONS]
        return {"class": cls, "filters": {}, "list": []}

    def homeVideoContent(self):
        try:
            h = self._get(self.base + SECTIONS[0][2])
            return {"list": self._items(h)[:30]}
        except Exception:
            return {"list": []}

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
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0, "total": 0}
        try:
            h = self._get(url)
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0, "total": 0}
        lst = self._actors(h) if tid == "av_actors" else self._items(h)
        pagecount = pg + 1 if lst else pg
        return {"list": lst, "page": pg, "pagecount": pagecount,
                "limit": len(lst) or 30, "total": len(lst) or 0}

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
            pic = m.group(1)
        desc = ""
        m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', h)
        if m:
            desc = _clean(m.group(1))[:500]
        return title, pic, desc

    def _video_key_page(self, kind, key):
        path = "/comic/index/%s?video_key=%s" % (kind, key)
        return path, self._get(self.base + path)

    def _playback_video(self, video_id, ref):
        d = self._post_json("%s/api/videos/%s/playback" % (self.base, video_id), {}, ref)
        data = d.get("data") or {}
        cdn = data.get("cdn") or {}
        if cdn:
            self._cdn = cdn
        streams = data.get("streams") or {}
        return (streams.get("main") or streams.get("hevc") or "").strip()

    def _playback_post(self, post_id, ref):
        d = self._post_json("%s/api/posts/%s/playback" % (self.base, post_id), {}, ref)
        data = d.get("data") or {}
        cdn = data.get("cdn") or {}
        if cdn:
            self._cdn = cdn
        return [(v.get("url") or "").strip() for v in (data.get("videos") or []) if v.get("url")]

    def detailContent(self, ids):
        raw = str(ids[0]).strip()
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
            return {"list": []}
        except Exception:
            return {"list": []}

    def _detail_video(self, raw):
        _, kind, key = raw.split(":", 2)
        path, h = self._video_key_page(kind, key)
        title, pic, desc = self._meta(h)

        post = re.search(r'data-playback-post="(\d+)"', h)
        if post:
            return self._detail_post("p:" + post.group(1), title, pic, desc)

        m = re.search(r"let videoId\s*=\s*['\"](\d+)['\"]", h)
        if not m:
            return {"list": []}
        vid = m.group(1)
        self._vcache[raw] = vid

        eps = ["正片$" + raw]
        if not pic:
            m2 = re.search(r'data-src="(https?://[^"]+)"', h)
            pic = m2.group(1) if m2 else ""
        vod = {
            "vod_id": raw, "vod_name": title or ("91视频 " + key), "vod_pic": pic,
            "type_name": "91视频", "vod_year": "", "vod_area": "日本/国产",
            "vod_remarks": "直连", "vod_actor": "", "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _detail_post(self, raw, title=None, pic=None, desc=None):
        _, pid = raw.split(":", 1)
        path = "/heiliao-chigua/" + pid
        h = ""
        if not title:
            h = self._get(self.base + path)
            title, pic, desc = self._meta(h)
            m = re.search(r'data-playback-post="(\d+)"', h)
            if m:
                pid = m.group(1)
        urls = self._playback_post(pid, self.base + path)
        if not urls:
            return {"list": []}
        eps = []
        for i, _u in enumerate(urls):
            nm = "正片" if len(urls) == 1 else "第%d段" % (i + 1)
            eps.append("%s$pp:%s:%d" % (nm, pid, i))
        vod = {
            "vod_id": "p:" + pid, "vod_name": title or ("黑料 " + pid), "vod_pic": pic or "",
            "type_name": "黑料吃瓜", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "%d段" % len(urls), "vod_actor": "", "vod_director": "",
            "vod_content": desc or (title or ""),
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _melon_url(self, h):
        # 优先取页面 data-url 里带 auth_key 的直链（这个不需要额外认证头）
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
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*-\s*91短视频.*$", "", title).strip() if title else ("短视频 " + mid)
        u = self._melon_url(h)
        if not u:
            return {"list": []}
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

    def _detail_set(self, raw):
        _, path = raw.split(":", 1)
        h = self._get("%s/moviesets/%s" % (self.base, path))
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*[-_]\s*91.*$", "", title).strip() if title else ("合集 " + path)
        lst = self._items(h)
        if not lst:
            return {"list": []}
        eps = []
        for i, v in enumerate(lst):
            eps.append("%s$%s" % (v["vod_name"][:40] or ("第%d部" % (i + 1)), v["vod_id"]))
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or (lst[0]["vod_pic"] if lst else ""),
            "type_name": "精选合集", "vod_year": "", "vod_area": "日本/国产",
            "vod_remarks": "%d部" % len(lst), "vod_actor": "", "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _drama_playlist(self, key):
        h = self._get("%s/ai/%s/episode-1" % (self.base, key))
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

    def _detail_drama(self, raw):
        _, key = raw.split(":", 1)
        h = self._get("%s/ai/%s/episode-1" % (self.base, key))
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*第\s*\d+\s*集.*$", "", title).strip() if title else ("AI短剧 " + key)
        title = re.sub(r"\s*-\s*AI.*$", "", title).strip() or title
        pl = self._drama_playlist(key)
        if not pl:
            return {"list": []}
        eps = ["%s$de:%s:%s" % (t, key, ep) for t, ep, _u in pl]
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or "",
            "type_name": "AI短剧", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "%d集" % len(pl), "vod_actor": "", "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    def _detail_novel(self, raw):
        _, nid = raw.split(":", 1)
        h = self._get("%s/novels/%s" % (self.base, nid))
        title, pic, desc = self._meta(h)
        title = re.sub(r"\s*-\s*.*$", "", title) if title else ("小说 " + nid)
        vod = {
            "vod_id": raw, "vod_name": title, "vod_pic": pic or "",
            "type_name": "色情小说", "vod_year": "", "vod_area": "国产",
            "vod_remarks": "全文", "vod_actor": "", "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "91porna",
            "vod_play_url": "开始阅读$" + raw,
        }
        return {"list": [vod]}

    def _detail_actor(self, raw):
        _, model = raw.split(":", 1)
        name = "女优"
        path = "/comic/av/relvideo?model=%s&type=actors&order=week" % model
        h = self._get(self.base + path)
        title, pic, desc = self._meta(h)
        if title:
            name = re.split(r"\s*[-|]\s*", title)[0].strip() or name
        lst = self._items(h)
        if not lst:
            return {"list": []}
        eps = []
        for i, v in enumerate(lst):
            eps.append("%s$%s" % (v["vod_name"][:40] or ("作品%d" % (i + 1)), v["vod_id"]))
        vod = {
            "vod_id": raw, "vod_name": name, "vod_pic": pic or (lst[0]["vod_pic"] if lst else ""),
            "type_name": "AV女优", "vod_year": "", "vod_area": "日本",
            "vod_remarks": "%d部" % len(lst), "vod_actor": name, "vod_director": "",
            "vod_content": desc or ("%s 的作品" % name),
            "vod_play_from": "91porna",
            "vod_play_url": "#".join(eps),
        }
        return {"list": [vod]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        if not id:
            return {"parse": 1, "playUrl": "", "url": self.base + "/", "header": ""}
        pid = str(id).strip()
        try:
            if pid.startswith("pp:"):
                _, post_id, idx = (pid.split(":") + ["0"])[:3]
                urls = self._playback_post(post_id, self.base + "/")
                if not urls:
                    return {"parse": 1, "playUrl": "", "url": self.base + "/", "header": ""}
                u = urls[min(int(idx or 0), len(urls) - 1)]
                return self._wrap(u)
            if pid.startswith("de:"):
                _, key, ep = (pid.split(":") + ["1"])[:3]
                pl = self._drama_playlist(key)
                for t, e, u in pl:
                    if str(e) == str(ep):
                        return self._wrap(u)
                if pl:
                    return self._wrap(pl[0][2])
            if pid.startswith("m:"):
                _, mid = pid.split(":", 1)
                h = self._get("%s/melonshort/video/%s" % (self.base, mid))
                u = self._melon_url(h)
                if u:
                    return self._wrap(u)
            if pid.startswith("n:"):
                _, nid = pid.split(":", 1)
                port = self._ensure_server()
                if port:
                    return {"parse": 1, "playUrl": "", "jxs": "",
                            "url": "http://127.0.0.1:%d/novel/%s" % (port, urllib.parse.quote(nid)),
                            "header": ""}
                return {"parse": 1, "playUrl": "", "url": "%s/novels/%s" % (self.base, nid), "header": ""}
            if pid.startswith("k:"):
                _, kind, key = pid.split(":", 2)
                vid = self._vcache.get(pid)
                if not vid:
                    path, h = self._video_key_page(kind, key)
                    m = re.search(r"let videoId\s*=\s*['\"](\d+)['\"]", h)
                    if m:
                        vid = m.group(1)
                        self._vcache[pid] = vid
                    post = re.search(r'data-playback-post="(\d+)"', h)
                    if not vid and post:
                        urls = self._playback_post(post.group(1), self.base + path)
                        if urls:
                            return self._wrap(urls[0])
                if not vid:
                    return {"parse": 1, "playUrl": "", "url": self.base + "/", "header": ""}
                u = self._playback_video(vid, self.base + "/")
                if u:
                    return self._wrap(u)
            if pid.startswith("http"):
                return self._wrap(pid)
        except Exception:
            pass
        return {"parse": 1, "playUrl": "", "url": self.base + "/", "header": ""}

    def _wrap(self, url):
        """把 m3u8 包一层本地代理补 CDN 认证头；代理起不来就直连 + header"""
        if not url:
            return {"parse": 1, "playUrl": "", "url": self.base + "/", "header": ""}
        hdr = {"User-Agent": UA, "Referer": self.base + "/"}
        cdn = self._cdn or DEFAULT_CDN
        if cdn.get("authKey") and cdn.get("authValue"):
            hdr[cdn["authKey"]] = cdn["authValue"]
            if cdn.get("app"):
                hdr["x-cdn-app"] = cdn["app"]
        if self.cfg.get("local_server", True) and re.search(r"\.m3u8", url, re.I):
            port = self._ensure_server()
            if port:
                enc = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii")
                return {"parse": 0, "playUrl": "",
                        "url": "http://127.0.0.1:%d/m3u8?u=%s" % (port, enc),
                        "header": ""}
        return {"parse": 0, "playUrl": "", "url": url, "header": json.dumps(hdr)}

    # ---------------- 本地小代理（补 CDN 认证头 + 小说阅读页） ----------------
    def _ensure_server(self):
        if self._srv is not None:
            return self._srv_port
        spider = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code, ctype, body):
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(body)
                except Exception:
                    pass

            def do_GET(self):
                try:
                    path, _, qs = self.path.partition("?")
                    q = urllib.parse.parse_qs(qs)
                    if path == "/m3u8":
                        u = q.get("u", [""])[0]
                        u = base64.urlsafe_b64decode(u + "=" * (-len(u) % 4)).decode("utf-8")
                        body = spider._proxy_playlist(u)
                        self._send(200, "application/vnd.apple.mpegurl", body.encode("utf-8"))
                        return
                    if path.startswith("/novel/"):
                        nid = urllib.parse.unquote(path[7:])
                        page = spider._render_novel(nid)
                        self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
                        return
                    if path == "/favicon.ico":
                        self._send(204, "text/plain", b"")
                        return
                    self._send(404, "text/plain; charset=utf-8", "404".encode())
                except Exception as e:
                    self._send(502, "text/plain; charset=utf-8", ("err: %s" % e).encode())

        for port in (0, 9980, 9981, 9982, 9983):
            try:
                srv = ThreadingHTTPServer(("127.0.0.1", port), H)
                srv.daemon_threads = True
                real = srv.server_address[1]
                t = threading.Thread(target=srv.serve_forever)
                t.daemon = True
                t.start()
                self._srv = srv
                self._srv_port = real
                return real
            except Exception:
                continue
        return 0

    def _proxy_playlist(self, url):
        cdn = self._cdn or DEFAULT_CDN
        extra = {}
        if cdn.get("authKey") and cdn.get("authValue"):
            extra[cdn["authKey"]] = cdn["authValue"]
            if cdn.get("app"):
                extra["x-cdn-app"] = cdn["app"]
        txt = self._get(url, ref=self.base + "/", extra=extra)
        base_dir = url.split("?")[0].rsplit("/", 1)[0] + "/"

        out = []
        for line in txt.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith("#"):
                # EXT-X-KEY / MEDIA 里的 URI 转成绝对地址（带 auth_key，直连可取）
                def _abs(m):
                    u = m.group(2)
                    if u.startswith("http"):
                        return m.group(1) + u + m.group(3)
                    return m.group(1) + base_dir + u + m.group(3)
                out.append(re.sub(r'(URI=")([^"]+)(")', _abs, line))
                continue
            u = s if s.startswith("http") else base_dir + s
            if re.search(r"\.m3u8(\?|$)", u, re.I):
                enc = base64.urlsafe_b64encode(u.encode("utf-8")).decode("ascii")
                out.append("http://127.0.0.1:%d/m3u8?u=%s" % (self._srv_port, enc))
            else:
                out.append(u)
        return "\n".join(out) + "\n"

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
        try:
            h = self._get("%s/novels/%s" % (self.base, nid))
        except Exception as e:
            return "<html><head><meta charset='utf-8'>%s</head><body><h3>正文拿不到</h3><pre>%s</pre></body></html>" % (
                css, htmlmod.escape(str(e)))
        title, _pic, _d = self._meta(h)
        title = re.sub(r"\s*-\s*.*$", "", title) if title else ("小说 " + nid)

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
        if not paras:
            return "<html><head><meta charset='utf-8'>%s</head><body><h1>%s</h1><p>这篇没有正文。</p></body></html>" % (
                css, htmlmod.escape(title))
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
        url = "%s/comic/index/search?keyword=%s" % (self.base, urllib.parse.quote(key))
        if pg > 1:
            url += "&page=%d" % pg
        try:
            lst = self._items(self._get(url))
        except Exception:
            lst = []
        return {"list": lst}


if __name__ == "__main__":
    s = Spider()
    s.init("")
    hc = s.homeContent(True)
    print("分类数：", len(hc["class"]))
    for c in hc["class"][:4]:
        print("  ", c["type_id"], c["type_name"])

    for tid in ("v_play", "hl_rec", "s_amateur", "av_all", "anime_adult", "novel_dushi", "set_all"):
        c = s.categoryContent(tid, 1, False, {})
        name = dict((t, n) for t, n, _p, _k in SECTIONS)[tid]
        print("\n%s -> %d 条" % (name, len(c["list"])))
        for v in c["list"][:2]:
            print("   ", v["vod_id"], v["vod_name"][:34], v["vod_pic"][:50])

    print("\n--- 分页检查 ---")
    c2 = s.categoryContent("v_play", 2, False, {})
    print("视频热榜第2页:", len(c2["list"]), "例:", c2["list"][0]["vod_name"][:30] if c2["list"] else "-")

    print("\n--- 详情 / 播放 ---")
    for tid in ("v_play", "hl_rec"):
        c = s.categoryContent(tid, 1, False, {})
        if not c["list"]:
            continue
        v = c["list"][0]
        d = s.detailContent([v["vod_id"]])
        if not d["list"]:
            print(tid, "详情空")
            continue
        dv = d["list"][0]
        print(tid, "|", dv["vod_name"][:30])
        print("   分P:", dv["vod_play_url"][:160])
        pid = dv["vod_play_url"].split("#")[0].split("$")[-1]
        p = s.playerContent("", pid, [])
        print("   播放:", p["parse"], str(p["url"])[:100])
        try:
            u = p["url"]
            t = s._get(u, retry=1)
            print("   拉到:", t.splitlines()[0] if t else "(空)")
        except Exception as e:
            print("   拉流失败:", e)

    print("\n--- 女优 ---")
    c = s.categoryContent("av_actors", 1, False, {})
    print("女优数:", len(c["list"]), c["list"][0]["vod_name"] if c["list"] else "-")
    if c["list"]:
        d = s.detailContent([c["list"][0]["vod_id"]])
        if d["list"]:
            print("女优作品数:", len(d["list"][0]["vod_play_url"].split("#")))

    print("\n--- 小说 ---")
    c = s.categoryContent("novel_dushi", 1, False, {})
    print("小说数:", len(c["list"]), c["list"][0]["vod_name"][:30] if c["list"] else "-")
    if c["list"]:
        d = s.detailContent([c["list"][0]["vod_id"]])
        if d["list"]:
            p = s.playerContent("", d["list"][0]["vod_play_url"].split("$")[-1], [])
            print("阅读页:", p["url"][:80])

    print("\n--- 搜索 ---")
    sr = s.searchContent("熟女", True, "1")
    print("搜索「熟女」:", len(sr["list"]))
    for v in sr["list"][:3]:
        print("   ", v["vod_name"][:40])
