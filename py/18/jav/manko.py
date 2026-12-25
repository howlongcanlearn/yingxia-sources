# coding: utf-8
# Manko 爬虫站源（TVBox / FongMi Python 站源，config "type": 3, "api": "manko.py"）
#
# 站点: https://manko.fun/home （React SPA 空壳 + JSON API，无 Cloudflare
#   验证墙，裸域/www 均 200；m 子域不存在）
# 联调状态（2026-12-19 本机实测，经本机出口）:
# - 数据 API 不在 manko.fun 本域：首页 HTML 的 window.ip / window.ip2 给出
#   API 主/备域名（实测 klan6.shop / chinaevergreeen.com），前端
#   fetch("https://{ip}/{path}")。本源 init 时抓首页解析这两个域名，
#   解析不到才用内置兜底值；请求主域失败自动切备域。
# - 接口（实测）: 列表 swx/movie/search?page&size=24&can_manko=true，
#   参数 most_popular / top_rated / subtitle_link / category={Censored,
#   Uncensored,FC2,Leaked,No Mosaic} / genre= / country=(片商) /
#   keyword= / actor= / person_id=；随机 swx/movie/random-list；
#   详情 swx/movie/detail/{id}；女优列表 swx/movie/actor/{Censored|
#   Uncensored|Western}?offset&limit=48；类型表 common/list-genre
#   （115 个）；片商表 common/country-list（1000 个，实为片商名）。
#   列表/详情/女优的 data 字段是自定义字母表 base91 编码的 JSON
#   （前端 xn() 解码），本源内置同款解码；genre/country 表为明文。
# - 封面（先验结论）: 明文 JPEG 裸链 200（无 Referer 实测 117691 字节，
#   FFD8 魔数），不是 AES 加密图、无防盗链，故 vod_pic 直出，
#   不走 localProxy（与 avhub360 的加密封面不同）。
# - 播放: 详情含多条线路。wasabi_url_1 为明文 m3u8 直链，流服务器做
#   Referer 校验：裸请求/带 manko.fun 均 403，带 wasabi_embed_url 的
#   域名（实测 sadie-shop.site）作 Referer 后主清单/子清单/首分片
#   均 200/206（分片伪装 .css/.svg 等扩展名，内容为 TS 明文）。
#   故 playerContent 播放时重抓详情取当前直链与 embed 域名，
#   parse:0 直出并带 UA + Referer 头。missav_video（c.surrit.com
#   m3u8）本机出口各种 Referer 均 403（疑机房 IP 被 CF 拦，未在
#   手机验证），作第二线路 parse:0 + Referer 交手机实测。
#   wasabi_embed_url / upload18_player / mmtv_embed 为站方 iframe
#   播放页，作嗅探兜底线路 parse:1。无直链条目（列表约三成无
#   wasabi_url_1）靠 embed 嗅探。
# - 本机测试说明: 本机出口代理对 Python urllib 不稳（超时/截断，
#   curl 同 URL 正常），故本地六方法测试用 curl_cffi 替传输层验
#   接口/解析，源内网络层仍是标准 urllib（手机 Chaquopy 无此代理）。
# - extend 可选: {"proxy": "http://host:port"}，仅用户主动填时生效，
#   代码内无任何默认代理/cookie。
import base64
import gzip
import http.client
import json
import math
import re
import ssl
import urllib.error
import urllib.request
from urllib.parse import quote

from base.spider import Spider as BaseSpider

# 前端 xn() 的 base91 字母表（build.js 实测）
_B91 = ('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
        '!#$%&()*+,./:;<=>?@[]^_`{|}~"')


def _b91decode(s):
    v = -1
    b = 0
    n = 0
    out = bytearray()
    for ch in s or "":
        c = _B91.find(ch)
        if c < 0:
            continue
        if v < 0:
            v = c
        else:
            v += c * 91
            b |= v << n
            n += 13 if (v & 8191) > 88 else 14
            while n > 7:
                out.append(b & 255)
                b >>= 8
                n -= 8
            v = -1
    if v > -1:
        out.append((b | (v << n)) & 255)
    return bytes(out)


