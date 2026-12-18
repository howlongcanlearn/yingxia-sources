#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JavFuz TVBox 爬虫 (type=3 Python spider, 映匣)
================================================================
数据源: javfuz.com (Next.js SSR, 直连 200, 无 CF 墙; 全站约 24 万条)
        LTX 分类 tag=ltx 实测 950 条, 故 LTX 排第一分类。
列表:   /posts?tag=<tag>&page=<n>&sort=newest|oldest|title
        搜索 /posts?q=<番号>&page=<n> (站方表单 action=/posts name=q)
详情:   /posts/<slug>; 播放 embeds 藏在 RSC 数据的 html_embeds 里
        (转义层数不一, 直接按 embed URL 形态抽取, 不解 RSC)。
线路:   同一标题常有 4 个 server × 上下集, 只接已实测能出直链的两家:
        - Vidara (abjav.xyz/e/<code>): POST /api/stream
          {filecode,device,codecs} → streaming_url master.m3u8
          (实测含 1080p, 清单/分片无需特殊头, 直链交播放器)
        - F4 (f4jav.xyz/e/<code>): embed 页 data-api=/api/play/<uuid>
          → GET ?ab=0&ad=1&sb=1&r=<javfuz> → {src: playlist.txt}
          (实测 720p; 清单/分片必须带 Origin=<embed origin> 否则 403,
          且清单后缀 .txt, 故走本机 localProxy 重写下发, 同 FCJAV/
          SupJav 约定; 分片名为 .png 但载荷实测是裸 TS)
        同线多集 (上/下) 第一集为合并正片 (localProxy 拼 HLS,
        字幕按全片时长匹配), 上/下集保留备选。
        未接: vidhide (earnvidjavgg → vidhigh-play SPA, stream 接口
        混淆未解) / dood (助手侧连接被掐) / playrandom (连不上)。
        只有未接线路的标题详情会如实报无可用线路, 不造假线。
取数:   宿主 net.req 优先 (cookie jar + CF solver, 正文在 content,
        不是 text), 回落 requests; POST 走 method/data/postType。
