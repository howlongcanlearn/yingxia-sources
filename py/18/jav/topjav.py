#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TopJAV TVBox 爬虫 (type=3 Python spider, 映匣)
================================================================
数据源: topjav.tv (直连 200; 页面一律宿主 net.req 优先 ——
        cookie jar + CF solver, 正文在 content 不是 text ——
        失败再 requests 兜底)
分类:   /en/categories/reducing_mosaic 破解置顶 (实测 15.2K /
        506 页 × 30), 其后有码/无码/素人/中文/热门;
        分页 ?page=<n>, 排序 ?sort=most-viewed|best-reviews。
搜索:   /en/search?s=<关键词>[&page=<n>]; 番号精确重排:
        破解版 (-REDUCING-MOSAIC) > 原版 > 其它含番号
        (SNOS-334 两版都有, 破解版排第一; IPZZ-971 本站
        实测 0 结果, 如实回空)。
详情:   /en/video/<id>; 单标题单链接, 无分段/多集结构
        (抽样及目标番号均如此), 故不做合并, 一集正片。
播放:   详情页 JWPlayer file: f("<混淆串>"), 站方 f() 实测为
        atob(reverse(s.slice(16, -16))) -> 签名 m3u8
        https://topjav.tv/en/m3u8/<id>.m3u8?time=&sig=&sig2=
        (签名约 1 小时级过期, 播放时现解现取, 不缓存)。
        清单为媒体清单 (非 master), 分片在 b-cdn 带 token,
        清单/分片均无需特殊头 (无 Referer 实测 200/206),
        直链交播放器。解不出/签名失效回空 url + 可见 msg,
        不造假线、不退预告。
