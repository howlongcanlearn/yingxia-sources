# -*- coding: utf-8 -*-
#!/usr/bin/env python3
import base64
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

import sys
sys.path.append("..")
try:
    from base.spider import Spider as _BaseSpider
except ImportError:
    class _BaseSpider:
        pass

try:
    from base.p115 import P115 as _P115
except ImportError:
    _P115 = None


BASE_URL = "https://apidd.spthgb.com"
IMAGE_MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)
_SIGNING_SECRET = '71cf27bb3c0bcdf207b64abecddc970098c7421ee7203b9cdae54478478a199e7d5a6e1a57691123c1a931c057842fb73ba3b3c83bcd69c17ccf174081e3d8aa'
_SIGNATURE_NONCE = 'lpw6vgqzsp'
_LOGIN_FIELDS_B85 = {
    "username": "Y;1XTW@T<?HZVCrXKi6=Y%XJOZ2",
    "password": "ad%~MG&3?W",
    "device_uuid": "H#lQuFgY<aEjKYRWi2&0GBhn=FfuePHDWn2VmLNsIWRJ2",
    "device_name": "N;WVyMg",
    "device_model": "Ol59wc5g3CWo~bFZy;1cElM^pHbw",
}


class ProtocolError(Exception):
    pass


class SignatureUnavailable(Exception):
    pass


def _private_text(value):
    return base64.b85decode(value.encode("ascii")).decode("utf-8")


def _diagnostic(message):
    return {
        "list": [
            {
                "vod_id": "diagnostic",
                "vod_name": "JAVDB 配置/协议诊断",
                "vod_pic": "",
                "vod_remarks": message,
            }
        ]
    }


def _image_mime(data, header=""):
    for magic, mime in IMAGE_MAGIC:
        if data.startswith(magic):
            return mime
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return header if header.startswith("image/") else "application/octet-stream"


def _image_complete(data, mime):
    if mime == "image/jpeg":
        return _jpeg_complete(data)
    if mime == "image/png":
        return data.endswith(b"IEND\xaeB`\x82")
    if mime == "image/gif":
        return data.endswith(b";")
    if mime == "image/webp" and len(data) >= 12:
        return int.from_bytes(data[4:8], "little") + 8 == len(data)
    return False


def _jpeg_complete(data):
    if not data.startswith(b"\xff\xd8"):
        return False
    offset = 2
    saw_frame = False
    saw_scan = False
    while offset < len(data):
        if data[offset] != 0xFF:
            return False
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            return False
        marker = data[offset]
        offset += 1
        if marker == 0xD9:
            return saw_frame and saw_scan and offset == len(data)
        if marker == 0xD8 or marker == 0x00:
            return False
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            return False
        segment_length = int.from_bytes(data[offset:offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(data):
            return False
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            saw_frame = True
        offset += segment_length
        if marker != 0xDA:
            continue
        saw_scan = True
        while offset < len(data):
            marker_offset = data.find(b"\xff", offset)
            if marker_offset < 0 or marker_offset + 1 >= len(data):
                return False
            following = data[marker_offset + 1]
            if following == 0x00 or 0xD0 <= following <= 0xD7:
                offset = marker_offset + 2
                continue
            offset = marker_offset
            break
    return False


def decode_image_payload(data):
    if not data:
        raise ProtocolError("empty image payload")
    direct_mime = _image_mime(data)
    direct = data.rstrip(b"\r\n") if direct_mime == "image/jpeg" else data
    if direct_mime.startswith("image/") and _image_complete(direct, direct_mime):
        return direct_mime, direct
    key = data[0]
    decoded = bytes(value ^ key for value in data[1:])
    decoded_mime = _image_mime(decoded)
    if decoded_mime == "image/jpeg":
        decoded = decoded.rstrip(b"\r\n")
    if not decoded_mime.startswith("image/") or not _image_complete(decoded, decoded_mime):
        raise ProtocolError("image transform did not produce a complete recognized image")
    return decoded_mime, decoded


def _response_is_complete(response, body_length):
    content_range = response.headers.get("Content-Range")
    if content_range:
        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
        return bool(match and int(match.group(1)) == 0 and int(match.group(2)) + 1 == int(match.group(3)) == body_length)
    content_length = response.headers.get("Content-Length")
    return response.status == 200 and (content_length is None or int(content_length) == body_length)


def _normalize_infohash(value):
    candidate = (value or "").strip()
    if candidate.lower().startswith("magnet:"):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(candidate).query)
        xt = next(iter(query.get("xt", [])), "")
        candidate = xt.rsplit(":", 1)[-1]
    if not re.fullmatch(r"[0-9a-fA-F]{40}", candidate):
        raise ValueError("magnet infohash must be 40 hexadecimal characters")
    return candidate.lower()


def _magnet_uri(item):
    infohash = _normalize_infohash(item.get("hash") or item.get("url"))
    magnet = "magnet:?xt=urn:btih:" + infohash
    name = str(item.get("name") or "")
    if not name and str(item.get("url") or "").lower().startswith("magnet:"):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(str(item["url"])).query)
        name = next(iter(query.get("dn", [])), "")
    if name:
        if not name.startswith("[javdb.com]"):
            name = "[javdb.com]" + name
        magnet += "&dn=" + name
    return magnet


