#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
51吃瓜 映匣 py 源 (type=3)
================================================================
数据源: 51cg1.com (WordPress 风格站, 全站 28 分类 + 首页最新)
页面:   映匣宿主 net.req 优先 (cookie jar + CF solver, body 在
        content), 无宿主/失败时 urllib 兜底 (同为本机出口)。
播放:   详情页 data-config 里的 m3u8/mp4 直链, 带 UA+Referer
        直连播放; 集 id 只存文章 id+序号, 播放时重取详情拿
        新鲜 auth_key, 不缓存过期直链。无第三方解析器/中转。
封面:   站方封面是 AES-128-CBC 加密字节 (pic.* 域名, 直链打开
        不是图片), Rex 版靠 Cloudflare Worker 解封; 映匣版改走
        本机 localProxy: 手机上取图 + 纯 Python AES 解密下发,
        不需要 Worker, 无任何作者中转。解密后校验图片 magic,
        对不上回 502 暴露, 不把加密字节冒充图片。
失败:   一律可见报错 (带步骤), 不回假列表/原网页冒充播放。
安装:   仓库 py/51chigua.py (type 3), 不是 py/18/jav/
        (标题无番号, 不进 JavDB 聚合线)。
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
    BaseSpider = object

SITE = "https://51cg1.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# 全站分类 (站点导航; cbdj 不在顶部导航但分类页实测有内容)
CATS = [
    ("wpcz",   "今日吃瓜·每日更新"),
    ("cbdj",   "AI成人短剧"),
    ("mrds",   "每日大赛"),
    ("whhj",   "网黄合集"),
    ("mrdg",   "吃瓜榜单"),
    ("qghj",   "瓜友点播"),
    ("rdsj",   "热门大瓜"),
    ("bkdg",   "必看大瓜"),
    ("ysyl",   "成人视频"),
    ("lldd",   "伦理道德"),
    ("jpdm",   "精品动漫"),
    ("thjx",   "探花精选"),
    ("xsxy",   "学生校园"),
    ("whhl",   "网红黑料"),
    ("snsn",   "骚男骚女"),
    ("whmx",   "明星爆料"),
    ("hwcg",   "海外吃瓜"),
    ("rrcg",   "人人吃瓜"),
    ("ldcg",   "领导干部"),
    ("jpll",   "软萌甜妹"),
    ("sjb",    "竞技吃瓜"),
    ("qubk",   "吃瓜看戏"),
    ("dcbq",   "擦边撩骚"),
    ("zzs",    "性爱技巧"),
    ("cgxw",   "吃瓜新闻"),
    ("yczq",   "原创博主"),
    ("51djc",  "51原创短剧"),
    ("51hd",   "往期活动"),
]

CARD_RE = re.compile(r'<div class="post-card"\s+id="post-card-(\d+)"[^>]*>')
CFG_RE = re.compile(r"data-config='(\{.*?\})'", re.S)

# 站方封面 AES-128-CBC 参数 (与 Rex 版 Worker 同一套站方方案)
_PIC_KEY = b"f5d965df75336270"
_PIC_IV = b"97b60394abc2fbe1"


# ---------------- 纯 Python AES-128 解密 (iOS 无 cryptography) ----------------
def _gf_mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF
        b >>= 1
    return r


def _gf_pow(a, e):
    r = 1
    while e:
        if e & 1:
            r = _gf_mul(r, a)
        a = _gf_mul(a, a)
        e >>= 1
    return r


_SBOX = []
for _i in range(256):
    _inv = 0 if _i == 0 else _gf_pow(_i, 254)
    _v = _inv
    for _r in (1, 2, 3, 4):
        _v ^= ((_inv << _r) | (_inv >> (8 - _r))) & 0xFF
    _SBOX.append((_v ^ 0x63) & 0xFF)
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54]
# InvMixColumns 系数乘法表, 封面 ~100KB 时逐字节查表才够快
_MUL = {c: [_gf_mul(c, x) for x in range(256)] for c in (9, 11, 13, 14)}


def _round_keys(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 4 - 1], _SBOX[t[2]],
                 _SBOX[t[3]], _SBOX[t[0]]]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    # 每轮 16 字节, 按 state 下标 c*4+r 排
    return [bytes(w[rnd * 4 + c][r] for c in range(4) for r in range(4))
            for rnd in range(11)]


_PIC_RK = _round_keys(_PIC_KEY)
# InvMixColumns T 表: 列按大端 int 打包, 每字节查表异或 (封面 ~100KB,
# 逐字节 gf 乘法在手机上太慢)
def _pack(a, b, c, d):
    return (a << 24) | (b << 16) | (c << 8) | d


