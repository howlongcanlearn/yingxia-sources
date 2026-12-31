# GetAV Yingxia source (debranded)
import re
import json
import gzip
import zlib
import html as html_mod
import urllib.parse

TIMEOUT_MS = 15000  # 展开时搜索+详情两次请求, 8s 易被慢网吃掉整源沉底

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        pass


def format_seconds(secs):
    try:
        total = int(secs)
    except Exception:
        return ""
    if total <= 0:
        return ""
    hours = total // 3_600
    minutes = (total % 3600) // 60
    seconds = total % 60
    if hours > 0:
        return ('%02d:%'+'02d:%02d') % (
            hours,
            minutes,
            seconds
        )
    return ("%02d:%02"+"d") % (
        minutes,
        seconds
    )


def format_remarks(brand, meta):
    if meta:
        return brand + " · " + meta
    return brand


def _movie_id_from_url(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("http"):
        path = urllib.parse.urlparse(text).path
        text = path.rstrip("/").rsplit("/", 1)[-1]
    return text.strip().lower()


def _to_int(value, default):
    try:
        return int(value)
    except Exception:
        return default


def _clean_text(raw):
    if raw is None:
        return ""
    text = str(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _placeholder_url(text, width, height, is_ctrl):
    palette = [
        ("4f46e5", "7c3aed"),
        ("2563eb", "06b6d4"),
        ("059669", "10b981"),
        ("d97706", "f59e0b"),
        ("dc2626", "ea580c"),
        ("db2777", "f43f5e"),
        ("475569", "334155"),
        ("0891b2", "0284c7")
    ]
    label = (text or "GetAV").strip()
    if is_ctrl:
        bg = "1e293b"
        fg = "f8fafc"
    else:
        digest = zlib.crc32(label.encode("utf-8"))
        pair = palette[digest % len(palette)]
        bg = pair[0]
        fg = pair[1]
    display = label[:12]
    encoded = urllib.parse.quote(display, safe="")
    return (
        ("h"+"ttps://dummyimage.com/%dx%d/%s/%s.png&text=%s")
        % (
            width,
            height,
            bg,
            fg,
            encoded
        )
    )


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = ('h'+'ttps://getav.me')
        self.staticHost = ('ht'+'tps://static.worldstatic.com')
        self.brandActor = ""
        self.brandDirector = ""
        self._ua = ('Mozilla'+'/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36')
        self.options = {}
        self._last_err = ""
        self._last_code = 0

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return None

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(
            key in low
            for key in (
                ".m3u8",
                ".mp4",
                ".flv",
                ".mkv",
                ".avi",
                ".ts",
                ".mpd",
                ('inde'+'x.png'),
                ('index.t'+'xt')
            )
        )

    def manualVideoCheck(self):
        return False

    def _fetch(self, target_url, referer="", attempts=2):
        if not target_url:
            return {
                "code": 0,
                "text": "",
                "bytes": b"",
                "err": "",
                ('final_'+'url'): ""
            }
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        headers = {
            ("User-A"+"gent"): self._ua,
            "Referer": referer if referer else (self.siteUrl + "/zh"),
            "Origin": self.siteUrl,
            "Accept": ("appli"+"cation/json, text/plain, */*"),
            ("A"+"ccept-Language"): ('zh-CN'+',zh;q=0.9,en;q=0.8'),
            ("A"+"ccept-Encoding"): ('gzip, '+'deflate'),
            ('Co'+'nnection'): ("kee"+"p-alive")
        }
        last_err = ""
        attempts = max(1, _to_int(attempts, 2))
        for attempt in range(attempts):
            url = target_url
            if attempt >= 2 and "://getav.me/" in url:
                url = url.replace("://getav.me/", "://www.getav.me/", 1)
            try:
                resp = self.net.req(
                    url,
                    {
                        "headers": headers,
                        "timeout": TIMEOUT_MS if attempt == 0 else 10000,
                        "cookie": True,
                        "buffer": 3
                    }
                )
            except Exception as e:
                last_err = str(e)
                if attempt + 1 < attempts:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    ("final"+"_url"): target_url
                }
            if resp.get("error"):
                last_err = str(resp.get("error"))
                if attempt + 1 < attempts:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    ('final_'+'url'): target_url
                }
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            if not 200 <= code < 300:
                # 403/429/451=CF挡, 503/52x=CF/源站故障 (2026-12-30
                # 实测 getav.me 大量520+403), 都重试, 不能一次失败就空
                if code in (403, 429, 451, 503, 520, 521, 522, 523,
                            524, 525, 526) and attempt + 1 < attempts:
                    last_err = "HTTP %s" % code
                    continue
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("latin1", errors="ignore")
                return {
                    "code": code,
                    "text": text,
                    "bytes": b"",
                    "err": "HTTP %s" % code,
                    ("final_ur"+"l"): target_url
                }
            headers_out = resp.get("headers") or {}
            enc = ""
            if isinstance(headers_out, dict):
                enc = headers_out.get(("C"+"ontent-Encoding"), "") or ""
                if isinstance(enc, list):
                    if enc:
                        enc = enc[0]
                    else:
                        enc = ""
            if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("latin1", errors="ignore")
            if ("Just a moment" in text or "Attention Required" in text
                    or "challenges.cloudflare.com" in text
                    or "cf-challenge" in text):
                last_err = "Cloudflare 验证未通过 (HTTP %s 挑战页)" % code
                if attempt + 1 < attempts:
                    continue
                return {
                    "code": 403,
                    "text": text,
                    "bytes": b"",
                    "err": last_err,
                    ('f'+'inal_url'): target_url
                }
            return {
                "code": code,
                "text": text,
                "bytes": raw,
                "err": "",
                ('f'+'inal_url'): target_url
            }
        return {
            "code": -1,
            "text": "",
            "bytes": b"",
            "err": last_err,
            ('fi'+'nal_url'): target_url
        }

    def _api_json(self, path, attempts=2):
        res = self._fetch(path, attempts=attempts)
        self._last_code = _to_int(res.get("code"), 0)
        if res.get("err"):
            msg = res.get("err")
            try:
                err_data = json.loads(res.get("text", ""))
                if isinstance(err_data, dict):
                    api_msg = err_data.get("message", "")
                    if api_msg:
                        msg = api_msg
            except Exception:
                pass
            self._last_err = str(msg)
            raise RuntimeError(msg)
        try:
            parsed = json.loads(res.get("text", ""))
        except Exception:
            msg = "接口返回非 JSON (HTTP %s, %s 字节)" % (
                self._last_code, len(res.get("text", "") or ""))
            self._last_err = msg
            raise RuntimeError(msg)
        if isinstance(parsed, dict) and parsed.get("success") is False:
            msg = str(parsed.get("message") or "接口返回失败")
            self._last_err = msg
            raise RuntimeError(msg)
        self._last_err = ""
        return parsed

    def _error_item(self, exc=None):
        # 失败必须可见不许静默空; folder+search@ 让 JavDB 展开跳过
        code = self._last_code
        detail = str(exc or self._last_err or "").strip()
        blocked = code in (403, 429, 451, 503, 520, 521, 522, 523,
                           524, 525, 526) or "Cloudflare" in detail \
            or "Chunked" in detail or "Network request failed" in detail \
            or "Connection" in detail
        if blocked:
            name = ("⚠ GetAV 被 Cloudflare/源站挡住 (%s): 换节点后重试, "
                    "getav.me 与 challenges.cloudflare.com 走同一节点, "
                    "不要 DIRECT" % (detail or ("HTTP %s" % code)))
            vid = "search@cf-blocked"
        else:
            name = "⚠ GetAV 接口失败 (%s): 换节点或稍后重试" % (
                detail or "未知错误")
            vid = "search@api-error"
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": _placeholder_url("GetAV 失败", 640, 360, True),
            "vod_remarks": "点此无内容, 处理后重新进入",
            "vod_tag": "folder",
            "style": {"type": "rect", "ratio": 1.78}
        }

    def _empty_item(self):
        return {
            "vod_id": "search@empty",
            "vod_name": "⚠ GetAV 接口返回空 (HTTP 200, 0 条): "
                        "源站异常或该分类暂无内容, 稍后重试",
            "vod_pic": _placeholder_url("GetAV 空", 640, 360, True),
            "vod_remarks": "不是加载中, 接口已返回",
            "vod_tag": "folder",
            "style": {"type": "rect", "ratio": 1.78}
        }

    def _static_url(self, raw):
        if not raw:
            return ""
        url = str(raw).strip()
        if url.startswith("http"):
            return url
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.staticHost + url
        return self.staticHost + "/" + url

    @staticmethod
    def _mime_of(data):
        if not data:
            return ""
        if len(data) >= 12:
            if data[4:8] == b"ftyp":
                if data[8:12] in (b"avif", b"avis"):
                    return ('imag'+'e/avif')
        if data[:3] == b"\xff\xd8\xff":
            return ('image/j'+'peg')
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return ('image/'+'png')
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return ("image/"+"gif")
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return ("image"+"/webp")
        return ""

    def _proxy_pic(self, url):
        if not url:
            return ""
        try:
            return self.proxyUrl(
                {
                    "type": "img",
                    "url": url
                }
            )
        except Exception:
            return ("%"+"s@Referer=%s@User-Agent=%s") % (
                url,
                self.siteUrl + "/",
                urllib.parse.quote(self._ua, safe="")
            )

    def proxy(self, params):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url", "") or "").strip()
        if not url.startswith("http"):
            return [400, ('text/'+'plain'), b"bad url"]
        try:
            resp = self.net.req(
                url,
                {
                    "headers": {
                        ("U"+"ser-Agent"): self._ua,
                        "Referer": self.siteUrl + "/",
                        "Accept": "*/*"
                    },
                    "timeout": TIMEOUT_MS,
                    "cookie": True,
                    "buffer": 3
                }
            )
        except Exception:
            return [502, ('text/p'+'lain'), b"proxy fetch failed"]
        if resp.get("error"):
            return [502, ('te'+'xt/plain'), b"proxy fetch failed"]
        code = resp.get("code", 0)
        if not 200 <= code < 300:
            return [502, ("tex"+"t/plain"), b"proxy upstream error"]
        raw = resp.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 20 * 1_024 * 1024:
            return [502, ('text/p'+'lain'), b"body over 20MiB"]
        mime = self._mime_of(raw)
        if not mime:
            return [404, ("text/pla"+"in"), b"bad image data"]
        return [200, mime, raw]

    def _pagination(self, data_obj):
        pagination = data_obj.get(("p"+"agination")) or {}
        total = pagination.get("total")
        if total is None:
            total = data_obj.get("total")
        total_pages = pagination.get(('t'+'otalPages'))
        if total_pages is None:
            total_pages = data_obj.get(('to'+'talPages'))
        return total, total_pages

    def _page_result(self, cards, pg, page_size, pagecount, total):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        if not cards:
            return {
                "list": [],
                "page": page,
                ('pagecou'+'nt'): 1,
                "limit": page_size,
                "total": 0
            }
        pagecount = _to_int(pagecount, 1)
        if pagecount < 1:
            pagecount = 1
        if total is None:
            total = len(cards)
        else:
            total = _to_int(total, len(cards))
            if total < 0:
                total = len(cards)
        return {
            "list": cards,
            "page": page,
            ('page'+'count'): pagecount,
            "limit": len(cards),
            "total": total
        }

    def _summary(self, title, type_name, vid, rec_names, desc):
        host = self.siteUrl.replace("https://", "").replace("http://", "")
        lines = []
        lines.append("当前主站：" + host)
        lines.append("━" * 28)
        lines.append("━" * 7)
        if desc:
            lines.append(desc)
        else:
            lines.append("片名：" + title)
            if type_name:
                lines.append("分类：" + type_name)
            lines.append("片源：GetAV")
            lines.append("编号：" + str(vid))
            if rec_names:
                lines.append("相关推荐：" + "、".join(rec_names[:6]))
        lines.append("━" * 7)
        return "\n".join(lines)

    def _clean_ep_name(self, name):
        cleaned = _clean_text(name)
        cleaned = cleaned.replace("$", " ")
        cleaned = cleaned.replace("#", " ")
        return cleaned.strip()

    def _movie_card(self, m):
        cid = str(m.get("id", "") or "").strip().lower()
        if not cid or cid.isdigit():
            return None
        title = m.get("title") or cid.upper()
        raw_pic = m.get("localImg") or m.get("img") or ""
        if raw_pic:
            pic = self._proxy_pic(self._static_url(raw_pic))
        else:
            pic = ""
        dur_raw = m.get(('videoLe'+'ngth'))
        if dur_raw is None:
            dur_raw = m.get(('durati'+'onSeconds'))
        dur_str = format_seconds(dur_raw)
        if dur_str:
            remarks = format_remarks("GetAV", dur_str)
        else:
            remarks = "GetAV"
        card = {
            "vod_id": cid,
            "vod_name": title,
            "vod_pic": pic,
            ("vod_re"+"marks"): remarks,
            "style": {
                "type": "rect",
                "ratio": 1.49
            }
        }
        return card

    def homeContent(self, filter):
        classes = [
            {
                ("type_"+"name"): "🔥 最近更新",
                "type_id": ("a"+"pi@@latest")
            },
            {
                ('type_'+'name'): "📈 热门影片",
                "type_id": "api@@hot"
            },
            {
                ("t"+"ype_name"): "✨ 新片上市",
                "type_id": ('api@@n'+'ew-releases')
            },
            {
                ('ty'+'pe_name'): "🔞 无码影片",
                "type_id": ("api"+"@@uncensored")
            },
            {
                ("type_"+"name"): "🈵 有码影片",
                "type_id": ('api@@c'+'ensored')
            },
            {
                ("type_nam"+"e"): "🔤 字幕专区",
                "type_id": ("a"+"pi@@subtitle")
            },
            {
                ('t'+'ype_name'): "💎 4K 超高清",
                "type_id": "api@@4k"
            },
            {
                ('ty'+'pe_name'): "📂 类型大全",
                "type_id": ('folder@'+'@genres')
            },
            {
                ('type'+'_name'): "📂 演员大全",
                "type_id": ('folder@'+'@stars')
            },
            {
                ('type_n'+'ame'): "📂 片商大全",
                "type_id": ("folder"+"@@studios")
            },
            {
                ("type_"+"name"): "📂 番号系列",
                "type_id": ("f"+"older@@codes")
            }
        ]
        result = {
            "class": classes
        }
        if filter:
            video_filters = [
                {
                    "key": "sortBy",
                    "name": "排序",
                    "value": [
                        {
                            "n": "最新",
                            "v": "latest"
                        },
                        {
                            "n": "最热",
                            "v": "popular"
                        },
                        {
                            "n": "评分",
                            "v": "rating"
                        },
                        {
                            "n": "时长",
                            "v": "duration"
                        }
                    ]
                },
                {
                    "key": ('subti'+'tles'),
                    "name": "字幕",
                    "value": [
                        {
                            "n": "全部",
                            "v": ""
                        },
                        {
                            "n": "中文字幕",
                            "v": "true"
                        }
                    ]
                },
                {
                    "key": ("r"+"esolution"),
                    "name": "画质",
                    "value": [
                        {
                            "n": "全部",
                            "v": ""
                        },
                        {
                            "n": "4K超高清",
                            "v": "4k"
                        }
                    ]
                }
            ]
            folder_sort_filters = [
                {
                    "key": "sort",
                    "name": "排序",
                    "value": [
                        {
                            "n": "最热",
                            "v": "popular"
                        },
                        {
                            "n": "名称",
                            "v": "name"
                        },
                        {
                            "n": "数量",
                            "v": "movies"
                        }
                    ]
                }
            ]
            filters = {
                ('api@@l'+'atest'): video_filters,
                "api@@hot": video_filters,
                ('ap'+'i@@new-releases'): video_filters,
                ("api"+"@@uncensored"): video_filters,
                ("api@@"+"censored"): video_filters,
                ('api@@s'+'ubtitle'): video_filters,
                "api@@4k": video_filters,
                ("folder@@"+"genres"): folder_sort_filters,
                ("f"+"older@@studios"): folder_sort_filters,
                ('f'+'older@@codes'): folder_sort_filters,
                ('fo'+'lder@@stars'): [
                    {
                        "key": "gender",
                        "name": "性别",
                        "value": [
                            {
                                "n": "女优",
                                "v": "2"
                            },
                            {
                                "n": "男优",
                                "v": "1"
                            }
                        ]
                    },
                    {
                        "key": "sort",
                        "name": "排序",
                        "value": [
                            {
                                "n": "最热",
                                "v": "popular"
                            },
                            {
                                "n": "最新",
                                "v": "latest"
                            },
                            {
                                "n": "数量",
                                "v": "movies"
                            },
                            {
                                "n": "名称",
                                "v": "name"
                            }
                        ]
                    }
                ]
            }
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        try:
            res = self._api_json(
                ('/api/mo'+'vies?category=latest&sortBy=latest&limit=20&page=1&locale=zh'),
                attempts=3
            )
        except Exception as e:
            return {"list": [self._error_item(e)]}
        movies = (res.get("data") or {}).get("movies") or []
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        if not v_list:
            return {"list": [self._empty_item()]}
        return {"list": v_list}

    def categoryContent(self, tid, pg, filter, extend):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        extend = extend or {}
        tid_text = str(tid or "")
        if tid_text.startswith("folder@@"):
            f_type = tid_text.replace("folder@@", "", 1)
            if f_type == "stars":
                return self._folder_stars(page, extend)
            if f_type == "genres":
                return self._folder_items(page, extend, "genres", "genre")
            if f_type == "studios":
                return self._folder_items(page, extend, "studios", "studio")
            if f_type == "codes":
                return self._folder_items(page, extend, "codes", "code")
            return self._page_result([], page, 40, 1, 0)
        if tid_text.startswith(('subf'+'older@@')):
            return self._subfolder(page, tid_text)
        return self._category_movies(page, tid_text, extend)

    def _folder_stars(self, page, extend):
        gender = str(extend.get("gender", "2") or "")
        sort_type = str(extend.get("sort", "popular") or "popular")
        params = {
            "page": str(page),
            "limit": "24",
            "sort": sort_type,
            "locale": "zh"
        }
        if gender:
            params["gender"] = gender
        path = ('/api/st'+'ars?') + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path, attempts=3)
        except Exception as e:
            return self._page_result([self._error_item(e)], page, 24, 1, 1)
        data_obj = res.get("data") or {}
        stars = data_obj.get("stars") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for s in stars:
            s_id = str(s.get("id", "") or "").strip()
            base_name = (
                s.get("name")
                or s.get(('origin'+'alName'))
                or s.get("nameJp")
                or ""
            )
            if not base_name:
                continue
            count = s.get(("movieC"+"ount")) or s.get(("movie"+"_count")) or ""
            if count:
                display_name = base_name + " (" + str(count) + "部)"
                remarks = "GetAV · " + str(count) + "部"
            else:
                display_name = base_name
                remarks = "GetAV"
            raw_avatar = (
                s.get(("l"+"ocalAvatar"))
                or s.get("avatar")
                or s.get("localImg")
                or s.get("img")
                or ""
            )
            if raw_avatar:
                avatar = self._proxy_pic(self._static_url(raw_avatar))
            else:
                avatar = _placeholder_url(base_name, 300, 300, False)
            sub_id = (
                ('subfo'+'lder@@star@@')
                + s_id
                + ("@"+"@sortBy=popular@@subtitles=@@resolution=@@name=")
                + urllib.parse.quote(base_name)
            )
            v_list.append(
                {
                    "vod_id": sub_id,
                    "vod_name": display_name,
                    "vod_pic": avatar,
                    ('vod_re'+'marks'): remarks,
                    "vod_tag": "folder",
                    "style": {
                        "type": "oval",
                        "ratio": 1.0
                    }
                }
            )
        if not v_list and page == 1:
            v_list = [self._empty_item()]
        return self._page_result(v_list, page, 24, total_pages, total)

    def _folder_items(self, page, extend, kind, sub_type):
        sort_type = str(extend.get("sort", "popular") or "popular")
        params = {
            "page": str(page),
            "limit": "100",
            "sort": sort_type,
            "locale": "zh-CN"
        }
        path = "/api/" + kind + "?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path, attempts=3)
        except Exception as e:
            return self._page_result([self._error_item(e)], page, 100, 1, 1)
        data_obj = res.get("data") or {}
        items = data_obj.get(kind) or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for item in items:
            if kind == "codes":
                code = str(
                    item.get("code") or item.get("name", "")
                ).strip().upper()
                item_id = code
                name = code
            else:
                item_id = str(item.get("id", "") or "")
                name = (
                    item.get("name")
                    or item.get(('or'+'iginalName'), "")
                    or ""
                )
            if not name:
                continue
            count = item.get(("mov"+"ieCount")) or item.get(("movie"+"_count")) or ""
            if count:
                remarks = "GetAV · " + str(count) + "部"
            else:
                remarks = "GetAV"
            sub_id = (
                ('subfol'+'der@@')
                + sub_type
                + "@@"
                + item_id
                + ("@@sortBy"+"=latest@@subtitles=@@resolution=@@name=")
                + urllib.parse.quote(name)
            )
            v_list.append(
                {
                    "vod_id": sub_id,
                    "vod_name": name,
                    "vod_pic": _placeholder_url(name, 640, 360, False),
                    ("v"+"od_remarks"): remarks,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.78
                    }
                }
            )
        if not v_list and page == 1:
            v_list = [self._empty_item()]
        return self._page_result(v_list, page, 100, total_pages, total)

    def _subfolder(self, page, tid_text):
        parts = tid_text.split("@@")
        if len(parts) < 3:
            return self._page_result([], page, 40, 1, 0)
        sub_type = parts[1]
        target_id = parts[2]
        p_dict = {
            "sortBy": "popular" if sub_type == "star" else "latest",
            ('s'+'ubtitles'): "",
            ('re'+'solution'): "",
            "name": target_id
        }
        for p in parts[3:]:
            if "=" in p:
                key, value = p.split("=", 1)
                p_dict[key] = urllib.parse.unquote(value)
        curr_sort = p_dict.get("sortBy", "latest")
        curr_sub = p_dict.get(('subtitl'+'es'), "")
        curr_res = p_dict.get(('reso'+'lution'), "")
        sub_name = p_dict.get("name", target_id)
        if sub_type == "star":
            base_path = ('/api/st'+'ars/') + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "genre":
            base_path = ('/api/g'+'enres/') + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "studio":
            base_path = ("/api/s"+"tudios/") + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "code":
            base_path = ("/api/"+"codes/") + urllib.parse.quote(
                target_id,
                safe=""
            )
        else:
            return self._page_result([], page, 40, 1, 0)
        params = {
            "page": str(page),
            "limit": "40",
            "sortBy": curr_sort,
            "locale": "zh"
        }
        if curr_sub == "true":
            params["sub"] = "1"
        if curr_res == "4k":
            params["4k"] = "1"
        path = base_path + "?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path, attempts=3)
        except Exception as e:
            return self._page_result([self._error_item(e)], page, 40, 1, 1)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        if page == 1:
            sort_next_map = {
                "popular": ("latest", "最热", "最新"),
                "latest": ("duration", "最新", "时长"),
                "duration": ("popular", "时长", "最热")
            }
            next_sort, cur_s_n, next_s_n = sort_next_map.get(
                curr_sort,
                ("popular", curr_sort, "最热")
            )
            sort_tid = (
                ("s"+"ubfolder@@")
                + sub_type
                + "@@"
                + target_id
                + ('@@sor'+'tBy=')
                + next_sort
                + ("@"+"@subtitles=")
                + curr_sub
                + ('@@reso'+'lution=')
                + curr_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": sort_tid,
                    "vod_name": "🔀 排序: " + cur_s_n + " (点击切换)",
                    "vod_pic": _placeholder_url(
                        "排序:" + cur_s_n,
                        640,
                        430,
                        True
                    ),
                    ('vo'+'d_remarks'): "切至 " + next_s_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
            next_sub = "" if curr_sub == "true" else "true"
            cur_sub_n = "中文字幕" if curr_sub == "true" else "全部版本"
            next_sub_n = "全部版本" if curr_sub == "true" else "中文字幕"
            sub_tid = (
                ("sub"+"folder@@")
                + sub_type
                + "@@"
                + target_id
                + ("@@sor"+"tBy=")
                + curr_sort
                + ('@@subt'+'itles=')
                + next_sub
                + ("@@resolu"+"tion=")
                + curr_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": sub_tid,
                    "vod_name": "🔤 字幕: " + cur_sub_n,
                    "vod_pic": _placeholder_url(cur_sub_n, 640, 430, True),
                    ("v"+"od_remarks"): "切至 " + next_sub_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
            next_res = "" if curr_res == "4k" else "4k"
            cur_res_n = "4K超清" if curr_res == "4k" else "全部画质"
            next_res_n = "全部画质" if curr_res == "4k" else "4K超清"
            res_tid = (
                ('s'+'ubfolder@@')
                + sub_type
                + "@@"
                + target_id
                + ('@@'+'sortBy=')
                + curr_sort
                + ('@@subti'+'tles=')
                + curr_sub
                + ('@@re'+'solution=')
                + next_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": res_tid,
                    "vod_name": "💎 画质: " + cur_res_n,
                    "vod_pic": _placeholder_url(cur_res_n, 640, 430, True),
                    ('vod_rem'+'arks'): "切至 " + next_res_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        if not movies:
            total = 0
            total_pages = 1
            if page == 1:
                v_list.append(self._empty_item())
        return self._page_result(v_list, page, 40, total_pages, total)

    def _category_movies(self, page, tid_text, extend):
        if tid_text.startswith("api@@"):
            cat = tid_text.replace("api@@", "", 1)
        else:
            cat = "latest"
        sort_val = str(extend.get("sortBy", "latest") or "latest")
        params = {
            "category": cat,
            "sortBy": sort_val,
            "limit": "40",
            "page": str(page),
            "locale": "zh"
        }
        if extend.get(('subtit'+'les')) == "true":
            params["sub"] = "1"
        if extend.get(("resolu"+"tion")) == "4k":
            params["4k"] = "1"
        path = ("/api/"+"movies?") + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path, attempts=3)
        except Exception as e:
            return self._page_result([self._error_item(e)], page, 40, 1, 1)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        if not v_list and page == 1:
            v_list = [self._empty_item()]
        return self._page_result(v_list, page, 40, total_pages, total)

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, (list, tuple)):
            id_list = list(ids)
        else:
            id_list = [str(ids)]
        if len(id_list) == 1:
            single = str(id_list[0] or "")
            if single.startswith(("s"+"ubfolder@@")):
                return self.categoryContent(single, 1, None, None)
        responses = []
        for video_id in id_list:
            responses.append(self._detail(video_id))
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg", "详情解析失败")
                }
        merged = []
        for response in responses:
            merged.extend(response.get("list") or [])
        result = dict(responses[0])
        result["list"] = merged
        return result

    def _detail(self, video_id):
        code = str(video_id or "").strip().lower()
        if not code:
            return {"list": [], "msg": "缺少影片 ID"}
        try:
            res = self._api_json(
                ('/api/'+'movies/') + urllib.parse.quote(code, safe="")
            )
        except Exception as e:
            msg = str(e) or "详情解析失败"
            if self._last_code in (403, 429, 451, 503, 520, 521, 522,
                                   523, 524, 525, 526):
                msg += (": GetAV 被 Cloudflare/源站挡住, 换节点后重试, "
                        "getav.me 与 challenges.cloudflare.com "
                        "走同一节点, 不要 DIRECT")
            return {"list": [], "msg": msg}
        data = res.get("data") or {}
        if not data or not data.get("id"):
            return {"list": [], "msg": "影片不存在或已下架"}
        title = _clean_text(data.get("title")) or code.upper()
        raw_pic = data.get("localImg") or data.get("img") or ""
        if raw_pic:
            pic = self._proxy_pic(self._static_url(raw_pic))
            bg = self._static_url(raw_pic)
        else:
            pic = ""
            bg = ""
        stars = data.get("stars") or []
        actor_names = []
        for star in stars:
            star_name = _clean_text(star.get("name"))
            if star_name:
                actor_names.append(star_name)
        if actor_names:
            actor_str = ", ".join(actor_names) + " " + self.brandActor
        else:
            actor_str = self.brandActor
        genres = data.get("genres") or []
        genre_names = []
        for genre in genres:
            genre_name = _clean_text(genre.get("name"))
            if genre_name:
                genre_names.append(genre_name)
        if genre_names:
            type_str = " / ".join(genre_names)
        else:
            type_str = "情色"
        dur_raw = data.get(("v"+"ideoLength"))
        if dur_raw is None:
            dur_raw = data.get(('durati'+'onSeconds'))
        dur_str = format_seconds(dur_raw)
        if dur_str:
            remarks = format_remarks("GetAV", dur_str)
        else:
            remarks = "GetAV"
        desc = _clean_text(data.get(('de'+'scription')) or data.get("plot") or "")
        related = data.get(("rel"+"atedMovies")) or []
        rec_names = []
        for rec in related:
            rec_title = _clean_text(rec.get("title"))
            if rec_title:
                rec_names.append(rec_title)

        def _ver_key(s_type):
            t = str(s_type or "").lower()
            if "ltx" in t:
                cls = 3
            elif t.startswith("uc") or "uncensored" in t or "_u_" in t:
                cls = 2
            else:
                cls = 1
            if "4k" in t:
                q = 5
            elif "1080" in t:
                q = 4
            elif "720" in t:
                q = 3
            elif "480" in t:
                q = 2
            elif "240" in t:
                q = 1
            else:
                q = 0
            return cls, q

        def _ver_label(s_type):
            t = str(s_type or "").strip()
            low = t.lower()
            cls, q = _ver_key(t)
            qname = {5: "4K", 4: "1080P", 3: "720P", 2: "480P", 1: "240P"}.get(q, "")
            if cls == 3:
                return ("LTX·%s %s" % (qname, t)).strip()
            if cls == 2:
                return ("破解·%s %s" % (qname, t)).strip()
            base = {"raw_1080p": "正片 1080P", "raw_720p": "高清 720P",
                    "raw_480p": "标清 480P", "raw_240p": "流畅 240P",
                    "raw_4k": "正片 4K"}.get(low)
            return base or (t or "默认线路")

        video_sources = data.get(("videoSou"+"rces")) or []
        ranked = []
        for vs in video_sources:
            s_url = vs.get("url", "")
            if not s_url:
                continue
            s_type = str(vs.get("type", "") or "")
            cls, q = _ver_key(s_type)
            try:
                prio = int(vs.get("priority", 0) or 0)
            except Exception:
                prio = 0
            ranked.append((cls, q, prio, s_type, s_url))
        ranked.sort(reverse=True)
        episodes = []
        for cls, q, prio, s_type, s_url in ranked:
            episodes.append(
                self._clean_ep_name(_ver_label(s_type)) + "$" + s_url
            )
        if not episodes:
            if data.get(("l"+"ocalM3u8Path4k")):
                episodes.append(
                    "超清 4K$"
                    + self._static_url(data.get(('l'+'ocalM3u8Path4k')))
                )
            if data.get(('lo'+'calM3u8Path')):
                episodes.append(
                    "高清 1080P$"
                    + self._static_url(data.get(('localM3'+'u8Path')))
                )
            if data.get(('loca'+'lM3u8PathUc')):
                episodes.append(
                    "破解·无码专线 uc$"
                    + self._static_url(data.get(('localM3'+'u8PathUc')))
                )
        preview = data.get(('previe'+'wVideoUrl'))
        if preview and episodes:
            episodes.append(
                "精彩预告$" + self._static_url(preview)
            )
        if not episodes:
            return {"list": [], "msg": "该影片暂无可用线路"}
        content = self._summary(
            title,
            type_str,
            code.upper(),
            rec_names,
            desc
        )
        escaped = content.replace("&", "&amp;")
        escaped = escaped.replace("<", "&lt;")
        escaped = escaped.replace(">", "&gt;")
        vod = {
            "vod_id": code,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": bg,
            ("vod_b"+"ackground"): bg,
            ("v"+"od_banner"): bg,
            ('type_'+'name'): type_str,
            "vod_year": str(data.get("date", "") or "")[:4],
            "vod_area": "日本",
            ("v"+"od_remarks"): remarks,
            ('vod_ac'+'tor'): actor_str,
            ('vo'+'d_director'): self.brandDirector,
            ("vod"+"_content"): escaped,
            "vod_play_from": "GetAV",
            "vod_play_url": "#".join(episodes)
        }
        return {"list": [vod]}

    def _direct_play(self, url, headers):
        if not url:
            return {"parse": 0, "msg": "无播放地址"}
        result = {
            "parse": 0,
            "url": url,
            "header": headers
        }
        path = urllib.parse.urlparse(url).path.lower()
        if not path.endswith((".m3u8", ".mp4", ".mpd")):
            sep = "&" if "?" in url else "?"
            result["url"] = url + sep + "format=.m3u8"
        return result

    def _resolve_movie_play(self, movie_id, headers):
        detail = self._detail(movie_id)
        if not detail.get("list"):
            return {
                "parse": 0,
                "msg": detail.get("msg", "影片解析失败")
            }
        vod = detail["list"][0]
        play_url = vod.get("vod_play_url", "")
        if not play_url:
            return {"parse": 0, "msg": "该影片暂无可用线路"}
        first = play_url.split("#", 1)[0]
        if "$" in first:
            direct = first.split("$", 1)[1]
        else:
            direct = first
        return self._direct_play(direct, headers)

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/zh",
            "Origin": self.siteUrl
        }
        if not raw:
            return {"parse": 0, "msg": "无播放地址"}
        if "@@@" in raw:
            head = raw.split("@@@", 1)[0].strip()
            movie_id = _movie_id_from_url(head)
            if not movie_id:
                return {"parse": 0, "msg": "无播放地址"}
            return self._resolve_movie_play(movie_id, headers)
        if raw.startswith("http"):
            return self._direct_play(raw, headers)
        return self._resolve_movie_play(raw.lower(), headers)

    def searchContent(self, key, quick, pg="1"):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        params = {
            "q": str(key or "").strip(),
            "sortBy": "latest",
            "limit": "40",
            "page": str(page),
            "locale": "zh"
        }
        path = "/api/search?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path, attempts=2)
        except Exception as e:
            return self._page_result([self._error_item(e)], page, 40, 1, 1)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        return self._page_result(v_list, page, 40, total_pages, total)

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def destroy(self):
        self.options = {}
        return None

# --- System Signature ---