def _magnet_play_id(item):
    infohash = _normalize_infohash(item.get("hash") or item.get("url"))
    name = str(item.get("name") or "")
    encoded_name = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii").rstrip("=")
    return "jdbm_" + infohash + "_" + encoded_name


def _magnet_from_play_id(value):
    raw = urllib.parse.unquote(str(value))
    match = re.fullmatch(r"jdbm_([0-9a-fA-F]{40})_([A-Za-z0-9_-]*)", raw)
    if not match:
        return _magnet_uri({"url": raw})
    encoded_name = match.group(2)
    padding = "=" * (-len(encoded_name) % 4)
    try:
        name = base64.urlsafe_b64decode(encoded_name + padding).decode("utf-8") if encoded_name else ""
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError("invalid magnet play id") from error
    return _magnet_uri({"hash": match.group(1), "name": name})


def _numeric(item, *names):
    for name in names:
        value = item.get(name)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
    return 0.0


def _magnet_score(item):
    seeders = _numeric(item, "seeders", "seeds", "heat", "popularity")
    name = str(item.get("name") or "").lower()
    cnsub = bool(item.get("cnsub")) or any(marker in name for marker in ("中文字幕", "中字", "中文", "chinese", "chs", "cht"))
    hd = bool(item.get("hd")) or any(marker in name for marker in ("2160p", "4k", "1080p", "高清", "hd"))
    size = _numeric(item, "size")
    reasonable_size = 1 if 500 <= size <= 8000 else 0
    timestamp = 0.0
    created = str(item.get("created_at") or item.get("release_date") or "")
    match = re.match(r"(20\d{2})[-/]?(\d{2})?[-/]?(\d{2})?", created)
    if match:
        timestamp = int(match.group(1)) * 10000 + int(match.group(2) or 0) * 100 + int(match.group(3) or 0)
    return seeders, int(cnsub), int(hd), reasonable_size, timestamp, -abs(size - 2500)


def rank_magnets(items):
    unique = {}
    for raw in items or []:
        item = dict(raw)
        try:
            infohash = _normalize_infohash(item.get("hash") or item.get("url"))
        except ValueError:
            continue
        item["hash"] = infohash
        previous = unique.get(infohash)
        if previous is None or _magnet_score(item) > _magnet_score(previous):
            unique[infohash] = item
    return sorted(unique.values(), key=_magnet_score, reverse=True)


def _magnet_label(item):
    parts = [str(item.get("name") or item["hash"])]
    if item.get("cnsub"):
        parts.append("中文字幕")
    if item.get("hd"):
        parts.append("高清")
    if item.get("size") is not None:
        parts.append(f"{item['size']} MB")
    if item.get("files_count") is not None:
        parts.append(f"{item['files_count']} 文件")
    if item.get("created_at"):
        parts.append(str(item["created_at"]))
    heat = _numeric(item, "seeders", "seeds", "heat", "popularity")
    if heat:
        parts.append(f"热度/做种 {heat:g}")
    return " · ".join(parts)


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

