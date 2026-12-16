# AV0118 FongMi 爬虫 v1.0.0（Rocky，2026-12-15）
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
import json
import re
from urllib.parse import quote

TIMEOUT_MS = 8000
PAGE_SIZE = 20
DEFAULT_HOST = "https://www.av01.media"
GEO_URL = "https://files.iw01.xyz/edge/geo.js?json"
CDN_HOST = "https://rental168.streamcdn.net"
COVER_HOST = "https://static.av01.tv"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
BRAND_ACTOR = "🦋 TG群: @tvshare23"
BRAND_DIRECTOR = "🦋 蝴蝶影视"
LINE_NAME = "蝴蝶专线"
RELATED_NAME = "相关推荐"
BANNED = ("导演", "已为您解析汇聚")
MINOR_WORDS = (
    "ロリ",
    "萝莉",
    "未成年",
    "学生",
    "制服",
    "スクール",
    "女子校生",
    "JK",
    "少女",
    "幼",
)
CATEGORIES = [
    ("latest", "最新"),
    ("hottest", "热门"),
    ("subtitles", "中文字幕"),
    ("actress", "女优专区"),
    ("tag", "标签专区"),
    ("maker", "片商专区"),
]
ENTITY_KINDS = {
    "actress": ("actresses", "选择女优"),
    "tag": ("tags", "选择标签"),
    "maker": ("makers", "选择片商"),
}

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class _ApiError(Exception):
    def __init__(self, status, message):
        Exception.__init__(self, message)
        self.status = status


def _fold(value):
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _banned(text):
    for word in BANNED:
        if word in text:
            return True
    if "━" in text:
        return True
    return False


def _has_minor_word(text):
    value = str(text or "")
    for word in MINOR_WORDS:
        if word in value:
            return True
    return False


def _cn_name(translations, fallback):
    if isinstance(translations, dict) and translations.get("cn"):
        return _fold(translations.get("cn"))
    return _fold(fallback)


def _fmt_duration(seconds):
    try:
        total = int(seconds)
    except Exception:
        return ""
    if total <= 0:
        return ""
    hours = total // 3600
    minutes = (total % 3600) // 60
    rest = total % 60
    if hours > 0:
        return "%d:%02d:%02d" % (hours, minutes, rest)
    return "%d:%02d" % (minutes, rest)