封面:   topjav.tv/storage/images/<id>/thumbnail.jpg 直链。
"""
import re
import base64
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
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
HOST = 'https://topjav.tv'
PAGE_SIZE = 30

# 破解第一 (本站定位), 其余对齐站方分类表
CATS = [
    ('reducing_mosaic', '破解'),
    ('censored', '有码'),
    ('uncensored', '无码'),
    ('amateur', '素人'),
    ('chinese-av', '中文'),
    ('__popular', '热门'),
]

SORTS = [
    {'key': 'sort', 'name': '排序',
     'value': [{'n': '最新', 'v': ''},
               {'n': '最多观看', 'v': 'most-viewed'},
               {'n': '最高评分', 'v': 'best-reviews'}]},
]


class Spider(BaseSpider):

    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = 'TopJAV'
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
    def _req_text(self, url, referer=''):
        headers = {'User-Agent': UA,
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
        if referer:
            headers['Referer'] = referer
        net = getattr(self, 'net', None)
        if net is not None:
            try:
                r = net.req(url, {'headers': headers, 'cookie': True,
                                  'timeout': 55000})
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
                r = self._sess.get(url, headers=headers, timeout=25)
                if r.status_code < 400:
                    return r.text
            except Exception:
                pass
        return ''

    def _page(self, path):
        return self._req_text(HOST + path, referer=HOST + '/en')

    # ---------------- 列表解析 ----------------
    def _cards(self, page_html):
        out, seen = [], set()
        blocks = re.split(r'<article class="movie-item">',
                          page_html or '')[1:]
        for b in blocks:
            m = re.search(r'href="(?:https://topjav\.tv)?/en/video/(\d+)"',
                          b)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            tm = re.search(r'<h3[^>]*>([^<]+)</h3>', b)
            title = _html.unescape(tm.group(1)).strip() if tm else ''
            if not title:
                am = re.search(r'class="main-image"[^>]*alt="([^"]*)"', b)
                title = _html.unescape(am.group(1)).strip() if am else vid
            seen.add(vid)
            pic = ''
            im = re.search(r'class="main-image"[^>]*src="([^"]+)"', b)
            if not im:
                im = re.search(r'src="(https://topjav\.tv/storage/'
                               r'images/\d+/thumbnail\.jpg)"', b)
            if im:
                pic = _html.unescape(im.group(1)).strip()
            if not pic:
                pic = '%s/storage/images/%s/thumbnail.jpg' % (HOST, vid)
            dm = re.search(r'class="duration">([^<]+)<', b)
            duration = dm.group(1).strip() if dm else ''
            dtm = re.search(r'class="date">([^<]+)<', b)
            date = dtm.group(1).strip() if dtm else ''
            tags = []
            if 'REDUCING-MOSAIC' in title.upper():
                tags.append('破解')
            remarks = ' '.join(x for x in
                               (' '.join(tags), duration, date) if x)
            out.append({'vod_id': vid, 'vod_name': title[:160],
                        'vod_pic': pic, 'vod_remarks': remarks})
        return out

    @staticmethod
    def _pagecount(page_html, page):
        nums = [int(n) for n in
                re.findall(r'(?:[?&]|&amp;)page=(\d+)',
                           page_html or '')]
        if nums:
            return max(page, max(nums))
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
        filters = {cid: SORTS for cid, _ in CATS
                   if cid != '__popular'}
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        # 首页推荐 = 破解最新一页 (本站定位)
        return {'list': self._cards(
            self._page('/en/categories/reducing_mosaic'))}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        page = max(1, int(pg or 1))
        tid = str(tid or '').strip()
        ext = extend if isinstance(extend, dict) else {}
        if tid == '__popular':
            path = '/en/popular'
            params = {}
        elif re.fullmatch(r'[a-z0-9_-]+', tid):
            path = '/en/categories/' + tid
            params = {}
            sort = str(ext.get('sort') or '').strip()
            if sort in ('most-viewed', 'best-reviews'):
                params['sort'] = sort
        else:
            path = '/en/categories/reducing_mosaic'
            params = {}
        if page > 1:
            params['page'] = str(page)
        if params:
            path += '?' + urllib.parse.urlencode(params)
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
        path = '/en/search?s=' + urllib.parse.quote(kw)
        if page > 1:
            path += '&page=%d' % page
        result = self._list_result(self._page(path), page)
        # 番号精确优先, 精确里破解版第一
        code = self._norm_code(kw)

        def rank(it):
            title = it['vod_name']
            head = title.split(' ')[0]
            base = re.sub(r'-REDUCING-MOSAIC(?:-\d+)?$', '', head,
                          flags=re.I)
            exact = bool(code) and self._norm_code(base) == code
            if not exact:
                exact = bool(code) and code in self._norm_code(title)
                return 2 if exact else 3
            return 0 if 'REDUCING-MOSAIC' in title.upper() else 1
        result['list'] = sorted(result['list'], key=rank)
        return result

    # ---------------- 详情 ----------------
    @staticmethod
    def _info_field(page_html, label):
        m = re.search(r'<span class="info-data">' + re.escape(label) +
                      r':</span>(.*?)(?=<li>|</ul>)',
                      page_html or '', re.S)
        if not m:
            return []
        names = []
        for name in re.findall(r'<a[^>]*>([^<]+)</a>', m.group(1)):
            name = ' '.join(_html.unescape(name).split())
            if name and name not in names:
                names.append(name)
        return names

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids).strip()
        vid = vid.rstrip('/').split('/')[-1]
        if not vid.isdigit():
            return {'list': []}
        page_html = self._page('/en/video/' + vid)
        if not page_html:
            return {'list': []}
        hm = re.search(r'<h1 class="movie-detail-name">([^<]+)</h1>',
                       page_html)
        if not hm:
            return {'list': []}
        title = _html.unescape(hm.group(1)).strip()
        pm = re.search(r'property="og:image" content="([^"]+)"',
                       page_html)
        pic = _html.unescape(pm.group(1)).strip() if pm else \
            '%s/storage/images/%s/thumbnail.jpg' % (HOST, vid)
        cast = self._info_field(page_html, 'Actress')
        genres = self._info_field(page_html, 'Genre')
        maker = self._info_field(page_html, 'Maker')
        cats = self._info_field(page_html, 'Category')

        remarks = '破解' if 'REDUCING-MOSAIC' in title.upper() else ''
        content = title
        if cast:
            content += '\n演员: ' + ', '.join(cast[:6])
        if maker:
            content += '\n片商: ' + ', '.join(maker[:2])
        if cats:
            content += '\n分类: ' + ', '.join(cats[:6])
        if genres:
            content += '\n类型: ' + ', '.join(genres[:12])

        vod = {
            'vod_id': vid,
            'vod_name': title[:200],
            'vod_pic': pic,
            'vod_year': '',
            'vod_remarks': remarks,
            'vod_actor': ', '.join(cast[:6]),
            'vod_content': content[:900],
            'vod_play_from': 'TopJAV',
            'vod_play_url': '正片$top:' + vid,
        }
        return {'list': [vod]}

    # ---------------- 播放解析 ----------------
    @staticmethod
    def _decode_file(page_html):
        """详情页 file: f("<串>") -> 签名 m3u8。
        站方 f() = atob(reverse(s.slice(16, -16)))。"""
        m = re.search(r'file:\s*f\("([^"]+)"\)', page_html or '')
        if not m:
            # 明文 m3u8 兜底 (站方改版时), 仍须是本站签名清单形态
            m2 = re.search(r'https://topjav\.tv/en/m3u8/\d+\.m3u8'
                           r'\?[^\s"\'<>]+', page_html or '')
            return _html.unescape(m2.group(0)) if m2 else ''
        enc = m.group(1)
        if len(enc) <= 32:
            return ''
        try:
            raw = base64.b64decode(enc[16:-16][::-1])
            url = raw.decode('utf-8', 'ignore').strip()
        except Exception:
            return ''
        if url.startswith('http') and '.m3u8' in url:
            return url
        return ''

    def playerContent(self, flag, id, vipFlags=None):
        pid = str(id or '').strip()
        vid = pid[4:] if pid.startswith('top:') else pid
        vid = vid.rstrip('/').split('/')[-1]
        fail = {'parse': 0, 'playUrl': '', 'url': '', 'jx': 0,
                'msg': 'TopJAV: 该标题暂无可用播放地址'}
        if not vid.isdigit():
            return fail
        # 签名短时效: 播放时现取详情现解, 不缓存
        page_html = self._page('/en/video/' + vid)
        url = self._decode_file(page_html)
        if not url:
            return fail
        return {'parse': 0, 'playUrl': '', 'url': url, 'jx': 0,
                'header': {'User-Agent': UA,
                           'Referer': HOST + '/en/video/' + vid}}
