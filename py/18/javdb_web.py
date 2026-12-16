# -*- coding: utf-8 -*-
# JavDB 网页版 TVBox 源 (映匣): 抓 javdb.com 网页, 不登录/无 token。
# 取数先走宿主 self.net.req (cookie jar + CF solver, 正文在 content),
# 失败回落 requests。榜单路径按 EmbySkin 网页抓取: 热播
# /rankings/playback?p=daily|weekly|monthly, TOP250 /rankings/top
# (t=0有码/1无码/2欧美/3FC2, 年份 t=y2025; 分区与年份共用 t, 年份优先)。
# 普通分类筛选走网页参数 vft (1可下载/2含字幕/3含短评) + vst
# (1发布日期/2磁链更新)。注: 热播/TOP250 网页版可能要求登录/VIP,
# 未登录会被站方跳 /login 或 /plans, 列表为空属站方限制。
# 播放线: 动态列 repo py/18/ 每个 .py, 详情时并行展开各源内部
# 线路 (源·线, 如 sextb·F4/sextb·SW; 5 线程总预算 25s, 按番号缓存,
# 展开失败/超时回落该源单线)。已知 missav/Jable/18av 展开失败时
# 仍走直连, 其余通用搜索->详情->播放 (LTX 优先 + 详情番号验证)。
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse

import sys
sys.path.append("..")
try:
    from base.spider import Spider as _BaseSpider
except ImportError:
    class _BaseSpider:
        pass

HOST = "https://javdb.com"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

def _int2base(x, base):
    chars = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if x < 0:
        return "-" + _int2base(-x, base)
    res = ""
    while x > 0:
        res = chars[x % base] + res
        x = x // base
    return res or "0"


_WORD_RE = re.compile(r"\b\w+\b", re.ASCII)



def _unpack_packer(p, a, c, k):
    d = {}
    cc = c
    while cc > 0:
        cc -= 1
        key = _int2base(cc, a)
        if cc < len(k) and k[cc]:
            val = k[cc]
        else:
            val = key
        d[key] = val
    return _WORD_RE.sub(lambda m: d.get(m.group(0), m.group(0)), p)


_BANNED_SLUGS = {
    "chinese-subtitle",
    "new",
    "release",
    "uncensored-leak",
    "today-hot",
    "weekly-hot",
    "monthly-hot",
    "genres",
    "actresses",
    "makers",
    "series",
    "tags",
    "vip",
    "saved",
    "playlists",
    "history",
    "login",
    "register",
    "siro",
    "luxu",
    "gana"
}



def _clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", _html.unescape(text)).strip()


