#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TBJAV TVBox 爬虫 (type=3 Python spider, 映匣)
================================================================
数据源: tbjav.com (直连 200, 无 CF 墙时 requests 亦可; 页面一律
        宿主 net.req 优先 —— cookie jar + CF solver, 正文在
        content 不是 text —— 失败再 requests 兜底)
分类:   /genre/ltx-encode LTX 置顶 (实测 6,671 条 / 191 页 × 35),
        /genre/reducing-mosaic 破解 (25,275), 其后有码/无码/
        英文字幕/素人 (/jav-*); 分页 /pg-<n>, 带筛选时
        ?version=&quality=&year=&sort=&pg=<n> (站方表单实测)。
搜索:   /search/<关键词>; 番号精确重排: LTX 版 > 破解版 >
        原版 > 英字版 > 其它含番号 (SNOS-334 本站只有原版,
        /snos-334-rm 实测 404; IPZZ-971 有 LTX 版排第一)。
详情:   /<slug>; 线路按钮在 .episode-list 里按真实按钮解析
        (抽样均为单 F4; 若出现 episode-group 分组或同线多
        按钮, 视为分段: 第一集合并正片, 分段保留备选)。
播放:   /e/<slug> 页内 pt/pk 一次性令牌 -> POST /ajax/player
        {episode,filmId,pt,ts} -> player_enc base64+XOR(pk)
        解出播放器 iframe (实测 f4scdn.com/e/<tok> 301 到
        f4splay.vip) -> embed 页 data-api=/api/play/<uuid>
        -> GET ?ab=0&ad=1&sb=1&r=<详情> 回 {src: playlist.txt,
        expires_in:300}。清单/分片必须带 Origin (无 Origin
        403 实测), 清单后缀 .txt, 分片 .png 伪装裸 TS, 故走
        本机 localProxy 重写下发 (同 JavFuz/SupJav 约定)。
        详情页 Trailer iframe (f4s:<tok>) 绝不取用; ajax
        E_HUMAN/E_RATE 重试一次仍失败时回空 url + 可见 msg,
        不静默退 Trailer、不造假线。
合并:   同线多段时第一集为合并正片 (localProxy 拼 HLS:
        #EXT-X-DISCONTINUITY + 每段 MAP/KEY 原样代理,
        字幕按全片时长匹配), 分段保留备选; 任一段解析
        失败回可见「合并失败」。
