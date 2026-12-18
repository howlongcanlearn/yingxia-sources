#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JAVYW TVBox 爬虫 (type=3 Python spider)
================================================================
数据源: javyw.com (Bootstrap 列表站, 直连可达, 无 CF 墙时 requests
        亦可; 页面一律宿主 net.req 优先 —— cookie jar + CF solver,
        body 在 content 不是 text —— 失败再 requests 兜底)
分类:   /category/<slug>[/page/N], LTX 破解置顶
        (ltx-reduce-mosaic 实测 17 页 × 48 ≈ 781 部)
搜索:   /search.php?s=<kw>[&page=N]; 番号精确重排:
        LTX 版 > 原版 > 破解版 > 中字 > 英字 > 其它含番号
详情:   /<slug> 页内 hidden #links = base64(链接1,,,链接2),
        与站内 #SV1/#SV2 按钮一一对应 (get_link.php 只是按序号
        选取, 故直接解码, 不必再 POST)。同族多链接是分集
        (实测 SNOS-334 LTX 两集各 ~80min, 合计=详情 160min;
        FC2 双链接标题 _1/_2), 异族是备线 —— 按族分组:
        一族一条线; 族内多链接合并为一集正片 (localProxy 拼 HLS, 字幕按全片时长匹配), 分段保留备选。
播放链: ① vidhigh 族 (vidhigh-play.com/e/<slug>, 及
        earnvidjavgg.xyz/v/<id> 302 到 vidhigh-play.com/<slug>):
        AES-128-CBC 加密 slug (key=固定串码点 hex + UTC 天数,
        iv=固定盐码点 hex + hostname hex, 各截/补 32 hex)
        → GET /api/stream/tracking?c=<hex>&transport=body
        → 响应头 x-tracking 为加密 JSON, 同 key/iv 解密
        → stream.hls = master.txt (1080p/720p/540p + 独立音轨,
        fMP4 分片伪装 .woff/.woff2; tiktok 线实测 403 不用)
        master.txt 走本机 localProxy 重写下发 (清单/分片都在
        手机上取)。iOS Python 无 cryptography, AES 纯 Python 实现。
        ② javstreamhq.xyz/e/<id> (StreamHG/XFileSharing):
        页内 packer 解包 var links, 取 hls4 相对
        /stream/.../master.m3u8 (token 短时效, 播放时现解;
        hls2/hls3 实测 404, 仅 hls4 缺失时才试)。
        ③ 其它未知 embed 域: 抓页找明文 m3u8/mp4, 找不到
        返回空 url 暴露失败, 不喂假地址。
去推广: 只收站内 /<slug> 的 post-entry-1 卡片, 外链/Telegram/
        广告卡一律丢弃; 详情不带站方推广文案。