_T = [[_pack(_MUL[14][x], _MUL[9][x], _MUL[13][x], _MUL[11][x])
       for x in range(256)],
      [_pack(_MUL[11][x], _MUL[14][x], _MUL[9][x], _MUL[13][x])
       for x in range(256)],
      [_pack(_MUL[13][x], _MUL[11][x], _MUL[14][x], _MUL[9][x])
       for x in range(256)],
      [_pack(_MUL[9][x], _MUL[13][x], _MUL[11][x], _MUL[14][x])
       for x in range(256)]]


def _aes_cbc_decrypt(data, rk=_PIC_RK, iv=_PIC_IV):
    """AES-128-CBC 解密 + 去 PKCS7; 长度不对回 b''。"""
    if not data or len(data) % 16:
        return b""
    inv = _INV_SBOX
    t0, t1, t2, t3 = _T
    rk_cols = [[int.from_bytes(rk[rnd][c * 4:c * 4 + 4], "big")
                for c in range(4)] for rnd in range(11)]
    out = bytearray()
    prev = iv
    for off in range(0, len(data), 16):
        blk = data[off:off + 16]
        cols = [int.from_bytes(blk[c * 4:c * 4 + 4], "big")
                ^ rk_cols[10][c] for c in range(4)]
        for rnd in range(9, -1, -1):
            st = b"".join(c.to_bytes(4, "big") for c in cols)
            # InvShiftRows + InvSubBytes
            st = bytes(inv[st[((c - r) % 4) * 4 + r]]
                       for c in range(4) for r in range(4))
            cols = [int.from_bytes(st[c * 4:c * 4 + 4], "big")
                    ^ rk_cols[rnd][c] for c in range(4)]
            if rnd > 0:
                cols = [t0[(c >> 24) & 0xFF] ^ t1[(c >> 16) & 0xFF]
                        ^ t2[(c >> 8) & 0xFF] ^ t3[c & 0xFF]
                        for c in cols]
        plain = b"".join(c.to_bytes(4, "big") for c in cols)
        out += bytes(plain[i] ^ prev[i] for i in range(16))
        prev = blk
    pad = out[-1]
    if 1 <= pad <= 16 and out[-pad:] == bytes([pad]) * pad:
        del out[-pad:]
    return bytes(out)


def _img_magic(b):
    if len(b) < 4:
        return ""
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"\x89PNG":
        return "image/png"
    if b[:4] == b"GIF8":
        return "image/gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = htmlmod.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u3000", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


