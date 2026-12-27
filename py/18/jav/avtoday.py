# avtoday FongMi 爬虫 v1.0.0（Rocky，2026-12-09）
import re
import json
import gzip
import zlib
import urllib.parse

from lxml import etree

TIMEOUT_MS = 18000
PAGE_SIZE = 16
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

CATS = [
    # catalog/最新.html 是伪分类 (?page 每页同 16 条); /cht/new.html
    # 才有真分页 (实测 page1/2/3 不同, 分页器 1694 页)
    ("latest", "最新", "/cht/new.html"),
    ("wuma", "無碼", "/cht/catalog/無碼.html"),
    ("siwa", "絲襪", "/cht/catalog/絲襪.html"),
    ("fc2", "FC2", "/cht/catalog/FC2.html"),
    ("duoren", "多人", "/cht/catalog/多人.html"),
    ("changtui", "長腿", "/cht/catalog/長腿.html"),
    ("juru", "巨乳", "/cht/catalog/巨乳.html"),
    ("ziwei", "自慰", "/cht/catalog/自慰.html"),
    ("suren", "素人", "/cht/catalog/素人.html"),
    ("zujiao", "足交", "/cht/catalog/足交.html"),
    ("chaochui", "潮吹", "/cht/catalog/潮吹.html"),
    ("chinu", "痴女", "/cht/catalog/痴女.html"),
    ("shunu", "熟女", "/cht/catalog/熟女.html"),
    ("zhifu", "制服", "/cht/catalog/制服.html"),
    ("renqi", "人妻", "/cht/catalog/人妻.html"),
    ("paopaoyu", "泡泡浴", "/cht/catalog/泡泡浴.html"),
]

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


