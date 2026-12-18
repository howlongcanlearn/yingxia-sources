#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JAVMost TVBox 爬虫 (type=3 Python spider, 映匣)
================================================================
数据源: www.javmost.ws (javmost.com 301 至此; Cloudflare 后,
        设备侧走宿主 net.req cookie jar + CF solver)
列表:   /category/censor|uncensor/page/<n>/, /release/new/,
        /topview (每页 24 卡, 卡片标题即番号)
搜索:   /search/<番号>/page/<n>/ (SNOS-334/IPZZ-971 均命中,
        精确番号排变体如 -REDUCING-MOSAIC 前)
详情:   /<番号>/; SERVER 按钮 select_part(part,group,this,
        'parent',code,code2,code3), 页内 var YWRzMQo=value
播放:   POST /ri3123o235r/ form{group,part,code,code2,code3,
        value,sound=av} → {data:[embed URL]}
          - dooplayer.com / mostplayer.com /embed/e/<tok>:
            页内 meta x-embed-{token,api,et,sig} (无 Accept
            头时回 204 空, 必须带浏览器 Accept), 再
            POST <api>/<token> json{ref:origin} +
            X-Embed-Auth/ET/SIG 头 → {url: m3u8/mp4}
          - emturbovid.com/t/<code>: turboviplay 页明文 m3u8
          - 其余 embed: 明文/packer/VOE JSON 通用抽取
        抽不到如实报错, 不造假线。m3u8 走本机 localProxy
        (清单/分片同出口取, 防 token 绑 IP)。
取数:   宿主 net.req 优先 (正文在 content 不是 text;
        POST 走 method/data/postType), 回落 requests。
