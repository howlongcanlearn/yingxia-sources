#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
7MMTV TVBox 爬虫 (type=3 Python spider)
================================================================
数据源: 7mmtv.sx/zh 中文版。站内量 (2026-12-17 导航实数):
        無碼破解 107397 / 中字AV 41737 / 有碼AV 160538 /
        素人AV 38767 / 無碼AV 46794 / 國產 27336。
        同一番号常有多版 (如 SNOS-334: 中字+無碼破解+有碼),
        搜索排序: 精确番号优先, 同番号 無碼破解>中字>其余。
搜索:   GET /zh/searchall_search/all/<kw>/<pg>.html (实测可用,
        不必走表单 POST)。
详情:   mvarr 加密播放器表 (二进制段 XOR + base64 + AES-128-CBC,
        key/iv 在详情页变量里, 同 18av 的 protect 方案)。
线路:   SP (站方默认, play.php -> streamsuperpro m3u8 480/720,
        SNOS-334 实测 1916 段 159.6 分 = 全片) 优先;
        SW (mmsi02 / streamwish 系) / VH (mmvh02 / vidhide 系)
        各 CD1/CD2, embed 页 packer 解包取 hls2, 走本机
        localProxy 转流 (token 绑 IP, 清单/分片同手机出口)。
        SW/VH 助手出口 hls4 403、hls2 超时, 真机待验;
        SP 已实测全片。失败返回 parse:1 embed 页, 不假兜底。
过盾:   页面走映匣宿主 net.req (cookie jar + CF solver),
        无宿主时 requests/urllib 兜底 (CLI 可测)。
分类:   主分类 + 二级筛选 (排序最新/隨機; 有碼/破解/中字走有碼題材
        分組, 素人走素人題材分組, 無碼/素人另有片商; 已剔未成年
        指向类目)。站内无热门排序, 不造假排序。