class Spider(BaseSpider):

    # (type_id, 名称, search 附加参数)；None 表示特殊路由
    CATS = [
        ("new", "最新", ""),
        ("popular", "最热门", "&most_popular=true"),
        ("top", "高分", "&top_rated=true"),
        ("subtitle", "字幕", "&subtitle_link=true"),
        ("random", "随机", None),
        ("censored", "有码", "&category=Censored"),
        ("uncensored", "无码", "&category=Uncensored"),
        ("fc2", "FC2", "&category=FC2"),
        ("leaked", "流出", "&category=Leaked"),
        ("nomosaic", "无马赛克", "&category=" + quote("No Mosaic")),
        ("genre", "类型", None),
        ("maker", "片商", None),
        ("actors", "女优", None),
    ]
    # category_id -> 分类名 (2026-12-24 按 category 参数逐类实测;
    # No Mosaic 与 Leaked 同 id, 是流出的子集筛选, 无独立 id)。
    # 流出必须进 remarks/detail: 否则 JavDB 展开把流出版当普通版,
    # 且同番号有码+流出两条搜索项会被合并成重复的普通线。
    CATEGORY_LABELS = {
        "5f75927b5c425008d254a788": "有码",
        "5f7592975c425008d254a789": "无码",
        "606d1f633a5281073f6c18b4": "FC2",
        "638ba0b6e6248f567f04b84c": "流出",
    }
    PAGE_SIZE = 24
    FOLDER_SIZE = 48

    def getName(self):
        return "Manko"

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        return None

    def init(self, extend=""):
        self.host = "https://manko.fun"
        self.ua = ("Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/home",
            "Accept": "application/json,text/html,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip",
        }
        self._proxy = ""
        ext = {}
        s_ext = extend
        if isinstance(s_ext, str):
            s = (s_ext or "").strip()
            if s.startswith("{"):
                try:
                    ext = json.loads(s) or {}
                except Exception:
                    ext = {}
        elif isinstance(s_ext, dict):
            ext = s_ext
        if isinstance(ext, dict):
            self._proxy = str(ext.get("proxy") or "").strip()
        # API 主/备域名：先内置兜底，首次请求时从首页 window.ip/ip2 刷新
        self._api_hosts = ["chinaevergreeen.com", "meetlocal.shop", "klan6.shop"]
        self._api_ok = ""
        self._hosts_loaded = False
        self._genres = None
        self._makers = None
        return None

    # ---------- 网络层（urllib 自带实现，唯一取数入口） ----------
    def _raw_get(self, url, timeout=20):
        net = getattr(self, "net", None)
        if net is not None and not self._proxy:
            try:
                headers = {k: v for k, v in self.headers.items()
                           if k != "Accept-Encoding"}
                r = net.req(url, {"headers": headers, "cookie": True,
                                  "timeout": int(timeout * 1000)})
                if isinstance(r, dict):
                    code = r.get("code") or r.get("status") or 0
                    text = r.get("content") or ""
                    if isinstance(text, bytes):
                        text = text.decode("utf-8", "ignore")
                    if text and int(code) < 400:
                        return text
            except Exception:
                pass
        headers = dict(self.headers)
        req = urllib.request.Request(url, headers=headers)
        openers = []
        if self._proxy:
            openers.append(urllib.request.ProxyHandler(
                {"http": self._proxy, "https": self._proxy}))
        ctx = ssl.create_default_context()
        openers.append(urllib.request.HTTPSHandler(context=ctx))
        opener = urllib.request.build_opener(*openers)
        try:
            resp = opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e
        except Exception:
            # 证书校验失败时降级重试一次
            try:
                ctx2 = ssl._create_unverified_context()
                ops = [urllib.request.HTTPSHandler(context=ctx2)]
                if self._proxy:
                    ops.append(urllib.request.ProxyHandler(
                        {"http": self._proxy, "https": self._proxy}))
                resp = urllib.request.build_opener(*ops).open(req, timeout=timeout)
            except Exception:
                return ""
        try:
            chunks = []
            while True:
                try:
                    chunk = resp.read(65536)
                except http.client.IncompleteRead as e:
                    chunks.append(e.partial or b"")
                    break
                if not chunk:
                    break
                chunks.append(chunk)
            data = b"".join(chunks)
        except Exception:
            return ""
        if resp.headers.get("Content-Encoding") == "gzip" and data[:2] == b"\x1f\x8b":
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        return data.decode("utf-8", "ignore")

    def _load_api_hosts(self):
        if self._hosts_loaded:
            return
        self._hosts_loaded = True
        try:
            html = self._raw_get(self.host + "/home", timeout=15)
            hosts = []
            for key in ("ip", "ip2"):
                m = re.search(r"window\.%s\s*=\s*'([^']+)'" % key, html or "")
                if m and m.group(1) not in hosts:
                    hosts.append(m.group(1).strip())
            if hosts:
                self._api_hosts = hosts
        except Exception:
            pass

    def _api(self, path):
        """GET API，返回解析后的 dict；data 为 base91 字符串时解码成对象。"""
        self._load_api_hosts()
        hosts = list(self._api_hosts)
        if self._api_ok and self._api_ok in hosts:
            hosts.remove(self._api_ok)
            hosts.insert(0, self._api_ok)
        for host in hosts:
            for _ in range(2):
                txt = self._raw_get("https://%s/%s" % (host, path))
                if not txt:
                    continue
                try:
                    obj = json.loads(txt)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                self._api_ok = host
                data = obj.get("data")
                if isinstance(data, str) and data:
                    try:
                        obj["data"] = json.loads(
                            _b91decode(data).decode("utf-8", "ignore"))
                    except Exception:
                        obj["data"] = []
                return obj
        return {}

    # ---------- 字段映射 ----------
    def _title(self, item):
        names = item.get("title_display_name") or []
        by_lang = {}
        if isinstance(names, list):
            for n in names:
                if isinstance(n, dict) and n.get("title"):
                    by_lang[n.get("language") or ""] = n["title"]
        for lang in ("zh", "tw", "ja", "en"):
            if by_lang.get(lang):
                return by_lang[lang]
        if by_lang:
            return next(iter(by_lang.values()))
        return item.get("title") or ""

    def _pack_id(self, item, name, pic):
        payload = json.dumps({"n": name, "p": pic}, ensure_ascii=False)
        b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode()
        return "%s@@%s" % (item.get("_id") or "", b64)

    def _unpack_id(self, vod_id):
        vod_id = str(vod_id or "")
        if "@@" in vod_id:
            mid, b64 = vod_id.split("@@", 1)
            try:
                pad = "=" * (-len(b64) % 4)
                info = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
                return mid, info.get("n") or "", info.get("p") or ""
            except Exception:
                return mid, "", ""
        return vod_id, "", ""

    def _category_label(self, item):
        return self.CATEGORY_LABELS.get(str(item.get("category_id") or ""), "")

    def _vod(self, item):
        name = self._title(item)
        if not item.get("_id") or not name:
            return None
        pic = item.get("wide_thumbnail") or item.get("thumbnail_image") or ""
        remarks = []
        label = self._category_label(item)
        if label:
            remarks.append(label)
        if item.get("subtitle_link"):
            remarks.append("字幕")
        rating = item.get("rating") or item.get("imdb_score")
        if rating and str(rating) not in ("0", "NA"):
            remarks.append(str(rating))
        if item.get("share_date"):
            remarks.append(str(item["share_date"])[:10])
        tags = item.get("tags") or []
        return {
            "vod_id": self._pack_id(item, name, pic),
            "vod_name": name.replace("$", " "),
            "vod_pic": pic,
            "vod_remarks": " ".join(remarks),
            "vod_year": str(item.get("startyear") or item.get("share_date") or "")[:4],
            "vod_class": ",".join(str(t) for t in tags if t),
        }

    def _list_result(self, obj, pg, size=None):
        size = size or self.PAGE_SIZE
        items = obj.get("data") if isinstance(obj, dict) else []
        vods = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    v = self._vod(it)
                    if v:
                        vods.append(v)
        total = 0
        try:
            total = int(obj.get("total") or 0)
        except Exception:
            total = 0
        pagecount = int(math.ceil(total / float(size))) if total else pg
        if pagecount < pg:
            pagecount = pg
        return {"list": vods, "page": pg, "pagecount": pagecount,
                "limit": size, "total": total or len(vods)}

    def _search_path(self, pg, extra=""):
        return ("swx/movie/search?page=%d&size=%d&can_manko=true%s"
                % (pg, self.PAGE_SIZE, extra))

    # ---------- 六方法 ----------
    def homeContent(self, filter):
        try:
            classes = [{"type_id": tid, "type_name": name}
                       for tid, name, _ in self.CATS]
            filters = {tid: [] for tid, _, _ in self.CATS}
            genres = self._genre_list()
            if genres:
                filters["genre"] = [{
                    "key": "genre", "name": "类型",
                    "value": [{"n": "全部", "v": ""}] +
                             [{"n": g, "v": g} for g in genres],
                }]
            filters["actors"] = [{
                "key": "cat", "name": "分类",
                "value": [{"n": "全部", "v": ""},
                          {"n": "有码", "v": "Censored"},
                          {"n": "无码", "v": "Uncensored"},
                          {"n": "欧美", "v": "Western"}],
            }]
            return {"class": classes, "filters": filters}
        except Exception:
            return {"class": [], "filters": {}}

    def homeVideoContent(self):
        try:
            obj = self._api(self._search_path(1, "&most_popular=true"))
            result = self._list_result(obj, 1)
            if not result["list"]:
                obj = self._api(self._search_path(1))
                result = self._list_result(obj, 1)
            return {"list": result["list"]}
        except Exception:
            return {"list": []}

    def _genre_list(self):
        if self._genres is None:
            obj = self._api("common/list-genre")
            data = obj.get("data") if isinstance(obj, dict) else []
            self._genres = [str(g) for g in data if g] if isinstance(data, list) else []
        return self._genres

    def _maker_list(self):
        if self._makers is None:
            obj = self._api("common/country-list")
            data = obj.get("data") if isinstance(obj, dict) else []
            self._makers = [str(g) for g in data if g] if isinstance(data, list) else []
        return self._makers

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        extend = extend if isinstance(extend, dict) else {}
        try:
            tid = str(tid or "new")
            # folder 二级：女优作品 / 片商作品
            if tid.startswith("person@@"):
                pid = tid.split("@@", 1)[1]
                obj = self._api(self._search_path(
                    pg, "&person_id=" + quote(pid)))
                return self._list_result(obj, pg)
            if tid.startswith("maker@@"):
                name = tid.split("@@", 1)[1]
                obj = self._api(self._search_path(
                    pg, "&country=" + quote(name)))
                return self._list_result(obj, pg)
            if tid == "actors":
                cat = str(extend.get("cat") or "Censored")
                if cat not in ("Censored", "Uncensored", "Western"):
                    cat = "Censored"
                offset = (pg - 1) * self.FOLDER_SIZE
                obj = self._api("swx/movie/actor/%s?offset=%d&limit=%d"
                                % (cat, offset, self.FOLDER_SIZE))
                return self._actor_result(obj, pg)
            if tid == "maker":
                makers = self._maker_list()
                start = (pg - 1) * self.FOLDER_SIZE
                page_items = makers[start:start + self.FOLDER_SIZE]
                vods = [{
                    "vod_id": "maker@@" + name,
                    "vod_name": name,
                    "vod_pic": "",
                    "vod_remarks": "片商",
                    "vod_tag": "folder",
                } for name in page_items]
                pagecount = int(math.ceil(len(makers) / float(self.FOLDER_SIZE))) or 1
                return {"list": vods, "page": pg, "pagecount": pagecount,
                        "limit": self.FOLDER_SIZE, "total": len(makers)}
            if tid == "genre":
                genre = str(extend.get("genre") or "")
                extra = "&genre=" + quote(genre) if genre else ""
                obj = self._api(self._search_path(pg, extra))
                return self._list_result(obj, pg)
            if tid == "random":
                obj = self._api("swx/movie/random-list?page=%d&size=%d&can_manko=true"
                                % (pg, self.PAGE_SIZE))
                return self._list_result(obj, pg)
            extra = ""
            for cid, _, param in self.CATS:
                if cid == tid and param:
                    extra = param
                    break
            obj = self._api(self._search_path(pg, extra))
            return self._list_result(obj, pg)
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": self.PAGE_SIZE, "total": 0}

    def _actor_result(self, obj, pg):
        items = obj.get("data") if isinstance(obj, dict) else []
        vods = []
        if isinstance(items, list):
            for it in items:
                if not isinstance(it, dict):
                    continue
                pid = it.get("person_id") or ""
                aka = it.get("also_known_as") or {}
                name = ""
                if isinstance(aka, dict):
                    name = aka.get("tw") or aka.get("jp") or aka.get("en") or ""
                name = name or it.get("name") or ""
                if not pid or not name:
                    continue
                vods.append({
                    "vod_id": "person@@" + str(pid),
                    "vod_name": str(name).replace("$", " "),
                    "vod_pic": it.get("profile_path") or "",
                    "vod_remarks": "女优",
                    "vod_tag": "folder",
                })
        total = 0
        try:
            total = int(obj.get("total") or 0)
        except Exception:
            total = 0
        pagecount = int(math.ceil(total / float(self.FOLDER_SIZE))) if total else pg
        return {"list": vods, "page": pg, "pagecount": max(pagecount, pg),
                "limit": self.FOLDER_SIZE, "total": total or len(vods)}

    def detailContent(self, ids):
        try:
            vod_id = ids[0] if isinstance(ids, list) and ids else ids
            mid, pack_name, pack_pic = self._unpack_id(vod_id)
            item = {}
            if mid:
                obj = self._api("swx/movie/detail/" + quote(str(mid)))
                data = obj.get("data") if isinstance(obj, dict) else None
                if isinstance(data, dict):
                    item = data
            name = self._title(item) if item else ""
            name = name or pack_name or str(mid or "Manko")
            pic = (item.get("cover_image") or pack_pic or "")
            lines = []  # (线路名, 集名$播放标识)
            if item.get("wasabi_url_1"):
                lines.append(("直链", "正片$%s|wasabi" % mid))
            if item.get("missav_video"):
                lines.append(("MissAV", "正片$%s|missav" % mid))
            embed = item.get("wasabi_embed_url") or ""
            upload18 = item.get("upload18_player") or []
            if not embed and isinstance(upload18, list) and upload18:
                embed = upload18[0]
            if not embed:
                embed = item.get("mmtv_embed") or ""
            if embed:
                lines.append(("嗅探", "正片$%s|embed" % mid))
            # 无任何线路就诚实空, 不造一条指向详情页的假正片线
            content = ""
            desc = item.get("discription") or []
            if isinstance(desc, list):
                by_lang = {d.get("language"): d.get("overview")
                           for d in desc if isinstance(d, dict)}
                content = (by_lang.get("zh") or by_lang.get("ja")
                           or by_lang.get("en") or "")
            remarks = []
            label = self._category_label(item)
            if label:
                remarks.append(label)
            if item.get("file_size_2") or item.get("file_size_1"):
                remarks.append(str(item.get("file_size_2") or item.get("file_size_1")))
            if item.get("share_date"):
                remarks.append(str(item["share_date"])[:10])
            vod = {
                "vod_id": str(vod_id),
                "vod_name": str(name).replace("$", " "),
                "vod_pic": pic,
                "vod_remarks": " ".join(remarks),
                "vod_year": str(item.get("share_date") or "")[:4],
                "vod_area": "",
                "vod_actor": "",
                "vod_director": str(item.get("maker") or ""),
                "vod_class": ",".join(str(t) for t in (item.get("tags") or []) if t),
                "type_name": label,
                "vod_content": content,
                "vod_play_from": "$$$".join(n for n, _ in lines),
                "vod_play_url": "$$$".join(u for _, u in lines),
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            key = str(key or "").strip()
            if not key:
                return {"list": [], "page": pg, "pagecount": pg,
                        "limit": self.PAGE_SIZE, "total": 0}
            obj = self._api(self._search_path(pg, "&keyword=" + quote(key)))
            result = self._list_result(obj, pg)
            if not result["list"] and pg == 1:
                obj = self._api(self._search_path(pg, "&actor=" + quote(key)))
                result = self._list_result(obj, pg)
            return result
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": self.PAGE_SIZE, "total": 0}

    def _probe_stream(self, url, referer):
        """播放前探直链: 真机出口上 wasabi 直链可能 404/403,
        原样返回只会让播放器报 404; 探不到就切嗅探线。"""
        try:
            net = getattr(self, "net", None)
            if net is not None:
                r = net.req(url, {"headers": {"User-Agent": self.ua,
                                              "Referer": referer},
                                  "cookie": True, "timeout": 8000})
                if isinstance(r, dict):
                    code = r.get("code") or r.get("status") or 0
                    text = r.get("content") or ""
                    if isinstance(text, bytes):
                        text = text.decode("utf-8", "ignore")
                    return bool(text) and int(code or 0) < 400
        except Exception:
            pass
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": self.ua, "Referer": referer})
            resp = urllib.request.build_opener(
                urllib.request.HTTPSHandler(
                    context=ssl.create_default_context())).open(req, timeout=8)
            return resp.status < 400 and bool(resp.read(256))
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        try:
            play_id = str(id or "").rsplit("$", 1)[-1]
            mid, _, kind = play_id.partition("|")
            kind = kind or "wasabi"
            item = {}
            if mid:
                obj = self._api("swx/movie/detail/" + quote(mid))
                data = obj.get("data") if isinstance(obj, dict) else None
                if isinstance(data, dict):
                    item = data
            if kind == "wasabi" and item.get("wasabi_url_1"):
                referer = self.host + "/"
                embed = item.get("wasabi_embed_url") or ""
                m = re.match(r"(https?://[^/]+)", embed)
                if m:
                    referer = m.group(1) + "/"
                if self._probe_stream(item["wasabi_url_1"], referer):
                    return {"parse": 0, "url": item["wasabi_url_1"],
                            "header": {"User-Agent": self.ua, "Referer": referer}}
                # 直链在当前出口探不到(404/403): 切 embed 嗅探, 不报死链
                embed_url = item.get("wasabi_embed_url") or ""
                if embed_url:
                    return {"parse": 1, "url": embed_url,
                            "header": {"User-Agent": self.ua,
                                       "Referer": self.host + "/home"}}
                if item.get("missav_video"):
                    return self.playerContent(flag, "%s|missav" % mid, vipFlags)
                return {"parse": 0, "url": "",
                        "msg": "Manko 直链在当前网络不可用(404/403)，无嗅探线"}
            if kind == "missav" and item.get("missav_video"):
                return {"parse": 0, "url": item["missav_video"],
                        "header": {"User-Agent": self.ua,
                                   "Referer": "https://missav.ai/"}}
            # 嗅探线路明确走 embed 页 parse:1
            if kind == "embed":
                embed = item.get("wasabi_embed_url") or ""
                upload18 = item.get("upload18_player") or []
                if not embed and isinstance(upload18, list) and upload18:
                    embed = upload18[0]
                if not embed:
                    embed = item.get("mmtv_embed") or ""
                if embed:
                    return {"parse": 1, "url": embed,
                            "header": {"User-Agent": self.ua,
                                       "Referer": self.host + "/home"}}
            # 直链缺失时按序兜底：wasabi -> missav -> embed 嗅探
            if item.get("wasabi_url_1"):
                return self.playerContent(flag, "%s|wasabi" % mid, vipFlags)
            if item.get("missav_video"):
                return self.playerContent(flag, "%s|missav" % mid, vipFlags)
            embed = item.get("wasabi_embed_url") or ""
            upload18 = item.get("upload18_player") or []
            if not embed and isinstance(upload18, list) and upload18:
                embed = upload18[0]
            if not embed:
                embed = item.get("mmtv_embed") or ""
            if embed:
                return {"parse": 1, "url": embed,
                        "header": {"User-Agent": self.ua,
                                   "Referer": self.host + "/home"}}
            return {"parse": 0, "url": "",
                    "msg": "Manko 该片无可用播放线路"}
        except Exception:
            return {"parse": 0, "url": "",
                    "msg": "Manko 播放解析失败"}
