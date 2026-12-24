#INSAV FongMi 蜘蛛 v1.0.3（Kavi，2026-12-02）
import base64
import gzip
import hashlib
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    try:
        from base.spider import BaseSpider
    except ImportError:
        try:
            from spider import Spider as BaseSpider
        except ImportError:
            try:
                from spider import BaseSpider
            except ImportError:
                class BaseSpider(object):
                    pass
_SBOX = [99, 124, 119, 123, 242, 107, 111, 197, 48, 1, 103, 43, 254, 215, 171, 118, 202, 130, 201, 125, 250, 89, 71, 240, 173, 212, 162, 175, 156, 164, 114, 192, 183, 253, 147, 38, 54, 63, 247, 204, 52, 165, 229, 241, 113, 216, 49, 21, 4, 199, 35, 195, 24, 150, 5, 154, 7, 18, 128, 226, 235, 39, 178, 117, 9, 131, 44, 26, 27, 110, 90, 160, 82, 59, 214, 179, 41, 227, 47, 132, 83, 209, 0, 237, 32, 252, 177, 91, 106, 203, 190, 57, 74, 76, 88, 207, 208, 239, 170, 251, 67, 77, 51, 133, 69, 249, 2, 127, 80, 60, 159, 168, 81, 163, 64, 143, 146, 157, 56, 245, 188, 182, 218, 33, 16, 255, 243, 210, 205, 12, 19, 236, 95, 151, 68, 23, 196, 167, 126, 61, 100, 93, 25, 115, 96, 129, 79, 220, 34, 42, 144, 136, 70, 238, 184, 20, 222, 94, 11, 219, 224, 50, 58, 10, 73, 6, 36, 92, 194, 211, 172, 98, 145, 149, 228, 121, 231, 200, 55, 109, 141, 213, 78, 169, 108, 86, 244, 234, 101, 122, 174, 8, 186, 120, 37, 46, 28, 166, 180, 198, 232, 221, 116, 31, 75, 189, 139, 138, 112, 62, 181, 102, 72, 3, 246, 14, 97, 53, 87, 185, 134, 193, 29, 158, 225, 248, 152, 17, 105, 217, 142, 148, 155, 30, 135, 233, 206, 85, 40, 223, 140, 161, 137, 13, 191, 230, 66, 104, 65, 153, 45, 15, 176, 84, 187, 22]
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54, 108, 216, 171, 77]
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
def _xtime(a):
    return (a << 1 ^ 27) & 255 if a & 128 else a << 1 & 255
def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r
_MUL2 = [_gmul(i, 2) for i in range(256)]
_MUL3 = [_gmul(i, 3) for i in range(256)]
_MUL9 = [_gmul(i, 9) for i in range(256)]
_MUL11 = [_gmul(i, 11) for i in range(256)]
_MUL13 = [_gmul(i, 13) for i in range(256)]
_MUL14 = [_gmul(i, 14) for i in range(256)]
def _expand_key256(key):
    Nk, Nr = (8, 14)
    w = [list(key[4 * i:4 * i + 4]) for i in range(Nk)]
    for i in range(Nk, 4 * (Nr + 1)):
        t = list(w[i - 1])
        if i % Nk == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // Nk - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        elif i % Nk == 4:
            t = [_SBOX[x] for x in t]
        w.append([w[i - Nk][j] ^ t[j] for j in range(4)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(Nr + 1)]
def _shift_rows(s):
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[4 * c + r] = s[4 * ((c + r) % 4) + r]
    return out
def _inv_shift_rows(s):
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[4 * c + r] = s[4 * ((c - r) % 4) + r]
    return out
def _mix_columns(s):
    out = [0] * 16
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c:4 * c + 4]
        out[4 * c + 0] = _MUL2[a0] ^ _MUL3[a1] ^ a2 ^ a3
        out[4 * c + 1] = a0 ^ _MUL2[a1] ^ _MUL3[a2] ^ a3
        out[4 * c + 2] = a0 ^ a1 ^ _MUL2[a2] ^ _MUL3[a3]
        out[4 * c + 3] = _MUL3[a0] ^ a1 ^ a2 ^ _MUL2[a3]
    return out