def _sanitize_ep_name(name):
    text = _fold(name)
    text = text.replace("$", "")
    text = text.replace("#", "")
    return text


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = DEFAULT_HOST

    def init(self, extend=""):
        self.siteUrl = DEFAULT_HOST
        data = {}
        if isinstance(extend, dict):
            data = extend
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("{"):
                try:
                    parsed = json.loads(text)
                except Exception:
                    parsed = {}
                if isinstance(parsed, dict):
                    data = parsed
            elif text.startswith("http"):
                data = {"host": text}
        host = str(data.get("host") or "").strip()
        if host.startswith("http"):
            self.siteUrl = host.rstrip("/")
        return None

    def isVideoFormat(self, url):
        path = str(url or "").lower().split("?")[0]
        return path.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".mpd"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def _headers(self):
        return {
            "User-Agent": UA,
            "Referer": self.siteUrl + "/cn",
        }

    def _request(self, url, post_body=None, buffer=0):
        headers = self._headers()
        options = {
            "headers": headers,
            "timeout": TIMEOUT_MS,
            "buffer": buffer,
        }
        if post_body is not None:
            options["method"] = "POST"
            options["postType"] = "json"
            options["data"] = post_body
        response = self.net.req(url, options)
        if not isinstance(response, dict):
            raise RuntimeError("AV01 接口异常")
        if response.get("error"):
            raise RuntimeError(str(response.get("error")))
        return response

    def _api(self, path, post_body=None):
        url = self.siteUrl + "/api/v1/" + path
        response = self._request(url, post_body=post_body)
        code = response.get("code") or 0
        content = response.get("content")
        if isinstance(content, bytes):
            content = content.decode("utf-8", "replace")
        try:
            body = json.loads(content)
        except Exception:
            raise _ApiError(code, "AV01 接口异常（HTTP %s）" % code)
        if not isinstance(body, dict):
            raise _ApiError(code, "AV01 接口异常（HTTP %s）" % code)
        if code >= 400:
            detail = _fold(body.get("error"))
            message = "AV01 接口错误（HTTP %s）" % code
            if detail:
                message += "：" + detail
            raise _ApiError(code, message)
        return body

    def _fetch_geo(self):
        response = self._request(GEO_URL)
        code = response.get("code") or 0
        content = response.get("content")
        if isinstance(content, bytes):
            content = content.decode("utf-8", "replace")
        try:
            geo = json.loads(content)
        except Exception:
            geo = None
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
        if not isinstance(geo, dict):
            raise RuntimeError("AV01 区域令牌获取失败（HTTP %s）" % code)
        if not geo.get("token_v2") or not geo.get("access_token"):
            raise RuntimeError("AV01 区域令牌获取失败（HTTP %s）" % code)
        return geo

    def _geo(self):
        return self.net.cached(
            "av01_geo",
            {"ttl": 600000, "stale": False},
            lambda: self._fetch_geo(),
        )

    def _poster_direct_url(self, video_id, geo):
        return (
            COVER_HOST
            + "/media/videos/tmb/"
            + str(video_id)
            + "/1.jpg/format=webp/wlv=800?access_token="
            + quote(str(geo.get("access_token") or ""), safe="")
        )

    def _poster_url(self, video_id):
        try:
            return self.proxyUrl({"type": "img", "id": str(video_id)})
        except Exception:
            return ""

    def _remarks(self, row):
        meta = ""
        dvd_id = _fold(row.get("dvd_id"))
        if dvd_id:
            meta = dvd_id
        duration = _fmt_duration(row.get("duration"))
        if duration:
            meta = (meta + " | " + duration) if meta else duration
        if row.get("forced_flow") == 3:
            meta = (meta + " | 暂不支持播放") if meta else "暂不支持播放"
        if meta:
            return "蝴蝶影视 | " + meta
        return "蝴蝶影视"

    def _title_of(self, row):
        title = _cn_name(row.get("title_translations"), row.get("title"))
        if title:
            return title
        dvd_id = _fold(row.get("dvd_id"))
        if dvd_id:
            return dvd_id
        return str(row.get("id") or "")

    def _card(self, row):
        video_id = str(row.get("id"))
        card = {
            "vod_id": video_id,
            "vod_name": self._title_of(row),
            "vod_pic": "",
            "vod_remarks": self._remarks(row),
            "style": {"type": "rect", "ratio": 1.78},
        }
        if row.get("cover") is not False:
            card["vod_pic"] = self._poster_url(video_id)
        return card

    def _rows_to_cards(self, rows):
        playable = []
        restricted = []
        if not isinstance(rows, list):
            rows = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("id") is None or str(row.get("id")) == "":
                continue
            if row.get("forced_flow") == 3:
                restricted.append(self._card(row))
            else:
                playable.append(self._card(row))
        return playable + restricted

    def _page_result(self, body, page):
        cards = self._rows_to_cards(body.get("videos"))
        pagination = body.get("pagination")
        if not isinstance(pagination, dict):
            pagination = {}
        try:
            total = int(pagination.get("total") or 0)
        except Exception:
            total = 0
        try:
            pagecount = int(pagination.get("totalPages") or 0)
        except Exception:
            pagecount = 0
        if not cards:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        if pagecount < page:
            pagecount = page
        return {
            "list": cards,
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total,
        }

    def _list_videos(self, path, page):
        body = self._api(path)
        return self._page_result(body, page)

    def _entity_options(self, kind):
        def loader():
            body = self._api(kind + "/by-video-count?page=1&limit=50")
            options = [{"n": "全部", "v": ""}]
            rows = body.get(kind)
            if not isinstance(rows, list):
                rows = []
            for row in rows:
                if not isinstance(row, dict) or row.get("id") is None:
                    continue
                name = _cn_name(row.get("name_translations"), row.get("name"))
                if not name:
                    continue
                if _has_minor_word(name) or _has_minor_word(row.get("name")):
                    continue
                options.append({"n": name, "v": str(row.get("id"))})
            return options

        return self.net.cached(
            "av01_options_" + kind,
            {"ttl": 86400000, "stale": False},
            loader,
        )

    def homeContent(self, filter):
        classes = []
        for type_id, type_name in CATEGORIES:
            classes.append({
                "type_id": type_id,
                "type_name": type_name,
            })
        result = {"class": classes}
        if filter:
            filters = {}
            for type_id, kind_and_label in ENTITY_KINDS.items():
                kind = kind_and_label[0]
                label = kind_and_label[1]
                try:
                    options = self._entity_options(kind)
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
                except Exception:
                    options = [{"n": "全部", "v": ""}]
                filters[type_id] = [{
                    "key": "slug",
                    "name": label,
                    "init": "",
                    "value": options,
                }]
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        body = self._api("videos/types/latest?page=1&limit=" + str(PAGE_SIZE))
        return {"list": self._rows_to_cards(body.get("videos"))}

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        return page if page >= 1 else 1

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        extend = extend if isinstance(extend, dict) else {}
        slug = str(extend.get("slug") or "").strip()
        category_id = str(tid or "latest").strip()
        suffix = "?page=" + str(page) + "&limit=" + str(PAGE_SIZE)
        if category_id == "hottest":
            return self._list_videos("videos/types/hottest" + suffix, page)
        if category_id == "subtitles":
            path = "videos/types/subtitles?lang=cn"
            path += "&page=" + str(page) + "&limit=" + str(PAGE_SIZE)
            return self._list_videos(path, page)
        if category_id in ENTITY_KINDS:
            kind = ENTITY_KINDS[category_id][0]
            singular = {
                "actresses": "actress",
                "tags": "tag",
                "makers": "maker",
            }[kind]
            if slug:
                path = "videos/" + singular + "/" + quote(slug, safe="")
                return self._list_videos(path + suffix, page)
            if category_id == "tag":
                return self._list_videos("videos/types/hottest" + suffix, page)
            return self._list_videos("videos/types/latest" + suffix, page)
        return self._list_videos("videos/types/latest" + suffix, page)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        keyword = _fold(key)
        if not keyword:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        body = self._api(
            "videos/search?lang=cn",
            post_body={
                "query": keyword,
                "pagination": {"page": page, "limit": PAGE_SIZE},
            },
        )
        return self._page_result(body, page)

    def _brand_content(self, fields):
        rule = ""
        for _index in range(28):
            rule += "━"
        lines = [
            "🦋 蝴蝶影视交流群: @tvshare23",
            "当前主站: " + self.siteUrl,
            rule,
        ]
        elems = []
        for field in fields:
            folded = _fold(field)
            if folded and not _banned(folded):
                elems.append(folded)
        body = ""
        while elems:
            joined = " · ".join(elems)
            if not _banned(joined):
                body = joined
                break
            elems.pop()
        if body:
            lines.append(body)
        return "\n".join(lines)

    def _genres_of(self, row, limit):
        genres = []
        tags = row.get("tags")
        if not isinstance(tags, list):
            tags = []
        for tag in tags:
            if len(genres) >= limit:
                break
            if not isinstance(tag, dict):
                continue
            name = _cn_name(tag.get("name_translations"), tag.get("name"))
            if not name:
                continue
            if _has_minor_word(name) or _has_minor_word(tag.get("name")):
                continue
            genres.append(name)
        return genres

    def _detail(self, video_id):
        video_id = str(video_id or "").strip()
        if not re.match(r"^\d+$", video_id):
            raise _ApiError(404, "未找到该影片")
        row = self._api("videos/" + video_id + "?lang=cn")
        if not isinstance(row, dict) or row.get("id") is None:
            raise _ApiError(404, "未找到该影片")
        title = self._title_of(row)
        genres = self._genres_of(row, 8)
        description = _cn_name(
            row.get("description_translations"),
            row.get("description"),
        )
        fields = []
        if description:
            fields.append(description)
        else:
            fields.append(title)
            if genres:
                fields.append("、".join(genres))
            maker = _cn_name(row.get("maker_translations"), row.get("maker"))
            if maker:
                fields.append(maker)
            if row.get("dvd_id"):
                fields.append(str(row.get("dvd_id")))
        flow = row.get("forced_flow") or 0
        play_from = [LINE_NAME]
        play_url = ["正片$" + video_id + "@" + str(flow)]
        try:
            similar = self._api(
                "videos/" + video_id + "/similars?page=1&limit=20"
            )
        except _ApiError:
            similar = {}
        similar_rows = similar.get("videos")
        if not isinstance(similar_rows, list):
            similar_rows = []
        episodes = []
        related_names = []
        for similar_row in similar_rows:
            if not isinstance(similar_row, dict):
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
                continue
            if similar_row.get("id") is None:
                continue
            similar_id = str(similar_row.get("id"))
            if similar_id == video_id:
                continue
            similar_title = self._title_of(similar_row)
            ep_name = _sanitize_ep_name(similar_title) or similar_id
            if similar_row.get("forced_flow") == 3:
                ep_name += "（暂不支持播放）"
            similar_flow = similar_row.get("forced_flow") or 0
            episodes.append(ep_name + "$" + similar_id + "@" + str(similar_flow))
            if len(related_names) < 6:
                related_names.append(similar_title)
        if episodes:
            play_from.append(RELATED_NAME)
            play_url.append("#".join(episodes))
            if not description and related_names:
                fields.append("相关推荐：" + "、".join(related_names))
        actresses = row.get("actresses")
        if not isinstance(actresses, list):
            actresses = []
        actor_names = []
        for actress in actresses:
            if not isinstance(actress, dict):
                continue
            name = _cn_name(
                actress.get("name_translations"),
                actress.get("name"),
            )
            if name:
                actor_names.append(name)
        if actor_names:
            actor = " ".join(actor_names) + " " + BRAND_ACTOR
        else:
            actor = BRAND_ACTOR
        geo = self._geo()
        direct_pic = self._poster_direct_url(video_id, geo)
        vod = {
            "vod_id": video_id,
            "vod_name": title,
            "vod_pic": self._poster_url(video_id),
            "vod_bg": direct_pic,
            "vod_background": direct_pic,
            "vod_banner": direct_pic,
            "vod_actor": actor,
            "vod_director": BRAND_DIRECTOR,
            "vod_remarks": self._remarks(row),
            "vod_content": self._brand_content(fields),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
            "style": {"type": "rect", "ratio": 1.78},
        }
        if genres:
            vod["type_name"] = "、".join(genres)
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        items = []
        try:
            for video_id in ids:
                response = self._detail(video_id)
                items.extend(response.get("list") or [])
        except Exception as error:
            if len(ids) > 1:
                message = _fold(error) or "详情获取失败"
                return {"list": [], "msg": message}
            if isinstance(error, _ApiError) and error.status == 404:
                return {"list": []}
            raise
        return {"list": items}

    def playerContent(self, flag, id, vipFlags):
        value = str(id or "").strip()
        parts = value.split("@")
        video_id = parts[0] if parts else ""
        flow = parts[1] if len(parts) > 1 else ""
        if not re.match(r"^\d+$", video_id):
            return {"parse": 0, "url": "", "msg": "AV01 播放参数无效"}
        if flow == "3":
            return {
                "parse": 0,
                "url": "",
                "msg": "该影片为站方受限流，暂不支持播放",
            }
        geo = self._geo()
        query = (
            "token_v2=" + quote(str(geo.get("token_v2") or ""), safe="")
            + "&expires=" + quote(str(geo.get("expires") or ""), safe="")
            + "&ip=" + quote(str(geo.get("ip") or ""), safe="")
            + "&comp=true"
        )
        cdn_url = CDN_HOST + "/api/v1/videos/" + video_id + "/cdn-access?" + query
        cdn_response = self._request(cdn_url)
        cdn_code = cdn_response.get("code") or 0
        cdn_content = cdn_response.get("content")
        if isinstance(cdn_content, bytes):
            cdn_content = cdn_content.decode("utf-8", "replace")
        try:
            cdn = json.loads(cdn_content)
        except Exception:
            cdn = None
        if not isinstance(cdn, dict) or not cdn.get("access_token"):
            if cdn_code == 403:
                return {
                    "parse": 0,
                    "url": "",
                    "msg": "该影片暂不可播放（站方受限）",
                }
            raise RuntimeError("AV01 播放授权失败（HTTP %s）" % cdn_code)
        master_url = (
            self.siteUrl
            + "/api/v1/videos/"
            + video_id
            + "/manifest/master.m3u8"
        )
        master_response = self._request(master_url)
        master_code = master_response.get("code") or 0
        master = master_response.get("content")
        if isinstance(master, bytes):
            master = master.decode("utf-8", "replace")
        if not isinstance(master, str) or not master.startswith("#EXTM3U"):
            raise RuntimeError("AV01 播放列表获取失败（HTTP %s）" % master_code)
        variants = []
        pending_height = 0
        for line in master.split("\n"):
            text = _fold(line)
            if text.startswith("#EXT-X-STREAM-INF"):
                match = re.search(r"RESOLUTION=\d+x(\d+)", text)
                pending_height = int(match.group(1)) if match else 0
            elif text and not text.startswith("#"):
                variants.append((pending_height, text.split("?")[0]))
                pending_height = 0
        if not variants:
            raise RuntimeError("AV01 播放列表无可用清晰度")
        variants.sort(key=lambda item: item[0], reverse=True)
        play_url = (
            CDN_HOST
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
            + "/api/v1/videos/"
            + video_id
            + "/manifest/"
            + variants[0][1]
            + "?access_token="
            + quote(str(cdn.get("access_token")), safe="")
            + "&segment_path=hls"
        )
        return {
            "parse": 0,
            "url": play_url,
            "header": {
                "User-Agent": UA,
                "Referer": self.siteUrl + "/",
            },
        }

    def liveContent(self, url=""):
        return ""

    def action(self, action):
        return {"msg": "ok"}

    def proxy(self, params):
        params = params if isinstance(params, dict) else {}
        if str(params.get("type") or "") != "img":
            return [404, "text/plain; charset=utf-8", "not found"]
        video_id = str(params.get("id") or "").strip()
        if not re.match(r"^\d+$", video_id):
            return [404, "text/plain; charset=utf-8", "bad id"]
        try:
            geo = self._geo()
            target = self._poster_direct_url(video_id, geo)
            response = self._request(target, buffer=3)
        except Exception:
            return [502, "text/plain; charset=utf-8", "fetch failed"]
        code = response.get("code") or 0
        body = response.get("content")
        if isinstance(body, str):
            body = body.encode("utf-8")
        if not 200 <= code < 300 or not body:
            return [502, "text/plain; charset=utf-8", "fetch failed"]
        if len(body) > 20 * 1024 * 1024:
            return [502, "text/plain; charset=utf-8", "too large"]
        mime = ""
        if body.startswith(b"RIFF") and body[8:12] == b"WEBP":
            mime = "image/webp"
        elif body.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif body.startswith(b"\x89PNG"):
            mime = "image/png"
        if not mime:
            return [502, "text/plain; charset=utf-8", "not image"]
        return [200, mime, body]

# --- System Signature ---
#‍​​‌‌​​​‌​​‌‌​​‌‌​​‌‌​‌‌‌​​‌‌​‌​​​​‌‌​‌‌​​​‌‌​​​​​​‌‌​​​‌​​‌‌​​​​​​‌‌​​‌‌​​‌‌​​‌‌‍