封面:   javcode.net 直链实测无防盗链 (无 UA 也 200), 不加 @Headers。
"""
import re
import json
import time
import html as _html
import urllib.parse
import base64

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object

try:
    import requests
except Exception:
    requests = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
HOST = 'https://javfuz.com'
PAGE_SIZE = 24

# 分类: LTX 第一 (本站定位), 其余对齐站方 tag (均实测有量)
#   ltx 950 / chinese-subtitle 7,378 / reduce-mosaic 70,755 /
#   english-subtitle 15,826 / censored 118,777 / uncensored 21,854
CATS = [
    ('tag:ltx', 'LTX'),
    ('tag:chinese-subtitle', '中文字幕'),
    ('tag:reduce-mosaic', '破解'),
    ('__all', '全部最新'),
    ('tag:censored', '有码'),
    ('tag:uncensored', '无码'),
    ('tag:english-subtitle', '英文字幕'),
]

SORTS = [
    {'key': 'sort', 'name': '排序',
     'value': [{'n': '最新', 'v': 'newest'},
               {'n': '最旧', 'v': 'oldest'},
               {'n': '标题', 'v': 'title'}]},
]

# 已接线路: embed host → (线路名, 排序权重)
# Vidara 1080p 直链在前, F4 720p 代理在后
LINE_HOSTS = {
    'abjav.xyz': ('Vidara', 0),
    'f4jav.xyz': ('F4', 10),
}

_PROMO = ('t.me/', 'telegram', 'playrandom', 'juicyads')


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'JavFuz'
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
        return bool(url and re.search(r'\.(m3u8|mp4|ts)(\?|$)', url, re.I))

    def manualVideoCheck(self):
        return False

    # ---------------- 网络层: 宿主优先, requests 回落 ----------------
    def _req_text(self, url, referer='', method='GET', data=None):
        headers = {'User-Agent': UA,
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
        if referer:
            headers['Referer'] = referer
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                opts = {'headers': headers, 'cookie': True,
                        'timeout': 55000}
                if method != 'GET':
                    opts['method'] = method
                    opts['data'] = data
                    opts['postType'] = 'json'
                r = net.req(url, opts)
                if isinstance(r, dict):
                    text = r.get('content') or ''
                    if isinstance(text, bytes):
                        text = text.decode('utf-8', 'ignore')
                    code = r.get('code') or 0
                    if text and 'Just a moment' not in text \
                            and int(code or 0) < 400:
                        return text
            except Exception:
                pass
        if self._sess is not None:
            try:
                if method == 'POST':
                    r = self._sess.post(url, json=data, headers=headers,
                                        timeout=25)
                else:
                    r = self._sess.get(url, headers=headers, timeout=25)
                if r.status_code < 400:
                    return r.text
            except Exception:
                pass
        return ''

    def _page(self, path):
        return self._req_text(HOST + path, referer=HOST + '/')

    # ---------------- 列表解析 ----------------
    @staticmethod
    def _variant(slug, title):
        s = (slug + ' ' + title).lower()
        tags = []
        if 'ltx' in s:
            tags.append('LTX')
        if 'chinese-subtitle' in s or 'chinese subtitle' in s:
            tags.append('中字')
        if 'english-subtitle' in s or 'english subtitle' in s:
            tags.append('英字')
        if 'reduce-mosaic' in s or 'reduce mosaic' in s:
            tags.append('破解')
        return ' '.join(tags)

    def _cards(self, page_html):
        out, seen = [], set()
        blocks = re.split(r'<article class="post-card">', page_html or '')[1:]
        for b in blocks:
            m = re.search(r'class="post-card-cover"[^>]*href="/posts/([^"/]+)"', b)
            if not m:
                m = re.search(r'href="/posts/([^"/]+)"[^>]*class="post-card-cover"', b)
            if not m:
                continue
            slug = _html.unescape(m.group(1)).strip()
            if not slug or slug in seen:
                continue
            tm = re.search(r'post-card-overlay-title">([^<]+)</span>', b)
            title = _html.unescape(tm.group(1)).strip() if tm else ''
            if not title:
                am = re.search(r'aria-label="([^"]+)"', b)
                title = _html.unescape(am.group(1)).strip() if am else slug
            low = (slug + ' ' + title).lower()
            if any(p in low for p in _PROMO):
                continue
            seen.add(slug)
            pic = ''
            im = re.search(r'<img[^>]+src="([^"]+)"', b)
            if im:
                pic = _html.unescape(im.group(1)).strip()
                if pic.startswith('//'):
                    pic = 'https:' + pic
            dm = re.search(r'post-card-date">([^<]+)<', b)
            date = dm.group(1).strip() if dm else ''
            remarks = ' '.join(x for x in (self._variant(slug, title),
                                           date) if x)
            out.append({'vod_id': slug, 'vod_name': title[:120],
                        'vod_pic': pic, 'vod_remarks': remarks})
        return out

    @staticmethod
    def _total(page_html):
        # <p class="muted">950 posts ... / 搜索页同样式
        m = re.search(r'class="muted">([\d,]+)', page_html or '')
        if m:
            try:
                return int(m.group(1).replace(',', ''))
            except Exception:
                pass
        return 0

    def _list_result(self, page_html, page):
        items = self._cards(page_html)
        total = self._total(page_html)
        if total:
            pagecount = max(page, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        else:
            pagecount = page + 1 if len(items) >= PAGE_SIZE else page
            total = len(items)
        return {'page': page, 'pagecount': pagecount,
                'limit': len(items) or PAGE_SIZE, 'total': total,
                'list': items}

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter=False):
        classes = [{'type_id': cid, 'type_name': cname}
                   for cid, cname in CATS]
        filters = {cid: SORTS for cid, _ in CATS}
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        # 首页推荐 = LTX 最新一页 (本站定位)
        return {'list': self._cards(self._page('/posts?tag=ltx'))}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        page = max(1, int(pg or 1))
        tid = str(tid or '').strip()
        ext = extend if isinstance(extend, dict) else {}
        sort = str(ext.get('sort') or '').strip()
        params = []
        if tid.startswith('tag:'):
            params.append('tag=' + urllib.parse.quote(tid[4:]))
        if sort in ('newest', 'oldest', 'title'):
            params.append('sort=' + sort)
        if page > 1:
            params.append('page=%d' % page)
        path = '/posts' + ('?' + '&'.join(params) if params else '')
        return self._list_result(self._page(path), page)

    @staticmethod
    def _norm_code(s):
        return re.sub(r'[^a-z0-9]', '', str(s or '').lower())

    def searchContent(self, key, quick=False, pg="1"):
        page = max(1, int(pg or 1))
        kw = str(key or '').strip()
        path = '/posts?q=' + urllib.parse.quote(kw)
        if page > 1:
            path += '&page=%d' % page
        result = self._list_result(self._page(path), page)
        # 番号精确优先, 精确里 LTX 第一, 其次中字 (稳定排序保站方原序)
        code = self._norm_code(kw)

        def rank(it):
            slug = it['vod_id'].lower()
            exact = bool(code) and self._norm_code(
                slug.split('-reduce')[0].split('-chinese')[0]
                .split('-english')[0]) == code
            if not exact:
                exact = bool(code) and code in self._norm_code(
                    it['vod_name'])
            if exact and 'ltx' in slug:
                return 0
            if exact and 'chinese-subtitle' in slug:
                return 1
            if exact:
                return 2
            return 3
        result['list'] = sorted(result['list'], key=rank)
        return result

    def detailContent(self, ids):
        slug = str(ids[0] if isinstance(ids, list) else ids).strip()
        slug = slug.rstrip('/').split('/posts/')[-1].split('/')[-1]
        page_html = self._page('/posts/' + urllib.parse.quote(slug))
        if not page_html:
            return {'list': []}

        tm = re.search(r'<h1>([^<]+)</h1>', page_html)
        title = _html.unescape(tm.group(1)).strip() if tm else slug
        pm = re.search(r'property="og:image" content="([^"]+)"', page_html)
        pic = _html.unescape(pm.group(1)).strip() if pm else ''

        cast = []
        for _href, name in re.findall(
                r'href="(/actresses/[^"]+)"[^>]*>([^<]+)</a>', page_html):
            name = _html.unescape(name).strip()
            if name and name not in cast:
                cast.append(name)
        genres = []
        for _href, name in re.findall(
                r'href="(/genres/[^"]+)"[^>]*>([^<]+)</a>', page_html):
            name = _html.unescape(name).strip()
            if name and name not in genres:
                genres.append(name)
        rm = re.search(r'Release date</dt><dd>([^<]+)</dd>', page_html)
        release = rm.group(1).strip() if rm else ''
        um = re.search(r'Runtime</dt><dd>([^<]+)</dd>', page_html)
        runtime = um.group(1).strip() if um else ''

        # embeds: RSC 里转义层数不一, URL 本体不转义, 按形态抽取去重
        embeds, seen = [], set()
        for u in re.findall(
                r'https://([a-z0-9.-]+)/(?:e|embed)/([A-Za-z0-9]+)',
                page_html):
            host, code = u[0].lower(), u[1]
            if host not in LINE_HOSTS:
                continue
            url = 'https://%s/e/%s' % (host, code)
            if url not in seen:
                seen.add(url)
                embeds.append((host, url))

        lines = {}
        for host, url in embeds:
            lines.setdefault(host, []).append(url)
        ordered = sorted(lines.items(),
                           key=lambda kv: LINE_HOSTS[kv[0]][1])
        froms, urls = [], []
        for host, eps in ordered:
            froms.append(LINE_HOSTS[host][0])
            if len(eps) == 1:
                named = ['正片$' + eps[0]]
            else:
                merged = 'merge:' + base64.urlsafe_b64encode(
                    json.dumps(eps).encode()).decode().rstrip('=')
                named = ['正片$' + merged]
                for i, ep in enumerate(eps):
                    if len(eps) == 2:
                        name = '上集' if i == 0 else '下集'
                    else:
                        name = '第%d集' % (i + 1)
                    named.append('%s$%s' % (name, ep))
            urls.append('#'.join(named))

        remarks = ' '.join(x for x in (self._variant(slug, title),
                                       runtime) if x)
        content = title
        if cast:
            content += '\n演员: ' + ', '.join(cast[:6])
        if genres:
            content += '\n类型: ' + ', '.join(genres[:12])
        if release:
            content += '\n发行: ' + release
        if not froms:
            content += '\n(本站该标题只有未接线路, 暂无可用播放源)'

        vod = {
            'vod_id': slug,
            'vod_name': title,
            'vod_pic': pic,
            'vod_year': release[:4],
            'vod_remarks': remarks,
            'vod_actor': ', '.join(cast[:6]),
            'vod_content': content[:800],
            'vod_play_from': '$$$'.join(froms) if froms else 'JavFuz',
            'vod_play_url': '$$$'.join(urls) if urls
                            else ('暂无可用线路$' + slug),
        }
        return {'list': [vod]}

    # ---------------- 播放解析 ----------------
    _PLAY_CACHE = {}
    _PLAY_TTL = 240  # F4 签名 expires_in=300, 留余量

    @classmethod
    def _cache_get(cls, key):
        v = cls._PLAY_CACHE.get(key)
        if v and time.time() - v[0] <= cls._PLAY_TTL:
            return v[1]
        cls._PLAY_CACHE.pop(key, None)
        return None

    @classmethod
    def _cache_put(cls, key, val):
        cls._PLAY_CACHE[key] = (time.time(), val)
        if len(cls._PLAY_CACHE) > 60:
            for k in sorted(cls._PLAY_CACHE,
                            key=lambda x: cls._PLAY_CACHE[x][0])[:20]:
                cls._PLAY_CACHE.pop(k, None)

    def _resolve_vidara(self, embed_url):
        code = embed_url.rstrip('/').split('/')[-1]
        origin = 'https://abjav.xyz'
        text = self._req_text(origin + '/api/stream', referer=embed_url,
                              method='POST',
                              data={'filecode': code, 'device': 'web',
                                    'codecs': []})
        try:
            d = json.loads(text or '{}')
        except Exception:
            return None
        url = str(d.get('streaming_url') or '')
        if not url.startswith('http'):
            return None
        return {'u': url, 'ref': origin + '/', 'org': ''}

    def _play_vidara(self, embed_url):
        got = self._resolve_vidara(embed_url)
        if not got:
            return None
        return {'parse': 0, 'playUrl': '', 'url': got['u'], 'jx': 0,
                'header': {'User-Agent': UA, 'Referer': got['ref']}}

    def _resolve_f4(self, embed_url):
        page_html = self._req_text(embed_url, referer=HOST + '/')
        m = re.search(r'data-api="([^"]+)"', page_html or '')
        if not m:
            return None
        api = urllib.parse.urljoin(embed_url, _html.unescape(m.group(1)))
        api += '?ab=0&ad=1&sb=1&r=' + urllib.parse.quote(HOST + '/', safe='')
        text = self._req_text(api, referer=embed_url)
        try:
            d = json.loads(text or '{}')
        except Exception:
            return None
        src = str(d.get('src') or '')
        if not src.startswith('http'):
            return None
        return {'u': src, 'ref': embed_url, 'org': 'https://f4jav.xyz'}

    def _play_f4(self, embed_url):
        got = self._resolve_f4(embed_url)
        if not got:
            return None
        # 清单 .txt + 必须 Origin, 走本机代理重写 (清单/分片同出口)
        play = self._proxy_url('m3u8', got['u'], referer=got['ref'],
                               origin=got['org'])
        return {'parse': 0, 'playUrl': '', 'url': play, 'jx': 0,
                'header': {'User-Agent': UA}}

    def _resolve_embed(self, embed):
        host = (urllib.parse.urlsplit(embed).hostname or '').lower()
        if host == 'abjav.xyz':
            return self._resolve_vidara(embed)
        if host == 'f4jav.xyz':
            return self._resolve_f4(embed)
        return None

    def playerContent(self, flag, id, vipFlags=None):
        embed = str(id or '').strip()
        fail = {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0,
                'msg': 'JavFuz: 该线路暂不可用'}
        if embed.startswith('merge:'):
            try:
                embeds = self._b64json(embed[6:])
            except Exception:
                return fail
            parts = []
            for e in embeds:
                try:
                    got = self._resolve_embed(str(e))
                except Exception:
                    got = None
                if not got:
                    return {'parse': 0, 'playUrl': '', 'url': '',
                            'jx': 0,
                            'msg': '合并失败: 有分段解析不到播放地址'}
                parts.append(got)
            return {'parse': 0, 'playUrl': '',
                    'url': self._merge_proxy('merge', parts), 'jx': 0,
                    'header': {'User-Agent': UA}}
        host = (urllib.parse.urlsplit(embed).hostname or '').lower()
        if host not in LINE_HOSTS:
            return fail
        cached = self._cache_get(embed)
        if cached:
            return cached
        try:
            if host == 'abjav.xyz':
                res = self._play_vidara(embed)
            else:
                res = self._play_f4(embed)
        except Exception:
            res = None
        if not res:
            return fail
        self._cache_put(embed, res)
        return res

    # ---------------- localProxy 本机转流 (F4) ----------------
    def _proxy_url(self, kind, real_url, referer='', origin=''):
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
        if origin:
            u += '&org=' + urllib.parse.quote(origin, safe='')
        if kind == 'm3u8':
            u += '&format=.m3u8'
        return u

    def _fetch_bytes(self, url, referer='', origin=''):
        headers = {'User-Agent': UA}
        if referer:
            headers['Referer'] = referer
        if origin:
            headers['Origin'] = origin
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                r = net.req(url, {'headers': headers, 'cookie': True,
                                  'timeout': 20000, 'buffer': 3})
                code = int(r.get('code') or 0)
                body = r.get('content') or b''
                if isinstance(body, str):
                    body = body.encode('latin1', 'ignore')
                if 200 <= code < 300 and body:
                    return code, body
                if code:
                    return code, body
            except Exception:
                pass
        if self._sess is not None:
            try:
                r = self._sess.get(url, headers=headers, timeout=20)
                return r.status_code, r.content
            except Exception:
                pass
        return 0, b''

    @staticmethod
    def _strip_png_head(data):
        # 分片名 .png 但实测裸 TS; 只有真 PNG 头才剥 (同 SupJav)
        if not data or data[:8] != b'\x89PNG\r\n\x1a\n':
            return data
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
        return b''

    def _rewrite_m3u8(self, text, base_url, referer, origin):
        out = []
        for line in text.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith('#'):
                def _sub(m, _s=s):
                    absu = urllib.parse.urljoin(base_url, m.group(1))
                    kind = 'key' if _s.startswith('#EXT-X-KEY') else 'ts'
                    if re.search(r'\.(m3u8|txt)(\?|$)', absu, re.I) \
                            and kind == 'ts':
                        kind = 'm3u8'
                    return 'URI="%s"' % self._proxy_url(
                        kind, absu, referer, origin)
                out.append(re.sub(r'URI="([^"]+)"', _sub, s))
                continue
            absu = urllib.parse.urljoin(base_url, s)
            kind = 'm3u8' if re.search(r'\.(m3u8|txt)(\?|$)', absu,
                                       re.I) else 'ts'
            out.append(self._proxy_url(kind, absu, referer, origin))
        return '\n'.join(out) + '\n'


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
        code, body = self._fetch_bytes(parts[0]['u'],
                                       parts[0].get('ref', ''),
                                       parts[0].get('org', ''))
        if not (200 <= code < 300) or not body:
            return [502, 'text/plain', b'merge: first master failed']
        text = body.decode('utf-8', 'ignore')
        variants, audio = self._parse_master(text, parts[0]['u'])
        if not variants:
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
            ref, org = part.get('ref', ''), part.get('org', '')
            code, body = self._fetch_bytes(part['u'], ref, org)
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
                playlists.append((text, part['u'], ref, org))
                continue
            code, body = self._fetch_bytes(track_url, ref, org)
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain', b'merge: track fetch failed']
            playlists.append((body.decode('utf-8', 'ignore'),
                              track_url, ref, org))
        target = 0
        bodies = []
        for text, base_url, referer, origin in playlists:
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
                    def _sub(m, _b=base_url, _r=referer, _o=origin,
                             _s=s):
                        absu = urllib.parse.urljoin(_b, m.group(1))
                        kind = 'key' if _s.startswith(
                            '#EXT-X-KEY') else 'ts'
                        if kind == 'ts' and re.search(
                                r'\.(m3u8|txt)(\?|$)', absu, re.I):
                            kind = 'm3u8'
                        return 'URI="%s"' % self._proxy_url(
                            kind, absu, _r, _o)
                    lines.append(re.sub(r'URI="([^"]+)"', _sub, s))
                elif s:
                    absu = urllib.parse.urljoin(base_url, s)
                    kind = 'm3u8' if re.search(
                        r'\.(m3u8|txt)(\?|$)', absu, re.I) else 'ts'
                    lines.append(self._proxy_url(kind, absu,
                                                 referer, origin))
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
            if kind in ('merge', 'merge_track'):
                parts = self._b64json(p.get('urls'))
                if not parts:
                    return [404, 'text/plain', b'']
                if kind == 'merge':
                    return self._merged_master(parts)
                return self._merged_track(
                    parts, str(p.get('track') or 'video'),
                    str(p.get('res') or ''))
            url = str(p.get('url') or '')
            referer = str(p.get('ref') or '')
            origin = str(p.get('org') or '')
            if kind not in ('m3u8', 'ts', 'key') or not url.startswith(
                    ('http://', 'https://')):
                return [404, 'text/plain', b'']
            code, body = self._fetch_bytes(url, referer, origin)
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain',
                        ('upstream %s failed: %s'
                         % (kind, code or 'no response')).encode()]
            if kind == 'key':
                return [200, 'application/octet-stream', body]
            head = body[:1024].lstrip(b'\xef\xbb\xbf \t\r\n')
            if head.startswith(b'#EXTM3U'):
                text = body.decode('utf-8', 'ignore')
                return [200, 'application/vnd.apple.mpegurl',
                        self._rewrite_m3u8(text, url, referer,
                                           origin).encode('utf-8')]
            if kind == 'm3u8':
                return [502, 'text/plain', b'upstream playlist is not m3u8']
            body = self._strip_png_head(body)
            if not body:
                return [502, 'text/plain',
                        b'segment: no TS payload after PNG head']
            mime = 'video/mp2t' if body[0:1] == b'\x47' \
                else 'application/octet-stream'
            return [200, mime, body]
        except Exception as e:
            return [500, 'text/plain',
                    str(e)[:200].encode('utf-8', 'ignore')]
