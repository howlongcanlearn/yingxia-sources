#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SupJav TVBox 爬虫 (type=3 Python spider)
================================================================
数据源: supjav.com/zh 中文版 (WordPress supjav2 主题, Cloudflare 保护)
        英文站根路径标题全英文; /zh/ 为站方中文版, 同 post id、同一播放链。
        zh 页拿不到时回落英文页; 残留英文标题再批量机翻兜底 (失败保留原文)。
过盾:   页面走映匣宿主 net.req (cookie jar + CF solver)
播放链: 详情 data-link(hex)
        → supjav.php?l=<hex>        (需 Referer=详情页)
        → 页内 OLID 反转
        → supjav.php?c=<reversed>   (需 Referer=step1)
        → TV 线路: 明文 m3u8 (turboviplay, 分片伪装 PNG)
          FST 线路: packer 解包 → m3u8 (premilkyway)
          VOE 线路: 混淆 JSON 解包 → m3u8
          ST 线路: streamtape get_video 直链
        m3u8 一律走本机 localProxy 重写下发 (清单/分片/key 都在
        手机上取, 与取 token 同一出口 IP); 不再依赖任何第三方
        转流代理 (旧 py.fzcrym.link:1314 已失效: TCP 可连但
        TLS/HTTP 一律空回复, 封面/播放曾全灭于此)。