class Spider(BaseSpider):
    def __init__(self):
        if hasattr(BaseSpider, "__init__"):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = "51吃瓜"
        self.base = SITE

    def getName(self):
        return self.name

    def init(self, extend=""):
        # ext 可选 {"base": "https://新域名"} 应对站方换域名
        ext = {}
        if extend:
            try:
                ext = json.loads(extend) if isinstance(extend, str) else (extend or {})
            except Exception:
                ext = {"base": str(extend).strip()}
        b = str((ext or {}).get("base") or "").strip()
        if b:
            if not b.startswith("http"):
                b = "https://" + b
            self.base = b.rstrip("/")
        else:
            self.base = SITE
        return None

    def destroy(self):
        pass

    def isVideoFormat(self, url):
        return bool(url) and bool(re.search(r"\.(m3u8|mp4)(\?|$)", url, re.I))

    def manualVideoCheck(self):
        return False

    # ---------------- 网络: 宿主 net.req 优先, urllib 兜底 ----------------
    def _headers(self, ref=None):
        return {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": ref or (self.base + "/"),
        }

    @staticmethod
    def _challenge(txt):
        return bool(txt) and ("Just a moment" in txt[:3000]
                              or "安全验证" in txt[:1500])

    def _get(self, url, ref=None):
        """取页面文本。宿主失败 (code 空/0/非2xx/挑战页) 才落 urllib;
        两条都失败抛带步骤的错, 不回空页装成功。"""
        host_err = ""
        try:
            net = self.net
        except Exception:
            net = None
        if net is not None:
            try:
                r = net.req(url, {"headers": self._headers(ref),
                                  "cookie": True, "timeout": 30000})
                try:
                    code = int(r.get("code") or 0)
                except Exception:
                    code = 0
                txt = r.get("content") or ""
                if isinstance(txt, bytes):
                    txt = txt.decode("utf-8", "ignore")
                if 200 <= code < 300 and txt and not self._challenge(txt):
                    return txt
                host_err = "host code=%s len=%d" % (code or "空", len(txt))
            except Exception as e:
                host_err = "host %s" % e
        try:
            h = self._headers(ref)
            h["Accept-Encoding"] = "gzip, deflate"
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip":
                raw = gzip.decompress(raw)
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            txt = raw.decode("utf-8", "ignore")
            if txt and not self._challenge(txt):
                return txt
            raise Exception("挑战页/空页 len=%d" % len(txt))
        except Exception as e:
            raise Exception("取页失败 %s (%s; urllib %s)"
                            % (url, host_err or "无宿主", e))

    def _fetch_bytes(self, url):
        """localProxy 取封面字节: 宿主 buffer=3 优先, urllib 兜底。"""
        try:
            net = self.net
        except Exception:
            net = None
        if net is not None:
            try:
                r = net.req(url, {"headers": self._headers(),
                                  "cookie": True, "timeout": 20000,
                                  "buffer": 3})
                code = int(r.get("code") or 0)
                body = r.get("content") or b""
                if isinstance(body, str):
                    body = body.encode("latin1", "ignore")
                if 200 <= code < 300 and body:
                    return body
            except Exception:
                pass
        req = urllib.request.Request(url, headers=self._headers())
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()

    # ---------------- 封面 localProxy 本机解封 ----------------
    def _pic(self, pic):
        pic = (pic or "").strip().replace("&amp;", "&")
        if not pic.startswith("http"):
            return ""
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ""
        if not base:
            # 映匣宿主会把 loopback /proxy 占位重绑到本会话真实端口
            base = "http://127.0.0.1:9978/proxy?do=py"
        sep = "&" if "?" in base else "?"
        return base + sep + "type=pic&url=" + urllib.parse.quote(pic, safe="")

    def localProxy(self, param):
        try:
            p = param if isinstance(param, dict) else {}
            url = str(p.get("url") or "")
            host = urllib.parse.urlsplit(url).hostname or ""
            # 只解站方图片域名, 不做开放代理
            if str(p.get("type") or "") != "pic" or not url.startswith(
                    ("http://", "https://")) or not re.match(
                    r"^(pic|img|cdn|static)[a-z0-9-]*\.[a-z0-9-]+\.[a-z]{2,10}$",
                    host, re.I):
                return [404, "text/plain", b"bad pic request"]
            raw = self._fetch_bytes(url)
            mime = _img_magic(raw)
            if mime:
                return [200, mime, raw]
            dec = _aes_cbc_decrypt(raw)
            mime = _img_magic(dec)
            if not mime:
                return [502, "text/plain",
                        ("cover decrypt failed len=%d" % len(raw)).encode()]
            return [200, mime, dec]
        except Exception as e:
            return [502, "text/plain",
                    ("cover fetch failed: %s" % e)[:200].encode(
                        "utf-8", "ignore")]

    # ---------------- 列表解析 ----------------
    def _cards(self, h):
        pos = [(m.start(), m.group(1)) for m in CARD_RE.finditer(h)]
        out, seen = [], set()
        for i, (p, aid) in enumerate(pos):
            if aid in seen:
                continue
            seen.add(aid)
            end = pos[i + 1][0] if i + 1 < len(pos) else p + 6000
            seg = h[p:end]
            t = re.search(r'post-card-title[^>]*>(.*?)</h2>', seg, re.S)
            name = _clean(t.group(1)) if t else ""
            pic = ""
            m = re.search(r'x-bg-loader-url="([^"]+)"', seg)
            if m:
                pic = m.group(1)
            if not pic:
                m = re.search(r'<img[^>]+(?:data-src|src)="(https?://[^"]+)"', seg)
                if m:
                    pic = m.group(1)
            if not name:
                m = re.search(r'alt="([^"]{4,})"', seg)
                if m:
                    name = _clean(m.group(1))
            if not name:
                continue
            tags = [_clean(x) for x in
                    re.findall(r'post-card-tag[^>]*>([^<]+)<', seg)]
            out.append({
                "vod_id": aid,
                "vod_name": name,
                "vod_pic": self._pic(pic),
                "vod_remarks": " / ".join(tags[:2]) or "吃瓜",
            })
        return out

    @staticmethod
    def _pagecount(h, pg):
        """真实总页数取分页链接最大值 (含末页), 不编 pg+1。"""
        nums = [int(x) for x in re.findall(r'/(\d+)/["\']', h)]
        nums = [n for n in nums if 1 < n < 100000]
        return max(nums) if nums else pg

    def _page_result(self, lst, pg, pagecount):
        return {"list": lst, "page": pg, "pagecount": max(pagecount, pg),
                "limit": len(lst) or 30, "total": len(lst)}

    # ---------------- 首页 / 分类 ----------------
    def homeContent(self, filter):
        cls = [{"type_id": "home", "type_name": "首页最新"}]
        for slug, name in CATS:
            cls.append({"type_id": "c:" + slug, "type_name": name})
        return {"class": cls, "filters": {}, "list": []}

    def homeVideoContent(self):
        h = self._get(self.base + "/")
        return {"list": self._cards(h)[:30]}

    def _list_url(self, tid, pg):
        pg = max(1, int(pg or 1))
        if tid in ("home", "", None):
            return self.base + ("/" if pg <= 1 else "/page/%d/" % pg)
        slug = tid[2:] if tid.startswith("c:") else tid
        if slug not in dict(CATS):
            raise Exception("未知分类 %s" % tid)
        if pg <= 1:
            return "%s/category/%s/" % (self.base, slug)
        return "%s/category/%s/%d/" % (self.base, slug, pg)

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        h = self._get(self._list_url(tid, pg))
        lst = self._cards(h)
        if not lst:
            raise Exception("分类 %s 第%d页解析为空 (页面 %d 字节)"
                            % (tid, pg, len(h)))
        return self._page_result(lst, pg, self._pagecount(h, pg))

    # ---------------- 详情 ----------------
    def _raw_urls(self, h):
        urls = []
        for cfg in CFG_RE.findall(h):
            try:
                d = json.loads(cfg)
            except Exception:
                continue
            u = ((d.get("video") or {}).get("url") or "").strip()
            if (u and not u.startswith("data:")
                    and re.search(r"\.m3u8|\.mp4", u, re.I)
                    and u not in urls):
                urls.append(u)
        return urls

    def detailContent(self, ids):
        aid = str(ids[0]).strip()
        if aid.startswith("51cg:"):
            aid = aid.split(":")[1]
        if not aid.isdigit():
            raise Exception("详情 id 不合法: %s" % aid)
        h = self._get("%s/archives/%s/" % (self.base, aid))

        title = ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        if m:
            title = _clean(m.group(1))
        if not title:
            m = re.search(r"<title>(.*?)</title>", h, re.S)
            title = _clean(m.group(1)).split(" - ")[0] if m else ""
        if not title:
            raise Exception("详情 %s 标题解析为空 (页面 %d 字节)"
                            % (aid, len(h)))

        pic = ""
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', h)
        if m:
            pic = m.group(1)
        if not pic:
            m = re.search(r'x-bg-loader-url="([^"]+)"', h)
            if m:
                pic = m.group(1)

        desc = ""
        i = h.find('<div class="post-content"')
        if i > 0:
            seg = h[i:i + 30000]
            seg = re.sub(r'<div class="txt-apps".*?</div>', "", seg, flags=re.S)
            txt = _clean(seg)
            txt = re.sub(r"(🔗|👉|📩|🌍|🔒|🎬|👥).{0,80}", " ", txt)
            desc = re.sub(r"\s{2,}", " ", txt)[:600].strip()

        urls = self._raw_urls(h)
        if not urls:
            raise Exception("详情 %s 未解析到 m3u8/mp4 (页面 %d 字节)"
                            % (aid, len(h)))
        # 多个 data-config = 多段, 如实标段, 不冒充合并正片
        eps = [("%s$51cg:%s:%d" % (
            "正片" if len(urls) == 1 else "第%d段" % (i + 1), aid, i))
            for i in range(len(urls))]

        tags = [_clean(x) for x in
                re.findall(r'post-card-tag[^>]*>([^<]+)<', h)]
        return {"list": [{
            "vod_id": aid,
            "vod_name": title,
            "vod_pic": self._pic(pic),
            "type_name": " / ".join(dict.fromkeys(tags))[:60] or "51吃瓜",
            "vod_year": "",
            "vod_area": "国产",
            "vod_remarks": "直连" if len(urls) == 1 else "%d段" % len(urls),
            "vod_actor": "",
            "vod_director": "",
            "vod_content": desc or title,
            "vod_play_from": "51吃瓜",
            "vod_play_url": "#".join(eps),
        }]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        m = re.match(r"^51cg:(\d+):(\d+)$", str(id or ""))
        if not m:
            raise Exception("播放 id 不合法: %s" % id)
        aid, idx = m.group(1), int(m.group(2))
        # 重取详情拿新鲜 auth_key 直链; 序号对不上就报错, 不播错段
        h = self._get("%s/archives/%s/" % (self.base, aid))
        urls = self._raw_urls(h)
        if idx >= len(urls):
            raise Exception("播放 %s 第%d段不存在 (详情只有 %d 段)"
                            % (aid, idx + 1, len(urls)))
        return {"parse": 0, "playUrl": "", "url": urls[idx],
                "header": json.dumps({"User-Agent": UA,
                                      "Referer": self.base + "/"})}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        key = (key or "").strip()
        if not key:
            return {"list": []}
        pg = max(1, int(pg or 1))
        url = "%s/search/%s/" % (self.base, urllib.parse.quote(key))
        if pg > 1:
            url = "%s/search/%s/%d/" % (self.base,
                                        urllib.parse.quote(key), pg)
        h = self._get(url)
        lst = self._cards(h)
        # 搜不到就如实空, 不扫分类冒充站内搜索结果
        return self._page_result(lst, pg, self._pagecount(h, pg) if lst else pg)