封面:   cdn001.imggle.net / cdna.sextb.net 直链, 不加 @Headers。
"""
import re
import json
import time
import base64
import html as _html
import urllib.parse
from html.parser import HTMLParser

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
HOST = 'https://tbjav.com'
PAGE_SIZE = 35

# LTX 第一 (本站定位), 破解第二, 其余对齐站方导航
CATS = [
    ('genre:ltx-encode', 'LTX'),
    ('genre:reducing-mosaic', '破解'),
    ('jav-censored', '有码'),
    ('jav-uncensored', '无码'),
    ('jav-subtitle', '英文字幕'),
    ('jav-amateur', '素人'),
]

FILTERS = [
    {'key': 'sort', 'name': '排序',
     'value': [{'n': '最新更新', 'v': 'desc'},
               {'n': '新发行', 'v': 'release'},
               {'n': '最多观看', 'v': 'viewed'},
               {'n': '最多喜欢', 'v': 'liked'},
               {'n': '最多收藏', 'v': 'favorite'}]},
    {'key': 'version', 'name': '版本',
     'value': [{'n': '全部', 'v': 'all'},
               {'n': 'LTX', 'v': 'ltx'},
               {'n': '破解', 'v': 'rm'},
               {'n': '原版', 'v': 'original'},
               {'n': '英文字幕', 'v': 'sub'}]},
    {'key': 'quality', 'name': '画质',
     'value': [{'n': '全部', 'v': 'all'},
               {'n': 'HD', 'v': 'hd'},
               {'n': 'SD', 'v': 'sd'}]},
    {'key': 'year', 'name': '年份',
     'value': [{'n': '全部', 'v': 'all'}] +
              [{'n': str(y), 'v': str(y)} for y in range(2026, 2015, -1)]},
]

# 非影片 slug (导航/索引), 卡片解析时排除
RESERVED = {'jav-censored', 'jav-uncensored', 'jav-subtitle',
            'jav-amateur', 'genres', 'genre', 'list-actors', 'actor',
            'search', 'contact', 'terms', 'privacy', 'user', 'faq'}


class _EpisodeParser(HTMLParser):
    """解析 .episode-list: 线路按钮 / 分组 toggle / 分组菜单。
    按钮记录祖先菜单 id, 以区分「多服务器」与「同线分段」。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []          # (tag, class, menu_id)
        self.in_list = 0
        self.buttons = []        # {id, source, label, menu}
        self.toggles = {}        # menu_id -> label
        self._cur = None         # 正在收集文本的 button

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get('class') or ''
        menu_id = a.get('data-episode-group-menu') or ''
        if 'episode-list' in cls.split() or 'e-servers' in cls.split():
            self.in_list += 1
        self.stack.append((tag, cls, menu_id))
        if not self.in_list or tag != 'button':
            return
        menu = ''
        for _t, _c, mid in reversed(self.stack[:-1]):
            if mid:
                menu = mid
                break
        self._cur = {'attrs': a, 'label': '', 'menu': menu}

    def handle_data(self, data):
        if self._cur is not None:
            self._cur['label'] += data

    def handle_endtag(self, tag):
        if tag == 'button' and self._cur is not None:
            a = self._cur['attrs']
            label = ' '.join(self._cur['label'].split())
            toggle = a.get('data-episode-group-toggle')
            if toggle is not None:
                self.toggles[toggle] = label
            elif 'btn-player' in (a.get('class') or ''):
                self.buttons.append({
                    'id': str(a.get('data-id') or ''),
                    'source': str(a.get('data-source') or ''),
                    'label': label,
                    'menu': self._cur['menu'],
                })
            self._cur = None
        # 弹出到匹配标签 (容忍未闭合标签)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                popped = self.stack[i:]
                del self.stack[i:]
                for _t, cls, _m in popped:
                    if 'episode-list' in cls.split() \
                            or 'e-servers' in cls.split():
                        self.in_list = max(0, self.in_list - 1)
                break


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'TBJAV'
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
    def _req_text(self, url, referer='', method='GET', data=None,
                  post_type='form', extra_headers=None):
        headers = {'User-Agent': UA,
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
        if referer:
            headers['Referer'] = referer
        if extra_headers:
            headers.update(extra_headers)
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                opts = {'headers': headers, 'cookie': True,
                        'timeout': 55000}
                if method != 'GET':
                    opts['method'] = 'post'
                    opts['data'] = {str(k): str(v)
                                     for k, v in dict(data or {}).items()}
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
                    if text and method == 'POST':
                        # ajax 错误码 JSON (E_HUMAN 等) 也要回正文
                        return text
            except Exception:
                pass
        if self._sess is not None:
            try:
                if method == 'POST':
                    if post_type == 'json':
                        r = self._sess.post(url, json=data,
                                            headers=headers, timeout=25)
                    else:
                        r = self._sess.post(url, data=data,
                                            headers=headers, timeout=25)
                else:
                    r = self._sess.get(url, headers=headers, timeout=25)
                if r.status_code < 400 or method == 'POST':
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
        if '[ltx]' in s or 'ltx decensored' in s:
            tags.append('LTX')
        if 'reducing mosaic' in s or slug.endswith('-rm'):
            tags.append('破解')
        if 'english subtitle' in s or slug.endswith('-sub'):
            tags.append('英字')
        if 'uncensored' in s or slug.endswith('-un'):
            tags.append('无码')
        return ' '.join(tags)

    @staticmethod
    def _display_name(slug, title, code=''):
        """标题前置番号: 站方卡片/详情标题只有英文片名, 番号只在
        tray-item-code / slug / 封面上。番号进 vod_name 才方便
        搜索核对、JavDB 展开匹配与字幕按番号匹配。"""
        title = (title or '').strip()
        cand = (code or '').strip().upper() or slug.upper()
        pat = r'[A-Z0-9]{1,10}-\d{2,7}(?:-(?:RM|SUB|UN|LTX))?'
        if not re.fullmatch(pat, cand):
            cand = slug.upper()
        if not re.fullmatch(pat, cand):
            return title or slug.upper()
        if not title:
            return cand
        norm = lambda s: re.sub(r'[^A-Z0-9]', '', s.upper())
        if norm(cand) in norm(title[:40]):
            return title
        return cand + ' ' + title

    def _cards(self, page_html):
        out, seen = [], set()
        blocks = re.split(r'<div class="tray-item movie-card[^"]*">',
                          page_html or '')[1:]
        for b in blocks:
            m = re.search(r'<a href="/([^"/]+)" title="([^"]*)"', b)
            if not m:
                continue
            slug = _html.unescape(m.group(1)).strip()
            if not slug or slug in seen or slug in RESERVED:
                continue
            title = _html.unescape(m.group(2)).strip() or slug.upper()
            seen.add(slug)
            pic = ''
            im = re.search(
                r'class="tray-item-thumbnail[^"]*"[^>]*'
                r'(?:data-src|src)="([^"]+)"', b)
            if not im:
                im = re.search(r'<img[^>]+src="([^"]+)"', b)
            if im:
                pic = _html.unescape(im.group(1)).strip()
                if pic.startswith('//'):
                    pic = 'https:' + pic
                if 'default-cover' in pic or 'blank.gif' in pic:
                    pic = ''
            rm = re.search(r'tray-item-runtime">([^<]+)<', b)
            runtime = rm.group(1).strip() if rm else ''
            cm = re.search(r'tray-item-code">([^<]+)<', b)
            code = cm.group(1).strip() if cm else ''
            remarks = ' '.join(x for x in (
                self._variant(slug, title), runtime) if x)
            out.append({'vod_id': slug,
                        'vod_name': self._display_name(
                            slug, title, code)[:180],
                        'vod_pic': pic, 'vod_remarks': remarks})
        return out

    @staticmethod
    def _pagecount(page_html, page):
        nums = [int(n) for n in re.findall(r'pg-(\d+)', page_html or '')]
        nums += [int(n) for n in
                 re.findall(r'(?:[?&]|&amp;)pg=(\d+)',
                            page_html or '')]
        nums += [int(n) for n in
                 re.findall(r'\b\d+ of (\d+)\b', page_html or '')]
        if nums:
            return max(page, min(max(nums), 200))
        return page

    def _list_result(self, page_html, page):
        items = self._cards(page_html)
        pagecount = self._pagecount(page_html, page)
        if pagecount <= page and len(items) >= PAGE_SIZE:
            pagecount = page + 1
        return {'page': page, 'pagecount': pagecount,
                'limit': len(items) or PAGE_SIZE,
                'total': pagecount * PAGE_SIZE, 'list': items}

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter=False):
        classes = [{'type_id': cid, 'type_name': cname}
                   for cid, cname in CATS]
        filters = {cid: FILTERS for cid, _ in CATS}
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        # 首页推荐 = LTX 最新一页 (本站定位)
        return {'list': self._cards(self._page('/genre/ltx-encode'))}

    @staticmethod
    def _cat_path(tid):
        tid = str(tid or '').strip()
        if tid.startswith('genre:'):
            return '/genre/' + tid[6:]
        if tid in ('jav-censored', 'jav-uncensored', 'jav-subtitle',
                   'jav-amateur'):
            return '/' + tid
        if re.fullmatch(r'[a-z0-9-]+', tid):
            return '/genre/' + tid
        return '/genre/ltx-encode'

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        page = max(1, int(pg or 1))
        ext = extend if isinstance(extend, dict) else {}
        path = self._cat_path(tid)
        params = {}
        sort = str(ext.get('sort') or '').strip()
        if sort and sort != 'desc':
            params['sort'] = sort
        version = str(ext.get('version') or '').strip()
        if version and version != 'all':
            params['version'] = version
        quality = str(ext.get('quality') or '').strip()
        if quality and quality != 'all':
            params['quality'] = quality
        year = str(ext.get('year') or '').strip()
        if year and year != 'all':
            params['year'] = year
        if params:
            if page > 1:
                params['pg'] = str(page)
            path += '?' + urllib.parse.urlencode(params)
        elif page > 1:
            path += '/pg-%d' % page
        return self._list_result(self._page(path), page)

    @staticmethod
    def _norm_code(s):
        return re.sub(r'[^a-z0-9]', '', str(s or '').lower())

    def searchContent(self, key, quick=False, pg="1"):
        page = max(1, int(pg or 1))
        kw = str(key or '').strip()
        if not kw:
            return {'list': [], 'page': page, 'pagecount': page,
                    'limit': PAGE_SIZE, 'total': 0}
        path = '/search/' + urllib.parse.quote(kw, safe='')
        if page > 1:
            path += '/pg-%d' % page
        result = self._list_result(self._page(path), page)
        # 番号精确优先, 精确里 LTX > 破解 > 原版 > 英字
        code = self._norm_code(kw)

        def rank(it):
            slug = it['vod_id'].lower()
            base = re.sub(r'-(rm|sub|un|ltx)$', '', slug)
            exact = bool(code) and self._norm_code(base) == code
            if not exact:
                exact = bool(code) and code in self._norm_code(
                    it['vod_name'])
            if not exact:
                return 5
            title = it['vod_name'].lower()
            if '[ltx]' in title:
                return 0
            if slug.endswith('-rm') or 'reducing mosaic' in title:
                return 1
            if slug.endswith('-sub'):
                return 3
            return 2
        result['list'] = sorted(result['list'], key=rank)
        return result

    # ---------------- 详情 ----------------
    @staticmethod
    def _field(page_html, label):
        m = re.search(re.escape(label) + r':\s*(?:<strong>)?([^<]+)',
                      page_html or '')
        return _html.unescape(m.group(1)).strip() if m else ''

    @staticmethod
    def _links_field(page_html, label, kind):
        m = re.search(re.escape(label) + r':(.*?)(?:</div>|$)',
                      page_html or '', re.S)
        if not m:
            return []
        names = []
        for name in re.findall(
                r'href="/' + kind + r'/[^"]+"[^>]*>'
                r'(?:<strong>)?([^<]+)', m.group(1)):
            name = _html.unescape(name).strip()
            if name and name not in names:
                names.append(name)
        return names

    def _parse_lines(self, page_html):
        """回 [(线路名, [episode_id, ...]), ...] 按页面顺序。
        分组菜单内按钮 = 同线分段; 无分组按钮按标签归线
        (同名重复 / 'F4 Part 1' 形 = 分段, 纯分段标签归一条线)。"""
        parser = _EpisodeParser()
        try:
            parser.feed(page_html or '')
        except Exception:
            pass
        lines, order = {}, []

        def add(name, ep_id):
            name = (name or '').strip() or '播放'
            if name not in lines:
                lines[name] = []
                order.append(name)
            if ep_id and ep_id not in lines[name]:
                lines[name].append(ep_id)

        part_only = []
        for btn in parser.buttons:
            if not btn['id'] or btn['id'] == '0':
                continue
            label = btn['label']
            if btn['menu']:
                add(parser.toggles.get(btn['menu']) or label or 'F4',
                    btn['id'])
                continue
            m = re.fullmatch(
                r'([A-Za-z]{1,5})\s*(?:part|ep\.?|#|-|_)?\s*\d+',
                label, re.I)
            if m and label.upper() not in ('F4', 'SW', 'FL', 'DD',
                                           'ST', 'VIP'):
                add(m.group(1).upper(), btn['id'])
            elif re.fullmatch(
                    r'(?:part|ep\.?|episode)?\s*\d+|上集|下集|第\d+集',
                    label, re.I):
                part_only.append(btn['id'])
            else:
                add(label.upper() if len(label) <= 5 else label,
                    btn['id'])
        if part_only:
            # 纯分段标签: 若已有线路则并入第一条, 否则自成一条
            target = order[0] if order else '播放'
            for ep_id in part_only:
                add(target, ep_id)
        return [(name, lines[name]) for name in order if lines[name]]

    def detailContent(self, ids):
        slug = str(ids[0] if isinstance(ids, list) else ids).strip()
        slug = slug.rstrip('/').split('/')[-1]
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', slug):
            return {'list': []}
        page_html = self._page('/' + slug)
        if not page_html or 'Page Not Found' in page_html[:4000]:
            return {'list': []}

        tm = re.search(r'property="og:title" content="([^"]+)"',
                       page_html)
        title = _html.unescape(tm.group(1)).strip() if tm else ''
        title = re.sub(r'^Watch\s+\S+\s+Online:\s*', '', title)
        if not title:
            hm = re.search(r'<h1[^>]*>(.*?)</h1>', page_html, re.S)
            title = ' '.join(re.sub(r'<[^>]+>', ' ',
                                    _html.unescape(hm.group(1))
                                    ).split()) if hm else slug.upper()
            title = re.sub(r'^\S+\s+', '', title, count=1) \
                if title.upper().startswith(slug.upper()) else title
        pm = re.search(r'property="og:image" content="([^"]+)"',
                       page_html)
        pic = _html.unescape(pm.group(1)).strip() if pm else ''
        # 详情封面 webp poster 优先 (竖版)
        cm = re.search(r'data-src="(https://[^"]+/poster/[^"]+)"',
                       page_html)
        if cm:
            pic = _html.unescape(cm.group(1)).strip()

        cast = self._links_field(page_html, 'Cast(s)', 'actor')
        genres = self._links_field(page_html, 'Genre(s)', 'genre')
        studio = self._links_field(page_html, 'Studio', 'studio')
        release = self._field(page_html, 'Release Date')
        runtime = self._field(page_html, 'Runtimes')
        quality = self._field(page_html, 'Quality')
        year_m = re.search(r'(\d{4})', release or '')

        lines = self._parse_lines(page_html)
        froms, urls = [], []
        for name, eps in lines:
            froms.append(name)
            if len(eps) == 1:
                named = ['正片$tb:%s|%s' % (slug, eps[0])]
            else:
                merged = 'tbmerge:' + base64.urlsafe_b64encode(
                    json.dumps({'slug': slug, 'eps': eps}).encode()
                ).decode().rstrip('=')
                named = ['正片$' + merged]
                for i, ep in enumerate(eps):
                    if len(eps) == 2:
                        ep_name = '上集' if i == 0 else '下集'
                    else:
                        ep_name = '第%d集' % (i + 1)
                    named.append('%s$tb:%s|%s' % (ep_name, slug, ep))
            urls.append('#'.join(named))

        remarks = ' '.join(x for x in (
            self._variant(slug, title),
            (runtime + ' min') if runtime else '', quality) if x)
        display = self._display_name(slug, title)
        content = display
        if cast:
            content += '\n演员: ' + ', '.join(cast[:6])
        if studio:
            content += '\n片商: ' + ', '.join(studio[:2])
        if genres:
            content += '\n类型: ' + ', '.join(genres[:12])
        if release:
            content += '\n发行: ' + release
        if not froms:
            content += '\n(本站该标题暂无可用播放线路)'

        vod = {
            'vod_id': slug,
            'vod_name': display[:220],
            'vod_pic': pic,
            'vod_year': year_m.group(1) if year_m else '',
            'vod_remarks': remarks,
            'vod_actor': ', '.join(cast[:6]),
            'vod_content': content[:900],
            'vod_play_from': '$$$'.join(froms) if froms else 'TBJAV',
            'vod_play_url': '$$$'.join(urls) if urls
                            else ('暂无可用线路$' + slug),
        }
        return {'list': [vod]}

    # ---------------- 播放解析 ----------------
    def _ajax_episode(self, slug, episode, state):
        """POST /ajax/player 取正片 iframe; state 持有 pt/pk/film
        令牌链 (next_pt 轮换), 失败刷新 /e/ 重试一次。
        成功回 iframe URL 列表, 失败回 (None, 错误码)。"""
        embed_url = HOST + '/e/' + slug
        last_err = 'empty'
        for _attempt in range(2):
            if not state.get('pt'):
                page_html = self._req_text(embed_url,
                                           referer=HOST + '/' + slug)
                tm = re.search(r'var pt = "([^"]+)", pk = "([^"]+)"',
                               page_html or '')
                fm = re.search(r'data-film="(\d+)"', page_html or '')
                if not tm or not fm:
                    last_err = 'no-token'
                    continue
                state['pt'], state['pk'] = tm.group(1), tm.group(2)
                state['film'] = fm.group(1)
            pk = state['pk']
            text = self._req_text(
                HOST + '/ajax/player', referer=embed_url,
                method='POST', post_type='form',
                data={'episode': str(episode),
                      'filmId': state['film'],
                      'pt': state['pt'], 'ts': ''},
                extra_headers={'Origin': HOST,
                               'X-Requested-With': 'XMLHttpRequest'})
            try:
                item = json.loads(text or '{}')
            except Exception:
                item = {}
            if item.get('next_pt') and item.get('next_pk'):
                state['pt'] = str(item['next_pt'])
                state['pk'] = str(item['next_pk'])
            else:
                state['pt'] = ''
            enc = item.get('player_enc') or ''
            if enc:
                try:
                    raw = base64.b64decode(enc)
                    dec = ''.join(
                        chr(b ^ ord(pk[i % len(pk)]))
                        for i, b in enumerate(raw))
                except Exception:
                    return None, 'decode-failed'
                iframes = []
                for src in re.findall(
                        r'<iframe[^>]+src=["\']([^"\']+)["\']',
                        dec, re.I):
                    src = _html.unescape(src).strip()
                    if src.startswith('//'):
                        src = 'https:' + src
                    if src.startswith('http') and not re.search(
                            r'whitetrafsa|realsrv|exoclick|trafficjunky',
                            src, re.I):
                        iframes.append(src)
                if iframes:
                    return iframes, ''
                m = re.search(
                    r'https?://[^\s"\'<>]+\.(?:m3u8|mp4|txt)'
                    r'(?:\?[^\s"\'<>]*)?', dec, re.I)
                if m:
                    return [m.group(0)], ''
                return None, 'no-iframe'
            last_err = str(item.get('code') or item.get('error')
                           or 'empty')[:40]
            state['pt'] = ''  # 下一轮重新 GET /e/ 取新鲜令牌
        return None, last_err

    def _resolve_embed(self, embed, slug):
        """embed 页 -> {u, ref, org} 直链 dict; 失败 None。
        f4 系: data-api -> /api/play/<uuid> -> {src: playlist.txt}。"""
        if re.search(r'\.(m3u8|mp4|txt)(\?|$)', embed, re.I):
            return {'u': embed, 'ref': HOST + '/' + slug, 'org': ''}
        page_html = self._req_text(embed, referer=HOST + '/' + slug)
        if not page_html:
            return None
        origin = 'https://' + (urllib.parse.urlsplit(embed).netloc or '')
        dm = re.search(r'data-api=["\']([^"\']+)["\']', page_html)
        if dm:
            api = urllib.parse.urljoin(embed, _html.unescape(dm.group(1)))
            api += ('&' if '?' in api else '?') + \
                'ab=0&ad=1&sb=1&r=' + urllib.parse.quote(
                    HOST + '/' + slug, safe='')
            text = self._req_text(api, referer=embed)
            try:
                item = json.loads(text or '{}')
            except Exception:
                item = {}
            src = str(item.get('src') or '')
            if src.startswith('http'):
                return {'u': src, 'ref': embed, 'org': origin}
            return None
        m = re.search(r'https?://[^\s"\'<>]+\.(?:m3u8|mp4)'
                      r'(?:\?[^\s"\'<>]*)?', page_html, re.I)
        if m:
            return {'u': _html.unescape(m.group(0)), 'ref': embed,
                    'org': ''}
        return None

    def _resolve_episode(self, slug, episode, state):
        iframes, err = self._ajax_episode(slug, episode, state)
        if not iframes:
            return None, err
        for embed in iframes:
            got = self._resolve_embed(embed, slug)
            if got:
                return got, ''
        return None, 'embed-unresolved'

    @staticmethod
    def _fail(msg):
        return {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0,
                'msg': msg}

    def playerContent(self, flag, id, vipFlags=None):
        pid = str(id or '').strip()
        if pid.startswith('tbmerge:'):
            try:
                data = self._b64json(pid[8:])
                slug = str(data['slug'])
                eps = [str(e) for e in data['eps']]
            except Exception:
                return self._fail('合并失败: 分段信息损坏')
            state, parts = {}, []
            for ep in eps:
                got, err = self._resolve_episode(slug, ep, state)
                if not got or re.search(r'\.mp4(\?|$)', got['u'], re.I):
                    return self._fail(
                        '合并失败: 有分段解析不到播放地址 (%s)' % err)
                parts.append(got)
            return {'parse': 0, 'playUrl': '',
                    'url': self._merge_proxy('merge', parts), 'jx': 0,
                    'header': {'User-Agent': UA}}
        if pid.startswith('tb:'):
            rest = pid[3:]
            if '|' not in rest:
                return self._fail('TBJAV: 播放信息损坏')
            slug, episode = rest.split('|', 1)
            got, err = self._resolve_episode(slug, episode, {})
            if not got:
                return self._fail(
                    'TBJAV: 该线路暂不可用 (%s)' % (err or 'unknown'))
            if re.search(r'\.mp4(\?|$)', got['u'], re.I):
                return {'parse': 0, 'playUrl': '', 'url': got['u'],
                        'jx': 0,
                        'header': {'User-Agent': UA,
                                   'Referer': got['ref']}}
            # HLS 清单 .txt + 必须 Origin: 本机代理重写下发
            play = self._proxy_url('m3u8', got['u'],
                                   referer=got['ref'],
                                   origin=got['org'])
            return {'parse': 0, 'playUrl': '', 'url': play, 'jx': 0,
                    'header': {'User-Agent': UA}}
        return self._fail('TBJAV: 该线路暂不可用')

    # ---------------- localProxy 本机转流 ----------------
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
        # 分片名 .png 但实测裸 TS; 只有真 PNG 头才剥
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
                    if kind == 'ts' and re.search(
                            r'\.(m3u8|txt)(\?|$)', absu, re.I):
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
                return [502, 'text/plain',
                        b'upstream playlist is not m3u8']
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