class Spider(_BaseSpider):
    filterable = True

    def getName(self):
        return "JavDB"

    def init(self, extend=""):
        config = {}
        if isinstance(extend, dict):
            config = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                config = json.loads(extend)
            except ValueError:
                config = {}
        self._host = str(config.get("host") or HOST).rstrip("/")
        self._github_dir = str(config.get("github_dir") or
                               "howlongcanlearn/yingxia-sources/py/18").strip().strip("/")
        self._cookie = str(config.get("cookie") or config.get("Cookie") or "").strip()
        self._play_sources_cache = None
        self._spider_cache = {}
        self._vod_cache = {}      # (fname, code) -> 展开/播放共用的源详情 vod
        self._expand_cache = {}   # (fname, code) -> [(线名, 线序号), ...]
        self._expand_inflight = set()
        self._expand_lock = threading.Lock()
        self._load_lock = threading.Lock()

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    # ---------- 取数: 宿主 net.req 优先 (过盾+cookie jar), 回落 requests ----------
    def _get_text(self, url, cookie=""):
        headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Referer": self._host + "/"}
        ck = cookie or getattr(self, "_cookie", "")
        if ck:
            headers["Cookie"] = ck
        net = getattr(self, "net", None)
        if net is not None:
            try:
                r = net.req(url, {"headers": headers, "cookie": True, "timeout": 55000})
                if isinstance(r, dict):
                    text = r.get("content") or ""
                    if isinstance(text, bytes):
                        text = text.decode("utf-8", "ignore")
                    if text and "Just a moment" not in text and "cf-challenge" not in text:
                        return text, url
            except Exception:
                pass
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=20)
            return r.text, r.url
        except Exception:
            return "", url

    # ---------- 列表解析 ----------
    def _parse_list(self, page_html):
        items = []
        # 每条: <a href="/v/<id>" class="box"> ... </a>
        for m in re.finditer(r'<a[^>]+href="(/v/[A-Za-z0-9]+)"[^>]*class="box"[^>]*>(.*?)</a>',
                             page_html or "", re.S):
            vid, chunk = m.group(1)[3:], m.group(2)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            title_m = re.search(r'class="video-title"[^>]*>(.*?)</div>', chunk, re.S)
            code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else "", re.S)
            code = _clean(code_m.group(1)) if code_m else ""
            title = _clean(title_m.group(1)) if title_m else code
            meta_m = re.search(r'class="meta"[^>]*>(.*?)</div>', chunk, re.S)
            score_m = re.search(r'class="score"[^>]*>(.*?)</div>', chunk, re.S)
            tags = [_clean(t) for t in re.findall(r'class="tag[^"]*"[^>]*>(.*?)</span>', chunk, re.S)]
            remarks = " · ".join(x for x in [code, _clean(meta_m.group(1)) if meta_m else "",
                                             _clean(score_m.group(1)) if score_m else ""] + tags if x)
            items.append({"vod_id": vid, "vod_name": title or code or vid,
                          "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": remarks})
        if items:
            return items
        # 榜单页兜底: .movie-list .item 内的 /v/ 链接未必带 class=box
        seen = set()
        for m in re.finditer(r'<a[^>]+href="(/v/[A-Za-z0-9]+)"[^>]*>(.*?)</a>',
                             page_html or "", re.S):
            vid, chunk = m.group(1)[3:], m.group(2)
            if vid in seen or "<img" not in chunk:
                continue
            seen.add(vid)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            title_m = re.search(r'class="video-title"[^>]*>(.*?)</div>', chunk, re.S)
            code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else chunk, re.S)
            code = _clean(code_m.group(1)) if code_m else ""
            title = _clean(title_m.group(1)) if title_m else code
            tags = [_clean(t) for t in re.findall(r'class="tag[^"]*"[^>]*>(.*?)</span>', chunk, re.S)]
            remarks = " · ".join(x for x in [code] + tags if x)
            items.append({"vod_id": vid, "vod_name": title or code or vid,
                          "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": remarks})
        return items

    def _list_page(self, url, page, cnsub=""):
        page_html, _ = self._get_text(url)
        items = self._parse_list(page_html)
        if cnsub in ("1", "0"):
            def _has_cnsub(it):
                return bool(re.search(r"中字|字幕|cnsub|chinese\s*sub",
                                      (it.get("vod_name") or "") + " " +
                                      (it.get("vod_remarks") or ""), re.I))
            items = [it for it in items if _has_cnsub(it) == (cnsub == "1")]
        return {"list": items, "page": page,
                "pagecount": page + (1 if items else 0),
                "limit": len(items), "total": len(items)}

    # ---------- 首页/分类 ----------
    _CATS = [
        ("latest", "最新", "/"),
        ("censored", "有码", "/"),
        ("uncensored", "无码", "/uncensored"),
        ("fc2", "FC2", "/fc2"),
        ("western", "欧美", "/western"),
        ("hot", "热播", "/rankings/playback"),
        ("top250", "TOP250", "/rankings/top"),
        ("rank_censored", "有码排行", "/rankings/movies?t=censored"),
        ("rank_uncensored", "无码排行", "/rankings/movies?t=uncensored"),
        ("rank_western", "欧美排行", "/rankings/movies?t=western"),
        ("rank_fc2", "FC2排行", "/rankings/movies?t=fc2"),
        ("rank_fanza", "FANZA奖", "/rankings/fanza_award"),
        ("actors", "女优", "/actors"),
        ("series_list", "系列", "/series"),
        ("makers_list", "片商", "/makers"),
        ("tags_list", "类别", "/tags"),
        ("want", "想看", "/users/want_watch_videos"),
        ("watched", "看过", "/users/watched_videos"),
        ("lists", "我的清单", "/users/lists"),
        ("favlists", "收藏清单", "/users/favorite_lists"),
    ]

    @staticmethod
    def _flt(key, name, pairs, init=""):
        return {"key": key, "name": name, "init": init,
                "value": [{"n": n, "v": v} for n, v in pairs]}

    @classmethod
    def _filters(cls):
        # 普通分类: 网页 vft 过滤 + vst 排序 (vft=6 LTX破解要 VIP, 不放)
        list_flt = [
            cls._flt("vft", "过滤", [("全部", ""), ("可下载", "1"),
                                     ("含字幕", "2"), ("含短评", "3")]),
            cls._flt("vst", "排序", [("默认", ""), ("发布日期", "1"),
                                     ("磁链更新", "2")]),
        ]
        cnsub_flt = cls._flt("cnsub", "字幕", [("全部", ""), ("含中字", "1"),
                                               ("无字幕", "0")])
        try:
            import datetime
            cur_year = datetime.date.today().year
        except Exception:
            cur_year = 2026
        years = [("全部", "")] + [(str(y), str(y))
                                  for y in range(cur_year, 2007, -1)]
        filters = {tid: list_flt for tid in
                   ("latest", "censored", "uncensored", "fc2", "western")}
        filters["hot"] = [
            cls._flt("period", "周期", [("日榜", "daily"), ("周榜", "weekly"),
                                        ("月榜", "monthly")], init="daily"),
            cnsub_flt,
        ]
        # TOP250 分区与年份共用网页 t 参数, 不能叠加: 年份优先 (同 App 版)
        filters["top250"] = [
            cls._flt("zone", "分区", [("全部", ""), ("有码", "0"),
                                      ("无码", "1"), ("欧美", "2"),
                                      ("FC2", "3")]),
            cls._flt("year", "年份", years),
            cnsub_flt,
        ]
        period_flt = cls._flt("period", "周期", [("日榜", "daily"), ("周榜", "weekly"),
                                                 ("月榜", "monthly")], init="daily")
        for tid in ("rank_censored", "rank_uncensored", "rank_western", "rank_fc2"):
            filters[tid] = [period_flt, cnsub_flt]
        filters["rank_fanza"] = [cnsub_flt]
        name_sort = cls._flt("nsort", "排序", [("默认", ""), ("名称A-Z", "name")])
        filters["actors"] = [
            cls._flt("zone", "分区", [("推荐", ""), ("有码", "censored"),
                                      ("无码", "uncensored"), ("欧美", "western")]),
            name_sort,
        ]
        filters["series_list"] = [
            cls._flt("zone", "分区", [("全部/有码", ""), ("无码", "uncensored"),
                                      ("欧美", "western")]),
            name_sort,
        ]
        filters["makers_list"] = [
            cls._flt("zone", "分区", [("全部/有码", ""), ("无码", "uncensored")]),
            name_sort,
        ]
        # 女优/系列/片商详情(文件夹点入)共用过滤: 网页 f 参数
        filters["folder"] = [
            cls._flt("f", "过滤", [("全部", ""), ("可播放", "playable"),
                                   ("单体作品", "single"), ("可下载", "download"),
                                   ("含字幕", "cnsub")]),
        ]
        return filters

    def homeContent(self, filter):
        return {"class": [{"type_id": tid, "type_name": name}
                          for tid, name, _ in self._CATS],
                "filters": self._filters()}

    def homeVideoContent(self):
        return self.categoryContent("latest", 1, False, {})

    @staticmethod
    def _extend_dict(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                parsed = json.loads(extend)
                return parsed if isinstance(parsed, dict) else {}
            except ValueError:
                return {}
        return {}


    _ZONE_SLUGS = {"censored", "uncensored", "western", "fc2", "anime"}

    def _folder_page(self, url, page, kind, nsort=""):
        # kind: actor/series/maker/tag -> 文件夹条目, 点入走 categoryContent 前缀
        page_html, _ = self._get_text(url)
        folders, seen = [], set()
        if kind == "tag":
            pat = r'href="(/tags\?[^"]+)"[^>]*>(.*?)</a>'
        else:
            plural = {"actor": "actors", "series": "series", "maker": "makers"}[kind]
            pat = r'href="/%s/([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>' % plural
        for m in re.finditer(pat, page_html or "", re.S):
            slug, chunk = m.group(1), m.group(2)
            if kind == "tag":
                fid = "tag@" + slug.split("?", 1)[1]
            else:
                if slug in self._ZONE_SLUGS:
                    continue
                fid = kind + "@" + slug
            name = _clean(chunk)
            # 名称可能带作品数后缀, 原样保留; 空名(纯图链接)跳过等带名链接
            if fid in seen or not name:
                continue
            seen.add(fid)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            folders.append({"vod_id": fid, "vod_name": name,
                            "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                            "vod_remarks": {"actor": "女优", "series": "系列",
                                            "maker": "片商", "tag": "类别"}[kind],
                            "vod_tag": "folder"})
        if nsort == "name":
            folders.sort(key=lambda it: it["vod_name"].lower())
        return {"list": folders, "page": page,
                "pagecount": page + (1 if folders else 0),
                "limit": len(folders), "total": len(folders)}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "latest")
        page = max(1, int(pg or 1))
        ext = self._extend_dict(extend)
        def pick(key, allowed, default=""):
            val = str(ext.get(key) or "").strip()
            return val if val in allowed else default
        params = {}
        cnsub = ""
        if tid in ("want", "watched", "lists", "favlists") and not getattr(self, "_cookie", ""):
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        if tid.startswith("list@"):
            if not getattr(self, "_cookie", ""):
                return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
            lid = tid.split("@", 1)[1]
            return self._list_page(self._host + "/users/list_detail?id=" + lid + "&page=" + str(page), page)
        # 文件夹点入: actor@/series@/maker@/tag@ 直接拼网页路径
        for prefix, base in (("actor@", "/actors/"), ("series@", "/series/"),
                             ("maker@", "/makers/")):
            if tid.startswith(prefix):
                slug = tid.split("@", 1)[1]
                if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
                    return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
                f = pick("f", ("playable", "single", "download", "cnsub"))
                if f:
                    params["f"] = f
                params["page"] = str(page)
                return self._list_page(self._host + base + slug + "?" +
                                       urllib.parse.urlencode(params), page)
        if tid.startswith("tag@"):
            for k, v in urllib.parse.parse_qsl(tid.split("@", 1)[1]):
                params[k] = v
            params["page"] = str(page)
            return self._list_page(self._host + "/tags?" +
                                   urllib.parse.urlencode(params), page)
        path = dict((t, p) for t, _, p in self._CATS).get(tid)
        if path is None:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        if tid in ("actors", "series_list", "makers_list", "tags_list"):
            kind = {"actors": "actor", "series_list": "series",
                    "makers_list": "maker", "tags_list": "tag"}[tid]
            zone = pick("zone", ("censored", "uncensored", "western"))
            url = self._host + path + ("/" + zone if zone and tid != "tags_list" else "")
            url += "?page=" + str(page)
            return self._folder_page(url, page, kind,
                                     nsort=pick("nsort", ("name",)))
        if tid.startswith("rank_"):
            if tid != "rank_fanza":
                params["p"] = pick("period", ("daily", "weekly", "monthly"), "daily")
            cnsub = pick("cnsub", ("1", "0"))
            base, _, query = path.partition("?")
            for k, v in urllib.parse.parse_qsl(query):
                params[k] = v
            params["page"] = str(page)
            return self._list_page(self._host + base + "?" +
                                   urllib.parse.urlencode(params), page, cnsub=cnsub)
        elif tid == "hot":
            params["p"] = pick("period", ("daily", "weekly", "monthly"), "daily")
            cnsub = pick("cnsub", ("1", "0"))
            # 热播榜网页无分页参数, 只取第一页
            result = self._list_page(
                self._host + path + "?" + urllib.parse.urlencode(params),
                page, cnsub=cnsub)
            result["pagecount"] = 1
            return result
        elif tid == "top250":
            year = pick("year", tuple(str(y) for y in range(2008, 2100)))
            zone = pick("zone", ("0", "1", "2", "3"))
            if year:
                params["t"] = "y" + year
            elif zone:
                params["t"] = zone
            cnsub = pick("cnsub", ("1", "0"))
        else:
            vft = pick("vft", ("1", "2", "3"))
            vst = pick("vst", ("1", "2"))
            if tid == "latest" and not vst:
                vst = "1"  # 最新默认按发布日期
            if vft:
                params["vft"] = vft
            if vst:
                params["vst"] = vst
        if tid in ("lists", "favlists"):
            page_html, _ = self._get_text(self._host + path)
            folders = []
            seen = set()
            for m in re.finditer(r'href="(?:/users/list_detail\?id=|/lists/)([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>', page_html or "", re.S):
                lid, name = m.group(1), _clean(m.group(2))
                if lid in seen or not name:
                    continue
                seen.add(lid)
                folders.append({"vod_id": "list@" + lid, "vod_name": name, "vod_pic": "", "vod_remarks": "清单", "vod_tag": "folder"})
            return {"list": folders, "page": page, "pagecount": 1, "limit": len(folders), "total": len(folders)}
        if "?" in path:
            path, _, query = path.partition("?")
            for k, v in urllib.parse.parse_qsl(query):
                params.setdefault(k, v)
        params["page"] = str(page)
        return self._list_page(
            self._host + path + "?" + urllib.parse.urlencode(params),
            page, cnsub=cnsub)

    def searchContent(self, key, quick=False, pg=1):
        keyword = str(key or "").strip()
        page = max(1, int(pg or 1))
        if not keyword:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        url = (self._host + "/search?q=" + urllib.parse.quote(keyword) +
               "&f=all&page=" + str(page))
        return self._list_page(url, page)

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        if vid.startswith(("list@", "actor@", "series@", "maker@", "tag@")):
            return self.categoryContent(vid, 1, False, {})
        if not re.fullmatch(r"[A-Za-z0-9]{1,32}", vid):
            return {"list": []}
        page_html, _ = self._get_text(self._host + "/v/" + vid)
        if not page_html:
            return {"list": []}
        title_m = re.search(r'<h2 class="title[^"]*"[^>]*>(.*?)</h2>', page_html, re.S)
        title = _clean(title_m.group(1)) if title_m else vid
        code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else "", re.S)
        code = _clean(code_m.group(1)) if code_m else ""
        if not code:
            cm = re.search(r"番[號号][^<]*</strong>\s*<span[^>]*>([^<]+)</span>", page_html)
            code = _clean(cm.group(1)) if cm else ""
        pic_m = re.search(r'class="video-cover"[^>]+src="([^"]+)"', page_html) or \
            re.search(r'property="og:image"[^>]+content="([^"]+)"', page_html)
        # 信息面板: <strong>标签:</strong> <span class="value">...</span> / 链接列
        info = {}
        for lm in re.finditer(r"<strong>([^<]{1,12})[:：]</strong>\s*<span[^>]*>(.*?)</span>",
                              page_html, re.S):
            info[_clean(lm.group(1))] = lm.group(2)
        def field(*names):
            for n in names:
                if n in info:
                    return _clean(info[n])
            return ""
        actors = [_clean(a) for a in re.findall(r'href="/actors/[A-Za-z0-9]+"[^>]*>(.*?)</a>',
                                                page_html, re.S)]
        tags = [_clean(t) for t in re.findall(r'href="/tags\?[^"]*"[^>]*>(.*?)</a>',
                                              page_html, re.S)]
        magnets = len(re.findall(r'href="magnet:\?xt=', page_html))
        # 短评: 多种 class 兜底, 去重取前 30 条, 编号分行
        reviews = []
        for pat in (r'class="review-content"[^>]*>(.*?)</div>',
                    r'class="review-body"[^>]*>(.*?)</div>',
                    r'class="comment-content"[^>]*>(.*?)</div>'):
            for r in re.findall(pat, page_html, re.S):
                text = _clean(r)
                if text and text not in reviews:
                    reviews.append(text)
            if reviews:
                break
        reviews = reviews[:30]
        maker = field("片商", "メーカー")
        series = field("系列")
        head_bits = [b for b in [title,
                                 ("片商: " + maker) if maker else "",
                                 ("系列: " + series) if series else "",
                                 ("磁力 " + str(magnets)) if magnets else "",
                                 field("評分", "评分")] if b]
        content = " · ".join(head_bits)
        if reviews:
            content += "\n短评:\n" + "\n".join(
                "%d. %s" % (i + 1, r) for i, r in enumerate(reviews))
        content_bits = [content]
        sources = self._play_sources()
        lines = self._expanded_lines(sources, code)
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
            "vod_remarks": code,
            "vod_year": field("日期")[:4],
            "vod_area": "",
            "vod_actor": ", ".join(dict.fromkeys(a for a in actors if a)),
            "vod_director": field("導演", "导演"),
            "vod_class": ", ".join(dict.fromkeys(t for t in tags if t)),
            "vod_content": content_bits[0],
            "vod_play_from": "$$$".join(name for name, _ in lines),
            "vod_play_url": "$$$".join(ep for _, ep in lines),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").rsplit("$", 1)[-1].strip()
        if raw.startswith("dyn:"):
            parts = raw.split(":", 3)
            if len(parts) >= 3:
                idx = int(parts[3]) if len(parts) == 4 and parts[3].isdigit() else 0
                return self._play_dynamic(parts[1], parts[2], idx)
        return {"parse": 0, "url": "", "header": {}, "msg": "无播放线"}

    def _fetch_plain(self, url):
        # GitHub 目录/源文件: 宿主 net.req 优先 (与 _get_text 同路), 不带 JavDB cookie/Referer
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}
        net = getattr(self, "net", None)
        if net is not None:
            try:
                r = net.req(url, {"headers": headers, "cookie": True, "timeout": 55000})
                if isinstance(r, dict):
                    text = r.get("content") or ""
                    if isinstance(text, bytes):
                        text = text.decode("utf-8", "ignore")
                    if text:
                        return text
            except Exception:
                pass
        try:
            import requests
            resp = requests.get(url, headers=headers, timeout=15)
            return resp.text if resp.status_code == 200 else ""
        except Exception:
            return ""

    def _play_sources(self):
        if self._play_sources_cache is not None:
            return self._play_sources_cache
        sources = []  # 只列仓库 py/18 真实文件, 无兜底假线
        parts = self._github_dir.split("/")
        api = "https://api.github.com/repos/%s/%s/contents/%s" % (parts[0], parts[1], "/".join(parts[2:]))
        try:
            items = json.loads(self._fetch_plain(api) or "[]")
        except Exception:
            items = []
        for item in items if isinstance(items, list) else []:
            name = str(item.get("name") or "")
            if name.endswith(".py") and name not in ("javdb_tg.py", "javdb_web.py"):
                sources.append((name[:-3], name))
        self._play_sources_cache = sources
        return sources

    def _load_spider(self, fname):
        if fname in self._spider_cache:
            return self._spider_cache[fname]
        with self._load_lock:
            if fname in self._spider_cache:
                return self._spider_cache[fname]
            return self._load_spider_locked(fname)

    def _load_spider_locked(self, fname):
        import types
        parts = self._github_dir.split("/")
        raw = "https://raw.githubusercontent.com/%s/%s/main/%s/%s" % (parts[0], parts[1], "/".join(parts[2:]), fname)
        code_text = self._fetch_plain(raw)
        if "class Spider" not in code_text:
            raise RuntimeError("源文件读取失败: " + fname)
        mod = types.ModuleType("dyn_" + fname[:-3])
        exec(compile(code_text, fname, "exec"), mod.__dict__)
        spider = mod.Spider()
        for attr in ("net", "local"):
            if hasattr(self, attr) and not hasattr(spider, attr):
                setattr(spider, attr, getattr(self, attr))
        ext_map = {"missav.py": '{"host":"https://missav.media"}', "18av.py": '{"host":"https://mjv015.com"}'}
        try:
            spider.init(ext_map.get(fname, "{}"))
        except Exception:
            try:
                spider.init("")
            except Exception:
                pass
        self._spider_cache[fname] = spider
        return spider

    def _resolve_source_vod(self, fname, code):
        """通用搜索->详情, 拿到该源对该番号的 vod (含内部线路)。成功才缓存。"""
        key = (fname, code.upper())
        vod_cache = getattr(self, "_vod_cache", None)
        if vod_cache is None:
            vod_cache = self._vod_cache = {}
        if key in vod_cache:
            return vod_cache[key]
        spider = self._load_spider(fname)
        search = spider.searchContent(code, False, "1") or {}
        items = search.get("list") or []
        target = None
        items = sorted(items, key=lambda it: 0 if "ltx" in str(it.get("vod_name") or "").lower() else 1)
        for item in items:
            if code.lower().replace("-", "") in str(item.get("vod_name") or "").lower().replace("-", "") or code.lower() in str(item.get("vod_id") or "").lower():
                target = item
                break
        if target is None and items:
            # 标题不带番号时逐条打开详情校验: 简介/标签/标题含番号才算命中
            code_norm = code.lower().replace("-", "")
            for item in items[:5]:
                try:
                    d = spider.detailContent([item.get("vod_id")]) or {}
                    v = (d.get("list") or [{}])[0]
                    blob = " ".join(str(v.get(k) or "") for k in ("vod_name", "vod_content", "vod_class", "vod_remarks")).lower().replace("-", "")
                    if code_norm in blob:
                        target = item
                        break
                except Exception:
                    continue
            if target is None:
                target = items[0]
        if target is None:
            return None
        detail = spider.detailContent([target.get("vod_id")]) or {}
        vod = (detail.get("list") or [{}])[0]
        if not str(vod.get("vod_play_url") or ""):
            return None
        vod_cache[key] = vod
        return vod

    def _expand_one(self, name, fname, code):
        """展开单源内部线路 -> [(线名, 线序号)]; 失败返回 None (调用方回落单线)。"""
        key = (fname, code.upper())
        expand_cache = getattr(self, "_expand_cache", None)
        if expand_cache is None:
            expand_cache = self._expand_cache = {}
        if key in expand_cache:
            return expand_cache[key]
        lock = getattr(self, "_expand_lock", None)
        if lock is None:
            lock = self._expand_lock = threading.Lock()
            self._expand_inflight = set()
        with lock:
            if key in self._expand_inflight:
                return None
            self._expand_inflight.add(key)
        try:
            return self._expand_one_inner(name, fname, code, key, expand_cache)
        finally:
            with lock:
                self._expand_inflight.discard(key)

    def _expand_one_inner(self, name, fname, code, key, expand_cache):
        try:
            vod = self._resolve_source_vod(fname, code)
        except Exception:
            return None
        if not vod:
            return None
        flags = str(vod.get("vod_play_from") or "").split("$$$")
        urls = str(vod.get("vod_play_url") or "").split("$$$")
        count = min(len(flags), len(urls))
        if count <= 0:
            return None
        if count == 1:
            lines = [(name, 0)]
        else:
            lines, seen = [], {}
            for i in range(count):
                line = flags[i].strip() or ("线路%d" % (i + 1))
                label = name + "·" + line
                if label in seen:
                    seen[label] += 1
                    label = label + str(seen[label])
                else:
                    seen[label] = 1
                lines.append((label, i))
        expand_cache[key] = lines
        return lines

    def _expanded_lines(self, sources, code):
        """详情播放线: 各源内部线路展开为 源·线; 并行+总预算, 超时/失败回落单线。"""
        def single(name, fname):
            return [(name, "播放$dyn:%s:%s:0" % (fname, code))]
        if not code or not sources:
            return [line for name, fname in sources for line in single(name, fname)]
        results = {}
        # 不用 ThreadPoolExecutor: 映匣宿主给 executor 提交挂了请求所有权,
        # 详情返回后宿主 drain 会等未完成的 future, 25s 预算形同虚设,
        # 慢源能把详情拖到一分钟以上。daemon 线程不挂所有权, 超时先回
        # 单线, 后台跑完进缓存, 下次打开直接展开。
        try:
            gate = threading.Semaphore(5)

            def run(name, fname):
                with gate:
                    try:
                        results[(name, fname)] = self._expand_one(name, fname, code)
                    except Exception:
                        results[(name, fname)] = None

            threads = [threading.Thread(target=run, args=(name, fname), daemon=True)
                       for name, fname in sources]
            for t in threads:
                t.start()
            deadline = time.time() + 25
            for t in threads:
                t.join(max(0, deadline - time.time()))
        except Exception:
            deadline = time.time() + 25
            for name, fname in sources:
                if time.time() > deadline:
                    break
                if (name, fname) not in results:
                    results[(name, fname)] = self._expand_one(name, fname, code)
        lines = []
        for name, fname in sources:
            expanded = results.get((name, fname))
            if expanded:
                lines.extend((label, "播放$dyn:%s:%s:%d" % (fname, code, idx))
                             for label, idx in expanded)
            else:
                lines.extend(single(name, fname))
        return lines

    def _play_dynamic(self, fname, code, idx=0):
        known = {"missav.py": self._play_missav, "Jable.py": self._play_jable, "18av.py": self._play_av18}
        # 已知源单线且未展开缓存时直连, 不必先通用搜索
        if fname in known and idx == 0 and (fname, code.upper()) not in getattr(self, "_vod_cache", {}):
            return known[fname](code)
        try:
            spider = self._load_spider(fname)
            vod = self._resolve_source_vod(fname, code)
            if not vod:
                if fname in known:
                    return known[fname](code)
                return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未找到该番号"}
            flags = str(vod.get("vod_play_from") or "").split("$$$")
            urls = str(vod.get("vod_play_url") or "").split("$$$")
            idx = min(max(idx, 0), min(len(flags), len(urls)) - 1)
            first_ep = urls[idx].split("#")[0]
            ep_id = first_ep.rsplit("$", 1)[-1] if "$" in first_ep else first_ep
            result = spider.playerContent(flags[idx], ep_id, [])
            if isinstance(result, dict) and result.get("url"):
                return result
            if fname in known and idx == 0:
                return known[fname](code)
            return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未取到播放地址"}
        except Exception as e:
            if fname in known and idx == 0:
                return known[fname](code)
            return {"parse": 0, "url": "", "header": {}, "msg": fname + " 播放失败: %s" % e}

    def _play_missav(self, code):
        code = code.strip().lower()
        for host in ("https://missav.media", "https://missav.fans", "https://missav.ws"):
            try:
                for slug in (code, code + "-uncensored-leak", code + "-chinese-subtitle"):
                    detail, _ = self._get_text(host + "/cn/" + slug)
                    pm = re.search(r"eval\(function\(p,a,c,k,e,d\)\{(.*?)\}\('(.*?)',\s*(\d+),\s*(\d+),\s*'(.*?)'\.split\('\|'\)", detail, re.S)
                    if pm:
                        dec = _unpack_packer(pm.group(2), int(pm.group(3)), int(pm.group(4)), pm.group(5).split('|')).replace(chr(92)+chr(39), chr(39))
                        sm = re.search(r"source1280\s*=\s*['\"]([^'\"]+)['\"]", dec) or re.search(r"source\s*=\s*['\"]([^'\"]+)['\"]", dec)
                        if sm and 'sample' not in sm.group(1):
                            return {"parse": 0, "url": sm.group(1), "header": {"Referer": host + "/"}}
                    mm = re.search(r'hls\.loadSource\(["\']https?://[^/]+/([a-f0-9-]{36})/playlist\.m3u8["\']\)', detail) or re.search(r'https?://(?:[a-z0-9-]+\.)?(?:surrit\.com|sixyik\.com)/([a-f0-9-]{36})/(?:playlist\.m3u8)?', detail)
                    if mm:
                        return {"parse": 0, "url": "https://surrit.com/%s/playlist.m3u8" % mm.group(1), "header": {"Referer": host + "/"}}
                html_text, _ = self._get_text(host + "/cn/search/" + urllib.parse.quote(code))
                m = re.search(r'href="[^"]*/cn/([a-z0-9-]+)"[^>]*>[^<]*' , html_text)
                links = re.findall(r'href="((?:https?://[^"]+)?/cn/[a-z0-9-]+)"', html_text)
                target = ""
                for link in links:
                    if code.replace("-", "") in link.replace("-", ""):
                        target = link
                        break
                if not target and links:
                    continue
                if target.startswith("/"):
                    target = host + target
                detail, _ = self._get_text(target)
                mm = re.search(r'hls\.loadSource\(["\']https?://[^/]+/([a-f0-9-]{36})/playlist\.m3u8["\']\)', detail) or re.search(r'https?://(?:[a-z0-9-]+\.)?(?:surrit\.com|sixyik\.com)/([a-f0-9-]{36})/(?:playlist\.m3u8)?', detail)
                if mm:
                    return {"parse": 0, "url": "https://surrit.com/%s/playlist.m3u8" % mm.group(1), "header": {"Referer": host + "/"}}
            except Exception:
                continue
        return {"parse": 0, "url": "", "header": {}, "msg": "MissAV 未找到该番号"}

    def _play_jable(self, code):
        code = code.strip()
        for host in ("https://jable.sbs", "https://91jable.sbs", "https://jable01.net"):
            try:
                html_text, _ = self._get_text(host + "/search/" + urllib.parse.quote(code) + "/")
                target = ""
                for link in re.findall(r'href="([^"]+/videos/[^"]+/)"', html_text):
                    if code.lower().replace("-", "") in link.lower().replace("-", ""):
                        target = link
                        break
                if not target:
                    continue
                if target.startswith("/"):
                    target = host + target
                detail, _ = self._get_text(target)
                m = re.search(r"hlsUrl\s*=\s*['\"](https?://[^'\"]+\.m3u8[^'\"]*)['\"]", detail)
                if m:
                    return {"parse": 0, "url": m.group(1), "header": {"Referer": host + "/"}}
            except Exception:
                continue
        return {"parse": 0, "url": "", "header": {}, "msg": "Jable 未找到该番号"}

    def _play_av18(self, code):
        host = "https://mjv015.com"
        cookie = "YES_Eighteen=IamOverEighteenYearsOld"
        try:
            html_text, _ = self._get_text(host + "/zh/chinese_search/all/" + urllib.parse.quote(code) + "/1.html", cookie)
            links = re.findall(r'href="([^"]+\.html)"', html_text)
            target = ""
            for link in links:
                if code.lower().replace("-", "") in link.lower().replace("-", ""):
                    target = link
                    break
            if not target:
                return {"parse": 0, "url": "", "header": {}, "msg": "18AV 未找到该番号"}
            if target.startswith("/"):
                target = host + target
            elif not target.startswith("http"):
                target = host + "/" + target
            detail, _ = self._get_text(target, cookie)
            m = re.search(r"mvarr\['[^']+'\]=\[\['[^']*','([^']+)','[^']*','([^']*)'", detail)
            if not m:
                return {"parse": 0, "url": "", "header": {}, "msg": "18AV 详情无播放线路"}
            decoded = self._decode_mvarr_id(m.group(1), detail)
            play_url = urllib.parse.urljoin(target, m.group(2) + decoded)
            play_html, _ = self._get_text(play_url, cookie)
            mm = re.search(r'https?://[^"\' ]+\.m3u8[^"\' ]*', play_html)
            if mm:
                return {"parse": 0, "url": mm.group(0), "header": {"Referer": host + "/"}}
            return {"parse": 1, "url": play_url, "header": {"Referer": host + "/"}}
        except Exception as e:
            return {"parse": 0, "url": "", "header": {}, "msg": "18AV 读取失败: %s" % e}

    @staticmethod
    def _aes_cbc_decrypt(data, key, iv):
        """纯 Python AES-CBC 解密（128/192/256），带 PKCS7 去填充。"""

        def gf_mul(a, b):
            result = 0
            while b:
                if b & 1:
                    result ^= a
                a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
                b >>= 1
            return result

        def gf_pow(a, power):
            result = 1
            while power:
                if power & 1:
                    result = gf_mul(result, a)
                a = gf_mul(a, a)
                power >>= 1
            return result

        sbox = []
        for i in range(256):
            inv = 0 if i == 0 else gf_pow(i, 254)
            s = inv
            for shift in (1, 2, 3, 4):
                s ^= ((inv << shift) | (inv >> (8 - shift))) & 0xFF
            sbox.append((s ^ 0x63) & 0xFF)
        inv_sbox = [0] * 256
        for i, value in enumerate(sbox):
            inv_sbox[value] = i
        rcon = [1]
        for _ in range(14):
            rcon.append(gf_mul(rcon[-1], 2))
        nk = len(key) // 4
        nr = nk + 6
        words = [list(key[i : i + 4]) for i in range(0, len(key), 4)]
        for i in range(nk, 4 * (nr + 1)):
            temp = list(words[i - 1])
            if i % nk == 0:
                temp = temp[1:] + temp[:1]
                temp = [sbox[b] for b in temp]
                temp[0] ^= rcon[i // nk - 1]
            elif nk > 6 and i % nk == 4:
                temp = [sbox[b] for b in temp]
            words.append([words[i - nk][j] ^ temp[j] for j in range(4)])
        # round_keys[r] 按列优先展开，与 state 的列优先布局一致
        round_keys = []
        for r in range(nr + 1):
            rk = [0] * 16
            for c in range(4):
                for row in range(4):
                    rk[c * 4 + row] = words[4 * r + c][row]
            round_keys.append(rk)

        def decrypt_block(block):
            state = [block[i] ^ round_keys[nr][i] for i in range(16)]
            for rnd in range(nr - 1, 0, -1):
                state = [inv_sbox[b] for b in state]
                # InvShiftRows：state[c*4+row]，第 row 行右移 row 列
                state = [
                    state[((c - row) % 4) * 4 + row]
                    for c in range(4)
                    for row in range(4)
                ]
                state = [state[i] ^ round_keys[rnd][i] for i in range(16)]
                mixed = [0] * 16
                for c in range(4):
                    col = state[c * 4 : c * 4 + 4]
                    mixed[c * 4 + 0] = (
                        gf_mul(col[0], 14)
                        ^ gf_mul(col[1], 11)
                        ^ gf_mul(col[2], 13)
                        ^ gf_mul(col[3], 9)
                    )
                    mixed[c * 4 + 1] = (
                        gf_mul(col[0], 9)
                        ^ gf_mul(col[1], 14)
                        ^ gf_mul(col[2], 11)
                        ^ gf_mul(col[3], 13)
                    )
                    mixed[c * 4 + 2] = (
                        gf_mul(col[0], 13)
                        ^ gf_mul(col[1], 9)
                        ^ gf_mul(col[2], 14)
                        ^ gf_mul(col[3], 11)
                    )
                    mixed[c * 4 + 3] = (
                        gf_mul(col[0], 11)
                        ^ gf_mul(col[1], 13)
                        ^ gf_mul(col[2], 9)
                        ^ gf_mul(col[3], 14)
                    )
                state = mixed
            state = [inv_sbox[b] for b in state]
            state = [
                state[((c - row) % 4) * 4 + row]
                for c in range(4)
                for row in range(4)
            ]
            return bytes(state[i] ^ round_keys[0][i] for i in range(16))

        plain = b""
        previous = iv
        for offset in range(0, len(data) - 15, 16):
            block = data[offset : offset + 16]
            decrypted = decrypt_block(block)
            plain += bytes(decrypted[i] ^ previous[i] for i in range(16))
            previous = block
        if plain:
            pad = plain[-1]
            if 1 <= pad <= 16 and plain[-pad:] == bytes([pad]) * pad:
                plain = plain[:-pad]
        return plain

    @classmethod

    @classmethod
    def _decode_mvarr_id(cls, encoded, html_text):
        text = html_text or ""
        def global_int(name, default):
            m = re.search(r"\b%s\s*=\s*0*(\d+)\s*;" % name, text)
            return int(m.group(1)) if m else default
        def global_str(name, default):
            m = re.search(r"\b%s\s*=\s*'([^']+)'" % name, text)
            return m.group(1) if m else default
        radix = global_int("hcdeedg252", 2)
        xor_value = global_int("hadeedg252", 13)
        key = global_str("argdeqweqweqwe", "ace1d36a9034bdfa").encode()
        iv = global_str("hdddedg252", "c990f3915245acfc").encode()
        if radix > 25:
            radix = radix % 25
        if radix < 2:
            radix = 21
        separator = chr(radix + 97)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        chars = []
        for group in encoded.split(separator):
            if not group:
                continue
            value = 0
            bad = False
            for ch in group:
                idx = digits.find(ch)
                if idx < 0 or idx >= radix:
                    bad = True
                    break
                value = value * radix + idx
            if not bad:
                chars.append(chr((value ^ xor_value) & 0xFF))
        cipher_b64 = urllib.parse.unquote("".join(chars))
        cipher = base64.b64decode(cipher_b64 + "=" * (-len(cipher_b64) % 4))
        return cls._aes_cbc_decrypt(cipher, key, iv).decode("utf-8", "ignore")