class Spider(_BaseSpider):
    filterable = True

    def __init__(self):
        self._initialized = False
        self._token = ""
        self._timeout = 8
        self._image_proxy = False
        self._ssl_context = None

    def getName(self):
        return "JAVDB Private (Read Only)"

    def init(self, extend=""):
        config = {}
        if isinstance(extend, dict):
            config = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                config = json.loads(extend)
            except ValueError:
                config = {}
        self._token = str(config.get("token") or os.environ.get("JAVDB_BEARER", ""))
        self._timeout = min(15, max(3, int(config.get("timeout") or os.environ.get("JAVDB_TIMEOUT", "8"))))
        self._ext_token = str(config.get("token") or "").strip()
        if self._ext_token:
            self._token = self._ext_token
        self._github_dir = str(config.get("github_dir") or "howlongcanlearn/yingxia-sources/py/18").strip().strip("/")
        self._username = str(config.get("username") or "").strip()
        self._password = str(config.get("password") or "")
        self._image_proxy = str(config.get("image_proxy") or os.environ.get("JAVDB_IMAGE_PROXY", "0")).lower() in ("1", "true", "yes")
        self._ssl_context = ssl.create_default_context()
        # 115 公共客户端(秒传/取直链): cookie 统一从 115.json 读取, 实例化即就绪
        self.p115 = _P115() if _P115 else None
        self._initialized = True

    def _login(self):
        boundary = "----javdb-tvbox-" + hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:24]
        if getattr(self, "_username", "") and getattr(self, "_password", ""):
            fields = {"username": self._username, "password": self._password}
        else:
            fields = {name: _private_text(value) for name, value in _LOGIN_FIELDS_B85.items()}
        fields.update({
            "platform": "android",
            "system_version": "11",
            "app_channel": "official",
            "app_version": "official",
            "app_version_number": "1.9.35",
        })
        body = bytearray()
        for name, value in fields.items():
            body.extend(("--" + boundary + "\r\n").encode())
            body.extend((f'Content-Disposition: form-data; name="{name}"\r\n\r\n').encode())
            body.extend(str(value).encode("utf-8"))
            body.extend(b"\r\n")
        body.extend(("--" + boundary + "--\r\n").encode())
        target = "/api/v1/sessions"
        request = urllib.request.Request(
            BASE_URL + target,
            data=bytes(body),
            headers={
                "User-Agent": "Dart/3.5 (dart:io)",
                "Accept-Language": "zh-TW",
                "Accept": "application/json",
                "Content-Type": "multipart/form-data; boundary=" + boundary,
                "jdsignature": self._signature("POST", target),
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self._timeout, context=self._ssl_context) as response:
            raw = response.read(1024 * 1024 + 1)
            if response.status != 200 or len(raw) > 1024 * 1024:
                raise ProtocolError("测试账号登录请求失败")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise ProtocolError("测试账号登录响应无效") from error
        token = ((payload.get("data") or {}).get("token") if isinstance(payload, dict) else None)
        if not isinstance(payload, dict) or payload.get("success") != 1 or not isinstance(token, str) or not token:
            raise ProtocolError("测试账号登录未返回有效 token")
        self._token = token

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def homeContent(self, filter):
        classes = [           
            {"type_id": "top250", "type_name": "TOP250"},
            {"type_id": "hot", "type_name": "热播"},
            {"type_id": "censored", "type_name": "有码"},
            {"type_id": "uncensored", "type_name": "无码"},           
            {"type_id": "fc2", "type_name": "FC2"},
            {"type_id": "western", "type_name": "欧美"},
            {"type_id": "recommend", "type_name": "手气不错"},
            {"type_id": "latest", "type_name": "最新"},
            {"type_id": "tags", "type_name": "类别"},
            {"type_id": "actors", "type_name": "演员排行"},
        ]
        filters = {
            "top250": [
                {"key": "zone", "name": "类别", "value": [
                    {"n": "全部", "v": ""},
                    {"n": "有码", "v": "0"},
                    {"n": "无码", "v": "1"},
                    {"n": "欧美", "v": "2"},
                    {"n": "FC2", "v": "3"},
                ]},
                {"key": "year", "name": "年份", "value": [
                    {"n": "全部", "v": ""},
                    {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}
                ]},
            ],
            "hot": [
                {"key": "period", "name": "发布时间", "value": [
                    {"n": "每日", "v": ""},
                    {"n": "每周", "v": "weekly"},
                    {"n": "每月", "v": "monthly"},
                    {"n": "每年", "v": "yearly"},
                ]},
                {"key": "sort", "name": "排序", "value": [
                    {"n": "高分", "v": ""},
                    {"n": "最新", "v": "recent"},
                    {"n": "播放", "v": "views"},
                    {"n": "周播", "v": "weekly_views"},
                    {"n": "磁力", "v": "magnet"},
                    {"n": "评分", "v": "score"},
                ]},
            ],
            "censored": [
                {"key": "period", "name": "发布时间", "value": [
                    {"n": "每日", "v": ""},
                    {"n": "每周", "v": "weekly"},
                    {"n": "每月", "v": "monthly"},
                    {"n": "每年", "v": "yearly"},
                ]},
            ],
            "uncensored": [
                {"key": "period", "name": "发布时间", "value": [
                    {"n": "每日", "v": ""},
                    {"n": "每周", "v": "weekly"},
                    {"n": "每月", "v": "monthly"},
                    {"n": "每年", "v": "yearly"},
                ]},
            ],
            "western": [
                {"key": "period", "name": "发布时间", "value": [
                    {"n": "每日", "v": ""},
                    {"n": "每周", "v": "weekly"},
                    {"n": "每月", "v": "monthly"},
                    {"n": "每年", "v": "yearly"},
                ]},
            ],
            "fc2": [
                {"key": "period", "name": "发布时间", "value": [
                    {"n": "每日", "v": ""},
                    {"n": "每周", "v": "weekly"},
                    {"n": "每月", "v": "monthly"},
                    {"n": "每年", "v": "yearly"},
                ]},
            ],
        }
        try:
            payload = self._api("/api/v2/tags?type=0")
            tag_values = [{"n": "全部", "v": ""}]
            for cat in (payload.get("data") or {}).get("tags") or []:
                for tag in cat.get("tags") or []:
                    tag_values.append({"n": "%s·%s" % (cat.get("category") or "", tag.get("name") or ""), "v": str(tag.get("id") or "")})
            filters["tags"] = [
                {"key": "zone", "name": "分区", "value": [{"n": "有码", "v": "0"}, {"n": "无码", "v": "1"}, {"n": "欧美", "v": "2"}, {"n": "FC2", "v": "3"}]},
                {"key": "tag", "name": "类别", "value": tag_values},
            ]
        except Exception:
            pass
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        return self.categoryContent("hot", 1, False, {})

    # type_id -> 接口 path (导航在 homeContent.classes, 路由在此处按 tid 分支, 不塞进导航)
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        page = max(1, int(pg or 1))
        if tid == "actors":
            try:
                payload = self._api("/api/v1/rankings/actors?type=daily")
                actors = (payload.get("data") or {}).get("actors") or []
                items = [{"vod_id": "actor@" + str(a.get("id") or ""), "vod_name": str(a.get("name_zht") or a.get("name") or ""), "vod_pic": re.sub(r"^https://tp\.[^/]+/[^/]+(/avatars/)", r"https://c0.jdbstatic.com\1", str(a.get("avatar_url") or "")), "vod_remarks": "演员", "vod_tag": "folder"} for a in actors]
                return {"list": items, "page": page, "pagecount": page, "limit": len(items), "total": len(items)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        if tid.startswith("actor@"):
            actor_id = tid.split("@", 1)[1]
            path = "/api/v1/movies/tags?filter_by=" + urllib.parse.quote("0:a:" + actor_id, safe="") + "&sort_by=release_date&order_by=desc&page=%d&limit=30" % page
            try:
                payload = self._api(path)
                movies = (payload.get("data") or {}).get("movies") or []
                return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        if tid == "tags":
            flt0 = extend if isinstance(extend, dict) else {}
            zone0 = (flt0.get("zone") or "0").strip() or "0"
            tag0 = (flt0.get("tag") or "").strip()
            main0 = tag0 if len(tag0) == 1 and tag0.isalpha() else ""
            tags0 = "" if main0 else tag0
            mask = "%s:t:%s:%s:::" % (zone0, main0, tags0)
            path = "/api/v1/movies/tags?filter_by=" + urllib.parse.quote(mask, safe="") + "&sort_by=release_date&order_by=desc&page=%d&limit=30" % page
            try:
                payload = self._api(path)
                movies = (payload.get("data") or {}).get("movies") or []
                return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        # 路由: hot/top250 各自独立 path; rankings 4 个分类共用同一模板(type 由 TYPE_BY_ID 区分)
        PATH_BY_ID = {
            "hot": "/api/v1/rankings/playback?filter_by=high_score&period=daily",
            "top250": "/api/v1/movies/top?start_rank=1&type=all&type_value=&ignore_watched=false&page={page}&limit=25",
            "rankings": "/api/v1/rankings?type={type}&period=daily",
            "recommend": "/api/v1/movies/recommend",
            "latest": "/api/v1/movies/latest?page={page}",
        }
        # tid -> rankings 接口的 type 取值 (与导航分离, 仅路由用)
        TYPE_BY_ID = {"censored": "0", "uncensored": "1", "western": "2", "fc2": "3"}
        if tid in TYPE_BY_ID:
            path = PATH_BY_ID["rankings"].format(type=TYPE_BY_ID[tid])
        else:
            path = PATH_BY_ID.get(tid)
            if not path:
                return _diagnostic("不支持的分类: %s" % tid)
        page = max(1, int(pg or 1))
        if page > 1 and "{page}" not in path:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        # 筛选选中值由框架通过 extend(dict) 传入
        flt = extend if isinstance(extend, dict) else {}
        period = (flt.get("period") or "").strip()
        year = (flt.get("year") or "").strip()
        zone = (flt.get("zone") or "").strip()
        if tid == "top250" and year:
            path = path.replace("type=all&type_value=", "type=year&type_value=" + year)
        elif tid == "top250" and zone:
            path = path.replace("type=all&type_value=", "type=video_type&type_value=" + zone)
        sort = (flt.get("sort") or "").strip()
        if "{page}" in path:
            path = path.format(page=page)
        if period:
            if "period=" in path:
                path = re.sub(r"period=[^&]*", "period=" + urllib.parse.quote(period, safe=""), path)
            else:
                path += ("&" if "?" in path else "?") + "period=" + urllib.parse.quote(period, safe="")
        if sort and "filter_by=" in path:
            path = re.sub(r"filter_by=[^&]*", "filter_by=" + urllib.parse.quote(sort, safe=""), path)
        try:
            payload = self._api(path)
            movies = (payload.get("data") or {}).get("movies") or []
            return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
        except Exception as error:
            return _diagnostic(self._public_error(error))

    def detailContent(self, ids):
        movie_id = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", movie_id):
            return _diagnostic("无效影片 ID")
        try:
            detail_payload = self._api("/api/v4/movies/" + urllib.parse.quote(movie_id, safe=""))
            detail_data = detail_payload.get("data") or {}
            movie = detail_data.get("movie") if isinstance(detail_data.get("movie"), dict) else detail_data
            magnet_payload = self._api("/api/v1/movies/" + urllib.parse.quote(movie_id, safe="") + "/magnets")
            magnets = rank_magnets((magnet_payload.get("data") or {}).get("magnets") or [])
            vod = self._movie_detail(movie_id, movie, magnets)
            return {"list": [vod]}
        except Exception as error:
            return _diagnostic(self._public_error(error))

    def searchContent(self, key, quick=False, pg=1):
        # 搜索接口 /api/v2/search?q=&page=&type=movie (与信息库版 javdb.js 同一路径,
        # 需登录; 未用真实账号实测, 解析做防御式: data.movies/results/list 三种形态都认)
        keyword = str(key or "").strip()
        if not keyword:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        page = max(1, int(pg or 1))
        if tid == "actors":
            try:
                payload = self._api("/api/v1/rankings/actors?type=daily")
                actors = (payload.get("data") or {}).get("actors") or []
                items = [{"vod_id": "actor@" + str(a.get("id") or ""), "vod_name": str(a.get("name_zht") or a.get("name") or ""), "vod_pic": re.sub(r"^https://tp\.[^/]+/[^/]+(/avatars/)", r"https://c0.jdbstatic.com\1", str(a.get("avatar_url") or "")), "vod_remarks": "演员", "vod_tag": "folder"} for a in actors]
                return {"list": items, "page": page, "pagecount": page, "limit": len(items), "total": len(items)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        if tid.startswith("actor@"):
            actor_id = tid.split("@", 1)[1]
            path = "/api/v1/movies/tags?filter_by=" + urllib.parse.quote("0:a:" + actor_id, safe="") + "&sort_by=release_date&order_by=desc&page=%d&limit=30" % page
            try:
                payload = self._api(path)
                movies = (payload.get("data") or {}).get("movies") or []
                return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        if tid == "tags":
            flt0 = extend if isinstance(extend, dict) else {}
            zone0 = (flt0.get("zone") or "0").strip() or "0"
            tag0 = (flt0.get("tag") or "").strip()
            main0 = tag0 if len(tag0) == 1 and tag0.isalpha() else ""
            tags0 = "" if main0 else tag0
            mask = "%s:t:%s:%s:::" % (zone0, main0, tags0)
            path = "/api/v1/movies/tags?filter_by=" + urllib.parse.quote(mask, safe="") + "&sort_by=release_date&order_by=desc&page=%d&limit=30" % page
            try:
                payload = self._api(path)
                movies = (payload.get("data") or {}).get("movies") or []
                return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
            except Exception as error:
                return _diagnostic(self._public_error(error))
        path = "/api/v2/search?q=" + urllib.parse.quote(keyword, safe="") + "&page=" + str(page) + "&type=movie"
        try:
            payload = self._api(path)
            data = payload.get("data") or {}
            movies = []
            if isinstance(data, dict):
                for field in ("movies", "results", "list"):
                    if isinstance(data.get(field), list):
                        movies = data[field]
                        break
            elif isinstance(data, list):
                movies = data
            movies = [movie for movie in movies if isinstance(movie, dict)]
            return {"list": [self._movie_summary(movie) for movie in movies], "page": page, "pagecount": page + (1 if movies else 0), "limit": len(movies), "total": len(movies)}
        except Exception as error:
            return _diagnostic(self._public_error(error))

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").rsplit("$", 1)[-1].strip()
        if raw.startswith("dyn:"):
            parts = raw.split(":", 2)
            if len(parts) == 3:
                return self._play_dynamic(parts[1], parts[2])
        if raw.startswith("missav:"):
            return self._play_missav(raw[7:])
        if raw.startswith("jable:"):
            return self._play_jable(raw[6:])
        if raw.startswith("av18:"):
            return self._play_av18(raw[5:])
        # 简单路径: 选集项形态 '标题$magnet', 取最后一个 $ 后的真实磁力 URI 即可
        raw_input = str(id or "")
        magnet = raw_input.rsplit("$", 1)[-1]
        magnet = urllib.parse.unquote(magnet).strip()
        if not magnet.lower().startswith("magnet:?"):
            # 不是磁力(异常数据) -> 退回原样, 让播放器自行处理
            return {"parse": 0, "url": raw_input, "header": {}}

        # 走 115 秒传取直链(内部已排除广告/预览小文件, 取体积最大正片); 失败则退回裸磁力
        if self.p115 is not None:
            pc = self.p115.offline_magnet(magnet)
            if pc:
                uh = self.p115.get_direct_url(pc)
                u, h = (uh if isinstance(uh, tuple) else (uh, {}))
                if u:
                    return {"parse": 0, "url": u, "header": h or {}}
        return {"parse": 0, "url": magnet, "header": {}}


    def _get_text(self, url, cookie=""):
        headers = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15", "Accept-Language": "zh-CN,zh;q=0.9"}
        if cookie:
            headers["Cookie"] = cookie
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=15)
            return r.text, r.url
        except Exception:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15, context=self._ssl_context or ssl.create_default_context()) as r:
                return r.read(4*1024*1024).decode("utf-8", "ignore"), r.geturl()


    _play_sources_cache = None
    _spider_cache = {}

    def _play_sources(self):
        if self._play_sources_cache is not None:
            return self._play_sources_cache
        sources = []
        try:
            import requests
            parts = self._github_dir.split("/")
            api = "https://api.github.com/repos/%s/%s/contents/%s" % (parts[0], parts[1], "/".join(parts[2:]))
            items = requests.get(api, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}, timeout=15).json()
            for item in items if isinstance(items, list) else []:
                name = str(item.get("name") or "")
                if name.endswith(".py") and name != "javdb_tg.py":
                    label = name[:-3]
                    sources.append((label, name))
        except Exception:
            pass
        if not sources:
            sources = [("missav", "missav.py"), ("Jable", "Jable.py"), ("18av", "18av.py")]
        self._play_sources_cache = sources
        return sources

    def _load_spider(self, fname):
        if fname in self._spider_cache:
            return self._spider_cache[fname]
        import requests, types
        parts = self._github_dir.split("/")
        raw = "https://raw.githubusercontent.com/%s/%s/main/%s/%s" % (parts[0], parts[1], "/".join(parts[2:]), fname)
        code_text = requests.get(raw, headers={"User-Agent": "Mozilla/5.0"}, timeout=20).text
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

    def _play_dynamic(self, fname, code):
        known = {"missav.py": self._play_missav, "Jable.py": self._play_jable, "18av.py": self._play_av18}
        if fname in known:
            return known[fname](code)
        try:
            spider = self._load_spider(fname)
            search = spider.searchContent(code, False, "1") or {}
            items = search.get("list") or []
            target = None
            for item in items:
                if code.lower().replace("-", "") in str(item.get("vod_name") or "").lower().replace("-", "") or code.lower() in str(item.get("vod_id") or "").lower():
                    target = item
                    break
            if target is None and items:
                target = items[0]
            if target is None:
                return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未找到该番号"}
            detail = spider.detailContent([target.get("vod_id")]) or {}
            vod = (detail.get("list") or [{}])[0]
            play_url = str(vod.get("vod_play_url") or "")
            first_line = play_url.split("$$$")[0]
            first_ep = first_line.split("#")[0]
            ep_id = first_ep.rsplit("$", 1)[-1] if "$" in first_ep else first_ep
            flag = str(vod.get("vod_play_from") or "").split("$$$")[0]
            result = spider.playerContent(flag, ep_id, [])
            if isinstance(result, dict) and result.get("url"):
                return result
            return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未取到播放地址"}
        except Exception as e:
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

    def localProxy(self, params):
        url = urllib.parse.unquote(str((params or {}).get("url") or ""))
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in ("tp.spfcas.com", "tp.mllsh.com"):
            return [403, "text/plain; charset=utf-8", b"image host rejected"]
        try:
            import requests
            body = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*"}, timeout=15).content
            if len(body) > 8 * 1024 * 1024:
                return [413, "text/plain; charset=utf-8", b"image too large"]
            mime, decoded = decode_image_payload(body)
            return [200, mime, decoded]
        except Exception:
            return [502, "text/plain; charset=utf-8", b"image proxy failed"]

    def _ensure_initialized(self):
        if not self._initialized:
            self.init("")

    def _signature(self, method, target):
        del method, target
        timestamp = int(time.time())
        digest = hashlib.md5((str(timestamp) + _SIGNING_SECRET).encode()).hexdigest()
        return f"{timestamp}.{_SIGNATURE_NONCE}.{digest}"

    def _api(self, target):
        self._ensure_initialized()
        if not self._token:
            self._login()
        headers = {"User-Agent": "Dart/3.5 (dart:io)", "Accept-Language": "zh-TW", "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = "Bearer " + self._token
        headers["jdsignature"] = self._signature("GET", target)
        import requests
        response = requests.get(BASE_URL + target, headers=headers, timeout=30)
        body = response.content
        if len(body) > 4 * 1024 * 1024:
            raise ProtocolError("API response exceeds 4 MiB bound")
        if response.status_code != 200:
            raise ProtocolError("HTTP status is not 200")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise ProtocolError("API response is not UTF-8 JSON") from error
        if not isinstance(payload, dict) or payload.get("success") != 1:
            raise ProtocolError("API business success assertion failed")
        return payload

    def _movie_summary(self, movie):
        remarks = [str(movie.get("number") or "")]
        if movie.get("release_date"):
            remarks.append(str(movie["release_date"]))
        if movie.get("has_cnsub"):
            remarks.append("中文字幕")
        if movie.get("magnets_count") is not None:
            remarks.append(f"{movie['magnets_count']} 磁力")
        picture = str(movie.get("cover_url") or movie.get("thumb_url") or "")
        # 封面图床已换 tp.mllsh.com 且图片 XOR 加密, 直连渲染不了;
        # 同路径在 c0.jdbstatic.com 是明文 JPEG
        picture = re.sub(r"^https://tp\.[^/]+/[^/]+(/covers/)", r"https://c0.jdbstatic.com\1", picture)
        picture = re.sub(r"^https://tp\.[^/]+/[^/]+/small_covers/", "https://c0.jdbstatic.com/covers/", picture)
        if picture.startswith("https://tp.spfcas.com/") or picture.startswith("https://tp.mllsh.com/"):
            try:
                proxy_base = self.getProxyUrl()
            except Exception:
                proxy_base = ""
            if proxy_base:
                picture = proxy_base + "&do=py&type=javdb_cover&url=" + urllib.parse.quote(picture, safe="")
        return {"vod_id": str(movie.get("id") or ""), "vod_name": str(movie.get("title") or movie.get("origin_title") or movie.get("number") or "未知标题"), "vod_pic": picture, "vod_remarks": " · ".join(part for part in remarks if part)}

    def _movie_detail(self, movie_id, movie, magnets):
        summary = self._movie_summary(dict(movie, id=movie_id))
        # 简单路径: 详情页不碰 115(零请求, 不转圈), 把每个磁力铺成选集项,
        # 播放时 playerContent 才离线取链。选集项形态: '标题$magnet'
        code = str(movie.get("number") or "").strip()
        urls = []
        for item in magnets:
            label = _magnet_label(item)
            magnet = _magnet_uri(item)
            # 选集项标题: 原磁力标签(含字幕/清晰度/大小) + 115 标记; 后面跟纯磁力 URI
            ep = (label + "  [115]").replace("$", " ")
            urls.append("%s$%s" % (ep, magnet))
        summary.update({
            "vod_year": str(movie.get("release_date") or "")[:4],
            "vod_area": str(movie.get("area") or movie.get("country") or ""),
            "vod_actor": self._join_names(movie.get("actors")),
            "vod_director": self._join_names(movie.get("directors")),
            "vod_content": str(movie.get("description") or movie.get("summary") or movie.get("title") or ""),
            "vod_play_from": "$$$".join([name for name, _ in self._play_sources()] + ["磁力"]),
            "vod_play_url": "$$$".join(
                ["播放$dyn:" + fname + ":" + code for _, fname in self._play_sources()]
                + ["#".join(urls) if urls else "无磁力$none"]
            ),
        })
        return summary

    @staticmethod
    def _join_names(value):
        if not isinstance(value, list):
            return str(value or "")
        return ", ".join(str(item.get("name") if isinstance(item, dict) else item) for item in value)

    @staticmethod
    def _public_error(error):
        if isinstance(error, SignatureUnavailable):
            return str(error)
        if isinstance(error, ProtocolError):
            return str(error)
        if isinstance(error, urllib.error.HTTPError):
            return f"API HTTP 错误 {error.code}"
        if isinstance(error, urllib.error.URLError):
            return "API 网络连接失败"
        return "客户端只读请求失败: " + type(error).__name__