"""
import re
import json
import base64
import codecs
import html as _html
import urllib.parse

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object

try:
    import requests
except Exception:
    requests = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36')
HOST = 'https://www.javmost.ws'
PAGE_SIZE = 24

CATS = [
    ('__new', '最新'),
    ('category/censor', '有码'),
    ('category/uncensor', '无码'),
    ('__top', '热门'),
]


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'JAVMost'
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
        return bool(url and re.search(r'\.(m3u8|mp4|ts)(\?|$)',
                                      url, re.I))

    # ---------------- 网络层: 宿主优先, requests 回落 ----------------
    def _headers(self, referer='', extra=None):
        h = {'User-Agent': UA,
             # dooplayer/mostplayer 无 Accept 头回 204 空
             'Accept': 'text/html,application/xhtml+xml,'
                       'application/xml;q=0.9,image/avif,'
                       'image/webp,*/*;q=0.8',
             'Accept-Language': 'en-US,en;q=0.9,zh;q=0.8'}
        if referer:
            h['Referer'] = referer
        if extra:
            h.update(extra)
        return h

    def _req_text(self, url, referer='', method='GET', data=None,
                  post_type='form', extra=None):
        headers = self._headers(referer, extra)
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                opts = {'headers': headers, 'cookie': True,
                        'timeout': 55000}
                if method != 'GET':
                    opts['method'] = method
                    opts['data'] = data
                    opts['postType'] = post_type
                r = net.req(url, opts)
                if isinstance(r, dict):
                    text = r.get('content') or ''
                    if isinstance(text, bytes):
                        text = text.decode('utf-8', 'ignore')
                    code = int(r.get('code') or 0)
                    if text and 'Just a moment' not in text \
                            and code < 400:
                        return text
            except Exception:
                pass
        if self._sess is not None:
            try:
                if method == 'POST' and post_type == 'json':
                    r = self._sess.post(url, json=data,
                                        headers=headers, timeout=25)
                elif method == 'POST':
                    r = self._sess.post(url, data=data,
                                        headers=headers, timeout=25)
                else:
                    r = self._sess.get(url, headers=headers,
                                       timeout=25)
                if r.status_code < 400:
                    return r.text
            except Exception:
                pass
        return ''

    def _fetch_bytes(self, url, referer=''):
        headers = self._headers(referer)
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                r = net.req(url, {'headers': headers, 'cookie': True,
                                  'timeout': 30000, 'buffer': 3})
                if isinstance(r, dict):
                    body = r.get('content') or b''
                    if isinstance(body, str):
                        body = body.encode('latin1', 'ignore')
                    code = int(r.get('code') or 0)
                    if code:
                        return code, body
            except Exception:
                pass
        if self._sess is not None:
            try:
                r = self._sess.get(url, headers=headers, timeout=25)
                return r.status_code, r.content
            except Exception:
                pass
        return 0, b''

    # ---------------- localProxy ----------------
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

    @staticmethod
    def _is_m3u8_url(url):
        try:
            return urllib.parse.urlsplit(url).path.lower() \
                .endswith('.m3u8')
        except Exception:
            return '.m3u8' in (url or '').lower()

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
                    kind = 'm3u8' if self._is_m3u8_url(absu) else \
                        ('key' if _s.startswith('#EXT-X-KEY')
                         else 'ts')
                    return 'URI="%s"' % self._proxy_url(
                        kind, absu, referer)
                out.append(re.sub(r'URI="([^"]+)"', _sub, s))
                continue
            absu = urllib.parse.urljoin(base_url, s)
            kind = 'm3u8' if self._is_m3u8_url(absu) else 'ts'
            out.append(self._proxy_url(kind, absu, referer))
        return '\n'.join(out) + '\n'

    def localProxy(self, param):
        try:
            p = param if isinstance(param, dict) else {}
            kind = str(p.get('type') or '')
            url = str(p.get('url') or '')
            referer = str(p.get('ref') or '')
            if kind not in ('m3u8', 'ts', 'key') or \
                    not url.startswith(('http://', 'https://')):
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
                return [200, 'application/vnd.apple.mpegurl',
                        self._rewrite_m3u8(
                            body.decode('utf-8', 'ignore'),
                            url, referer).encode('utf-8')]
            if kind == 'm3u8':
                return [502, 'text/plain',
                        b'upstream playlist is not m3u8']
            mime = 'video/mp2t' if body[0:1] == b'\x47' else \
                'application/octet-stream'
            return [200, mime, body]
        except Exception as e:
            return [500, 'text/plain',
                    str(e)[:200].encode('utf-8', 'ignore')]

    # ---------------- 列表解析 ----------------
    def _cards(self, page_html):
        out, seen = [], set()
        for m in re.finditer(
                r'href="https://www\.javmost\.ws/([A-Za-z0-9][^"/]*)'
                r'/"\s+id="[^"]*_tag"', page_html or ''):
            code = m.group(1)
            if code in seen or code in (
                    'category', 'search', 'tag', 'pornstar'):
                continue
            seen.add(code)
            seg = page_html[m.start():m.start() + 2500]
            pm = re.search(r'data-src="(https://img[^"]+)"', seg)
            if not pm:
                pm = re.search(r'data-srcset="(https://img[^"\s]+)',
                               seg)
            out.append({
                'vod_id': code,
                'vod_name': code,
                'vod_pic': pm.group(1) if pm else '',
                'vod_remarks': code,
                'style': {'type': 'rect', 'ratio': 0.71},
            })
        return out

    @staticmethod
    def _pagecount(page_html, page, count):
        nums = [int(x) for x in
                re.findall(r'/page/(\d+)/', page_html or '')]
        if nums:
            return max(nums + [page])
        return page + 1 if count >= PAGE_SIZE else page

    @staticmethod
    def _has_code(text, code):
        norm = lambda t: re.sub(r'[^a-z0-9]', '',
                                str(t or '').lower())
        return bool(norm(code)) and norm(code) in norm(text)

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter):
        return {'class': [{'type_id': cid, 'type_name': cname}
                          for cid, cname in CATS],
                'filters': {}}

    def homeVideoContent(self):
        return {'list': self._cards(
            self._req_text(HOST + '/', referer=HOST + '/'))}

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, int(pg or 1))
        tid = str(tid)
        if tid == '__new':
            url = HOST + '/release/new/' + (
                '' if page == 1 else 'page/%d/' % page)
        elif tid == '__top':
            url = HOST + '/topview' + (
                '' if page == 1 else '/page/%d/' % page)
        else:
            url = HOST + '/' + tid.strip('/') + '/' + (
                '' if page == 1 else 'page/%d/' % page)
        html = self._req_text(url, referer=HOST + '/')
        items = self._cards(html)
        pc = self._pagecount(html, page, len(items))
        return {'page': page, 'pagecount': pc,
                'limit': len(items) or PAGE_SIZE,
                'total': pc * max(len(items), 1), 'list': items}

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        kw = urllib.parse.quote(str(key).strip())
        url = HOST + '/search/' + kw + '/' + (
            '' if page == 1 else 'page/%d/' % page)
        html = self._req_text(url, referer=HOST + '/')
        items = self._cards(html)

        def rank(it):
            if it['vod_id'].upper() == str(key).strip().upper():
                return 0
            return 1 if self._has_code(it['vod_id'], key) else 2
        items = sorted(items, key=rank)
        pc = self._pagecount(html, page, len(items))
        return {'page': page, 'pagecount': pc,
                'limit': len(items) or PAGE_SIZE,
                'total': pc * max(len(items), 1), 'list': items}

    def _servers(self, html, code):
        """[(线路名, episode id json)] 去重保序。"""
        vm = re.search(r"YWRzMQo\s*=\s*'([^']+)'", html or '')
        value = vm.group(1) if vm else ''
        out, seen = [], set()
        for part, group, c1, c2, c3 in re.findall(
                r"select_part\('(\d+)','(\d+)',this,'parent',"
                r"'([^']+)','([^']+)','([^']+)'\)", html or ''):
            if (part, group) in seen:
                continue
            seen.add((part, group))
            out.append(('SERVER ' + str(len(out) + 1), json.dumps({
                'code': code, 'part': part, 'group': group,
                'c1': c1, 'c2': c2, 'c3': c3, 'value': value})))
        return out

    def detailContent(self, ids):
        code = str(ids[0] if isinstance(ids, list) else ids)
        code = code.strip().strip('/')
        durl = HOST + '/' + code + '/'
        html = self._req_text(durl, referer=HOST + '/')
        servers = self._servers(html, code)
        if not servers:
            return {'list': [], 'msg': '未找到该影片'}
        pic = ''
        pm = re.search(r'property="og:image"\s+content="([^"]+)"',
                       html)
        if pm:
            pic = _html.unescape(pm.group(1))
        desc = ''
        dm = re.search(r'name="description"\s+content="([^"]+)"',
                       html) or re.search(
            r'content="([^"]+)"\s+name="description"', html)
        if dm:
            desc = _html.unescape(dm.group(1))
        meta = []
        rm = re.search(r'Release\s+([\d-]+)\s+Time\s+(\d+)', html)
        if rm:
            meta.append('Release: %s  Time: %s min'
                        % (rm.group(1), rm.group(2)))
        mm = re.search(r'Maker\s+([^<\n]+?)\s+Tag', html)
        if mm:
            meta.append('Maker: ' + mm.group(1).strip())
        vod = {
            'vod_id': code,
            'vod_name': code,
            'vod_pic': pic,
            'vod_remarks': code,
            'vod_content': '\n'.join([desc] + meta)[:600],
            'vod_play_from': '$$$'.join(s[0] for s in servers),
            'vod_play_url': '$$$'.join('正片$' + s[1]
                                       for s in servers),
        }
        return {'list': [vod]}

    # ---------------- embed 抽取 ----------------
    @staticmethod
    def _unpack(text):
        m = re.search(
            r"}\('(.*?)',(\d+),(\d+),'(.*?)'\.split\('\|'\)",
            text or '', re.S)
        if not m:
            return ''
        payload, base = m.group(1), int(m.group(2))
        count, keys = int(m.group(3)), m.group(4).split('|')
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

        table = {enc(i): keys[i]
                 for i in range(min(count, len(keys))) if keys[i]}
        return re.sub(r'\b\w+\b',
                      lambda mm: table.get(mm.group(0),
                                           mm.group(0)), payload)

    @staticmethod
    def _voe_decode(html):
        m = re.search(
            r'<script[^>]*type=["\']application/json["\'][^>]*>'
            r'(.*?)</script>', html or '', re.S)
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
            cfg = json.loads(b64d(t[::-1]))
            return cfg if isinstance(cfg, dict) else {}
        except Exception:
            return {}

    def _embed_api(self, html, embed_url):
        """dooplayer/mostplayer: meta x-embed-* → POST api。"""
        meta = {k: v for v, k in re.findall(
            r'content="([^"]*)"\s*name="?(x-embed-[a-z]+)', html)}
        if not meta.get('x-embed-token') or \
                not meta.get('x-embed-api'):
            return '', ''
        origin = '%s://%s' % urllib.parse.urlsplit(embed_url)[:2]
        api = meta['x-embed-api'].rstrip('/') + '/' + \
            urllib.parse.quote(meta['x-embed-token'], safe='')
        text = self._req_text(
            api, referer=embed_url, method='POST',
            data={'ref': origin}, post_type='json',
            extra={'Origin': origin, 'X-Embed-Auth': '1',
                   'X-Embed-ET': meta.get('x-embed-et', ''),
                   'X-Embed-SIG': meta.get('x-embed-sig', ''),
                   'Accept': 'application/json',
                   'Sec-Fetch-Dest': 'empty',
                   'Sec-Fetch-Mode': 'cors',
                   'Sec-Fetch-Site': 'same-origin'})
        try:
            data = json.loads(text or '{}')
        except Exception:
            return '', ''
        url = str(data.get('url') or '') if isinstance(
            data, dict) else ''
        if not url:
            return '', ''
        if url.startswith('/'):
            url = origin + url
        if '.m3u8' in url:
            return url, ''
        return '', url

    def _extract(self, html, embed_url):
        text = html or ''
        if 'x-embed-token' in text:
            m3u8, direct = self._embed_api(text, embed_url)
            if m3u8 or direct:
                return m3u8, direct
        hits = re.findall(
            r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', text)
        if hits:
            return hits[0].replace('\\/', '/'), ''
        if 'eval(function(p,a,c,k,e' in text:
            dec = self._unpack(text)
            hits = re.findall(
                r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', dec)
            if hits:
                return hits[0].replace('\\/', '/'), ''
        cfg = self._voe_decode(text)
        src = str(cfg.get('source') or '')
        if '.m3u8' in src:
            return src, ''
        dau = str(cfg.get('direct_access_url') or '')
        if dau.startswith('http'):
            return '', dau
        return '', ''

    def playerContent(self, flag, id, vipFlags):
        fail = {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0,
                'msg': '未找到播放地址'}
        try:
            ref = json.loads(str(id))
        except Exception:
            return fail
        code = str(ref.get('code') or '')
        durl = HOST + '/' + code + '/'
        text = self._req_text(
            HOST + '/ri3123o235r/', referer=durl, method='POST',
            data={'group': ref.get('group'), 'part': ref.get('part'),
                  'code': ref.get('c1'), 'code2': ref.get('c2'),
                  'code3': ref.get('c3'), 'value': ref.get('value'),
                  'sound': 'av'},
            post_type='form',
            extra={'X-Requested-With': 'XMLHttpRequest'})
        try:
            data = json.loads(text or '{}')
        except Exception:
            return fail
        urls = data.get('data') if isinstance(data, dict) else None
        if not urls:
            return fail
        embed = str(urls[0]).replace('\\/', '/')
        if '.m3u8' in embed:
            m3u8, direct = embed, ''
        elif embed.endswith('.mp4'):
            m3u8, direct = '', embed
        else:
            # 无 Sec-Fetch 头时 dooplayer/mostplayer 回 204 空
            html = self._req_text(
                embed, referer=durl,
                extra={'Sec-Fetch-Dest': 'iframe',
                       'Sec-Fetch-Mode': 'navigate',
                       'Sec-Fetch-Site': 'cross-site',
                       'Upgrade-Insecure-Requests': '1'})
            if not html:
                return fail
            m3u8, direct = self._extract(html, embed)
        if direct:
            # cdn stream 直链无后缀, 加 format 提示播放器按 mp4 处理
            if not re.search(r'\.(mp4|m3u8)(\?|$)', direct, re.I):
                direct += ('&' if '?' in direct else '?') + \
                    'format=.mp4'
            return {'parse': 0, 'playUrl': '', 'url': direct,
                    'jx': 0,
                    'header': {'User-Agent': UA,
                               'Referer': HOST + '/'}}
        if not m3u8:
            return fail
        m3u8 = _html.unescape(m3u8.replace('\\/', '/'))
        origin = '%s://%s/' % urllib.parse.urlsplit(embed)[:2]
        play = self._proxy_url('m3u8', m3u8, referer=origin)
        return {'parse': 0, 'playUrl': '', 'url': play, 'jx': 0,
                'header': {'User-Agent': UA}}