"""
import re
import json
import time
import base64
import codecs
import urllib.parse

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object

try:
    import requests
except Exception:
    requests = None

import urllib.request
import ssl

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

HOST = 'https://supjav.com'
BASE = HOST + '/zh'  # 中文版: /zh/ /zh/popular/ /zh/category/<x>/ /zh/?s= /zh/<id>.html
LK_BASE = 'https://lk1.supremejav.com/supjav.php'

# 分类严格对齐站点导航栏 (supjav.com 顶部 nav):
#   Home / Popular / Censored / Uncensored / Amateur / Chn Sub /
#   Reducing Mosaic / Eng Sub
# Maker / Cast / Genre 是索引页(不是影片列表), 不做分类
CATS = [
    ('__home', '最新'),
    ('__popular', '热门'),
    ('censored-jav', '有码'),
    ('uncensored-jav', '无码'),
    ('amateur', '素人'),
    ('chinese-subtitles', '中文字幕'),
    ('reducing-mosaic', '无码破解'),
    ('english-subtitles', '英文字幕'),
]

# 线路排序(数字越小越靠前): FST 第一, TV 最后
#   FST 480p, packer 解包 + token 绑 IP, localProxy 本机转流
#   VOE 720p/1080p, localProxy 本机转流
#   ST  streamtape mp4 直链, 播放器自跟 302 + Range
#   TV  1080p 但分片伪装 PNG, localProxy 逐片剥头, 开销最大 → 垫底
LINE_ORDER = {
    'VOE': 20,
    'FST': 0,
    'ST': 30,
    'TV': 90,
}

# 站点支持 ?sort=views 排序
SORTS = [
    {'key': 'sort', 'name': '排序',
     'value': [{'n': '最新', 'v': ''}, {'n': '最多观看', 'v': 'views'}]},
]


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'SupJav'
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
                self._sess.headers.update({'User-Agent': UA})
            except Exception:
                self._sess = None

    def getName(self):
        return self.name

    def init(self, extend=""):
        pass

    def destroy(self):
        pass

    # ---------------- localProxy 本机转流 ----------------
    # 旧版 FST/VOE 走第三方 /stream、TV 走 /sj_hls 转流, 该代理已死
    # (见文件头)。改走映匣 loopback localProxy (同 JavDay 约定:
    # getProxyUrl() + type/url 参数): 清单与分片都在手机上取, 与
    # playerContent 取 token 同一出口 IP, FST 的 IP 绑定不破;
    # TV 分片的 PNG 头在本机剥。失败一律回 502 暴露, 不喂假数据。

    def _proxy_url(self, kind, real_url, strip=False, referer=''):
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ''
        if not base:
            # 映匣宿主会把 loopback /proxy 占位重绑到本会话真实端口
            base = 'http://127.0.0.1:9978/proxy?do=py'
        sep = '&' if '?' in base else '?'
        u = base + sep + 'type=%s&url=%s' % (
            kind, urllib.parse.quote(real_url, safe=''))
        if strip:
            u += '&strip=1'
        if referer:
            u += '&ref=' + urllib.parse.quote(referer, safe='')
        if kind == 'm3u8':
            u += '&format=.m3u8'
        return u

    def _fetch_bytes(self, url, referer=''):
        """取二进制 (清单/分片/key)。宿主 net.req buffer=3 优先
        (content 直接是 bytes; 与取 token 同出口、同 cookie jar);
        Referer 不确定时依次试 [传入值, 无, supjav] —— 只在
        401/403/无响应时换, 404 等直接暴露。无宿主或全失败时
        urllib 兜底一次 (同为本机出口)。返回 (code, bytes)。"""
        refs = []
        for r in (referer, '', HOST + '/'):
            if r not in refs:
                refs.append(r)
        last = (0, b'')
        try:
            net = self.net
        except Exception:
            net = None
        if net is not None:
            for ref in refs:
                h = {'User-Agent': UA}
                if ref:
                    h['Referer'] = ref
                try:
                    r = net.req(url, {'headers': h, 'cookie': True,
                                      'timeout': 20000, 'buffer': 3})
                except Exception:
                    break
                try:
                    code = int(r.get('code') or 0)
                except Exception:
                    code = 0
                body = r.get('content') or b''
                if isinstance(body, str):
                    body = body.encode('latin1', 'ignore')
                if 200 <= code < 300 and body:
                    return code, body
                last = (code, body)
                if code and code not in (401, 403):
                    return last
        # urllib 兜底 (离线/无宿主时也走这条)
        try:
            h = {'User-Agent': UA}
            if referer:
                h['Referer'] = referer
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=20,
                                        context=ctx) as resp:
                body = resp.read()
                if body:
                    return resp.getcode() or 200, body
        except Exception:
            pass
        return last

    @staticmethod
    def _strip_png_head(data):
        """TV 分片剥 PNG 头: 载荷是 PNG 后面缀的 TS。
        先按 PNG chunk 结构定位 IEND 后的载荷 (加密分片也适用);
        结构对不上再按 TS 同步字 0x47 (间隔 188) 定位; 再不行
        找 fMP4 的 ftyp。都找不到回 b'' —— 上层回 502 暴露失败,
        绝不把 PNG 原样喂给播放器装成功。"""
        if not data:
            return b''
        if data[0:1] == b'\x47' and (len(data) < 189
                                     or data[188:189] == b'\x47'):
            return data
        if len(data) > 8 and data[4:8] == b'ftyp':
            return data
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            pos = 8
            while pos + 8 <= len(data):
                length = int.from_bytes(data[pos:pos + 4], 'big')
                ctype = data[pos + 4:pos + 8]
                end = pos + 8 + length + 4
                if end > len(data):
                    break
                if ctype == b'IEND':
                    return data[end:]
                pos = end
        idx = data.find(b'\x47')
        while 0 <= idx < 1048576 and idx + 376 < len(data):
            if (data[idx + 188] == 0x47 and data[idx + 376] == 0x47
                    and (idx + 564 >= len(data)
                         or data[idx + 564] == 0x47)):
                return data[idx:]
            idx = data.find(b'\x47', idx + 1)
        f = data.find(b'ftyp', 0, 65536)
        if f >= 4:
            return data[f - 4:]
        return b''

    @staticmethod
    def _is_m3u8_url(url):
        try:
            return urllib.parse.urlsplit(url).path.lower().endswith('.m3u8')
        except Exception:
            return '.m3u8' in (url or '').lower()

    def _rewrite_m3u8(self, text, base_url, strip=False, referer=''):
        """清单重写: 变体清单递归走 m3u8, KEY/MAP/分片各归其类,
        相对地址先 urljoin 成绝对再包 localProxy。"""
        out = []
        for line in text.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith('#'):
                def _sub(m, _s=s):
                    absu = urllib.parse.urljoin(base_url, m.group(1))
                    if self._is_m3u8_url(absu):
                        kind = 'm3u8'
                    elif _s.startswith('#EXT-X-KEY'):
                        kind = 'key'
                    else:
                        kind = 'ts'
                    return 'URI="%s"' % self._proxy_url(
                        kind, absu, strip, referer)
                out.append(re.sub(r'URI="([^"]+)"', _sub, s))
                continue
            absu = urllib.parse.urljoin(base_url, s)
            kind = 'm3u8' if self._is_m3u8_url(absu) else 'ts'
            out.append(self._proxy_url(kind, absu, strip, referer))
        return '\n'.join(out) + '\n'

    def localProxy(self, param):
        try:
            p = param if isinstance(param, dict) else {}
            kind = str(p.get('type') or '')
            url = str(p.get('url') or '')
            strip = str(p.get('strip') or '') == '1'
            referer = str(p.get('ref') or '')
            if kind not in ('m3u8', 'ts', 'key') or not url.startswith(
                    ('http://', 'https://')):
                return [404, 'text/plain', b'']
            code, body = self._fetch_bytes(url, referer)
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain',
                        ('upstream %s failed: %s'
                         % (kind, code or 'no response')).encode()]
            if kind == 'key':
                return [200, 'application/octet-stream', body]
            head = body[:1024].lstrip(b'\xef\xbb\xbf \t\r\n')
            if head.startswith(b'#EXTM3U'):
                # kind 只是提示: 变体清单无 .m3u8 后缀时靠内容识别
                text = body.decode('utf-8', 'ignore')
                return [200, 'application/vnd.apple.mpegurl',
                        self._rewrite_m3u8(text, url, strip,
                                           referer).encode('utf-8')]
            if kind == 'm3u8':
                return [502, 'text/plain',
                        b'upstream playlist is not m3u8']
            if strip or body[:8] == b'\x89PNG\r\n\x1a\n':
                body = self._strip_png_head(body)
                if not body:
                    return [502, 'text/plain',
                            b'segment: no TS payload after PNG head']
            if len(body) > 8 and body[4:8] == b'ftyp':
                mime = 'video/mp4'
            elif body[0:1] == b'\x47':
                mime = 'video/mp2t'
            else:
                mime = 'application/octet-stream'
            return [200, mime, body]
        except Exception as e:
            return [500, 'text/plain', str(e)[:200].encode('utf-8',
                                                           'ignore')]

    def isVideoFormat(self, url):
        return bool(url and re.search(r'\.(m3u8|mp4|ts)(\?|$)', url, re.I))

    # ---------------- 网络层 ----------------
    def _get(self, url, timeout=60):
        """requests 优先, urllib 兜底"""
        if self._sess is not None:
            try:
                r = self._sess.get(url, timeout=timeout, verify=False)
                if r.status_code == 200:
                    return r.text
            except Exception:
                pass
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            return urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode('utf-8', 'replace')
        except Exception:
            return ''

    _cf_blocked = False
    _cf_code = 0

    def _cf_item(self):
        return {'vod_id': 'search@cf-blocked', 'vod_name': '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）',
                'vod_pic': '', 'vod_remarks': '点此无内容，换节点后重新进入',
                'vod_tag': 'folder', 'vod_play_from': '', 'vod_play_url': ''}

    def _page(self, url, retries=2, quick=False):
        # 映匣宿主 net.req (cookie:True, cookie jar + CF solver)。
        # 预算: 主域 18s + solver 后重试 18s + 镜像 supjav.net/.org
        # 各 7s, 单页最坏 50s; quick (搜索/展开) 主域 12s+8s 不试
        # 镜像, 最坏 20s。全失败置 _cf_blocked 供上层可见报错,
        # 不再静默空。镜像页链接域名归一回 supjav.com 供解析。
        if quick:
            attempts = [(url, 12000), (url, 8000)]
        else:
            attempts = [(url, 18000), (url, 18000)]
            for m in ('supjav.net', 'supjav.org'):
                if 'supjav.com' in url:
                    attempts.append((url.replace('supjav.com', m), 7000))
        self._cf_blocked = False
        self._cf_code = 0
        for u, tmo in attempts:
            try:
                r = self.net.req(u, {"headers": {"User-Agent": UA},
                                     "cookie": True, "timeout": tmo})
                html = r.get("content") or ""
                if isinstance(html, (bytes, bytearray)):
                    html = html.decode('utf-8', 'ignore')
                code = r.get("code") or 0
                if html and 'Just a moment' not in html and len(html) > 3000:
                    self._cf_blocked = False
                    return html.replace('supjav.net', 'supjav.com').replace('supjav.org', 'supjav.com')
                if code in (403, 503) or 'Just a moment' in html or 'cf-chl' in html:
                    self._cf_blocked = True
                    self._cf_code = code
            except Exception:
                continue
        if not self._cf_blocked:
            self._cf_blocked = True   # 全空也按取页失败可见报错
        return ''

    def _stream(self, url, referer='', timeout=90):
        try:
            h = {"User-Agent": UA}
            if referer:
                h["Referer"] = referer
            r = self.net.req(url, {"headers": h, "cookie": True, "timeout": 30000})
            return r.get("content") or ""
        except Exception:
            return ''

    # 播放地址解析缓存: 三跳解析(?l= → OLID 反转 → ?c=)每次要 3~6s,
    # 用户切线路/重进详情会反复付这个成本。token 有效期远大于 90s, 可安全缓存。
    _PLAY_CACHE = {}
    _PLAY_TTL = 90

    @classmethod
    def _play_cache_get(cls, key):
        v = cls._PLAY_CACHE.get(key)
        if not v:
            return None
        if time.time() - v[0] > cls._PLAY_TTL:
            cls._PLAY_CACHE.pop(key, None)
            return None
        return v[1]

    @classmethod
    def _play_cache_put(cls, key, val):
        cls._PLAY_CACHE[key] = (time.time(), val)
        if len(cls._PLAY_CACHE) > 60:
            for k in sorted(cls._PLAY_CACHE,
                            key=lambda x: cls._PLAY_CACHE[x][0])[:20]:
                cls._PLAY_CACHE.pop(k, None)


    # ---------------- 解析层 ----------------

    @staticmethod
    def _pic(raw):
        """封面直链 + TVBox @Headers 后缀 (映匣 PosterResource 解析)。
        旧版走第三方图片代理补 UA, 该代理已失效 → 列表/详情全无
        封面。img.supjav.com 无 UA 403,
        故直链带 User-Agent+Referer 后缀, 映匣图片加载器会带上。"""
        pic = (raw or '').strip().replace('&amp;', '&')
        if pic.startswith('//'):
            pic = 'https:' + pic
        if not pic.startswith('http'):
            return ''
        return pic + '@Headers=' + json.dumps(
            {'User-Agent': UA, 'Referer': HOST + '/'}, ensure_ascii=False)

    def _cards(self, html, translate=True):
        """列表卡片: <div class="post"> 块 → 去重列表。
        translate=False 只解析不机翻, 供搜索探路时查精确番号,
        免得 zh/en 两页各烧一轮机翻时限。"""
        out, seen = [], set()
        blocks = re.split(r'<div class="post">', html)[1:]
        for b in blocks:
            m = re.search(r'href="' + re.escape(HOST) + r'(?:/zh)?/(\d+)\.html"', b)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            t = re.search(r'title="([^"]+)"', b)
            title = t.group(1) if t else ''
            title = (title.replace('&amp;', '&').replace('&#8217;', "'")
                     .replace('&quot;', '"').replace('&#8211;', '-')).strip()
            if not title:
                continue
            seen.add(vid)
            pic = ''
            # 站点用 lazy-load: 真实地址在 data-original/data-src/data-lazy-src,
            # src 可能是 data: 占位符; zh 卡片结构同英文版, 另兜底 srcset/背景图
            for pat in (r'<img[^>]+data-original=["\']([^"\']+)',
                        r'<img[^>]+data-lazy-src=["\']([^"\']+)',
                        r'<img[^>]+data-src=["\']([^"\']+)',
                        r'<img[^>]+srcset=["\']([^"\'\s,]+)',
                        r'<img[^>]+src=["\']((?:https?:)?//[^"\']+)',
                        r'background-image:\s*url\(["\']?([^)"\']+)'):
                pm = re.search(pat, b)
                if pm and not pm.group(1).startswith('data:'):
                    pic = pm.group(1)
                    break
            pic = self._pic(pic)
            # 番号: 标题里的 ABC-123 / FC2PPV 1234567
            code = ''
            cm = re.search(r'\b([A-Z]{2,6}-?\d{2,6}|FC2PPV[\s-]?\d{5,8})\b', title)
            if cm:
                code = cm.group(1)
            out.append({
                'vod_id': vid,
                'vod_name': title[:90],
                'vod_pic': pic,
                'vod_remarks': code,
            })
        # zh 版标题应已是中文; 个别残留英文批量机翻, 失败保留原文, 不拖空列表
        if translate:
            try:
                tr = self._tr_many([it['vod_name'] for it in out[:40]])
                for it in out:
                    it['vod_name'] = tr.get(it['vod_name'].strip(), it['vod_name'])
            except Exception:
                pass
        return out

    @staticmethod
    def _pagecount(html, cur):
        nums = [int(x) for x in re.findall(r'/page/(\d+)', html)]
        if not nums:
            return cur
        mx = max(nums)
        return mx if 0 < mx <= 5000 else cur

    @staticmethod
    def _unpack(text):
        """Dean Edwards packer 解包"""
        m = re.search(r"}\('(.*?)',(\d+),(\d+),'(.*?)'\.split\('\|'\)", text, re.S)
        if not m:
            return ''
        payload, base, count, keys = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4).split('|')
        try:
            payload = payload.encode().decode('unicode_escape')
        except Exception:
            pass
        digits = '0123456789abcdefghijklmnopqrstuvwxyz'

        def enc(num):
            out = ''
            while num > 0:
                out = digits[num % base] + out
                num //= base
            return out or '0'

        table = {}
        for i in range(count):
            if i < len(keys) and keys[i]:
                table[enc(i)] = keys[i]
        return re.sub(r'\b\w+\b', lambda mm: table.get(mm.group(0), mm.group(0)), payload)

    def _list_html(self, path):
        """path 以 / 开头 (不含语言前缀): 先 zh 版, 无卡片再回落英文版。"""
        html = self._page(BASE + path)
        if self._cards(html):
            return html
        if getattr(self, '_cf_blocked', False):
            return html   # 已确认 CF 拦: 不再叠重试/英文站耗预算
        en = self._page(HOST + path)
        return en if self._cards(en) else html

    @staticmethod
    def _has_code(text, code):
        norm = lambda t: re.sub(r'[^a-z0-9]', '', str(t or '').lower())
        return bool(norm(code)) and norm(code) in norm(text)

    def _search_html(self, path, key):
        """搜索专用取页: 番号精确命中优先。
        旧版走 _list_html: zh 无卡片先重试两轮才试英文站, 每轮
        _page 宿主过盾最长 55s, 在 JavDB 详情 25s 展开预算里
        supjav 必然超时; 且 zh 模糊搜索有卡片但无精确番号时
        直接返回, 永不试英文站。现: zh 一次 -> 精确命中即用;
        无精确命中立即试英文站一次; 都无精确命中用有卡片的
        (zh 优先, 标题中文); 两边都空才 zh 再试一轮 (CF 间歇)。"""
        zh = self._page(BASE + path, quick=True)
        zh_cards = self._cards(zh, translate=False)
        if any(self._has_code(it['vod_name'], key) for it in zh_cards):
            return zh
        if getattr(self, '_cf_blocked', False) and not zh_cards:
            return zh   # CF 拦时英文站同盾, 不叠加超时
        en = self._page(HOST + path, quick=True)
        en_cards = self._cards(en, translate=False)
        if any(self._has_code(it['vod_name'], key) for it in en_cards):
            return en
        if zh_cards:
            return zh
        if en_cards:
            return en
        zh = self._page(BASE + path, quick=True)
        return zh if self._cards(zh, translate=False) else en

    # ---------------- 标题机翻兜底 (同 sextb 版: 批量/时限/熔断) ----------------
    _tr_cache = {}
    _tr_fail = set()
    _tr_dead_until = 0

    def _tr_request(self, q):
        try:
            u = ("https://clients5.google.com/translate_a/t"
                 "?client=dict-chrome-ex&sl=auto&tl=zh-CN&q="
                 + urllib.parse.quote(q))
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=2).read().decode("utf-8", "ignore")
            data = json.loads(raw)
            out = data[0] if isinstance(data, list) and data else ""
            if out:
                return out
            raise ValueError("empty")
        except Exception:
            u = ("https://translate.googleapis.com/translate_a/single"
                 "?client=gtx&sl=auto&tl=zh-CN&dt=t&q=" + urllib.parse.quote(q))
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=2).read().decode("utf-8", "ignore")
            data = json.loads(raw)
            return "".join(seg[0] for seg in data[0] if seg and seg[0])

    @staticmethod
    def _tr_needed(t):
        # 已含汉字 (中文/日文标题) 不翻; 纯英文才翻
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
        result = {}
        if time.time() < self._tr_dead_until:
            return {str(n or "").strip(): str(n or "").strip() for n in names}
        deadline = time.time() + 4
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
                lines = [x.strip() for x in out.split("\n")]
                if len(lines) != len(chunk) or not all(lines):
                    raise ValueError("line count mismatch")
                for src, dst in zip(chunk, lines):
                    self._tr_cache[src] = dst
                    result[src] = dst
            except Exception:
                Spider._tr_dead_until = time.time() + 1800
                for rest in chunks[idx:]:
                    for src in rest:
                        self._tr_fail.add(src)
                        result[src] = src
                break
        return result

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter):
        classes = [{'type_id': cid, 'type_name': cname} for cid, cname in CATS]
        # 只有真实 /category/ 分类支持 ?sort=views, 首页/热门不支持
        filters = {}
        for cid, _ in CATS:
            if not cid.startswith('__'):
                filters[cid] = SORTS
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        items = self._cards(self._list_html('/'))
        if not items and getattr(self, '_cf_blocked', False):
            items = [self._cf_item()]
        return {'list': items}

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, int(pg or 1))
        tid = str(tid).strip()
        ext = extend if isinstance(extend, dict) else {}
        sort = str(ext.get('sort') or '').strip()

        # 站点导航里的 Home / Popular 不是 /category/ 路径
        if tid == '__home':
            path = '/' if page == 1 else '/page/%d/' % page
        elif tid == '__popular':
            path = ('/popular/' if page == 1
                    else '/popular/page/%d/' % page)
        else:
            # 尾斜杠形式更稳（无斜杠更容易触发 CF challenge）
            path = '/category/' + tid + ('/' if page == 1 else '/page/%d/' % page)
            if sort:
                path += '?sort=' + urllib.parse.quote(sort)

        html = self._list_html(path)
        items = self._cards(html)
        if not items and getattr(self, '_cf_blocked', False):
            items = [self._cf_item()]
        return {
            'page': page,
            'pagecount': self._pagecount(html, page),
            'limit': len(items) or 24,
            'total': len(items),
            'list': items,
        }

    def searchContent(self, key, quick, pg="1"):
        # key 是番号 (JavDB 展开传的也是番号, 不是影片全称):
        # WordPress ?s=SNOS-334 模糊匹配, 精确番号排最前
        # (LTX 精确版再优先), 免得同系列其他番号占满首屏。
        page = max(1, int(pg or 1))
        kw = urllib.parse.quote(str(key).strip())
        path = ('/?s=' + kw) if page == 1 else ('/page/%d/?s=%s' % (page, kw))
        html = self._search_html(path, str(key).strip())
        items = self._cards(html)

        def rank(it):
            exact = self._has_code(it['vod_name'], key)
            ltx = 'ltx' in it['vod_name'].lower()
            return (0 if exact and ltx else 1 if exact else 2)
        items = sorted(items, key=rank)  # 稳定排序, 同级保持站方原序
        if not items and getattr(self, '_cf_blocked', False):
            items = [self._cf_item()]   # folder 标记, JavDB 展开会跳过
        return {
            'page': page,
            'pagecount': self._pagecount(html, page),
            'limit': len(items) or 24,
            'total': len(items),
            'list': items,
        }

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids)
        vid = re.sub(r'\D', '', vid.split('/')[-1].replace('.html', '')) or vid
        durl = BASE + '/' + vid + '.html'
        html = self._page(durl)
        if 'data-link="' not in html and not getattr(self, '_cf_blocked', False):
            en = self._page(HOST + '/' + vid + '.html')
            if 'data-link="' in en:
                html = en

        title = ''
        tm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if tm:
            title = re.sub(r'<[^>]+>', '', tm.group(1))
            title = (title.replace('&amp;', '&').replace('&#8217;', "'")
                     .replace('&#8211;', '-')).strip()

        pic = ''
        pm = re.search(r'background-image:\s*url\((https://img\.supjav\.com/[^)]+)\)', html)
        if pm:
            pic = pm.group(1)
        if not pic:
            # 兜底: 页内任意 img.supjav.com 图片
            im = re.search(r'(https://img\.supjav\.com/[^\s"\'<>)]+\.(?:jpg|jpeg|png|webp)[^\s"\'<>)]*)',
                           html, re.I)
            if im:
                pic = im.group(1)
        pic = self._pic(pic)

        views = ''
        vm = re.search(r'<span class="views">([^<]+)</span>', html)
        if vm:
            views = vm.group(1).strip()

        # 标签 / 演员
        tags = []
        for _kind, slug in re.findall(r'href="' + re.escape(HOST) + r'(?:/zh)?/(tag|actress)/([^"/]+)', html):
            s = slug.replace('-', ' ').strip()
            if s and s not in tags:
                tags.append(s)
        year = ''
        ym = re.search(r'/images/(\d{4})/', html)
        if ym:
            year = ym.group(1)

        # 线路: data-link
        links = re.findall(r'data-link="([0-9a-f]{40,})"', html)
        names = re.findall(r'data-link="[0-9a-f]{40,}"[^>]*>([^<]{1,12})<', html)
        pairs = []
        for i, lk in enumerate(links):
            nm = names[i].strip() if i < len(names) else ('线路%d' % (i + 1))
            pairs.append((nm, '正片$%s|%s' % (vid, lk)))

        # 线路排序: FST 第一, TV 垫底(需逐片剥 PNG 头)
        # 数字越小越靠前, 未列出的线路排中间
        def _rank(nm):
            u = nm.strip().upper()
            return LINE_ORDER.get(u, 50)

        pairs.sort(key=lambda x: _rank(x[0]))
        froms = [p[0] for p in pairs]
        urls = [p[1] for p in pairs]

        title = self._tr(title)
        content = title
        if tags:
            content += '\n标签: ' + ', '.join(tags[:10])

        if not froms and getattr(self, '_cf_blocked', False):
            views = '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）'
            content = (content + '\n' + views)[:600]
        vod = {
            'vod_id': vid,
            'vod_name': title or ('SupJav ' + vid),
            'vod_pic': pic,
            'vod_year': year,
            'vod_remarks': views,
            'vod_content': content[:600],
            'vod_play_from': '$$$'.join(froms) if froms else 'SupJav',
            'vod_play_url': '$$$'.join(urls) if urls else ('⚠CF验证未通过$%s|' % vid),
        }
        return {'list': [vod]}

    @staticmethod
    def _voe_decode(html):
        """VOE 系(tracylocalschool.com 等)混淆解包 → 返回 config dict

        混淆链路(实测): <script type="application/json"> 里的 payload
          1. 去掉哨兵串 @$ ^^ ~@ %? *~ !! #&
          2. rot13
          3. base64 解码
          4. 每字符 -3 (shift)
          5. 整串反转
          6. base64 解码 → JSON
        """
        m = re.search(
            r'<script[^>]*type=["\']application/json["\'][^>]*>(.*?)</script>',
            html or '', re.S)
        if not m:
            return {}
        blk = m.group(1).strip()
        try:
            j = json.loads(blk)
            raw = j[0] if isinstance(j, list) and j else blk
        except Exception:
            raw = blk

        s = str(raw)
        for k in ('@$', '^^', '~@', '%?', '*~', '!!', '#&'):
            s = s.replace(k, '_')
        s = s.replace('_', '')

        def b64d(x):
            x = re.sub(r'[^A-Za-z0-9+/=]', '', x)
            x += '=' * (-len(x) % 4)
            return base64.b64decode(x).decode('utf-8', 'replace')

        try:
            t = b64d(codecs.encode(s, 'rot13'))
            t = ''.join(chr(ord(c) - 3) for c in t)
            t = b64d(t[::-1])
            cfg = json.loads(t)
            return cfg if isinstance(cfg, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _origin(url):
        try:
            u = urllib.parse.urlsplit(url)
            return '%s://%s/' % (u.scheme, u.netloc) if u.netloc else ''
        except Exception:
            return ''

    def _extract_stream(self, s2, ref):
        """从 step2 页面抽取播放地址。返回 (m3u8, direct_mp4, referer)
        referer = embed 页 origin, localProxy 取清单/分片时优先试。

        supjav 四条线路各不相同:
          TV  turboviplay  → 页内明文 m3u8
          FST premilkyway  → packer 解包后 m3u8
          ST  streamtape   → 二跳 embed 页, robotlink 拼接 get_video 直链
          VOE tracylocal.. → 二跳 + application/json 六层混淆, 取 source(m3u8)
        """
        # 1) 明文 m3u8
        hits = re.findall(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', s2)
        if hits:
            return hits[0], '', self._origin(LK_BASE)

        # 2) packer 解包
        if 'eval(function(p,a,c,k,e' in s2:
            dec = self._unpack(s2)
            hits = re.findall(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', dec)
            if hits:
                return hits[0], '', self._origin(LK_BASE)

        # 3) Streamtape: /e/<id> → robotlink 拼 get_video
        em = re.search(r'https?://streamtape\.com/e/([A-Za-z0-9]+)', s2)
        if em:
            eurl = 'https://streamtape.com/e/%s/' % em.group(1)
            page = self._stream(eurl, referer=HOST + '/')
            for pat in (r"innerHTML\s*=\s*'([^']+)'\s*\+\s*\('([^']+)'\)"
                        r"\.substring\((\d+)\)",
                        r'innerHTML\s*=\s*"([^"]+)"\s*\+\s*\("([^"]+)"\)'
                        r'\.substring\((\d+)\)'):
                mm = re.search(pat, page or '')
                if not mm:
                    continue
                link = mm.group(1) + mm.group(2)[int(mm.group(3)):]
                if link.startswith('//'):
                    link = 'https:' + link
                if 'dl=' not in link:
                    link += ('&dl=1' if '?' in link else '?dl=1')
                return '', link, ''

        # 4) VOE 系: 二跳后解混淆 JSON
        tgt = re.findall(r"window\.location\.href\s*=\s*'([^']+)'", s2)
        tgt += re.findall(r'https?://[a-z0-9.-]+/e/[a-z0-9]{8,}', s2)
        if tgt:
            page = self._stream(tgt[0], referer=ref)
            cfg = self._voe_decode(page)
            src = str(cfg.get('source') or '')
            if '.m3u8' in src:
                return src, '', self._origin(tgt[0])
            dau = str(cfg.get('direct_access_url') or '')
            if dau.startswith('http'):
                return '', dau, ''
            if src.startswith('http'):
                return '', src, ''

        return '', '', ''

    def playerContent(self, flag, id, vipFlags):
        raw = str(id)
        vid, _, lk = raw.partition('|')
        vid = re.sub(r'\D', '', vid) or vid
        detail = HOST + '/' + vid + '.html'
        fail = {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0}

        if not lk:
            return fail

        # 命中解析缓存直接返回（三跳解析要 3~6s，切线路/重进详情不必重付）
        cached = self._play_cache_get(lk)
        if cached:
            return cached

        # step1: supjav.php?l=<hex>  (Referer=详情页) → 页内 OLID 反转
        s1_url = LK_BASE + '?l=' + lk
        s1 = self._stream(s1_url, referer=detail)
        olid = ''
        om = re.search(r"var\s+OLID\s*=\s*'([0-9a-f]{40,})'", s1 or '')
        if om:
            olid = om.group(1)[::-1]
        else:
            olid = lk[::-1]   # 兜底: JS 逻辑固定为反转 data-link

        # step2: supjav.php?c=<reversed>  (Referer=step1) → 各家播放页
        s2 = self._stream(LK_BASE + '?c=' + olid, referer=s1_url)
        if not s2:
            return fail

        m3u8, direct, referer = self._extract_stream(s2, s1_url)

        if not m3u8 and not direct:
            return fail

        if direct:
            # Streamtape / VOE mp4 直链:
            #  - get_video 链接本身不绑 IP (VPS 取也 200), 但 302 终点
            #    tapecontent.net 绑 IP (VPS 取 403)
            #  - 不能走 localProxy 转流: 会把整个 mp4(1.6GB) 读进内存
            #  → 直接把 get_video 链接交 TVBox, 由播放器自己跟 302 并发 Range 请求,
            #    这样最终 IP 就是 TVBox 自己的 IP, 与 302 签发方一致
            res = {
                'parse': 0,
                'playUrl': '',
                'url': direct,
                'jx': 0,
                'header': {'User-Agent': UA, 'Referer': HOST + '/'},
            }
            self._play_cache_put(lk, res)
            return res

        m3u8 = m3u8.replace('\\/', '/').replace('&amp;', '&')

        # 线路差异处理 (一律本机 localProxy, 无第三方代理):
        #  - premilkyway (FST) / VOE: 清单+分片在手机上取, 与取
        #    token 同一出口 IP, IP 绑定不破 (旧第三方代理反而是
        #    异 IP 取流)
        #  - turbosplayer (TV): 分片伪装成 image/png 托在
        #    googleusercontent, strip=1 让 localProxy 逐片剥 PNG 头
        low = m3u8.lower()
        strip = 'turbosplayer' in low or 'turboviplay' in low
        play = self._proxy_url('m3u8', m3u8, strip=strip,
                               referer=referer)

        res = {
            'parse': 0,
            'playUrl': '',
            'url': play,
            'jx': 0,
            'header': {'User-Agent': UA},
        }
        self._play_cache_put(lk, res)
        return res