def _inv_mix_columns(s):
    out = [0] * 16
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c:4 * c + 4]
        out[4 * c + 0] = _MUL14[a0] ^ _MUL11[a1] ^ _MUL13[a2] ^ _MUL9[a3]
        out[4 * c + 1] = _MUL9[a0] ^ _MUL14[a1] ^ _MUL11[a2] ^ _MUL13[a3]
        out[4 * c + 2] = _MUL13[a0] ^ _MUL9[a1] ^ _MUL14[a2] ^ _MUL11[a3]
        out[4 * c + 3] = _MUL11[a0] ^ _MUL13[a1] ^ _MUL9[a2] ^ _MUL14[a3]
    return out
def _aes256_encrypt_block(block, rkeys):
    s = [b ^ k for b, k in zip(block, rkeys[0])]
    for rnd in range(1, 14):
        s = [_SBOX[b] for b in s]
        s = _shift_rows(s)
        s = _mix_columns(s)
        s = [b ^ k for b, k in zip(s, rkeys[rnd])]
    s = [_SBOX[b] for b in s]
    s = _shift_rows(s)
    s = [b ^ k for b, k in zip(s, rkeys[14])]
    return bytes(s)
def _aes256_decrypt_block(block, rkeys):
    s = [b ^ k for b, k in zip(block, rkeys[14])]
    for rnd in range(13, 0, -1):
        s = [_INV_SBOX[b] for b in s]
        s = _inv_shift_rows(s)
        s = [b ^ k for b, k in zip(s, rkeys[rnd])]
        s = _inv_mix_columns(s)
    s = [_INV_SBOX[b] for b in s]
    s = _inv_shift_rows(s)
    s = [b ^ k for b, k in zip(s, rkeys[0])]
    return bytes(s)