"""
import re
import json
import base64
import urllib.parse
import urllib.request
import ssl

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
HOST = 'https://7mmtv.sx'

CATS = [
    ('reducing-mosaic', '無碼破解'),
    ('chinese', '中字AV'),
    ('censored', '有碼AV'),
    ('uncensored', '無碼AV'),
    ('amateurjav', '素人AV'),
    ('amateur', '國產影片'),
]
TYPE_LABEL = {
    'reducing-mosaic': '無碼破解', 'chinese': '中字', 'censored': '有碼',
    'uncensored': '無碼', 'amateurjav': '素人', 'amateur': '國產',
    'klive': '韓國直播', 'clive': '中國直播',
}
# 同番号多版排序: 破解 > 中字 > 無碼 > 素人 > 有碼 > 國產
TYPE_RANK = {'reducing-mosaic': 0, 'chinese': 1, 'uncensored': 2,
             'amateurjav': 3, 'censored': 4, 'amateur': 5}
LINE_ORDER = {'SP': 0, 'SW': 10, 'VH': 20}
# 二级题材分组 (站内類別清單实抓 2026-12-18, 已剔未成年指向类目)
CEN_TAGS = [('主題', [('1', '企畫'), ('2', '女同性戀'), ('3', '獵豔'), ('4', '野外・露出'), ('5', '偶像藝人'), ('6', '其他戀物癖'), ('7', '近親相姦'), ('8', '戀乳癖'), ('9', '情侶'), ('10', '男同性恋'), ('11', '花癡'), ('12', '偷窥'), ('13', '戀腿癖'), ('14', '其他'), ('15', '性騷擾'), ('16', '倒追'), ('17', '性奴'), ('18', '跳舞'), ('19', '雙性人'), ('20', '姐妹'), ('21', '通姦'), ('22', '粗暴'), ('24', '惡作劇'), ('25', '妄想'), ('26', '殘忍畫面'), ('27', '爛醉如泥的'), ('28', '處女'), ('29', '美容院'), ('30', '性感的'), ('31', '女同接吻'), ('32', '運動'), ('33', '瘙癢'), ('34', '出軌'), ('36', '處男'), ('37', '蠻橫嬌羞'), ('38', '觸手'), ('39', '嘔吐'), ('40', '折磨'), ('42', '女優ベスト・総集編'), ('43', '温泉'), ('44', 'M男'), ('45', '原作コラボ'), ('46', '16時間以上作品'), ('47', 'デカチン・巨根'), ('48', 'ファン感謝・訪問'), ('50', '巨尻'), ('51', 'ハーレム'), ('52', '日焼け'), ('53', '早漏'), ('54', 'キス・接吻'), ('55', '汗だく')]), ('腳色', [('56', '服務生'), ('58', '女主播'), ('60', '黑人演員'), ('61', '蕩婦'), ('62', '護士'), ('63', '家教'), ('64', '母親'), ('65', '女教師'), ('66', '展場女孩'), ('68', '賽車女郎'), ('69', '妓女'), ('70', '各種職業'), ('71', '女醫生'), ('72', '已婚婦女'), ('73', '白人'), ('74', '千金小姐'), ('75', '寡婦'), ('76', '車掌小姐'), ('77', '格鬥家'), ('78', '姐姐'), ('79', '新娘、嫩妻'), ('80', '美少女'), ('81', '秘書'), ('82', '模特兒'), ('83', '女主人、女老板'), ('84', '明星臉'), ('85', '女檢察官'), ('87', '義母'), ('88', '講師'), ('89', '伴侶'), ('90', '亞洲女演員'), ('91', '公主'), ('92', '童年朋友'), ('93', '黑幫成員')]), ('服裝', [('94', '角色扮演'), ('95', '眼鏡'), ('96', '泳裝'), ('98', '迷你裙'), ('99', '女樸'), ('100', '旗袍'), ('103', '內衣'), ('104', '體育服'), ('105', '和服・喪服'), ('106', 'OL'), ('107', '身體意識'), ('108', '連褲襪'), ('109', '空中小姐'), ('110', '迷你裙警察'), ('111', '裸體圍裙'), ('112', '緊身衣'), ('113', '制服'), ('115', '女祭司'), ('116', '貓耳女'), ('117', '兔女郎'), ('118', '猥褻穿著'), ('120', '女裝人妖'), ('121', '女忍者'), ('122', '娃娃'), ('123', '及膝襪'), ('124', '女戰士')]), ('體型', [('127', '巨乳'), ('128', '貧乳・微乳'), ('130', '熟女'), ('131', '孕婦'), ('132', '苗條'), ('133', '胖女人'), ('134', '無毛'), ('135', '變性者'), ('136', '高'), ('137', '屁股'), ('139', '乳房'), ('140', '肌肉'), ('141', '超乳')]), ('行為', [('142', '中出'), ('143', '顏射'), ('144', '自慰'), ('146', '肛交'), ('147', '吞精'), ('148', '打手槍'), ('149', '放尿'), ('150', '亂交'), ('151', '口交'), ('152', '飲尿'), ('153', '排便'), ('154', '乳交'), ('155', '潮吹'), ('156', '淫語'), ('157', '69'), ('158', '深喉'), ('159', '拳交'), ('160', '舔陰'), ('161', '騎乗位'), ('162', '按摩'), ('163', '手指插入'), ('164', '母乳'), ('165', '足交'), ('166', '食糞'), ('167', '顏面騎乘'), ('168', '肛内中出')]), ('玩法', [('169', '多P'), ('170', '按摩棒'), ('171', '緊縛'), ('172', '跳蛋'), ('173', '玩具'), ('174', '糞便'), ('175', 'SM'), ('176', '車震'), ('177', '藥物'), ('180', '監禁'), ('181', '灌腸'), ('182', '鴨嘴'), ('183', '插入異物'), ('184', '輪姦'), ('185', '拘束'), ('186', '凌辱'), ('187', '羞恥'), ('188', '乳液'), ('189', '催眠'), ('190', '子宮頸'), ('191', '女優按摩棒'), ('192', '立即口交')]), ('類別', [('193', '合集'), ('194', '單體作品'), ('195', 'DMM獨家'), ('197', '局部特寫'), ('198', '素人'), ('199', '第一人稱攝影'), ('200', '國外進口'), ('201', '纪录片'), ('202', '投稿'), ('203', '數位馬賽克'), ('204', '首次亮相'), ('206', '薄馬賽克'), ('207', '4小時以上作品'), ('208', '介紹影片'), ('209', '主觀視角'), ('210', '高畫質'), ('211', '戀愛'), ('212', '戲劇'), ('213', '複刻版'), ('214', '限時降價'), ('215', '故事集'), ('216', '特效'), ('217', '3D'), ('222', '教學'), ('223', '給女性觀眾'), ('224', '恐怖'), ('225', '合作作品')])]
AMA_TAGS = [('主題', [('3', '花癡'), ('4', '獵豔、搭訕'), ('19', '美容按摩'), ('21', '情侶'), ('55', '風俗'), ('24', '企畫'), ('27', '偷窥'), ('32', '通姦'), ('36', '女同性戀'), ('43', '處男'), ('48', '近親相姦'), ('58', '汗だく'), ('80', '奴隷'), ('81', 'デカチン・巨根'), ('86', '野外・露出'), ('102', '鬼畜'), ('115', '巨尻'), ('121', '倒追'), ('127', '運動'), ('128', '温泉'), ('130', '姐妹'), ('133', '處女'), ('143', '爛醉如泥的'), ('160', '偶像藝人'), ('169', '出軌'), ('187', '日焼け'), ('73', '金髪・ブロンド'), ('147', '淫亂')]), ('腳色', [('5', '人妻'), ('23', '痴女'), ('31', '新娘、嫩妻'), ('35', '姐姐'), ('39', '各種職業'), ('46', '妓女'), ('53', '美少女'), ('59', '女教師'), ('75', '護士'), ('76', '千金小姐'), ('175', '模特兒'), ('183', '女主播'), ('186', '教練'), ('195', '伴侶'), ('93', '空姐・CA')]), ('服裝', [('9', '角色扮演'), ('68', '和服・浴衣'), ('26', 'OL'), ('60', '制服'), ('65', '迷你裙'), ('69', '女僕'), ('70', '內衣'), ('101', '泳裝'), ('113', '及膝襪'), ('120', '眼鏡')]), ('體型', [('8', '乳房'), ('11', '苗條'), ('17', '熟女'), ('33', '巨乳'), ('85', '爆乳'), ('54', '屁股'), ('89', '無毛'), ('90', '貧乳・微乳'), ('119', '高'), ('129', '胖女人'), ('231', 'D杯'), ('226', 'E杯'), ('229', 'F杯'), ('230', 'G杯'), ('222', 'H杯')]), ('行為', [('125', '口内発射'), ('15', '中出'), ('16', '自慰'), ('18', '打手槍'), ('25', '顏射'), ('34', '潮吹'), ('40', '乳交'), ('57', '亂交'), ('62', '深喉'), ('79', '肛交'), ('95', '顏面騎乘'), ('104', '足交'), ('161', '母乳'), ('181', '吞精'), ('37', '放尿・失禁'), ('42', '羞恥・辱め')]), ('玩法', [('7', '女優按摩棒'), ('14', '拘束'), ('38', '按摩棒'), ('50', 'SM'), ('51', '車震'), ('64', '立即口交'), ('108', '多P'), ('123', '輪姦'), ('56', '乳液・油'), ('72', '藥物・壯陽藥')]), ('類別', [('1', '素人'), ('106', '配信専用素人'), ('228', '短髮'), ('145', '清楚'), ('66', '美腳'), ('67', '美尻'), ('103', '手マン'), ('78', '初撮り'), ('2', '纪录片'), ('61', '高清(HD)'), ('10', '第一人稱攝影'), ('44', '單體作品'), ('52', '主觀視角'), ('74', '國外進口'), ('132', '投稿'), ('216', '獨家'), ('246', '新登場メーカー')])]

MAKERS = {
    'uncensored': [('37','FC2'),('31','天然むすめ'),('32','一本道'),
        ('30','カリビアンコム'),('40','カリビアンコムPPV'),('17','HEYZO'),
        ('29','東京熱'),('35','ガチん娘'),('36','パコパコママ'),
        ('38','人妻斬り'),('39','エッチな0930'),('34','エッチな4610'),
        ('126','トリプルエックス')],
    'amateurjav': [('1586','ラグジュTV(LUXU)'),('1752','シロウトTV(SIRO)'),
        ('1069','S-CUTE'),('1751','ナンパTV(200GANA)'),
        ('1318','PRESTIGE PREMIUM'),('1585','ARA')],
}
# 主分类 -> 题材库 typesub 前缀 (站内表单 radio 实证)
TAG_PREFIX = {'censored': 'censored',
              'reducing-mosaic': 'reducing-mosaic-censored',
              'chinese': 'chinese-censored',
              'amateurjav': 'amateurjav'}


def _filters_for(tid):
    fs = [{'key': 'sort', 'name': '排序',
           'value': [{'n': '最新', 'v': 'new'},
                     {'n': '隨機', 'v': 'random'}]}]
    groups = AMA_TAGS if tid == 'amateurjav' else (
        CEN_TAGS if tid in TAG_PREFIX else [])
    for i, (gname, tags) in enumerate(groups):
        fs.append({'key': 'g%d' % i, 'name': gname,
                   'value': [{'n': '全部', 'v': ''}] +
                            [{'n': n, 'v': v} for v, n in tags]})
    if tid in MAKERS:
        fs.append({'key': 'maker', 'name': '片商',
                   'value': [{'n': '全部', 'v': ''}] +
                            [{'n': n, 'v': v} for v, n in MAKERS[tid]]})
    return fs



def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    for a, b in (('&amp;', '&'), ('&quot;', '"'), ('&#39;', "'"),
                 ('&nbsp;', ' '), ('&lt;', '<'), ('&gt;', '>')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


class Spider(BaseSpider):
    def __init__(self):
        if hasattr(BaseSpider, '__init__'):
            try:
                super().__init__()
            except Exception:
                pass
        self.name = '7MMTV'
        self.host = HOST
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
        # ext 可填 {"host": "https://镜像域名"} 换域名
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend.strip().startswith('{') else {}
            h = str(ext.get('host') or '').strip().rstrip('/')
            if h.startswith('http'):
                self.host = h
        except Exception:
            pass

    def destroy(self):
        pass

    # ---------------- 网络层 ----------------
    def _page(self, url, referer=''):
        try:
            h = {'User-Agent': UA}
            if referer:
                h['Referer'] = referer
            r = self.net.req(url, {'headers': h, 'cookie': True,
                                   'timeout': 55000})
            html = r.get('content') or ''
            if isinstance(html, bytes):
                html = html.decode('utf-8', 'ignore')
            if html and 'Just a moment' not in html and len(html) > 2000:
                return html
        except Exception:
            pass
        if self._sess is not None:
            try:
                r = self._sess.get(url, timeout=30, verify=False,
                                   headers={'Referer': referer} if referer else {})
                if r.status_code == 200 and len(r.text) > 2000:
                    return r.text
            except Exception:
                pass
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            h = {'User-Agent': UA}
            if referer:
                h['Referer'] = referer
            req = urllib.request.Request(url, headers=h)
            return urllib.request.urlopen(req, timeout=30, context=ctx).read().decode('utf-8', 'replace')
        except Exception:
            return ''

    # ---------------- 列表解析 ----------------
    def _cards(self, html):
        out, seen = [], set()
        for b in re.split(r"class='col-6 col-md-4 col-lg-3 col-item'", html or '')[1:]:
            m = re.search(r"class='video-title'>\s*<a[^>]+href=\"([^\"]+/zh/([a-z-]+)_content/\d+/[^\\\"]+\.html)\"[^>]*>(.*?)</a>", b, re.S)
            if not m:
                continue
            url, typ, title = m.group(1), m.group(2), _clean(m.group(3))
            vid = url.split('/zh/', 1)[-1]
            if vid in seen or not title:
                continue
            seen.add(vid)
            pic = ''
            pm = re.search(r"<img[^>]+data-src='([^']+)'", b) or re.search(r'<img[^>]+data-src="([^"]+)"', b)
            if pm:
                pic = pm.group(1)
            date = ''
            dm = re.search(r"text-muted'>\s*(\d{4}-\d{2}-\d{2})", b)
            if dm:
                date = dm.group(1)
            label = TYPE_LABEL.get(typ, typ)
            out.append({
                'vod_id': vid,
                'vod_name': title[:100],
                'vod_pic': pic,
                'vod_remarks': (label + (' ' + date if date else '')).strip(),
                '_type': typ,
            })
        return out

    @staticmethod
    def _pagecount(html, cur):
        nums = [int(x) for x in re.findall(r'_(?:list/all|category/\d+/[^/"]+|makersr/\d+/[^/"]+)/(\d+)\.html', html or '')]
        nums += [int(x) for x in re.findall(r'_search/all/[^/"]+/(\d+)\.html', html or '')]
        if not nums:
            return cur
        mx = max(nums)
        return mx if 0 < mx <= 20000 else cur

    def _list(self, url, pg, pagecount=None):
        html = self._page(url)
        items = self._cards(html)
        for it in items:
            it.pop('_type', None)
        return {'list': items, 'page': int(pg),
                'pagecount': pagecount or self._pagecount(html, int(pg)),
                'limit': len(items) or 20, 'total': 0}

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in CATS],
                'filters': {t: _filters_for(t) for t, _ in CATS}}

    def homeVideoContent(self):
        return self.categoryContent('reducing-mosaic', 1, False, {})

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or 'reducing-mosaic')
        if tid not in TYPE_LABEL:
            tid = 'reducing-mosaic'
        pg = int(pg or 1)
        ext = extend if isinstance(extend, dict) else {}
        # 二级: 片商 > 题材分组 (任一分组选中) > 随机 > 最新
        maker = str(ext.get('maker') or '').strip()
        if maker.isdigit() and tid in MAKERS:
            return self._list('%s/zh/%s_makersr/%s/x/%d.html'
                              % (self.host, tid, maker, pg), pg)
        if tid in TAG_PREFIX:
            for i in range(7):
                tag = str(ext.get('g%d' % i) or '').strip()
                if tag.isdigit():
                    return self._list(
                        '%s/zh/%s_category/%s/x/%d.html'
                        % (self.host, TAG_PREFIX[tid], tag, pg), pg)
        if str(ext.get('sort') or '') == 'random':
            # 随机页无分页, 每次刷新换一批 (40 条)
            return self._list('%s/zh/%s_random/all/index.html'
                              % (self.host, tid), 1, pagecount=1)
        return self._list('%s/zh/%s_list/all/%d.html' % (self.host, tid, pg), pg)

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        kw = urllib.parse.quote(str(key or '').strip(), safe='')
        if not kw:
            return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 20, 'total': 0}
        html = self._page('%s/zh/searchall_search/all/%s/%d.html' % (self.host, kw, pg))
        items = self._cards(html)
        code = str(key or '').strip().upper()

        def rank(it):
            exact = 0 if code and code in it['vod_name'].upper() else 1
            return (exact, TYPE_RANK.get(it.get('_type'), 9))

        items.sort(key=rank)
        for it in items:
            it.pop('_type', None)
        return {'list': items, 'page': pg,
                'pagecount': self._pagecount(html, pg),
                'limit': 20, 'total': len(items)}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or '')
        url = vid if vid.startswith('http') else self.host + '/zh/' + vid.lstrip('/')
        html = self._page(url)
        if not html:
            return {'list': []}
        title = ''
        m = re.search(r"class='fullvideo-title[^']*'>(.*?)</h1>", html, re.S) or re.search(r'<title>(.*?) - ', html, re.S)
        if m:
            title = _clean(m.group(1))
        pic = ''
        m = re.search(r'property="og:image" content="([^"]+)"', html) or re.search(r'"image":\s*"([^"]+)"', html)
        if m:
            pic = m.group(1)
        actor = director = maker = genre = year = ''
        m = re.search(r'"actor":\[\{"@type":\s*"Person",\s*"name":\s*"([^"]+)"', html)
        if m:
            actor = m.group(1)
        m = re.search(r'"director":\{"@type":\s*"Person",\s*"name":\s*"([^"]+)"', html)
        if m:
            director = m.group(1)
        m = re.search(r'"productionCompany":\{"@type":\s*"Organization",\s*"name":\s*"([^"]+)"', html)
        if m:
            maker = m.group(1)
        m = re.search(r'"genre":\s*\[([^\]]+)\]', html)
        if m:
            genre = ','.join(re.findall(r'"([^"]+)"', m.group(1)))
        m = re.search(r'text-muted me-3\'>([A-Z0-9-]+)</span>\s*<span class=\'text-muted me-3\'>(\d{4}-\d{2}-\d{2})</span>\s*<span class=\'text-muted me-3\'>([^<]+)</span>', html)
        code = dur = ''
        if m:
            code, year, dur = m.group(1), m.group(2), m.group(3)
        lines = self._lines(html)
        vod = {
            'vod_id': vid,
            'vod_name': title or code or vid,
            'vod_pic': pic,
            'vod_year': year,
            'vod_area': '',
            'vod_remarks': dur,
            'vod_actor': actor,
            'vod_director': director,
            'vod_content': ' '.join(x for x in [code, maker, genre] if x),
            'vod_play_from': '$$$'.join(n for n, _ in lines),
            'vod_play_url': '$$$'.join(
                '#'.join('%s$%s' % (ep, u) for ep, u in eps) for _, eps in lines),
        }
        return {'list': [vod]}

    def _lines(self, html):
        """mvarr 表 -> [(线路名, [(CDn, embed_url), ...]), ...]"""
        groups = {}
        for m in re.finditer(r"mvarr\['(\d+)_(\d+)'\]=\[\['[^']+','([0-9a-z]+)','<iframe[^']*','([^']*)'", html or ''):
            _srv, cd, enc, base = m.group(1), int(m.group(2)), m.group(3), m.group(4)
            try:
                ident = self._decode_mvarr_id(enc, html)
            except Exception:
                continue
            if not ident:
                continue
            if base.startswith('//'):
                base = 'https:' + base
            embed = base + ident
            if 'play.php' in base:
                name = 'SP'
            elif 'mmsi' in base or 'streamwish' in base or 'streamhg' in base:
                name = 'SW'
            elif 'mmvh' in base or 'vidhide' in base or 'earnvids' in base:
                name = 'VH'
            elif 'emturbovid' in base or 'turboviplay' in base:
                name = 'TV'
                embed = ident if ident.startswith('http') else base + ident
            else:
                name = urllib.parse.urlsplit(base).netloc.split('.')[0].upper() or '线'
            groups.setdefault(name, []).append((cd, embed))
        out = []
        for name in sorted(groups, key=lambda n: LINE_ORDER.get(n, 50)):
            eps = [('CD%d' % cd, u) for cd, u in sorted(groups[name])]
            # 同线同 CD 去重
            seen, uniq = set(), []
            for ep, u in eps:
                if u not in seen:
                    seen.add(u)
                    uniq.append((ep, u))
            out.append((name, uniq))
        return out

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or '')
        try:
            if 'play.php' in url:
                html = self._page(url, referer=self.host + '/')
                best, best_size = '', -1
                for m in re.finditer(r"\{src:\s*'([^']+\.m3u8[^']*)'[^}]*size:\s*(\d+)", html):
                    if int(m.group(2)) > best_size:
                        best, best_size = m.group(1), int(m.group(2))
                if not best:
                    m = re.search(r"https?://[^\"' ]+\.m3u8[^\"' ]*", html)
                    best = m.group(0) if m else ''
                if best:
                    return {'parse': 0, 'url': best,
                            'header': {'User-Agent': UA, 'Referer': self.host + '/'},
                            'format': 'application/x-mpegurl'}
            elif url.startswith('http'):
                html = self._page(url, referer=self.host + '/')
                stream = self._embed_stream(html, url)
                if stream:
                    return {'parse': 0,
                            'url': self._proxy_url('m3u8', stream, url),
                            'header': {'User-Agent': UA},
                            'format': 'application/x-mpegurl'}
        except Exception:
            pass
        # 解析失败: 嗅探 embed 页, 错误可见不假兜底
        return {'parse': 1, 'url': url,
                'header': {'User-Agent': UA, 'Referer': self.host + '/'}}

    def _embed_stream(self, html, embed_url):
        text = self._unpack(html or '') or (html or '')
        links = {}
        m = re.search(r'var links=(\{.*?\});', text, re.S)
        if m:
            try:
                links = json.loads(m.group(1))
            except Exception:
                links = {}
        for k in ('hls2', 'hls3', 'hls4', 'hls'):
            u = str(links.get(k) or '')
            if u:
                return urllib.parse.urljoin(embed_url, u)
        m = re.search(r"https?://[^\"' ]+\.m3u8[^\"' ]*", text)
        return m.group(0) if m else ''

    @staticmethod
    def _unpack(text):
        """Dean Edwards packer 解包 (SW/VH embed 页)"""
        m = re.search(r"}\('(.*?)',(\d+),(\d+),'(.*?)'\.split\('\|'\)", text or '', re.S)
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

        table = {enc(i): keys[i] for i in range(count) if i < len(keys) and keys[i]}
        return re.sub(r'\b\w+\b', lambda mm: table.get(mm.group(0), mm.group(0)), payload)

    # ---------------- localProxy 本机转流 (SW/VH) ----------------
    def _proxy_url(self, kind, real_url, referer=''):
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ''
        if not base:
            base = 'http://127.0.0.1:9978/proxy?do=py'
        sep = '&' if '?' in base else '?'
        u = base + sep + 'type=%s&url=%s' % (kind, urllib.parse.quote(real_url, safe=''))
        if referer:
            u += '&ref=' + urllib.parse.quote(referer, safe='')
        if kind == 'm3u8':
            u += '&format=.m3u8'
        return u

    def _fetch_bytes(self, url, referer=''):
        refs = []
        for r in (referer, '', self.host + '/'):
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
        try:
            h = {'User-Agent': UA}
            if referer:
                h['Referer'] = referer
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                body = resp.read()
                if body:
                    return resp.getcode() or 200, body
        except Exception:
            pass
        return last

    @staticmethod
    def _is_m3u8_url(url):
        try:
            return urllib.parse.urlsplit(url).path.lower().endswith(('.m3u8', '.txt'))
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
                    kind = 'm3u8' if self._is_m3u8_url(absu) else (
                        'key' if _s.startswith('#EXT-X-KEY') else 'ts')
                    return 'URI="%s"' % self._proxy_url(kind, absu, referer)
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
            if kind not in ('m3u8', 'ts', 'key') or not url.startswith(('http://', 'https://')):
                return [404, 'text/plain', b'']
            code, body = self._fetch_bytes(url, referer)
            if not (200 <= code < 300) or not body:
                return [502, 'text/plain',
                        ('upstream %s failed: %s' % (kind, code or 'no response')).encode()]
            if kind == 'key':
                return [200, 'application/octet-stream', body]
            head = body[:1024].lstrip(b'\xef\xbb\xbf \t\r\n')
            if head.startswith(b'#EXTM3U'):
                text = body.decode('utf-8', 'ignore')
                return [200, 'application/vnd.apple.mpegurl',
                        self._rewrite_m3u8(text, url, referer).encode('utf-8')]
            if kind == 'm3u8':
                return [502, 'text/plain', b'upstream playlist is not m3u8']
            if len(body) > 8 and body[4:8] == b'ftyp':
                mime = 'video/mp4'
            elif body[0:1] == b'\x47':
                mime = 'video/mp2t'
            else:
                mime = 'application/octet-stream'
            return [200, mime, body]
        except Exception as e:
            return [500, 'text/plain', str(e)[:200].encode('utf-8', 'ignore')]

    def isVideoFormat(self, url):
        return bool(url and re.search(r'\.(m3u8|mp4|ts)(\?|$)', url or '', re.I))

    # ---------------- mvarr 解密 (同 18av protect) ----------------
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
    def _decode_mvarr_id(cls, encoded, html_text):
        text = html_text or ''

        def global_int(name, default):
            m = re.search(r'\b%s\s*=\s*0*(\d+)\s*;' % name, text)
            return int(m.group(1)) if m else default

        def global_str(name, default):
            m = re.search(r"\b%s\s*=\s*'([^']+)'" % name, text)
            return m.group(1) if m else default

        radix = global_int('hcdeedg252', 2)
        xor_value = global_int('hadeedg252', 18)
        key = global_str('argdeqweqweqwe', 'e1571579a58f4bea').encode()
        iv = global_str('hdddedg252', 'ec780174ba00f954').encode()
        if radix > 25:
            radix = radix % 25
        if radix < 2:
            radix = 2
        separator = chr(radix + 97)
        digits = '0123456789abcdefghijklmnopqrstuvwxyz'
        chars = []
        for group in encoded.split(separator):
            if not group:
                continue
            value, bad = 0, False
            for ch in group:
                idx = digits.find(ch)
                if idx < 0 or idx >= radix:
                    bad = True
                    break
                value = value * radix + idx
            if not bad:
                chars.append(chr((value ^ xor_value) & 0xFF))
        cipher_b64 = urllib.parse.unquote(''.join(chars))
        cipher = base64.b64decode(cipher_b64 + '=' * (-len(cipher_b64) % 4))
        return cls._aes_cbc_decrypt(cipher, key, iv).decode('utf-8', 'ignore')