def format_remarks(brand="", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if brand and clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return clean_meta or brand


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = "https://avtoday.io"
        self.brandActor = ""
        self.brandDirector = ""
        self._ua = DESKTOP_UA
        self.options = {}
        self._cf_blocked = False

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        host = str(self.options.get("host") or "").strip().rstrip("/")
        if host.startswith("http://") or host.startswith("https://"):
            self.siteUrl = host
        return None

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(
            k in low
            for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd")
        )

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    def _headers(self, referer=""):
        return {
            "User-Agent": self._ua,
            "Accept-Language": "zh-TW",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Encoding": "gzip, deflate",
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Connection": "keep-alive",
        }

    def _blocked_text(self, code, text):
        t=text or ""
        return code in (403,429,451,503) or "Just a moment" in t or "challenges.cloudflare.com" in t or "cf-challenge" in t or "Attention Required" in t
    def _cf_placeholder(self):
        return {"vod_id":"search@cf-blocked","vod_name":"⚠ Cloudflare 验证未通过（换节点后重试，avtoday.io 与 challenges.cloudflare.com 走同一节点）","vod_pic":"","vod_remarks":"CF未通过","vod_tag":"folder","style":{"type":"rect","ratio":1.78}}
    def _fetch(self, target_url, referer="", follow=True, timeout=None,
               attempts=2):
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        options = {
            "headers": self._headers(referer),
            "timeout": timeout or TIMEOUT_MS,
            "buffer": 3,
            "cookie": True,
        }
        if not follow:
            options["redirect"] = 0
        last_err = ""
        for attempt in range(attempts):
            try:
                resp = self.net.req(target_url, options)
            except Exception as e:
                last_err = str(e)
                if attempt + 1 < attempts:
                    continue
                return {"code": -1, "text": "", "bytes": b"", "err": last_err}
            if resp.get("error"):
                last_err = str(resp.get("error"))
                if attempt + 1 < attempts:
                    continue
                return {"code": -1, "text": "", "bytes": b"", "err": last_err}
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            raw_text = raw.decode('utf-8',errors='ignore') if isinstance(raw,(bytes,bytearray)) else str(raw)
            if self._blocked_text(code, raw_text):
                self._cf_blocked = True
                if attempt + 1 < attempts:
                    if '://avtoday.io' in target_url:
                        target_url = target_url.replace('://avtoday.io','://www.avtoday.io',1)
                    continue
            elif 200 <= code < 300:
                self._cf_blocked = False
            headers_out = resp.get("headers") or {}
            enc = ""
            if isinstance(headers_out, dict):
                enc = headers_out.get("Content-Encoding", "") or ""
                if isinstance(enc, list):
                    enc = enc[0] if enc else ""
            if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("latin1", errors="ignore")
            err = "" if 200 <= code < 300 else "HTTP %s" % code
            return {"code": code, "text": text, "bytes": raw, "err": err}
        return {"code": -1, "text": "", "bytes": b"", "err": last_err}

    def _full_url(self, url):
        s = str(url or "").strip()
        if not s:
            return ""
        if s.startswith("//"):
            return "https:" + s
        if s.startswith("http://") or s.startswith("https://"):
            return s
        return urllib.parse.urljoin(self.siteUrl + "/", s)

    def _pic_url(self, poster):
        if not poster:
            return ""
        try:
            return self.proxyUrl({"type": "img", "url": poster})
        except Exception:
            return poster

    def _cat_path(self, tid):
        for cid, _name, path in CATS:
            if cid == tid:
                return path
        return CATS[0][2]

    def _parse_cards(self, html_text):
        root = etree.HTML(html_text or "")
        items = []
        if root is None:
            return items
        for node in root.xpath("//*[contains(@class,'thumbnail')]"):
            anchors = node.xpath(".//*[contains(@class,'video-title')]//a")
            if not anchors:
                continue
            anchor = anchors[0]
            title = "".join(anchor.itertext()).strip()
            if not title or "[廣告]" in title:
                continue
            href = anchor.get("href") or ""
            m = re.search(r"/video/([^/.]+)\.html", href)
            if not m:
                continue
            cover = ""
            previews = node.xpath(".//*[contains(@class,'preview-video')]")
            if previews:
                style = previews[0].get("style") or ""
                cm = re.search(r"url\('(.*?)'\)", style)
                if cm:
                    cover = self._full_url(cm.group(1))
            badge_parts = []
            durs = node.xpath(".//*[contains(@class,'video-duration')]")
            if durs:
                dur_text = "".join(durs[0].itertext()).strip()
                if dur_text:
                    badge_parts.append(dur_text)
            tags = node.xpath(".//*[contains(@class,'video-tag')]")
            if tags:
                tag_text = "".join(tags[0].itertext()).strip()
                if tag_text:
                    badge_parts.append(tag_text)
            badge = " ".join(badge_parts)[:24]
            items.append(
                {
                    "vod_id": m.group(1),
                    "vod_name": title,
                    "vod_pic": self._pic_url(cover),
                    "vod_remarks": format_remarks("", badge),
                    "style": {"type": "rect", "ratio": 1.78},
                }
            )
        return items

    def _page_result(self, items, page, pagecount=None):
        if not items:
            return {
                "list": [],
                "page": page,
                "pagecount": pagecount if pagecount else 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        if pagecount:
            # 站方分页器给的真实总页数 (如無碼 59 页); 不能只给 page+1,
            # 映匣按 page<pagecount 决定下拉加载, 且本页不足 16 条
            # (广告卡被过滤) 时旧逻辑误判末页、停在 10-20 条。
            pagecount = max(pagecount, page)
            total = (pagecount - 1) * PAGE_SIZE + (
                len(items) if page >= pagecount else PAGE_SIZE
            )
        else:
            full = len(items) >= PAGE_SIZE
            pagecount = page + 1 if full else page
            total = (
                pagecount * PAGE_SIZE
                if full
                else (page - 1) * PAGE_SIZE + len(items)
            )
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total,
        }

    @staticmethod
    def _parse_pagecount(html_text):
        # 只认桌面分页器里带数字文本的 page-link (末页号在内);
        # 单页分类该处为空, 移动版 Previous/Next 的 page=0/2 不算。
        nums = [
            int(n)
            for n in re.findall(
                r'class="page-link[^"]*"[^>]*href="[^"]*[?&]page=(\d+)"[^>]*>\s*\d+\s*</a>',
                html_text or "",
            )
        ]
        # 无数字分页器回 0, 交回满页推断 (单页不足 16 条自然停)
        return max(nums) if nums else 0

    def _list_page_full(self, tid, page):
        url = self.siteUrl + self._cat_path(tid)
        if page > 1:
            url += "?page=" + str(page)
        res = self._fetch(url, follow=False)
        code = res.get("code", 0)
        if code == 302 or code == 301:
            if page > 1:
                return [], page - 1
            raise RuntimeError("列表暂时不可用（HTTP %s）" % code)
        if code == -1:
            raise RuntimeError("列表请求失败：" + str(res.get("err") or "网络错误"))
        if not 200 <= code < 300:
            raise RuntimeError("列表暂时不可用（HTTP %s）" % code)
        html_text = res.get("text", "")
        return self._parse_cards(html_text), self._parse_pagecount(html_text)

    def _list_page(self, tid, page):
        return self._list_page_full(tid, page)[0]

    def homeContent(self, filter):
        return {
            "class": [
                {"type_id": cid, "type_name": name} for cid, name, _p in CATS
            ]
        }

    def homeVideoContent(self):
        # 首页推荐仍用 index 多板块 (约 26 条); 最新分类走目录页
        res = self._fetch(self.siteUrl + "/cht/index.html")
        if 200 <= res.get("code", 0) < 300:
            items = self._parse_cards(res.get("text", ""))
            if items:
                return {"list": items}
        try:
            items=self._list_page("latest",1)
        except Exception:
            items=[]
        return {"list": items or ([self._cf_placeholder()] if self._cf_blocked else [])}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = str(tid or "latest")
        try:
            items, pagecount = self._list_page_full(tid, page)
        except Exception:
            if self._cf_blocked:
                return {"list":[self._cf_placeholder()],"page":page,"pagecount":1,"limit":PAGE_SIZE,"total":1}
            raise
        if not items and self._cf_blocked:
            return {"list":[self._cf_placeholder()],"page":page,"pagecount":1,"limit":PAGE_SIZE,"total":1}
        return self._page_result(items, page, pagecount)

    # 日文新字体/简体 -> 站内繁体, 本地过滤时归一 (如 瀬戸 -> 瀨戶)
    _NORM = str.maketrans({
        "瀬": "瀨", "戸": "戶", "泽": "澤", "滨": "濱", "岛": "島",
        "宫": "宮", "桥": "橋", "樱": "櫻", "龙": "龍", "广": "廣",
        "爱": "愛", "优": "優", "国": "國", "时": "時", "间": "間",
        "长": "長", "门": "門", "关": "關", "开": "開", "东": "東",
        "车": "車", "马": "馬", "鸟": "鳥", "鱼": "魚", "风": "風",
        "云": "雲", "电": "電", "话": "話", "语": "語", "说": "說",
        "读": "讀", "写": "寫", "听": "聽", "见": "見", "观": "觀",
        "乐": "樂", "欢": "歡", "梦": "夢", "灵": "靈", "兰": "蘭",
        "丽": "麗", "华": "華", "万": "萬", "与": "與", "为": "為",
        "无": "無", "丝": "絲", "袜": "襪",
    })

    def _norm(self, text):
        return re.sub(r"\s+", "", str(text or "")).translate(self._NORM).lower()

    def _is_challenge(self, res):
        text = res.get("text", "") or ""
        return (
            res.get("code", 0) == -1
            or not 200 <= res.get("code", 0) < 300
            or "Just a moment" in text
            or "challenges.cloudflare.com" in text
            or "cf-challenge" in text
            or "Attention Required" in text
            or "Verify you are human" in text
        )

    # 繁体 -> 日文新字体 (演员页 URL 用日文原名, 如 瀨戶環奈 404,
    # 瀬戸環奈 才有; 标题里两种写法都有, 本地过滤靠 _norm 归一)
    _DENORM = str.maketrans({
        "瀨": "瀬", "戶": "戸", "澤": "沢", "濱": "浜", "島": "島",
        "宮": "宮", "橋": "橋", "櫻": "桜", "龍": "竜", "廣": "広",
        "愛": "愛", "優": "優", "國": "国", "時": "時", "長": "長",
        "門": "門", "關": "関", "開": "開", "東": "東", "車": "車",
        "馬": "馬", "鳥": "鳥", "魚": "魚", "風": "風", "雲": "雲",
        "電": "電", "話": "話", "語": "語", "說": "説", "讀": "読",
        "寫": "写", "聽": "聴", "見": "見", "觀": "観", "樂": "楽",
        "歡": "歓", "夢": "夢", "靈": "霊", "蘭": "蘭", "麗": "麗",
        "華": "華", "萬": "万", "與": "与", "為": "為", "無": "無",
        "絲": "糸", "襪": "靴下",
    })

    def _actor_search(self, keyword):
        """演员页 /cht/actor/<日文原名>.html 不被 CF 拦; 试字形变体。
        只认 200 且有卡片的, 部分名/不存在回空不冒充。"""
        variants = []
        for v in (keyword,
                  keyword.translate(self._DENORM),
                  keyword.translate(self._NORM)):
            v = v.strip()
            if v and v not in variants:
                variants.append(v)
        for name in variants:
            url = (self.siteUrl + "/cht/actor/"
                   + urllib.parse.quote(name) + ".html")
            try:
                res = self._fetch(url, timeout=12000, attempts=1)
            except Exception:
                continue
            if not 200 <= res.get("code", 0) < 300:
                continue
            items = self._parse_cards(res.get("text", ""))
            if items:
                return items
        return []

    def _local_search(self, keyword, page):
        """扫 /cht/new.html 真分页本地过滤; 只返回真实命中的卡片。
        旧版扫 catalog/最新 伪分类, 每页同 16 条, 等于只搜了首页。"""
        needle = self._norm(keyword)
        if not needle:
            return []
        import threading

        start = (page - 1) * 20 + 1
        pages = list(range(start, start + 20))
        found = {}

        def scan(p):
            try:
                items = self._list_page("latest", p)
            except Exception:
                items = []
            found[p] = [
                it for it in items if needle in self._norm(it.get("vod_name", ""))
            ]

        threads = [
            threading.Thread(target=scan, args=(p,), daemon=True) for p in pages
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=25)
        out, seen = [], set()
        for p in pages:
            for it in found.get(p, []):
                if it["vod_id"] not in seen:
                    seen.add(it["vod_id"])
                    out.append(it)
        return out[:PAGE_SIZE]

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        keyword = str(key or "").strip()
        if not keyword:
            return self._page_result([], page)
        # 1) 关键词就是分类名时直接给该分类
        needle = self._norm(keyword)
        for cid, name, _path in CATS:
            if needle == self._norm(name):
                try:
                    items, pagecount = self._list_page_full(cid, page)
                    return self._page_result(items, page, pagecount)
                except Exception:
                    return self._page_result([], page)
        # 2) 番号直达详情页 (详情页不被 CF 拦)
        m = re.match(r"^([A-Za-z]{2,10})-?(\d{2,6})$", keyword.replace(" ", ""))
        if m and page == 1:
            code_id = (m.group(1) + "-" + m.group(2)).upper()
            try:
                vod = self._detail(code_id)["list"][0]
                return self._page_result([{
                    "vod_id": vod["vod_id"],
                    "vod_name": vod["vod_name"],
                    "vod_pic": vod["vod_pic"],
                    "vod_remarks": vod.get("vod_remarks", ""),
                }], page)
            except Exception:
                pass
        # 3) 演员页 (全名才有, 字形变体都试)
        if page == 1:
            items = self._actor_search(keyword)
            if items:
                return self._page_result(items, page)
        # 4) 站方搜索: 表单真端点只有 /search?s=, 且常被 CF 拦
        #    (assistant 侧 403); 只试一次短超时, 真机 CF 求解过了
        #    就用全站结果, 没过立刻走本地扫, 不再热身+双端点
        #    各重试两次等满 55 秒 (旧版搜一次能挂几分钟)。
        url = self.siteUrl + "/search?s=" + urllib.parse.quote(keyword)
        if page > 1:
            url += "&page=" + str(page)
        try:
            res = self._fetch(url, referer=self.siteUrl + "/cht/index.html",
                              timeout=12000, attempts=1)
            if not self._is_challenge(res):
                items = self._parse_cards(res.get("text", ""))
                if items:
                    return self._page_result(
                        items, page, self._parse_pagecount(res.get("text", ""))
                    )
        except Exception:
            pass
        # 5) 本地扫最新真分页; 无命中诚实回空, 不抛错崩源
        items = self._local_search(keyword, page)
        if not items and self._cf_blocked:
            return {"list":[self._cf_placeholder()],"page":page,"pagecount":1,"limit":PAGE_SIZE,"total":1}
        return self._page_result(items, page)

    def _brand_block(self):
        rule = ""
        for _i in range(28):
            rule += "━"
        return [
            "当前主站: " + self.siteUrl,
            rule,
        ]

    def _summary(self, title, intro, actress, genres, date):
        lines = self._brand_block()
        body = ""
        clean_intro = re.sub(r"\s+", " ", str(intro or "")).strip()
        if clean_intro and clean_intro != title and "导演" not in clean_intro:
            body = clean_intro[:400]
        if not body:
            parts = [title]
            if actress:
                parts.append("女优：" + actress)
            if genres:
                parts.append("、".join(genres))
            if date:
                parts.append("上架：" + date)
            body = " · ".join(parts)
        if body:
            lines.append(body)
        return "\n".join(lines)

    def _detail(self, video_id):
        code = str(video_id or "").strip()
        if not code:
            raise ValueError("未找到该影片")
        url = self.siteUrl + "/cht/video/" + code + ".html"
        res = self._fetch(url)
        status = res.get("code", 0)
        if status == 404:
            raise ValueError("未找到该影片")
        if status == -1:
            raise RuntimeError("详情请求失败：" + str(res.get("err") or "网络错误"))
        if not 200 <= status < 300:
            raise RuntimeError(("Cloudflare 验证未通过（换节点重试）" if self._cf_blocked else "详情暂时不可用（HTTP %s）" % status))
        html_text = res.get("text", "")
        root = etree.HTML(html_text or "")
        if root is None:
            raise ValueError("未找到该影片")
        titles = root.xpath("//h1")
        title = "".join(titles[0].itertext()).strip() if titles else ""
        if not title:
            raise ValueError("未找到该影片")
        poster = ""
        og_images = root.xpath("//meta[@property='og:image']/@content")
        if og_images:
            poster = self._full_url(og_images[0])
        intro = ""
        og_descs = root.xpath("//meta[@property='og:description']/@content")
        if og_descs:
            intro = og_descs[0].strip()
        body_text = re.sub(r"\s+", " ", "".join(root.itertext()))

        def pick(label):
            pattern = (
                label
                + r"[:：]\s*(.+?)(?=\s+(?:番号|標題|上架日期|女優|標籤|推薦影片)[:：]|\s+推薦影片|$)"
            )
            m = re.search(pattern, body_text)
            return m.group(1).strip() if m else ""

        date = pick("上架日期")
        actress = pick("女優")
        tags_raw = pick("標籤")
        genres = [t for t in re.split(r"\s+", tags_raw) if t] if tags_raw else []
        year_m = re.search(r"(\d{4})", date)
        actor = self.brandActor
        if actress:
            actor = (actress + " " + self.brandActor).strip()
        vod = {
            "vod_id": code,
            "vod_name": title,
            "vod_pic": self._pic_url(poster),
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_year": year_m.group(1) if year_m else "",
            "vod_area": "",
            "vod_actor": actor,
            "vod_director": self.brandDirector,
            "vod_remarks": format_remarks(
                "", ("上架 " + date) if date else "正片"
            ),
            "vod_content": self._summary(title, intro, actress, genres, date),
            "vod_play_from": "正片",
            "vod_play_url": "正片$" + code,
        }
        if genres:
            vod["vod_class"] = "、".join(genres)
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as e:
            return {"list": [], "msg": str(e)}
        return {
            "list": [
                item for response in responses for item in response["list"]
            ]
        }

    def playerContent(self, flag, id, vipFlags):
        code = str(id or "").strip()
        code = re.sub(r"^.*/video/", "", code)
        code = re.sub(r"\.html$", "", code).rstrip("/")
        if not code:
            return {"parse": 0, "url": "", "msg": "作品编号无效"}
        player_url = self.siteUrl + "/player?s=" + urllib.parse.quote(code)
        referer = self.siteUrl + "/cht/video/" + code + ".html"
        res = self._fetch(player_url, referer=referer)
        status = res.get("code", 0)
        if status == -1:
            return {
                "parse": 0,
                "url": "",
                "msg": "播放解析请求失败：" + str(res.get("err") or "网络错误"),
            }
        if not 200 <= status < 300:
            return {
                "parse": 0,
                "url": "",
                "msg": ("Cloudflare 验证未通过（换节点重试）" if self._cf_blocked else "播放解析暂时不可用（HTTP %s）" % status),
            }
        html_text = res.get("text", "")
        # 直链签名绑定取链时的 UA (ua=md5(UA)[:16]), 换 UA 即 403:
        # header 与顶层 UA 都给, 宿主用 AVURLAssetHTTPUserAgentKey 透传。
        headers = {
            "User-Agent": DESKTOP_UA,
            "Referer": player_url,
        }

        def _link(name):
            m = re.search(r"var %s\s*=\s*'([^']+)'" % name, html_text)
            if not m:
                return ""
            link = m.group(1).replace("\\/", "/").replace("&amp;", "&").strip()
            return link if re.match(r"https?://", link) else ""

        # m3u8 优先 (分片流更稳); 实测多数片 m3u8_url 为空, 走 mp4 直链
        m3u8 = _link("m3u8_url")
        if m3u8:
            result = {"parse": 0, "url": m3u8, "header": headers, "UA": DESKTOP_UA}
            if ".m3u8" not in m3u8.lower():
                result["format"] = "hls"
            return result
        video = _link("video_link")
        if video:
            return {
                "parse": 0,
                "url": video,
                "header": headers,
                "UA": DESKTOP_UA,
                "format": "mp4",
            }
        return {"parse": 0, "url": "", "msg": "未解析到播放地址"}

    def proxy(self, params):
        ptype = str(params.get("type") or "")
        url = str(params.get("url") or "")
        if ptype != "img" or not url:
            return [404, "text/plain", b"not found"]
        res = self._fetch(url, referer=self.siteUrl + "/")
        raw = res.get("bytes", b"")
        if res.get("code", 0) != 200 or not raw:
            return [502, "text/plain", b"upstream error"]
        if len(raw) > 20 * 1024 * 1024:
            return [502, "text/plain", b"too large"]
        mime = ""
        if raw.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif raw.startswith(b"\x89PNG"):
            mime = "image/png"
        elif raw.startswith(b"GIF8"):
            mime = "image/gif"
        elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            mime = "image/webp"
        if not mime:
            return [502, "text/plain", b"bad image"]
        return [200, mime, raw]