"""
import re
import json
import time
import base64
import html as html_mod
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
HOST = 'https://javyw.com'

# LTX 置顶, 其余对齐站内 /categories 实有 slug
CATS = [
    ('ltx-reduce-mosaic', 'LTX 破解'),
    ('ltx-demosaic', 'LTX 去码'),
    ('__new', '最新'),
    ('__featured', '精选'),
    ('reduce-mosaic', '破解'),
    ('chinese-subtitle', '中文字幕'),
    ('english-subtitle-reduce-mosaic', '英字+破解'),
    ('english-subtitle', '英文字幕'),
    ('censored', '有码'),
    ('uncensored', '无码'),
    ('decensored', '去码'),
    ('fc2-reduce-mosaic', 'FC2 破解'),
    ('fc2-uncensored', 'FC2 无码'),
    ('amateur-censored', '素人有码'),
]

# 非影片 slug (导航/索引页), 卡片解析时排除
RESERVED = {'new-post', 'featured', 'genres', 'categories', 'actors',
            'search', 'search.php', 'category', 'genre', 'actor'}


# ---------------- 纯 Python AES-128-CBC (iOS 无 cryptography) ----------------
def _aes_tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= (q << 1) & 0xFF
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[p] = (s ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


_SBOX, _INV_SBOX = _aes_tables()
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def _xtime(a):
    return ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expand_key(key):
    w = list(key)
    for i in range(4, 44):
        t = w[(i - 1) * 4:i * 4]
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 4 - 1], _SBOX[t[2]],
                 _SBOX[t[3]], _SBOX[t[0]]]
        for j in range(4):
            w.append(w[(i - 4) * 4 + j] ^ t[j])
    return w


def _add_rk(s, w, rnd):
    for i in range(16):
        s[i] ^= w[rnd * 16 + i]


def _shift_rows(s):
    return [s[0], s[5], s[10], s[15], s[4], s[9], s[14], s[3],
            s[8], s[13], s[2], s[7], s[12], s[1], s[6], s[11]]


def _inv_shift_rows(s):
    return [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11],
            s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]


def _mix_cols(s):
    out = [0] * 16
    for c in range(4):
        a = s[c * 4:c * 4 + 4]
        out[c * 4] = _gmul(a[0], 2) ^ _gmul(a[1], 3) ^ a[2] ^ a[3]
        out[c * 4 + 1] = a[0] ^ _gmul(a[1], 2) ^ _gmul(a[2], 3) ^ a[3]
        out[c * 4 + 2] = a[0] ^ a[1] ^ _gmul(a[2], 2) ^ _gmul(a[3], 3)
        out[c * 4 + 3] = _gmul(a[0], 3) ^ a[1] ^ a[2] ^ _gmul(a[3], 2)
    return out


def _inv_mix_cols(s):
    out = [0] * 16
    for c in range(4):
        a = s[c * 4:c * 4 + 4]
        out[c * 4] = (_gmul(a[0], 14) ^ _gmul(a[1], 11)
                      ^ _gmul(a[2], 13) ^ _gmul(a[3], 9))
        out[c * 4 + 1] = (_gmul(a[0], 9) ^ _gmul(a[1], 14)
                          ^ _gmul(a[2], 11) ^ _gmul(a[3], 13))
        out[c * 4 + 2] = (_gmul(a[0], 13) ^ _gmul(a[1], 9)
                          ^ _gmul(a[2], 14) ^ _gmul(a[3], 11))
        out[c * 4 + 3] = (_gmul(a[0], 11) ^ _gmul(a[1], 13)
                          ^ _gmul(a[2], 9) ^ _gmul(a[3], 14))
    return out


def _aes_block(block, w, decrypt=False):
    s = list(block)
    if not decrypt:
        _add_rk(s, w, 0)
        for rnd in range(1, 10):
            s = _mix_cols(_shift_rows([_SBOX[b] for b in s]))
            _add_rk(s, w, rnd)
        s = _shift_rows([_SBOX[b] for b in s])
        _add_rk(s, w, 10)
    else:
        _add_rk(s, w, 10)
        for rnd in range(9, 0, -1):
            s = _inv_shift_rows([_INV_SBOX[b] for b in s])
            _add_rk(s, w, rnd)
            s = _inv_mix_cols(s)
        s = _inv_shift_rows([_INV_SBOX[b] for b in s])
        _add_rk(s, w, 0)
    return bytes(s)


def _aes_cbc(data, key, iv, decrypt=False):
    w = _expand_key(key)
    if not decrypt:
        pad = 16 - len(data) % 16
        data = data + bytes([pad]) * pad
    out = b''
    prev = iv
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        if len(chunk) < 16:
            raise ValueError('bad ciphertext length')
        if decrypt:
            dec = _aes_block(chunk, w, True)
            out += bytes(a ^ b for a, b in zip(dec, prev))
            prev = chunk
        else:
            x = bytes(a ^ b for a, b in zip(chunk, prev))
            prev = _aes_block(x, w, False)
            out += prev
    if decrypt:
        pad = out[-1]
        if pad < 1 or pad > 16 or out[-pad:] != bytes([pad]) * pad:
            raise ValueError('bad padding')
        out = out[:-pad]
    return out


# vidhigh 前端 Ie 类的固定串 (keyChars/saltChars 码点 hex 拼接)
_VH_KEY_CHARS = ['𝕊', '𝔼', '𝕮', '𝚁', '𝔼', '𝚃', '𝓚', '𝓔', '𝓨',
                 '𝟙', '𝟚', '𝟛']
_VH_SALT_CHARS = ['🔐', '🗝️', '🔑', '🚪', '🛡️', '⚡']


def _vh_key_iv(hostname, day_offset=0):
    e = ''.join(format(ord(c), 'x') for c in _VH_KEY_CHARS)
    e += format(int(time.time() * 1000 // 86400000) + day_offset, 'x')
    key_hex = e[:32].ljust(32, '0')
    n = ''.join(format(ord(c[0]), 'x') for c in _VH_SALT_CHARS)
    n += ''.join(format(b, '02x') for b in hostname.encode('utf-8'))
    iv_hex = n[:32].ljust(32, '0')
    return bytes.fromhex(key_hex), bytes.fromhex(iv_hex)


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'JAVYW'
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

    def isVideoFormat(self, url):
        return bool(url and re.search(
            r'\.(m3u8|mp4|ts|txt)(\?|$)', url, re.I))

    def manualVideoCheck(self):
        return False

    # ---------------- 网络层: 宿主优先, requests 兜底 ----------------
    @staticmethod
    def _norm_headers(h):
        out = {}
        if isinstance(h, dict):
            for k, v in h.items():
                out[str(k).lower()] = str(v)
        elif isinstance(h, (list, tuple)):
            for item in h:
                if isinstance(item, dict):
                    for k, v in item.items():
                        out[str(k).lower()] = str(v)
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    out[str(item[0]).lower()] = str(item[1])
        return out

    def _host_req(self, url, referer='', timeout=55000, buffer=None):
        """宿主 net.req (CF solver + cookie jar)。返回 dict 或 None。
        body 在 content, 不是 text。"""
        try:
            net = self.net
        except Exception:
            return None
        if net is None:
            return None
        headers = {'User-Agent': UA}
        if referer:
            headers['Referer'] = referer
        opts = {'headers': headers, 'cookie': True, 'timeout': timeout}
        if buffer is not None:
            opts['buffer'] = buffer
        try:
            r = net.req(url, opts)
        except Exception:
            return None
        if not isinstance(r, dict):
            return None
        try:
            code = int(r.get('code') or 0)
        except Exception:
            code = 0
        return {'code': code,
                'headers': self._norm_headers(r.get('headers')),
                'content': r.get('content') or '',
                'url': str(r.get('url') or '')}

    def _req_full(self, url, referer='', need_header='', no_redirect=False):
        """取页面/API: 宿主优先; 宿主拿不到正文/所需响应头/重定向
        目标时 requests 兜底。返回 {code,headers,content,url}。"""
        host = self._host_req(url, referer)
        if host and 200 <= host['code'] < 400:
            if need_header and not host['headers'].get(need_header):
                pass  # 宿主没透出该头, 落到 requests
            elif no_redirect and host['code'] < 300 \
                    and not host['headers'].get('location'):
                pass  # 宿主已跟随重定向且没给最终地址
            elif host['content'] or need_header or no_redirect:
                body = host['content']
                if isinstance(body, bytes):
                    body = body.decode('utf-8', 'replace')
                if 'Just a moment' not in body:
                    host['content'] = body
                    return host
        if self._sess is not None:
            try:
                h = {}
                if referer:
                    h['Referer'] = referer
                r = self._sess.get(url, headers=h, timeout=30,
                                   allow_redirects=not no_redirect)
                return {'code': r.status_code,
                        'headers': self._norm_headers(dict(r.headers)),
                        'content': r.text, 'url': r.url}
            except Exception:
                pass
        try:
            h = {'User-Agent': UA}
            if referer:
                h['Referer'] = referer
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=30,
                                        context=ctx) as resp:
                return {'code': resp.getcode() or 200,
                        'headers': self._norm_headers(
                            dict(resp.headers.items())),
                        'content': resp.read().decode('utf-8', 'replace'),
                        'url': resp.geturl()}
        except Exception:
            pass
        return host or {'code': 0, 'headers': {}, 'content': '', 'url': ''}

    def _page(self, url, referer=''):
        r = self._req_full(url, referer or HOST + '/')
        body = r.get('content') or ''
        if r.get('code') == 200 and len(body) > 2000 \
                and 'Just a moment' not in body:
            return body
        return ''

    # ---------------- 解析层 ----------------
    @staticmethod
    def _pic(raw):
        pic = (raw or '').strip().replace('&amp;', '&')
        if pic.startswith('//'):
            pic = 'https:' + pic
        if not pic.startswith('http'):
            return ''
        # 封面直链实测无头可达; 仍带 @Headers 后缀保底 (映匣解析)
        return pic + '@Headers=' + json.dumps(
            {'User-Agent': UA, 'Referer': HOST + '/'}, ensure_ascii=False)

    @staticmethod
    def _remark(slug):
        s = slug.lower()
        tags = []
        if 'ltx' in s:
            tags.append('LTX')
        if 'reduce-mosaic' in s:
            tags.append('破解')
        if 'chinese-subtitle' in s:
            tags.append('中字')
        if 'english-subtitle' in s:
            tags.append('英字')
        if 'uncensored' in s:
            tags.append('无码')
        return ' '.join(tags)

    def _cards(self, html):
        """列表卡片 post-entry-1; 只收站内 slug, 去推广/外链。"""
        out, seen = [], set()
        for block in re.split(r'<div class="post-entry-1">', html)[1:]:
            m = re.search(r'<a href="/([a-z0-9][a-z0-9\-_]*)" '
                          r'title="([^"]+)"', block)
            if not m:
                continue
            slug, title = m.group(1), html_mod.unescape(m.group(2)).strip()
            if slug in RESERVED or slug in seen or not title:
                continue
            if 't.me' in title.lower() or 'telegram' in title.lower():
                continue
            seen.add(slug)
            pic = ''
            im = re.search(r'<img[^>]+src="([^"]+)"', block)
            if im:
                pic = im.group(1)
            out.append({'vod_id': slug, 'vod_name': title,
                        'vod_pic': self._pic(pic),
                        'vod_remarks': self._remark(slug)})
        return out

    @staticmethod
    def _pagecount(html, pg):
        nums = [int(x) for x in re.findall(r'/page/(\d+)', html)]
        nums += [int(x) for x in re.findall(r'[?&]page=(\d+)', html)]
        return max([pg] + nums)

    def _list_result(self, html, pg):
        items = self._cards(html) if html else []
        pc = self._pagecount(html, pg) if html else pg
        return {'list': items, 'page': pg, 'pagecount': pc,
                'limit': len(items), 'total': pc * 48}

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter=False):
        classes = [{'type_id': tid, 'type_name': name}
                   for tid, name in CATS]
        html = self._page(HOST + '/category/ltx-reduce-mosaic')
        return {'class': classes, 'list': self._cards(html)[:24]}

    def homeVideoContent(self):
        html = self._page(HOST + '/category/ltx-reduce-mosaic')
        return {'list': self._cards(html)[:24]}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        try:
            pg = int(pg) if pg else 1
        except Exception:
            pg = 1
        tid = str(tid or 'ltx-reduce-mosaic')
        if tid == '__new':
            base = HOST + '/new-post'
        elif tid == '__featured':
            base = HOST + '/featured'
        else:
            slug = re.sub(r'[^a-z0-9\-]', '', tid.lower())
            base = HOST + '/category/' + slug
        url = base if pg <= 1 else '%s/page/%d' % (base, pg)
        return self._list_result(self._page(url), pg)

    @staticmethod
    def _code_of(key):
        """番号归一: SNOS334 / snos 334 / SNOS-334 -> SNOS-334。
        非番号返回 ''。"""
        k = re.sub(r'[\s_]+', '', str(key or '').strip().upper())
        m = re.fullmatch(r'([A-Z]{2,10})-?(\d{2,5})', k)
        if m:
            return '%s-%s' % (m.group(1), m.group(2))
        return ''

    def _search_rank(self, slug, code):
        """番号精确重排: LTX > 原版 > 破解 > 中字 > 英字 > 含番号。"""
        s = slug.lower()
        c = code.lower()
        if s == c + '-reduce-mosaic-ltx' or s == c + '-ltx':
            return 0
        if s == c:
            return 1
        if s == c + '-reduce-mosaic':
            return 2
        if s == c + '-chinese-subtitle':
            return 3
        if s.startswith(c + '-english-subtitle'):
            return 4
        if s.startswith(c + '-'):
            return 5
        if c in s:
            return 6
        return 7

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg) if pg else 1
        except Exception:
            pg = 1
        code = self._code_of(key)
        query = code or str(key or '').strip()
        if not query:
            return {'list': [], 'page': pg, 'pagecount': 1,
                    'limit': 0, 'total': 0}
        url = HOST + '/search.php?s=' + urllib.parse.quote(query)
        if pg > 1:
            url += '&page=%d' % pg
        html = self._page(url)
        result = self._list_result(html, pg)
        if code and pg == 1:
            items = result['list']
            if not any(self._search_rank(v['vod_id'], code) <= 1
                       for v in items):
                # 搜索页没带出精确版时实探 LTX/原版详情页,
                # 探到真链接才补卡 (不造假)
                for slug in (code.lower() + '-reduce-mosaic-ltx',
                             code.lower()):
                    detail = self._page(HOST + '/' + slug)
                    if detail and 'id="links"' in detail:
                        im = re.search(
                            r'class="information.*?<img[^>]+src="([^"]+)"',
                            detail, re.S)
                        h1 = re.search(
                            r'class="information.*?<h1>([^<]+)</h1>',
                            detail, re.S)
                        items.insert(0, {
                            'vod_id': slug,
                            'vod_name': html_mod.unescape(
                                h1.group(1)).strip() if h1
                            else slug.upper(),
                            'vod_pic': self._pic(
                                im.group(1) if im else ''),
                            'vod_remarks': self._remark(slug)})
            items.sort(key=lambda v: self._search_rank(v['vod_id'], code))
            result['list'] = items
            result['limit'] = len(items)
        return result

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) and ids else ids
        slug = str(vid or '').strip().strip('/')
        if slug.startswith('http'):
            slug = urllib.parse.urlsplit(slug).path.strip('/')
        if not slug:
            return {'list': []}
        html = self._page(HOST + '/' + slug)
        if not html:
            return {'list': []}
        # 页首 logo 也是 <h1>JAVYW</h1>, 标题在 information 区
        h1 = re.search(r'class="information.*?<h1>([^<]+)</h1>', html, re.S)
        if not h1:
            h1s = [t for t in re.findall(r'<h1>([^<]+)</h1>', html)
                   if t.strip().upper() != 'JAVYW']
            title = html_mod.unescape(h1s[0]).strip() if h1s \
                else slug.upper()
        else:
            title = html_mod.unescape(h1.group(1)).strip()
        pic = ''
        im = re.search(r'class="information.*?<img[^>]+src="([^"]+)"',
                       html, re.S)
        if im:
            pic = im.group(1)
        date = dur = ''
        dm = re.search(r'text-date-length">\s*<span[^>]*><b>([^<]+)</b>'
                       r'</span>\s*<span>([^<]+)</span>', html)
        if dm:
            date, dur = dm.group(1).strip(), dm.group(2).strip()
        actors, cats, genres = [], [], []
        for kind, text in re.findall(
                r'href="/(actor|category|genre)/[^"]*"[^>]*>([^<]+)</a>',
                html):
            text = html_mod.unescape(text).strip()
            if not text:
                continue
            bucket = {'actor': actors, 'category': cats,
                      'genre': genres}[kind]
            if text not in bucket:
                bucket.append(text)
        links = []
        lm = re.search(r'id="links" value="([^"]*)"', html)
        if lm and lm.group(1):
            try:
                decoded = base64.b64decode(lm.group(1)).decode(
                    'utf-8', 'replace')
                links = [u.strip() for u in decoded.split(',,,')
                         if u.strip().startswith('http')]
            except Exception:
                links = []
        # 按播放族分组: 同族多链接=分集, 异族=备线; 保站内顺序
        groups, order = {}, []
        for u in links:
            fam = self._family(u)
            if fam not in groups:
                groups[fam] = []
                order.append(fam)
            if u not in groups[fam]:
                groups[fam].append(u)
        froms, urls = [], []
        for i, fam in enumerate(order):
            eps = groups[fam]
            froms.append('播放' if len(order) == 1 else '线路%d' % (i + 1))
            if len(eps) == 1:
                urls.append('正片$' + eps[0])
            else:
                merged = 'merge:' + base64.urlsafe_b64encode(
                    json.dumps(eps).encode()).decode().rstrip('=')
                urls.append('#'.join(
                    ['正片$' + merged] +
                    ['第%d部分$%s' % (j + 1, u)
                     for j, u in enumerate(eps)]))
        content = title
        if cats:
            content += '\n分类: ' + ', '.join(cats)
        if genres:
            content += '\n标签: ' + ', '.join(genres[:12])
        vod = {
            'vod_id': slug,
            'vod_name': title,
            'vod_pic': self._pic(pic),
            'vod_remarks': ' '.join(
                x for x in (self._remark(slug), dur) if x),
            'vod_year': date,
            'vod_actor': ', '.join(actors),
            'vod_content': content[:600],
            'vod_play_from': '$$$'.join(froms) if froms else '播放',
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    @staticmethod
    def _family(url):
        host = urllib.parse.urlsplit(url).netloc.lower()
        if 'vidhigh' in host or 'earnvid' in host:
            return 'vidhigh'
        return host

    # ---------------- 播放解析 ----------------
    def _resolve_vidhigh(self, embed):
        """vidhigh 族 embed -> stream dict (含 hls)。失败 {}。"""
        url = embed
        host = urllib.parse.urlsplit(url).netloc.lower()
        if 'vidhigh' not in host:
            # earnvid 等 302 到 vidhigh-play.com/<slug>
            r = self._req_full(url, HOST + '/', no_redirect=True)
            loc = r['headers'].get('location') or r.get('url') or ''
            if loc:
                url = urllib.parse.urljoin(url, loc)
            host = urllib.parse.urlsplit(url).netloc.lower()
            if 'vidhigh' not in host:
                return {}
        slug = urllib.parse.urlsplit(url).path.rstrip('/').split('/')[-1]
        if not slug:
            return {}
        origin = 'https://' + host
        # key 按 UTC 天数轮换, 跨午夜时试 ±1 天
        for day_offset in (0, -1, 1):
            try:
                key, iv = _vh_key_iv(host, day_offset)
                c = _aes_cbc(slug.encode('utf-8'), key, iv).hex()
                api = '%s/api/stream/tracking?c=%s&transport=body' % (
                    origin, c)
                r = self._req_full(api, url, need_header='x-tracking')
                body = (r['headers'].get('x-tracking') or '').strip()
                if not body and r.get('content'):
                    try:
                        body = str(json.loads(r['content']).get(
                            'tracking') or '').strip()
                    except Exception:
                        body = ''
                if not body:
                    continue
                plain = _aes_cbc(bytes.fromhex(body), key, iv,
                                 decrypt=True)
                data = json.loads(plain.decode('utf-8', 'replace'))
                stream = data.get('stream') or {}
                if stream.get('hls') or stream.get('tiktok_alt') \
                        or stream.get('tiktok'):
                    return stream
            except Exception:
                continue
        return {}

    @staticmethod
    def _unpack_packer(html):
        m = re.search(
            r"eval\(function\(p,a,c,k,e,d\)\{.*?\}\('(.*)',(\d+),(\d+),"
            r"'([^']*)'\.split\('\|'\)", html, re.S)
        if not m:
            return ''
        p, a, c = m.group(1), int(m.group(2)), int(m.group(3))
        k = m.group(4).split('|')

        def base(n, b):
            digs = '0123456789abcdefghijklmnopqrstuvwxyz'
            if n == 0:
                return '0'
            out = ''
            while n:
                out = digs[n % b] + out
                n //= b
            return out

        for i in range(c - 1, -1, -1):
            if i < len(k) and k[i]:
                p = re.sub(r'\b' + base(i, a) + r'\b',
                           k[i].replace('\\', '\\\\'), p)
        return p

    def _resolve_streamhg(self, embed):
        """javstreamhq (StreamHG) embed -> m3u8。hls4 优先。"""
        html = self._page(embed, HOST + '/')
        if not html:
            return ''
        text = self._unpack_packer(html) or html
        links = {}
        m = re.search(r'var links=(\{.*?\});', text)
        if m:
            try:
                links = json.loads(m.group(1))
            except Exception:
                links = {}
        for name in ('hls4', 'hls3', 'hls2'):
            if links.get(name):
                return urllib.parse.urljoin(embed, links[name])
        m = re.search(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', text)
        return m.group(0) if m else ''

    def _resolve_embed_media(self, embed):
        """embed -> (media_url, referer) 或 None。"""
        if re.search(r'\.(m3u8|mp4)(\?|$)', embed, re.I):
            return embed, HOST + '/'
        fam = self._family(embed)
        if fam == 'vidhigh':
            stream = self._resolve_vidhigh(embed)
            media = (stream.get('hls') or stream.get('tiktok_alt')
                     or stream.get('tiktok') or '')
            if not media:
                return None
            host = urllib.parse.urlsplit(embed).netloc.lower()
            referer = ('https://vidhigh-play.com/'
                       if 'vidhigh' not in host
                       else 'https://' + host + '/')
            return media, referer
        if 'javstreamhq' in fam or 'streamhg' in fam:
            media = self._resolve_streamhg(embed)
            return (media, embed) if media else None
        html = self._page(embed, HOST + '/')
        if html:
            text = self._unpack_packer(html) or html
            m = re.search(
                r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*', text)
            if m:
                return m.group(0), embed
        return None

    def playerContent(self, flag, id, vipFlags=None):
        embed = str(id or '').strip()
        fail = {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0}
        if embed.startswith('merge:'):
            try:
                raw = embed[6:]
                raw += '=' * (-len(raw) % 4)
                embeds = json.loads(base64.urlsafe_b64decode(raw))
            except Exception:
                return fail
            parts = []
            for e in embeds:
                got = self._resolve_embed_media(str(e))
                if not got:
                    return {'parse': 0, 'playUrl': '', 'url': '',
                            'jx': 0, 'msg': '合并失败: 有分段解析不到播放地址'}
                parts.append({'u': got[0], 'ref': got[1]})
            enc = base64.urlsafe_b64encode(
                json.dumps(parts).encode()).decode().rstrip('=')
            try:
                base = self.getProxyUrl()
            except Exception:
                base = ''
            if not base:
                base = 'http://127.0.0.1:9978/proxy?do=py'
            sep = '&' if '?' in base else '?'
            return {'parse': 0,
                    'url': base + sep + 'type=merge&urls=' + enc
                    + '&format=.m3u8',
                    'header': {'User-Agent': UA}}
        if not embed.startswith('http'):
            return fail
        if re.search(r'\.(m3u8|mp4)(\?|$)', embed, re.I):
            return {'parse': 0, 'url': embed,
                    'header': {'User-Agent': UA, 'Referer': HOST + '/'}}
        fam = self._family(embed)
        if fam == 'vidhigh':
            stream = self._resolve_vidhigh(embed)
            # hls 实测直达 1080p; tiktok 线实测 403, 仅作最后备选
            media = (stream.get('hls') or stream.get('tiktok_alt')
                     or stream.get('tiktok') or '')
            if not media:
                return fail
            host = urllib.parse.urlsplit(embed).netloc.lower()
            referer = ('https://vidhigh-play.com/'
                       if 'vidhigh' not in host
                       else 'https://' + host + '/')
            return {'parse': 0,
                    'url': self._proxy_url('m3u8', media, referer),
                    'header': {'User-Agent': UA, 'Referer': referer}}
        if 'javstreamhq' in fam or 'streamhg' in fam:
            media = self._resolve_streamhg(embed)
            if not media:
                return fail
            # token 疑绑出口 IP: 清单/分片走本机 localProxy,
            # 与取 token 同一设备出口
            return {'parse': 0,
                    'url': self._proxy_url('m3u8', media, embed),
                    'header': {'User-Agent': UA, 'Referer': embed}}
        # 未知 embed 域: 抓页找明文媒体, 找不到诚实返回空
        html = self._page(embed, HOST + '/')
        if html:
            text = self._unpack_packer(html) or html
            m = re.search(
                r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*', text)
            if m:
                return {'parse': 0, 'url': m.group(0),
                        'header': {'User-Agent': UA, 'Referer': embed}}
        return fail

    # ---------------- localProxy 本机转流 (master.txt) ----------------
    def _proxy_url(self, kind, real_url, referer=''):
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ''
        if not base:
            base = 'http://127.0.0.1:9978/proxy?do=py'
        sep = '&' if '?' in base else '?'
        u = base + sep + 'type=%s&url=%s' % (
            kind, urllib.parse.quote(real_url, safe=''))
        if referer:
            u += '&ref=' + urllib.parse.quote(referer, safe='')
        if kind == 'm3u8':
            u += '&format=.m3u8'
        return u

    def _fetch_bytes(self, url, referer=''):
        host = self._host_req(url, referer, timeout=20000, buffer=3)
        if host and 200 <= host['code'] < 300 and host['content']:
            body = host['content']
            if isinstance(body, str):
                body = body.encode('latin1', 'ignore')
            return host['code'], body
        if self._sess is not None:
            try:
                h = {'Referer': referer} if referer else {}
                r = self._sess.get(url, headers=h, timeout=20)
                if r.content:
                    return r.status_code, r.content
            except Exception:
                pass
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
                return resp.getcode() or 200, resp.read()
        except Exception:
            return 0, b''

    def _rewrite_m3u8(self, text, base_url, referer=''):
        out = []
        for line in text.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith('#'):
                def _sub(m, _s=s):
                    absu = urllib.parse.urljoin(base_url, m.group(1))
                    # 音轨/变体清单 (.txt) 递归走 m3u8, MAP init 走 ts
                    kind = 'ts' if _s.startswith('#EXT-X-MAP') else 'm3u8'
                    return 'URI="%s"' % self._proxy_url(
                        kind, absu, referer)
                out.append(re.sub(r'URI="([^"]+)"', _sub, s))
                continue
            absu = urllib.parse.urljoin(base_url, s)
            # master 下的变体是 .txt 清单, variant 下是 .woff2 分片:
            # 靠路径名 index-/master 区分, 其余当分片; localProxy
            # 还会按内容 #EXTM3U 二次识别
            name = urllib.parse.urlsplit(absu).path.rsplit('/', 1)[-1]
            kind = 'm3u8' if name.startswith(('index-', 'master')) else 'ts'
            out.append(self._proxy_url(kind, absu, referer))
        return '\n'.join(out) + '\n'

    @staticmethod
    def _strip_png_head(data):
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

    # ---------------- 分段合并 (字幕按全片匹配) ----------------
    @staticmethod
    def _b64json(s):
        s = str(s or '')
        s += '=' * (-len(s) % 4)
        return json.loads(base64.urlsafe_b64decode(s))

    def _merge_proxy(self, kind, parts, extra=''):
        enc = base64.urlsafe_b64encode(
            json.dumps(parts).encode()).decode().rstrip('=')
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ''
        if not base:
            base = 'http://127.0.0.1:9978/proxy?do=py'
        sep = '&' if '?' in base else '?'
        return base + sep + 'type=%s&urls=%s%s&format=.m3u8' % (
            kind, enc, extra)

    @staticmethod
    def _parse_master(text, base_url):
        """返回 (variants[{bw,res,codecs,url}], audio_url)。"""
        variants, audio, pending = [], '', None
        for line in text.splitlines():
            s = line.strip()
            if s.startswith('#EXT-X-MEDIA:') and 'TYPE=AUDIO' in s:
                m = re.search(r'URI="([^"]+)"', s)
                if m and not audio:
                    audio = urllib.parse.urljoin(base_url, m.group(1))
            elif s.startswith('#EXT-X-STREAM-INF:'):
                bw = re.search(r'BANDWIDTH=(\d+)', s)
                res = re.search(r'RESOLUTION=([0-9x]+)', s)
                cod = re.search(r'CODECS="([^"]+)"', s)
                pending = {'bw': int(bw.group(1)) if bw else 0,
                           'res': res.group(1) if res else '',
                           'codecs': cod.group(1) if cod else ''}
            elif s and not s.startswith('#') and pending is not None:
                pending['url'] = urllib.parse.urljoin(base_url, s)
                variants.append(pending)
                pending = None
        return variants, audio

    def _merged_master(self, parts):
        code, body = self._fetch_bytes(parts[0]['u'], parts[0].get('ref', ''))
        if not (200 <= code < 300) or not body:
            return [502, 'text/plain', b'merge: first master failed']
        text = body.decode('utf-8', 'ignore')
        variants, audio = self._parse_master(text, parts[0]['u'])
        if not variants:
            # 本身就是媒体清单 (muxed): 直接拼段
            return self._merged_track(parts, 'video', '')
        out = ['#EXTM3U', '#EXT-X-VERSION:6']
        if audio:
            out.append('#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio0",'
                       'NAME="default",AUTOSELECT=YES,DEFAULT=YES,'
                       'CHANNELS="2",URI="%s"'
                       % self._merge_proxy('merge_track', parts,
                                           '&track=audio'))
        for v in sorted(variants, key=lambda x: -x['bw']):
            attrs = 'BANDWIDTH=%d' % v['bw']
            if v['res']:
                attrs += ',RESOLUTION=' + v['res']
            if v['codecs']:
                attrs += ',CODECS="%s"' % v['codecs']
            if audio:
                attrs += ',AUDIO="audio0"'
            out.append('#EXT-X-STREAM-INF:' + attrs)
            out.append(self._merge_proxy(
                'merge_track', parts,
                '&track=video&res=' + urllib.parse.quote(v['res'])))
        return [200, 'application/vnd.apple.mpegurl',
                ('\n'.join(out) + '\n').encode()]

    def _merged_track(self, parts, track, res):
        playlists = []
        for part in parts:
            code, body = self._fetch_bytes(part['u'], part.get('ref', ''))
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain', b'merge: master fetch failed']
            text = body.decode('utf-8', 'ignore')
            variants, audio = self._parse_master(text, part['u'])
            if track == 'audio':
                if not audio:
                    return [502, 'text/plain', b'merge: no audio track']
                track_url = audio
            elif variants:
                same = [v for v in variants if v['res'] == res]
                pick = (same or sorted(variants,
                                       key=lambda x: -x['bw']))[0]
                track_url = pick['url']
            else:
                track_url = part['u']
                playlists.append((text, track_url, part.get('ref', '')))
                continue
            code, body = self._fetch_bytes(track_url, part.get('ref', ''))
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain', b'merge: track fetch failed']
            playlists.append((body.decode('utf-8', 'ignore'),
                              track_url, part.get('ref', '')))
        target = 0
        bodies = []
        for text, base_url, referer in playlists:
            lines = []
            for line in text.splitlines():
                s = line.strip()
                if s.startswith('#EXT-X-TARGETDURATION:'):
                    try:
                        target = max(target, int(float(s.split(':')[1])))
                    except Exception:
                        pass
                    continue
                if s.startswith(('#EXTM3U', '#EXT-X-VERSION',
                                 '#EXT-X-PLAYLIST-TYPE',
                                 '#EXT-X-MEDIA-SEQUENCE',
                                 '#EXT-X-ALLOW-CACHE', '#EXT-X-ENDLIST',
                                 '#EXT-X-PROGRAM-DATE-TIME')):
                    continue
                if s.startswith('#'):
                    def _sub(m, _b=base_url, _r=referer):
                        return 'URI="%s"' % self._proxy_url(
                            'ts', urllib.parse.urljoin(_b, m.group(1)), _r)
                    lines.append(re.sub(r'URI="([^"]+)"', _sub, s))
                elif s:
                    lines.append(self._proxy_url(
                        'ts', urllib.parse.urljoin(base_url, s), referer))
            bodies.append(lines)
        out = ['#EXTM3U', '#EXT-X-VERSION:6',
               '#EXT-X-TARGETDURATION:%d' % (target or 8),
               '#EXT-X-PLAYLIST-TYPE:VOD', '#EXT-X-MEDIA-SEQUENCE:0']
        for i, lines in enumerate(bodies):
            if i:
                out.append('#EXT-X-DISCONTINUITY')
            out.extend(lines)
        out.append('#EXT-X-ENDLIST')
        return [200, 'application/vnd.apple.mpegurl',
                ('\n'.join(out) + '\n').encode()]

    def localProxy(self, param):
        try:
            p = param if isinstance(param, dict) else {}
            kind = str(p.get('type') or '')
            url = str(p.get('url') or '')
            referer = str(p.get('ref') or '')
            if kind in ('merge', 'merge_track'):
                parts = self._b64json(p.get('urls'))
                if not parts:
                    return [404, 'text/plain', b'']
                if kind == 'merge':
                    return self._merged_master(parts)
                return self._merged_track(
                    parts, str(p.get('track') or 'video'),
                    str(p.get('res') or ''))
            if kind not in ('m3u8', 'ts') or not url.startswith(
                    ('http://', 'https://')):
                return [404, 'text/plain', b'']
            code, body = self._fetch_bytes(url, referer)
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain',
                        ('upstream %s failed: %s'
                         % (kind, code or 'no response')).encode()]
            head = body[:1024].lstrip(b'\xef\xbb\xbf \t\r\n')
            if head.startswith(b'#EXTM3U'):
                text = body.decode('utf-8', 'ignore')
                return [200, 'application/vnd.apple.mpegurl',
                        self._rewrite_m3u8(text, url,
                                           referer).encode('utf-8')]
            if kind == 'm3u8':
                return [502, 'text/plain',
                        b'upstream playlist is not m3u8']
            if body[:8] == b'\x89PNG\r\n\x1a\n':
                # StreamHG 分片伪装 PNG, 剥头取 TS 载荷
                body = self._strip_png_head(body)
                if not body:
                    return [502, 'text/plain',
                            b'segment: no TS payload after PNG head']
            if len(body) > 8 and body[4:8] in (b'ftyp', b'styp', b'moof'):
                mime = 'video/mp4'
            elif body[0:1] == b'\x47':
                mime = 'video/mp2t'
            else:
                mime = 'application/octet-stream'
            return [200, mime, body]
        except Exception as e:
            return [500, 'text/plain',
                    str(e)[:200].encode('utf-8', 'ignore')]