class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteUrl = "https://insav.tv"
        self.siteName = "INSAV"
        self._ua = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
        self._picHost = "https://mmjs.1vkx.cn"
        self.options = {}
        self._rkeys = None
    def getName(self):
        return "INSAV"
    def init(self, extend=""):
        opts = {}
        if isinstance(extend, dict):
            opts = dict(extend)
        elif isinstance(extend, str) and extend.strip():
            try:
                parsed = json.loads(extend)
            except Exception:
                parsed = {}
            if isinstance(parsed, dict):
                opts = parsed
            else:
                opts = {}
        self.options = opts
        host = opts.get("host") or opts.get("web_url") or opts.get("url") or ""
        if isinstance(host, str) and host.strip().startswith("http"):
            self.siteUrl = host.strip().rstrip("/")
        return None
    def _to_int(self, value, default=1):
        try:
            return int(value)
        except Exception:
            return default
    def _rkeys_get(self):
        if self._rkeys is None:
            self._rkeys = _expand_key256(b"0XxdjmI55ZjjqQLO3nI7gGqrBP0Vz9jS")
        return self._rkeys
    def _aes_cbc_encrypt(self, plain):
        data = plain if isinstance(plain, bytes) else plain.encode("utf-8")
        pad = 16 - len(data) % 16
        data = data + bytes([pad]) * pad
        iv = b"RWf23muavY" + b"NWSdef"
        rkeys = self._rkeys_get()
        out = bytearray()
        prev = iv
        for i in range(0, len(data), 16):
            blk = bytes((a ^ b for a, b in zip(data[i:i + 16], prev)))
            enc = _aes256_encrypt_block(blk, rkeys)
            out.extend(enc)
            prev = enc
        return base64.b64encode(bytes(out)).decode("ascii")
    def _aes_cbc_decrypt(self, b64text, suffix):
        if isinstance(b64text, bytes):
            b64text = b64text.decode("ascii", "ignore")
        b64text = "".join(str(b64text).split())
        try:
            raw = base64.b64decode(b64text)
        except Exception:
            return b""
        if not raw or len(raw) % 16:
            return b""
        iv = b"RWf23muavY" + str(suffix or "").encode("utf-8")
        if len(iv) != 16:
            return b""
        rkeys = self._rkeys_get()
        out = bytearray()
        prev = iv
        for i in range(0, len(raw), 16):
            blk = raw[i:i + 16]
            dec = _aes256_decrypt_block(blk, rkeys)
            out.extend(bytes((a ^ b for a, b in zip(dec, prev))))
            prev = blk
        if out:
            pad = out[-1]
            if 1 <= pad <= 16 and len(out) >= pad:
                out = out[:-pad]
        return bytes(out)
    def _get_session(self):
        if hasattr(self, "_session"):
            return self._session
        try:
            import requests
            self._session = requests.Session()
        except Exception:
            self._session = None
        return self._session
    def _get_opener(self):
        if hasattr(self, "_opener"):
            return self._opener
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        jar = http.cookiejar.CookieJar()
        self._cookie_jar = jar
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=ctx))
        return self._opener
    def _post_outer(self, url, body, headers):
        sess = self._get_session()
        if sess is not None:
            try:
                r = sess.post(url, data=body.encode("utf-8"), headers=headers, timeout=8)
                outer = json.loads(r.text)
                if isinstance(outer, dict) and outer.get("data"):
                    return outer
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
            with self._get_opener().open(req, timeout=8) as resp:
                raw = resp.read()
            outer = json.loads(raw.decode("utf-8", "ignore"))
            if isinstance(outer, dict) and outer.get("data"):
                return outer
        except Exception:
            pass
        net = getattr(self, "net", None)
        if net is not None and hasattr(net, "req"):
            try:
                resp = net.req(url, {"method": "POST", "headers": headers, "data": body, "timeout": 8000, "buffer": 3})
                if isinstance(resp, dict) and not resp.get("error"):
                    raw = resp.get("content") or b""
                    if isinstance(raw, str):
                        raw = raw.encode("utf-8", "ignore")
                    try:
                        outer = json.loads(raw.decode("utf-8", "ignore"))
                    except Exception:
                        outer = None
                    if isinstance(outer, dict) and outer.get("data"):
                        return outer
            except Exception:
                pass
        return None

    def _api(self, endpoint, params=None):
        try:
            c = {"site": 1, "device": 1, "timestamp": int(time.time() * 1000)}
            if params:
                for k, v in params.items():
                    c[k] = v
            keys = sorted(c.keys())
            s = ""
            for k in keys:
                s += str(k) + "=" + str(c[k]) + "&"
            s += "NRkw0g3iJLDvw5tJ5PuVt5276z0SOuyL"
            c["encode_sign"] = hashlib.md5(s.encode("utf-8")).hexdigest()
            body = json.dumps({"post-data": self._aes_cbc_encrypt(json.dumps(c, separators=(",", ":")))}, separators=(",", ":"))
            headers = {"Content-Type": "application/json", "suffix": "NWSdef", "lang": "zh", "Origin": self.siteUrl, "Referer": self.siteUrl + "/", "User-Agent": self._ua}
            outer = self._post_outer(self.siteUrl + "/api/" + endpoint, body, headers)
            if not outer:
                return {}
            plain = self._aes_cbc_decrypt(outer.get("data") or "", outer.get("suffix") or "")
            if not plain:
                return {}
            data = json.loads(plain.decode("utf-8", "ignore"))
            if isinstance(data, dict):
                return data
            return {}
        except Exception:
            return {}
    def _pic(self, path):
        if not path:
            return ""
        p = str(path).strip()
        if p.startswith("http"):
            return p
        if p.startswith("//"):
            return "https:" + p
        if not p.startswith("/"):
            p = "/" + p
        return self._picHost + p

    def _mirror(self, thumb):
        p = str(thumb or "").strip()
        if not p.startswith("/"):
            return ""
        parts = p.split("/")
        if len(parts) < 4:
            return ""
        pref = parts[1] + "/" + parts[2]
        if pref not in ("ms/syms", "ms/sym", "ms/swms", "ms/swm", "hanime1/ms", "4k/ms"):
            return ""
        return "https://tvinsberk.bhstz.com/" + pref + "/" + parts[3] + "/hls/1/index.m3u8"

    def _card(self, v, site=1):
        if not isinstance(v, dict):
            return None
        vid = v.get("id")
        if vid is None:
            return None
        site = self._to_int(site, 1)
        vod_id = str(vid) if site == 1 else str(site) + "@@" + str(vid)
        title = str(v.get("title") or "").strip()
        if not title:
            return None
        mash = str(v.get("mash") or "").strip()
        play = str(v.get("play") or "").strip()
        remarks = mash
        if play:
            remarks = (remarks + " · " + play + "播放") if remarks else (play + "播放")
        actor = v.get("actor") or {}
        actor_name = str(actor.get("name") or "").strip() if isinstance(actor, dict) else ""
        if actor_name:
            remarks = (remarks + " · " + actor_name) if remarks else actor_name
        return {"vod_id": vod_id, "vod_name": title, "vod_pic": self._pic(v.get("thumb") or ""), "vod_remarks": remarks, "vod_actor": actor_name}

    def _free_page(self, pg):
        page = self._to_int(pg, 1)
        if page < 1:
            page = 1
        res = self._api("video/lists", {"page": page, "limit": 20, "type": "3"})
        data = res.get("data") or {}
        items = data.get("data") or []
        total = self._to_int(data.get("total"), 0)
        cards = []
        for v in items:
            if self._to_int(v.get("private"), 2) != 0:
                continue
            card = self._card(v)
            if card:
                cards.append(card)
        pagecount = (total + 19) // 20 if total > 0 else 1
        if pagecount < 1:
            pagecount = 1
        return cards, page, pagecount, total

    def _zone_page(self, site, pg):
        page = self._to_int(pg, 1)
        if page < 1:
            page = 1
        cards = []
        total = 0
        api_page = page
        tries = 0
        while len(cards) < 20 and tries < 3:
            res = self._api("video/lists", {"page": api_page, "limit": 20, "site": site})
            data = res.get("data") or {}
            items = data.get("data") or []
            total = self._to_int(data.get("total"), 0)
            if not items:
                break
            for v in items:
                if len(cards) >= 20:
                    break
                if self._to_int(v.get("private"), 2) == 0 or self._mirror(v.get("thumb")):
                    card = self._card(v, site)
                    if card:
                        cards.append(card)
            api_page += 1
            tries += 1
        pagecount = (total + 19) // 20 if total > 0 else 1
        if pagecount < 1:
            pagecount = 1
        return {"list": cards, "page": page, "pagecount": pagecount, "limit": 20, "total": total}

    def homeContent(self, filter):
        return {"class": [{"type_name": "免费放送", "type_id": "free"}, {"type_name": "有码区", "type_id": "1"}, {"type_name": "无码区", "type_id": "2"}, {"type_name": "动漫区", "type_id": "3"}, {"type_name": "4K区", "type_id": "4"}]}

    def homeVideoContent(self):
        cards, _, _, _ = self._free_page(1)
        return {"list": cards}

    def categoryContent(self, tid, pg, filter, extend):
        if str(tid) in ("1", "2", "3", "4"):
            return self._zone_page(self._to_int(tid, 1), pg)
        cards, page, pagecount, total = self._free_page(pg)
        return {"list": cards, "page": page, "pagecount": pagecount, "limit": 20, "total": total}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if not isinstance(ids, (list, tuple)):
            ids = [ids]
        out = []
        for raw in ids:
            vid = str(raw).strip()
            if not vid:
                continue
            site = 1
            if "@@" in vid:
                site, vid = vid.split("@@", 1)
                site = self._to_int(site, 1)
                vid = vid.strip()
                if not vid:
                    continue
            res = self._api("video/info", {"vid": vid, "site": site})
            if res.get("code") != 1:
                continue
            d = res.get("data") or {}
            if not isinstance(d, dict) or not d.get("id"):
                continue
            title = str(d.get("title") or "").strip()
            actor = d.get("actor") or {}
            actor_name = str(actor.get("name") or "").strip() if isinstance(actor, dict) else ""
            publisher = d.get("publisher") or {}
            pub_name = str(publisher.get("name") or "").strip() if isinstance(publisher, dict) else ""
            tags = d.get("tags") or []
            tag_names = []
            if isinstance(tags, list):
                for t in tags:
                    if isinstance(t, dict) and t.get("name"):
                        tag_names.append(str(t.get("name")))
            publish_date = str(d.get("publish_date") or "")
            year = publish_date[:4] if len(publish_date) >= 4 else ""
            mash = str(d.get("mash") or "").strip()
            play = str(d.get("play") or "").strip()
            remarks = mash
            if play:
                remarks = (remarks + " · " + play + "播放") if remarks else (play + "播放")
            private = self._to_int(d.get("private"), 2)
            play_url = ""
            play_from = "INSAV"
            mirror = self._mirror(d.get("thumb"))
            if private == 0:
                play_url = "正片$" + str(d.get("id"))
            elif mirror:
                play_from = "免签镜像"
                play_url = "正片$" + mirror
            else:
                remarks = (remarks + " · 会员专享") if remarks else "会员专享"
            out.append({"vod_id": str(d.get("id")), "vod_name": title, "vod_pic": self._pic(d.get("thumb") or ""), "vod_actor": actor_name, "vod_director": pub_name, "vod_year": year, "vod_remarks": remarks, "vod_content": str(d.get("description") or "").strip(), "type_name": "、".join(tag_names), "vod_play_from": play_from, "vod_play_url": play_url})
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        page = self._to_int(pg, 1)
        if page < 1:
            page = 1
        cards = []
        total = 0
        for site in (1, 2, 3, 4):
            if len(cards) >= 20:
                break
            res = self._api("video/lists", {"page": page, "limit": 20, "keyword": str(key or ""), "site": site})
            data = res.get("data") or {}
            items = data.get("data") or []
            total += self._to_int(data.get("total"), 0)
            for v in items:
                if len(cards) >= 20:
                    break
                if self._to_int(v.get("private"), 2) == 0 or self._mirror(v.get("thumb")):
                    card = self._card(v, site)
                    if card:
                        cards.append(card)
        pagecount = (total + 79) // 80 if total > 0 else 1
        if pagecount < 1:
            pagecount = 1
        return {"list": cards, "page": page, "pagecount": pagecount, "limit": 20, "total": total}

    def playerContent(self, flag, id, vipFlags):
        vid = str(id or "").strip()
        if not vid:
            return {"parse": 0, "msg": "无效视频ID"}
        if vid.startswith("http"):
            return {"parse": 0, "url": vid, "header": {"User-Agent": self._ua, "Referer": self.siteUrl + "/"}}
        res = self._api("video/getVideoUrl", {"vid": vid})
        if res.get("code") == 1:
            url = res.get("data") or ""
            if isinstance(url, str) and url.startswith("http"):
                return {"parse": 0, "url": url, "header": {"User-Agent": self._ua, "Referer": self.siteUrl + "/"}}
        msg = str(res.get("msg") or "播放地址未返回")
        return {"parse": 0, "msg": msg}
