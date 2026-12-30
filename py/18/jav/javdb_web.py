# -*- coding: utf-8 -*-
# JavDB 网页版 TVBox 源 (映匣): 抓 javdb.com 网页, 不登录/无 token。
# 取数先走宿主 self.net.req (cookie jar + CF solver, 正文在 content),
# 失败回落 requests。榜单路径按 EmbySkin 网页抓取: 热播
# /rankings/playback?p=daily|weekly|monthly, TOP250 /rankings/top
# (t=0有码/1无码/2欧美/3FC2, 年份 t=y2025; 分区与年份共用 t, 年份优先)。
# 普通分类筛选走网页参数 vft (1可下载/2含字幕/3含短评) + vst
# (1发布日期/2磁链更新)。注: 热播/TOP250 网页版可能要求登录/VIP,
# 未登录会被站方跳 /login 或 /plans, 列表为空属站方限制。
# 播放线: 动态列 repo py/18/jav/ 每个 .py, 详情时并行展开各源内部
# 线路 (源·线, 如 sextb·F4/sextb·SW; 5 线程总预算 25s, 按番号缓存,
# 展开失败/超时回落该源单线)。已知 missav/Jable/18av 展开失败时
# 仍走直连, 其余通用搜索->详情->播放 (LTX 优先 + 详情番号验证)。
# 展开排序 (ji 2026-12-18 二级分类, 2026-12-25 修订): MissAV/
# GetAV/SupJav/Jable 四源置最前 (其内 LTX > 破解 > 普通, 再画质),
# 其余源 LTX > 破解 > 普通 > 磁力 (磁力线不变, 恒在最后); 非磁力
# 每类最多 10 个源, 一源多条 >=1080 档线全放 (额外高清线不占
# 类 cap 名额), 1080 以下每源只留最佳一条, 类内先画质高->低、
# 再网站响应速度快->慢, 线名标
# [LTX·1080p]/[破解·720p]/[普通·画质未知]。候选是线级+集级:
# 有些源 (GetAV) 单 flag 下挂多集名版本 (正片1080/uc-u_4k/
# uc-ltx_1080p...), 只看 flag 首集会漏掉 LTX 集; 版本/画质集名
# 逐集成候选, 分段/分集仍整线候选。类内先比版本类 (LTX 集胜
# 普通 4K 集), 再比画质。画质以真实探测为准
# (ji 2026-12-18: 不要只看线名标记): 展开时对每源全部非预览
# 候选 (安全上限 20, 按类/标记画质排序, 预算内动态切片, 超时
# 后台继续写缓存) 调子源 playerContent 取真实播放地址, 再探 HLS master 的
# RESOLUTION/变体清单、DASH Representation、MP4 tkhd、fMP4 init/
# TS 首分片 H.264 SPS 得实际分辨率; 探不到才回落线名/标题标记并
# 标「未验」(如 [普通·720p未验]), 无标记仍「画质未知」。探测有
# 每源总预算 (见 _probe_candidates), 结果按 (源,番号,候选) 缓存; 响应
# 速度只算搜索->详情耗时, 不含探测, 免得探得越认真排得越后。
# 全仓审计 (2026-12-20, 23 源 SNOS-334/IPZZ-971): 相关/热门推荐
# flag 永不逐集化、rel:/@@@ 集剔除 (123AV/AV01/AV星球曾拆爆播错片);
# 单 flag 多服务器集 (FCJAV F4/SW/DD) 逐集比; 分段 flag 无合并正片
# (7mmtv CD1/CD2) 降权于单集全片; 占位「暂无可用线路」按预览沉底
# 并放宽合并类; 版本标记扫 vod_id slug (missav uncensored-leak) 与
# LADA/马赛克破坏/无修正/骑兵。
# 分类按线/集显式标记判 (集名 uc-ltx_1080p 即 LTX, 不只看标题),
# 无标记才继承选中版本标题/备注/类别: LTX > 破解/减码/reducing
# mosaic/无码流出等标记 > 普通。选片同序。预览-only
# 沉普通类末尾并标预览; 没找到/超时回落单线沉普通类末尾补位。
# 展开调度: 置顶四源先跑, 再已知 LTX/破解强源
# (javfuz/javyw/sextb/tbjav/topjav), 其余目录序 (否则冷缓存 25s
# 预算里排后的 LTX 源被慢源饿死, 详情里一个 LTX 都没有)。单源
# 搜索->详情分级封顶 (置顶/强源 22s、普通 12s)、探测与展开
# 合计封顶约 20s, 防慢源占死线程。
# 目录双读失败回落写死清单: jsDelivr 分支树是搬家前旧快照 (无 jav
# 子目录), GitHub API 未登录限流 60/时, VPN 共享出口两条路可同时
# 为空 -> 有评论无播放线。回落清单是 2026-12-17 核实的仓库真实
# 文件, 源文件仍走 raw 实时拉取, 不是假线。
# 磁力线 (ji 2026-12-17 加回): 详情解析磁力 (LTX>UC>其余), cap 10
# 之外一条「磁力网盘」线。映匣拒绝裸 magnet 且 App 不做离线, 播放
# 时源读 ENV/cloudDrive 登录态推网盘离线取直链。能磁力离线的只有
# 夸克/115/百度 (ji 2026-12-17 定序, 串行试, 首个 pending 锁定;
# UC 无已验证网页磁力接口, 跳过);
# 阿里/123/天翼/139 无磁力离线接口, 不列。
# 2026-12-23 搜索分类/排序 + 收藏同步 + 详情跳转 (ji): 搜索结果首屏
# 带分类切换文件夹 (影片/演员/片商/导演/系列/番号/可播放/单体/可下载/
# 含字幕/预览图, 网页 f=) 与排序 (相关度 sb=0/发布时间 sb=1/评分当前页
# 本地重排), 前缀语法 演员:名 等、尾缀 |最新/|评分; 演员/导演走
# credit 链接、片商/系列/类别走 vod_tag_ids 胶囊, 点开对应作品列表;
# 详情新增「收藏同步」线: 想看/看过/收藏演员/系列/片商/导演/存入现有清单/新建
# (系列/片商/导演端点无实证, 点选时抓实体页发现 collect 按钮才提交,
# 已收藏 uncollect 不重复提交, 无按钮可见报错不猜路径)
# 「映匣收藏」清单并存入, 写登录账号 (按站 cookie 优先), 结果 msg 弹窗, 表单
# 发现失败可见报错不假成功。
# 2026-12-23 演员排序 (ji): 演员/系列/片商列表排序加作品数 (当前页
# 本地, 名称带计数解析); 实体作品页 (演员/系列/片商/导演) 首屏带
# 排序切换文件夹 发布时间/评分/热度(评价人数), 网页无热度/播放/评分
# 排序参数 (RSSHub 演员路由只有 t= 过滤, vst=1/2 是主页发布时间/
# 磁链更新), 故合并前 5 页本地重排并在名字标明, 不冒充全站排序。
# 2026-12-23 GetAV 经常缺席 (START-695 LTX1080 不在播放源): 仓库
# 文件已改名 getav18.py->getav.py (旧名 raw 404), 而强源/优先/回落
# 清单仍写旧名 -> 目录双读失败走回落时子源加载 404 整源沉底被
# 普通类 cap 挤掉; 目录读成功时 getav.py 又不在强源表, 排普通
# 调度+12s 封顶被慢源饿死。修: 三处改新名 + 别名归一 (旧名自动
# 映射新名, 加载失败按别名重试, 目录双份去重), 目录读取加
# GitHub 网页树一路 (jsDelivr 分支树旧快照无 jav 子目录、API
# 共享出口限流, 网页 HTML 内嵌 JSON 有真实文件名)。
# 2026-12-24 清单同名 (ji): 已有清单只给「存入已有清单「X」」集,
# 新建集只给不存在的名字 (归一化比对去计数/空格, 精确比对漏判
# 标签带计数时点新建撞名报错); 旧详情/竞态点新建同名或服务端
# 回撞名错误时, 自动改存入已有同名清单, 不再报错。
# 2026-12-25 清单仍全空 (ji 真机: 已有「映匣收藏」仍显示新建集):
# 详情存入清单是 #modal-save-list 弹窗复选框 + 勾选即 AJAX
# (EmbySkin 实证: save_video_to_list, body {video_id,checked,list_id}),
# 不是带 action 的表单, 旧 _parse_save_list_form 恒空。修: 弹窗复选框
# 多维取 id (data-list-id/id=list_x/name[x]/value) + label 名/勾选态,
# 再抓 /users/lists 索引页 (list_detail?id= 链接, EmbySkin 实证结构)
# 枚举已有清单合并, 同名新建集隐藏; 存入走弹窗/详情里发现的
# save_video_to_list 地址 POST JSON, 无发现才回落旧表单, 都没有
# 可见报错不猜端点。新建后也靠 /users/lists 重枚举找 id 再存入。
# 2026-12-30 收藏同步 ext 门控 (ji 真机: cookie 已填映匣按站设置,
# 点加入想看仍报 ext 里没有 cookie; 详情仍全是新建清单): 按站
# cookie 由宿主 net.req cookie:True 注入, 脚本看不见, 不能拿 ext
# 是否为空当登录判据。修: 同步/清单枚举/想看等账号页一律先宿主
# 无显式 Cookie 头请求 (显式头会盖掉按站注入), 明确未登录/CF/失败
# 且 ext 有 cookie 时才带 ext 重试; 清单枚举不再 ext 门控, 并带
# verified 状态: 没验到登录态/清单页时不给新建集 (免得已有清单
# 因枚举失败被误判不存在), 只给可见的清单未确认集; 验到且真没有
# 才给新建。新建从没成功过时清单确实不存在, 修好后建一次, 下次
# 详情应变存入已有。
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse

import sys
sys.path.append("..")
try:
    from base.spider import Spider as _BaseSpider
except ImportError:
    class _BaseSpider:
        pass

HOST = "https://javdb.com"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

def _int2base(x, base):
    chars = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if x < 0:
        return "-" + _int2base(-x, base)
    res = ""
    while x > 0:
        res = chars[x % base] + res
        x = x // base
    return res or "0"


_WORD_RE = re.compile(r"\b\w+\b", re.ASCII)



def _unpack_packer(p, a, c, k):
    d = {}
    cc = c
    while cc > 0:
        cc -= 1
        key = _int2base(cc, a)
        if cc < len(k) and k[cc]:
            val = k[cc]
        else:
            val = key
        d[key] = val
    return _WORD_RE.sub(lambda m: d.get(m.group(0), m.group(0)), p)


_BANNED_SLUGS = {
    "chinese-subtitle",
    "new",
    "release",
    "uncensored-leak",
    "today-hot",
    "weekly-hot",
    "monthly-hot",
    "genres",
    "actresses",
    "makers",
    "series",
    "tags",
    "vip",
    "saved",
    "playlists",
    "history",
    "login",
    "register",
    "siro",
    "luxu",
    "gana"
}



def _clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", _html.unescape(text)).strip()


class Spider(_BaseSpider):
    filterable = True
    # ji 2026-12-17: 18av_t 先不显示 (目录/回落清单/展开三处都过滤,
    # 仓库里删不删文件都不影响; 要恢复删掉这一项即可)
    # ji 2026-12-18: ONE 已移出 py/18/jav (在 unwork), 但 jsDelivr 目录
    # 快照/回落清单仍可能带出 ONE18, 同样隐藏, 不再出现在播放源里
    _HIDDEN_SOURCES = frozenset(("18av_t.py", "one18.py"))
    # 仓库改名别名: 旧名 -> 现名。调度/优先/加载/去重都先归一,
    # 免得改名后强源表对不上、回落清单拉旧名 404 (getav 实证)。
    _SOURCE_ALIASES = {"getav18.py": "getav.py"}

    @classmethod
    def _canon_source(cls, fname):
        low = str(fname or "").lower()
        return cls._SOURCE_ALIASES.get(low, fname)

    def getName(self):
        return "JavDB"

    def init(self, extend=""):
        config = {}
        if isinstance(extend, dict):
            config = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                config = json.loads(extend)
            except ValueError:
                config = {}
        self._host = str(config.get("host") or HOST).rstrip("/")
        self._github_dir = str(config.get("github_dir") or
                               "howlongcanlearn/yingxia-sources/py/18/jav").strip().strip("/")
        self._cookie = str(config.get("cookie") or config.get("Cookie") or "").strip()
        if "REPLACE_WITH" in self._cookie:
            self._cookie = ""
        self._drive_ext = {k: str(config.get(k) or "").strip() for k in
                           ("quark_cookie", "pan115_cookie", "baidu_cookie", "uc_cookie")}
        self._play_sources_cache = None
        self._spider_cache = {}
        self._vod_cache = {}      # (fname, code) -> 展开/播放共用的源详情 vod
        self._vod_priority = {}   # (fname, code) -> LTX 排名 0=标题LTX+番号 1=LTX验到番号 2=其余
        self._vod_category = {}   # (fname, code) -> 0 LTX 1 破解 2 普通
        self._line_quality = {}   # (fname, code, 候选key "flag:ep") -> (画质分, 已实探, 码率)
        self._line_category = {}  # (fname, code, 候选key) -> 0 LTX 1 破解 2 普通
        self._quality_probe_cache = {}  # (fname, code, 候选key) -> (宽,高,码率,已实探)
        self._expand_started = {}  # (fname, code) -> 展开开始时刻 (速度排序不含探测)
        self._expand_cache = {}   # (fname, code) -> [(线名, 线序号), ...]
        self._expand_elapsed = {} # (fname, code) -> 展开耗时秒 (排序用, 缓存命中不覆盖)
        self._expand_inflight = set()
        self._expand_lock = threading.Lock()
        self._load_lock = threading.Lock()

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    # ---------- 取数: 宿主 net.req 优先 (过盾+按站 cookie 注入), ext 次之 ----------
    def _ext_cookie(self):
        ck = str(getattr(self, "_cookie", "") or "").strip()
        return "" if "REPLACE_WITH" in ck else ck

    @staticmethod
    def _cf_blocked_text(text):
        return bool(text) and ("Just a moment" in text or "cf-challenge" in text
                               or "cf-turnstile" in text)

    @staticmethod
    def _login_wall_text(text):
        h = text or ""
        return bool(re.search(r"请先登录|請先登入|请先登入|請先登錄|"
                              r"action=[\"'][^\"']*/(?:users/)?sign_in|"
                              r"window\.location[^<]{0,80}/login", h))

    @staticmethod
    def _logged_in_text(text):
        h = text or ""
        return bool(re.search(r"modal-save-list|save_video_to_list|"
                              r"/users/(?:lists|list_detail|want_to_watch|want_watch|watched|favorite_lists)|"
                              r"sign_out|logout|登出|退出登录|退出登入", h))

    def _host_req(self, url, options):
        """宿主 net.req 一次; 回 (code, text) 或 None (无宿主/异常/非 dict)。
        正文在 content, 不是 text。"""
        net = getattr(self, "net", None)
        if net is None:
            return None
        try:
            r = net.req(url, options)
        except Exception:
            return None
        if not isinstance(r, dict):
            return None
        text = r.get("content") or ""
        if isinstance(text, bytes):
            text = text.decode("utf-8", "ignore")
        try:
            code = int(r.get("code") or 0)
        except (TypeError, ValueError):
            code = 0
        return code, text

    def _get_text(self, url, cookie="", auth=False):
        """先宿主 cookie:True 且不带显式 Cookie 头 (映匣按站 cookie
        由宿主注入, 显式头会盖掉它); 宿主拿不到/被盾/明确登录墙,
        或 auth 页没验到登录态且 ext 有 cookie 时, 才带 ext 重试;
        最后 requests (只能带 ext, 按站 cookie 出不了宿主)。
        cookie 参数是调用方给的他站 cookie, 原样优先带。"""
        base = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": self._host + "/"}
        ext = self._ext_cookie()
        attempts = []
        if cookie:
            attempts.append(cookie)
        else:
            attempts.append("")          # 宿主按站注入
            if ext:
                attempts.append(ext)     # ext 次之
        host_text = ""
        for i, ck in enumerate(attempts):
            headers = dict(base)
            if ck:
                headers["Cookie"] = ck
            got = self._host_req(url, {"headers": headers, "cookie": True,
                                       "timeout": 55000})
            if got is None:
                break
            _code, text = got
            if text and not self._cf_blocked_text(text):
                if i == 0 and not cookie and ext and (
                        self._login_wall_text(text)
                        or (auth and not self._logged_in_text(text))):
                    host_text = text
                    continue
                return text, url
            if text and not host_text:
                host_text = text
        headers = dict(base)
        ck = cookie or ext
        if ck:
            headers["Cookie"] = ck
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=20)
            if r.text and not self._cf_blocked_text(r.text):
                return r.text, r.url
            return (host_text or r.text or ""), (r.url or url)
        except Exception:
            return host_text, url

    # ---------- 列表解析 ----------
    def _parse_list(self, page_html):
        items = []
        # 每条: <a href="/v/<id>" class="box"> ... </a>
        for m in re.finditer(r'<a[^>]+href="(/v/[A-Za-z0-9]+)"[^>]*class="box"[^>]*>(.*?)</a>',
                             page_html or "", re.S):
            vid, chunk = m.group(1)[3:], m.group(2)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            title_m = re.search(r'class="video-title"[^>]*>(.*?)</div>', chunk, re.S)
            code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else "", re.S)
            code = _clean(code_m.group(1)) if code_m else ""
            title = _clean(title_m.group(1)) if title_m else code
            meta_m = re.search(r'class="meta"[^>]*>(.*?)</div>', chunk, re.S)
            score_m = re.search(r'class="score"[^>]*>(.*?)</div>', chunk, re.S)
            tags = [_clean(t) for t in re.findall(r'class="tag[^"]*"[^>]*>(.*?)</span>', chunk, re.S)]
            remarks = " · ".join(x for x in [code, _clean(meta_m.group(1)) if meta_m else "",
                                             _clean(score_m.group(1)) if score_m else ""] + tags if x)
            items.append({"vod_id": vid, "vod_name": title or code or vid,
                          "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": remarks})
        if items:
            return items
        # 榜单页兜底: .movie-list .item 内的 /v/ 链接未必带 class=box
        seen = set()
        for m in re.finditer(r'<a[^>]+href="(/v/[A-Za-z0-9]+)"[^>]*>(.*?)</a>',
                             page_html or "", re.S):
            vid = m.group(1)[3:]
            # 榜单 .movie-list .item 结构里封面/标题未必在 <a> 内
            # (EmbySkin fetchOfficialTop 按 .item 取 link/title/img),
            # 取链接前后窗口一起解析, 否则整页被 "<img 不在 a 内" 滤空。
            chunk = (page_html or "")[max(0, m.start() - 600):m.end() + 1500]
            if vid in seen or "<img" not in chunk:
                continue
            seen.add(vid)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            title_m = re.search(r'class="video-title"[^>]*>(.*?)</div>', chunk, re.S)
            code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else chunk, re.S)
            code = _clean(code_m.group(1)) if code_m else ""
            title = _clean(title_m.group(1)) if title_m else code
            tags = [_clean(t) for t in re.findall(r'class="tag[^"]*"[^>]*>(.*?)</span>', chunk, re.S)]
            meta_m = re.search(r'class="meta"[^>]*>(.*?)</div>', chunk, re.S)
            score_m = re.search(r'class="score"[^>]*>(.*?)</div>', chunk, re.S)
            remarks = " · ".join(x for x in [code, _clean(meta_m.group(1)) if meta_m else "",
                                             _clean(score_m.group(1)) if score_m else ""] + tags if x)
            items.append({"vod_id": vid, "vod_name": title or code or vid,
                          "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": remarks})
        return items

    @staticmethod
    def _sort_items(items, sort):
        # 本地排序 (当前已抓页): date 发布时间 / rating 评分 /
        # hot 热度=评价人数 (列表无播放量, 不冒充播放排序)
        def date_key(it):
            m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})",
                          it.get("vod_remarks") or "")
            if m:
                return tuple(int(x) for x in m.groups())
            m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})",
                          it.get("vod_remarks") or "")
            return (int(m.group(3)), int(m.group(1)),
                    int(m.group(2))) if m else (0, 0, 0)
        def rating_key(it):
            m = re.search(r"(\d+(?:\.\d+)?)\s*分", it.get("vod_remarks") or "")
            return float(m.group(1)) if m else -1
        def hot_key(it):
            m = re.search(r"([\d,]+)\s*(?:人|評價|评价)",
                          it.get("vod_remarks") or "")
            return int(m.group(1).replace(",", "")) if m else -1
        key = {"date": date_key, "rating": rating_key,
               "hot": hot_key}.get(sort)
        return sorted(items, key=key, reverse=True) if key else items

    def _entity_page(self, prefix, base, slug, page, f="", sort=""):
        # 实体作品页: 首屏带排序切换文件夹 (映匣文件夹页无 filter UI);
        # 选排序后合并前 5 页本地重排一次返回, 名字标明范围。
        labels = (("date", "发布时间"), ("rating", "评分"),
                  ("hot", "热度(评价人数)"))
        switches = [{"vod_id": "%s%s~%s" % (prefix, slug, sv),
                     "vod_name": "↕ 按%s排序(前5页)" % label,
                     "vod_pic": "", "vod_remarks": "作品排序",
                     "vod_tag": "folder"}
                    for sv, label in labels if sv != sort]
        if sort:
            switches.insert(0, {"vod_id": prefix + slug,
                                "vod_name": "↕ 默认排序",
                                "vod_pic": "", "vod_remarks": "作品排序",
                                "vod_tag": "folder"})
        def fetch(pg):
            params = {"page": str(pg)}
            if f:
                params["f"] = f
            if sort == "date":
                params["vst"] = "1"  # 主页发布时间参数, 实体页不认也不害
            html_text, _ = self._get_text(
                self._host + base + slug + "?" +
                urllib.parse.urlencode(params))
            return self._parse_list(html_text)
        if not sort:
            items = fetch(page)
            if page == 1:
                items = switches + items
            return {"list": items, "page": page,
                    "pagecount": page + (1 if items else 0),
                    "limit": len(items), "total": len(items)}
        if page > 1:
            return {"list": [], "page": page, "pagecount": 1,
                    "limit": 0, "total": 0}
        merged, seen = [], set()
        for pg in range(1, 6):
            batch = fetch(pg)
            fresh = [it for it in batch if it["vod_id"] not in seen]
            if not fresh:
                break
            seen.update(it["vod_id"] for it in fresh)
            merged.extend(fresh)
            if len(batch) < 10:
                break
        items = switches + self._sort_items(merged, sort)
        return {"list": items, "page": 1, "pagecount": 1,
                "limit": len(items), "total": len(items)}

    def _rank_notice(self, page_html, kind):
        # 热播/TOP250 网页版是登录/VIP 墙 (EmbySkin 实证: 未登录
        # /rankings/top 回 200 + JS 跳 /login; 热播被 302 到 /plans)。
        # 空列表时给可见原因, 不再静默空 (ji 不要兜底, 但要看得见)。
        html_text = page_html or ""
        if self._login_wall_text(html_text) or (
                re.search(r"/login\b", html_text) and "/v/" not in html_text
                and not self._logged_in_text(html_text)):
            why = ("站方跳登录页: 登录态没验到, 检查映匣按站 Cookie "
                   "(javdb.com) 是否过期, 或 ext cookie")
        elif "/plans" in html_text or re.search(r"pricing|升級.*VIP|升级.*VIP|VIP.*專享|VIP.*专享", html_text, re.I):
            why = "站方 VIP 墙: 当前账号非 VIP, 网页版不给这榜"
        elif not html_text:
            why = "抓站失败 (超时/被盾), 换节点重试; sextb 与 challenges 同节点那套同样适用"
        else:
            why = "站方没返回榜单条目 (可能 VIP 墙或页面改版), 截图回来查"
        label = "热播榜" if kind == "hot" else "TOP250"
        return [{"vod_id": "notice@rank", "vod_name": "⚠ %s空: %s" % (label, why),
                 "vod_pic": "", "vod_remarks": "不是源坏了, 是站方限制/登录态问题"}]

    def _list_page(self, url, page, cnsub="", rank_kind=""):
        page_html, _ = self._get_text(url, auth="/users/" in url)
        items = self._parse_list(page_html)
        if rank_kind and not items:
            items = self._rank_notice(page_html, rank_kind)
        if cnsub in ("1", "0") and not (items and items[0].get("vod_id") == "notice@rank"):
            def _has_cnsub(it):
                return bool(re.search(r"中字|字幕|cnsub|chinese\s*sub",
                                      (it.get("vod_name") or "") + " " +
                                      (it.get("vod_remarks") or ""), re.I))
            items = [it for it in items if _has_cnsub(it) == (cnsub == "1")]
        return {"list": items, "page": page,
                "pagecount": page + (1 if items else 0),
                "limit": len(items), "total": len(items)}

    # ---------- 首页/分类 ----------
    _TAG_OPTS = [('淫亂真實', '23'), ('出軌', '51'), ('強姦', '52'), ('亂倫', '54'), ('溫泉', '56'), ('女同性戀', '64'), ('企畫', '86'), ('戀腿癖', '107'), ('獵豔', '112'), ('偷窺', '145'), ('洗澡', '165'), ('其他戀物癖', '2'), ('處女', '7'), ('性愛', '13'), ('學校作品', '33'), ('妄想', '34'), ('M男', '63'), ('跳舞', '75'), ('戀物癖', '103'), ('戀乳癖', '109'), ('惡作劇', '111'), ('運動', '128'), ('倒追', '130'), ('女同接吻', '132'), ('美容院', '135'), ('奴隸', '149'), ('白天出軌', '157'), ('流汗', '160'), ('性騷擾', '162'), ('情侶', '173'), ('爛醉如泥的', '184'), ('魔鬼系', '185'), ('處男', '187'), ('殘忍畫面', '196'), ('性感的', '200'), ('曬黑', '206'), ('雙性人', '211'), ('全裸', '218'), ('正太控', '221'), ('觸手', '234'), ('正常', '243'), ('奇異的', '244'), ('蠻橫嬌羞', '249'), ('性轉換·女體化', '258'), ('男同性戀', '277'), ('韓國', '291'), ('偷窺', '293'), ('形象俱樂部', '300'), ('友誼', '305'), ('亞洲', '316'), ('暗黑系', '318'), ('天賦', '323'), ('被外國人幹', '343'), ('刺青紋身', '344'), ('黑白配', '349'), ('絕頂高潮', '360'), ('運動', '361'), ('純欲', '362'), ('經歷告白', '386'), ('濕身', '387'), ('高中女生', '1'), ('美少女', '5'), ('已婚婦女', '20'), ('藝人', '27'), ('姐姐', '44'), ('各種職業', '47'), ('蕩婦', '48'), ('母親', '55'), ('辣妹', '67'), ('妓女', '70'), ('新娘，年輕妻子', '101'), ('女教師', '158'), ('白人', '6'), ('婆婆', '16'), ('女大學生', '30'), ('偶像', '32'), ('明星臉', '82'), ('大小姐', '105'), ('秘書', '108'), ('護士', '115'), ('角色扮演者', '118'), ('賽車女郎', '133'), ('家教', '136'), ('黑人演員', '137'), ('妹妹', '139'), ('寡婦', '140'), ('女醫生', '142'), ('老闆娘，女主人', '144'), ('女主播', '153'), ('其他學生', '163'), ('模特兒', '169'), ('格鬥家', '172'), ('展場女孩', '188'), ('禮儀小姐', '190'), ('女檢察官', '201'), ('講師', '204'), ('服務生', '224'), ('伴侶', '233'), ('車掌小姐', '237'), ('女兒', '245'), ('年輕女孩', '246'), ('公主', '264'), ('童年朋友', '265'), ('飛特族', '274'), ('亞洲女演員', '282'), ('痴漢', '341'), ('御宅族', '363'), ('老太婆', '365'), ('老年男性', '366'), ('拉拉隊', '371'), ('媽媽的朋友', '377'), ('養女', '383'), ('女王', '384'), ('眼鏡', '3'), ('角色扮演', '43'), ('內衣', '49'), ('制服', '58'), ('水手服', '78'), ('泳裝', '84'), ('和服，喪服', '95'), ('連褲襪', '106'), ('女傭', '113'), ('運動短褲', '127'), ('女戰士', '151'), ('校服', '154'), ('制服外套', '4'), ('裸體圍裙', '89'), ('女忍者', '96'), ('身體意識', '99'), ('OL', '114'), ('貓耳女', '116'), ('短裙', '125'), ('學校泳裝', '126'), ('迷你裙', '129'), ('浴衣', '143'), ('猥褻穿著', '156'), ('緊身衣', '177'), ('娃娃', '181'), ('蘿莉角色扮演', '182'), ('女裝人妖', '192'), ('絲襪、過膝襪', '198'), ('泡泡襪', '199'), ('空中小姐', '203'), ('旗袍', '207'), ('兔女郎', '216'), ('女祭司', '223'), ('動畫人物', '230'), ('迷你裙警察', '248'), ('修女', '270'), ('COSPLAY服飾', '297'), ('高跟鞋', '352'), ('靴子', '358'), ('熟女', '15'), ('巨乳', '17'), ('蘿莉塔', '19'), ('無毛', '22'), ('美臀', '57'), ('苗條', '65'), ('美乳', '91'), ('巨大陰莖', '98'), ('胖女人', '104'), ('平胸', '146'), ('素人', '338'), ('高挑', '62'), ('孕婦', '92'), ('大屁股', '131'), ('瘦小身型', '134'), ('變性者', '147'), ('肌肉', '166'), ('超乳', '217'), ('美腳', '339'), ('多毛', '388'), ('乳交', '14'), ('中出', '18'), ('多P', '24'), ('69', '25'), ('淫語', '36'), ('女上位', '37'), ('自慰', '38'), ('顏射', '46'), ('潮吹', '68'), ('口交', '72'), ('舔陰', '73'), ('肛門・肛交', '74'), ('手指插入', '77'), ('手淫', '102'), ('深喉', '123'), ('放尿', '42'), ('足交', '61'), ('按摩', '69'), ('吞精', '81'), ('母乳', '100'), ('濫交', '110'), ('接吻', '124'), ('拳交', '141'), ('飲尿', '195'), ('騎乗位', '197'), ('排便', '202'), ('食糞', '209'), ('剃毛', '340'), ('二穴同入', '342'), ('兩女一男', '354'), ('兩男兩女', '355'), ('兩男一女', '356'), ('打屁股', '368'), ('約會', '373'), ('不穿內褲', '374'), ('不穿胸罩', '375'), ('後入', '376'), ('瑜伽·健身', '378'), ('白眼失神', '379'), ('搔癢', '385'), ('凌辱', '21'), ('捆綁', '29'), ('緊縛', '31'), ('輪姦', '41'), ('玩具', '50'), ('SM', '60'), ('戶外', '66'), ('乳液', '71'), ('羞恥', '79'), ('女優按摩棒', '90'), ('拘束', '93'), ('調教', '94'), ('立即口交', '170'), ('跳蛋', '39'), ('監禁', '53'), ('按摩棒', '76'), ('插入異物', '120'), ('灌腸', '138'), ('藥物', '155'), ('露出', '159'), ('汽車性愛', '171'), ('催眠', '176'), ('鴨嘴', '179'), ('糞便', '180'), ('脫衣', '225'), ('子宮頸', '232'), ('導尿', '315'), ('蒙面・面罩', '346'), ('唾液敷面', '350'), ('乳釘、穿孔、乳環', '353'), ('口球', '357'), ('輔助自慰', '364'), ('夫妻交換', '369'), ('假陽具', '372'), ('鼻鉤', '380'), ('蠟燭', '382'), ('站立後入', '389'), ('單體作品', '28'), ('首次亮相', '80'), ('故事集', '164'), ('經典', '175'), ('戀愛', '178'), ('VR', '212'), ('感謝祭', '213'), ('給女性觀眾', '236'), ('無碼流出', '345'), ('4K', '347'), ('無碼破解', '348'), ('綜藝', '351'), ('LTX破解', '390'), ('精選綜合', '8'), ('國外進口', '9'), ('4小時以上作品', '10'), ('戲劇', '11'), ('成人電影', '12'), ('介紹影片', '26'), ('第一人稱攝影', '45'), ('薄馬賽克', '83'), ('數位馬賽克', '85'), ('投稿', '87'), ('業餘', '88'), ('紀錄片', '97'), ('去背影片', '117'), ('獨立製作', '121'), ('主觀視角', '148'), ('戰鬥行動', '150'), ('特效', '152'), ('16小時以上作品', '161'), ('局部特寫', '168'), ('重印版', '189'), ('歷史劇', '191'), ('寫真偶像', '194'), ('3D', '227'), ('原作改編', '238'), ('訪問', '242'), ('教學', '250'), ('恐怖', '253'), ('西洋片', '254'), ('科幻', '266'), ('行動', '267'), ('綜合短篇', '271'), ('滑稽模仿', '273'), ('男性', '280'), ('冒險', '284'), ('模擬', '285'), ('愛好，文化', '292'), ('懸疑', '296'), ('R-15', '311'), ('美少女電影', '312'), ('感官作品', '314'), ('觸摸打字', '325'), ('素人作品', '330'), ('HDTV', '335'), ('心理驚悚', '367'), ('養尊處優', '370'), ('共演', '381')]
    _ACTOR_OPTS = [('田中檸檬（220）', 'kzx6'), ('波多野結衣（4290）', 'R2Vg'), ('新有菜（324）', 'RJM8'), ('三上悠亜（318）', 'Av2e'), ('明日花綺羅（402）', 'wm9B'), ('涼森玲夢（181）', 'KxPb'), ('七森莉莉（160）', 'Ewa2'), ('園田美櫻（155）', 'QE4G'), ('君島美緒（1109）', '96AR'), ('安齋拉拉（230）', 'DXE5'), ('高崎聖子（163）', 'x4MV'), ('JULIA（1255）', '1KBW'), ('相澤南（218）', 'RAnD'), ('篠田優（2310）', 'WE4e'), ('佐佐木明希（1163）', 'ZOM6'), ('鈴木心春（257）', 'b7A0'), ('彩美旬果（240）', '5Dya'), ('椎名空（704）', 'NO1N'), ('葵司（476）', 'A5yq'), ('紗倉真菜（268）', 'J9dd'), ('柚木蒂娜（538）', '33nb'), ('桃乃木香奈（307）', '0dKX'), ('三浦歩美（178）', '19yv'), ('吉沢明歩（1422）', '0yVv'), ('岬奈奈美（147）', 'QNen'), ('吉根柚莉愛（1011）', '0Bw3'), ('天使萌（325）', '5Oyz'), ('麻里梨夏（1192）', 'G9P5'), ('星奈愛（1004）', 'GMN7'), ('坂道美琉（247）', 'vd5z'), ('美谷朱里（1250）', 'gyRE'), ('水卜櫻（221）', '0edE'), ('希崎潔西卡（521）', 'dxne'), ('蓮實克蕾兒（1920）', 'B0nG'), ('結城乃乃（380）', '8GYx'), ('白桃花（365）', 'Xa1G'), ('愛音麻里亞（125）', 'Ng03'), ('浜崎真緒（2703）', '6v9D'), ('里美尤利婭（525）', 'dxqQ'), ('櫻空桃（311）', 'bvWB'), ('本田岬（305）', 'qOA9'), ('西條琉璃（473）', 'gDWg'), ('鈴村愛裏（333）', 'nRKm'), ('倉多真央（1369）', 'WZGR'), ('新井愛麗（1216）', 'rD3r'), ('若菜奈央（309）', 'w49n'), ('河合明日菜（205）', '69A0'), ('水野朝陽（1511）', '35re'), ('三原穗香（811）', 'g40m'), ('西野翔（587）', 'gB4E'), ('神坂朋子（199）', '0317'), ('小野夕子（203）', '0x0v'), ('波木遙（316）', 'p7Nw'), ('唯井真尋（163）', 'nAnV'), ('大槻響（3029）', 'BKMM'), ('天海翼（517）', 'N4YG'), ('桃谷繪裏香（40）', 'gwE'), ('九重環奈（23）', 'EKz4'), ('佐山愛（833）', 'PO5v'), ('佐佐波綾（805）', 'M15A'), ('蒂亞（282）', '9dQE'), ('跡美珠裏（949）', '3Jdb'), ('深田詠美（847）', 'pRMq'), ('篠田步美（1438）', '5R56'), ('本真友裡（1031）', 'E4bx'), ('神宮寺奈緒（724）', 'ZzNm'), ('香椎梨亞（252）', 'YZm6'), ('佳苗琉華（955）', 'O1bD'), ('小島南（441）', 'A2Q0'), ('山岸逢花（305）', '8BDW'), ('松下紗栄子（151）', '6qA7'), ('松本芽依（458）', '94m6'), ('長谷川るい（127）', 'GW77'), ('澀谷果步（813）', 'R1GK'), ('日向真凜（111）', '4rw3'), ('夢乃愛華（392）', 'AbBK'), ('戶田真琴（174）', '36Qa'), ('伊東千奈美（53）', '1014'), ('奧田咲（440）', 'wVVz'), ('上原亜衣（1348）', '2D6w'), ('友田彩也香（1094）', 'dENv'), ('吉高寧寧（204）', 'rPrR'), ('林美玲（18）', 'bdpe'), ('吉川蓮（53）', 'kyGz'), ('稻場流花（1194）', 'vNKW'), ('希島愛裏（468）', 'wK0z'), ('音梓（32）', 'XxvJ'), ('栄川乃亜（749）', '5rkM'), ('藤浦惠（520）', 'BWy1'), ('蕾（2194）', 'M6mA'), ('夕美紫苑（318）', 'wBND'), ('星野娜美（253）', '1B29'), ('推川悠裡（1140）', 'ZqB6'), ('河南實裡（423）', 'zkJ7'), ('七瀬あいり（92）', '5BeM'), ('桐嶋莉乃（326）', 'ne2M'), ('神波多一花（780）', 'N74b'), ('渚光希（1559）', 'YJeb'), ('宮崎彩（821）', 'eKgR'), ('柚月向日葵（90）', '7BQJ')]
    _NEW_ACTOR_OPTS = [('桐谷エマ（4）', '0R0O7'), ('大原伶菜（2）', 'W1E2q'), ('夏目琴理（1）', 'zKg76'), ('橘春花（2）', 'MmNgR'), ('辻更紗（2）', 'p3RGw'), ('蒼井なぎさ（2）', '9DN0X'), ('尹秀雅（2）', 'YnbPp'), ('剱聖蓮（2）', 'RdgVD'), ('雪野緋七（2）', 'rm9Nr')]
    _CATS = [
        ("hot", "热播榜", "/rankings/playback"),
        ("rank_censored", "有码榜", "/rankings/movies?t=censored"),
        ("rank_uncensored", "无码榜", "/rankings/movies?t=uncensored"),
        ("ltx", "LTX破解", "/tags?c7=390"),
        ("rank_fc2", "FC2榜", "/rankings/movies?t=fc2"),
        ("rank_western", "欧美榜", "/rankings/movies?t=western"),
        ("latest", "最新发布", "/"),
        ("top250", "TOP250", "/rankings/top"),
        ("tag_zone", "分类专区", "/tags"),
        ("actor_zone", "女优专区", "/actors"),
        ("new_actor", "热门新人", "/actors"),
        ("censored", "有码", "/"),
        ("uncensored", "无码", "/uncensored"),
        ("fc2", "FC2", "/fc2"),
        ("western", "欧美", "/western"),
        ("rank_fanza", "FANZA奖", "/rankings/fanza_award"),
        ("actors", "女优", "/actors"),
        ("series_list", "系列", "/series"),
        ("makers_list", "片商", "/makers"),
        ("tags_list", "类别", "/tags"),
        ("want", "想看", "/users/want_watch_videos"),
        ("watched", "看过", "/users/watched_videos"),
        ("lists", "我的清单", "/users/lists"),
        ("favlists", "收藏清单", "/users/favorite_lists"),
    ]

    @staticmethod
    def _flt(key, name, pairs, init=""):
        return {"key": key, "name": name, "init": init,
                "value": [{"n": n, "v": v} for n, v in pairs]}

    @classmethod
    def _filters(cls):
        # 普通分类: 网页 vft 过滤 + vst 排序 (vft=6 LTX破解要 VIP, 不放)
        list_flt = [
            cls._flt("vft", "过滤", [("全部", ""), ("可下载", "1"),
                                     ("含字幕", "2"), ("含短评", "3")]),
            cls._flt("vst", "排序", [("默认", ""), ("发布日期", "1"),
                                     ("磁链更新", "2")]),
        ]
        cnsub_flt = cls._flt("cnsub", "字幕", [("全部", ""), ("含中字", "1"),
                                               ("无字幕", "0")])
        try:
            import datetime
            cur_year = datetime.date.today().year
        except Exception:
            cur_year = 2026
        years = [("全部", "")] + [(str(y), str(y))
                                  for y in range(cur_year, 2007, -1)]
        filters = {tid: list_flt for tid in
                   ("latest", "censored", "uncensored", "fc2", "western")}
        filters["hot"] = [
            cls._flt("period", "周期", [("日榜", "daily"), ("周榜", "weekly"),
                                        ("月榜", "monthly")], init="daily"),
            cnsub_flt,
        ]
        # TOP250 分区与年份共用网页 t 参数, 不能叠加: 年份优先 (同 App 版)
        filters["top250"] = [
            cls._flt("zone", "分区", [("全部", ""), ("有码", "0"),
                                      ("无码", "1"), ("欧美", "2"),
                                      ("FC2", "3")]),
            cls._flt("year", "年份", years),
            cnsub_flt,
        ]
        period_flt = cls._flt("period", "周期", [("日榜", "daily"), ("周榜", "weekly"),
                                                 ("月榜", "monthly")], init="daily")
        for tid in ("rank_censored", "rank_uncensored", "rank_western", "rank_fc2"):
            filters[tid] = [period_flt, cnsub_flt]
        filters["rank_fanza"] = [cnsub_flt]
        name_sort = cls._flt("nsort", "排序", [("默认(站方序)", ""),
                                               ("作品数(当前页)", "count"),
                                               ("名称A-Z(当前页)", "name")])
        filters["actors"] = [
            cls._flt("zone", "分区", [("推荐", ""), ("有码", "censored"),
                                      ("无码", "uncensored"), ("欧美", "western")]),
            name_sort,
        ]
        filters["series_list"] = [
            cls._flt("zone", "分区", [("全部/有码", ""), ("无码", "uncensored"),
                                      ("欧美", "western")]),
            name_sort,
        ]
        filters["makers_list"] = [
            cls._flt("zone", "分区", [("全部/有码", ""), ("无码", "uncensored")]),
            name_sort,
        ]
        # 女优/系列/片商详情(文件夹点入)共用过滤: 网页 f 参数
        filters["folder"] = [
            cls._flt("f", "过滤", [("全部", ""), ("可播放", "playable"),
                                   ("单体作品", "single"), ("可下载", "download"),
                                   ("含字幕", "cnsub")]),
            cls._flt("sort", "排序", [("默认", ""), ("发布时间(前5页)", "date"),
                                      ("评分(前5页)", "rating"),
                                      ("热度·评价人数(前5页)", "hot")]),
        ]
        filters["ltx"] = list_flt
        filters["tag_zone"] = [
            cls._flt("tag", "题材", [("全部", "")] + list(cls._TAG_OPTS)),
            cls._flt("vst", "排序", [("默认", ""), ("发布日期", "1"),
                                     ("磁链更新", "2")]),
        ]
        entity_sort = cls._flt("sort", "作品排序",
                               [("默认", ""), ("发布时间(前5页)", "date"),
                                ("评分(前5页)", "rating"),
                                ("热度·评价人数(前5页)", "hot")])
        filters["actor_zone"] = [
            cls._flt("actor", "选择女优", [("全部", "")] + list(cls._ACTOR_OPTS)),
            entity_sort,
        ]
        filters["new_actor"] = [
            cls._flt("actor", "选择新人", [("全部", "")] + list(cls._NEW_ACTOR_OPTS)),
            entity_sort,
        ]
        filters["latest"] = [
            cls._flt("type", "类型", [("全部", ""), ("有码", "censored"),
                                      ("无码", "uncensored"), ("欧美", "western"),
                                      ("FC2", "fc2")]),
        ] + list_flt
        return filters

    def homeContent(self, filter):
        return {"class": [{"type_id": tid, "type_name": name}
                          for tid, name, _ in self._CATS],
                "filters": self._filters()}

    def homeVideoContent(self):
        return self.categoryContent("latest", 1, False, {})

    @staticmethod
    def _extend_dict(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                parsed = json.loads(extend)
                return parsed if isinstance(parsed, dict) else {}
            except ValueError:
                return {}
        return {}


    _ZONE_SLUGS = {"censored", "uncensored", "western", "fc2", "anime"}

    def _folder_page(self, url, page, kind, nsort=""):
        # kind: actor/series/maker/tag -> 文件夹条目, 点入走 categoryContent 前缀
        page_html, _ = self._get_text(url)
        folders, seen = [], set()
        if kind == "tag":
            pat = r'href="(/tags\?[^"]+)"[^>]*>(.*?)</a>'
        else:
            plural = {"actor": "actors", "series": "series", "maker": "makers"}[kind]
            pat = r'href="/%s/([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>' % plural
        for m in re.finditer(pat, page_html or "", re.S):
            slug, chunk = m.group(1), m.group(2)
            if kind == "tag":
                fid = "tag@" + slug.split("?", 1)[1]
            else:
                if slug in self._ZONE_SLUGS:
                    continue
                fid = kind + "@" + slug
            name = _clean(chunk)
            # 名称可能带作品数后缀, 原样保留; 空名(纯图链接)跳过等带名链接
            if fid in seen or not name:
                continue
            seen.add(fid)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            folders.append({"vod_id": fid, "vod_name": name,
                            "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                            "vod_remarks": {"actor": "女优", "series": "系列",
                                            "maker": "片商", "tag": "类别"}[kind],
                            "vod_tag": "folder"})
        if nsort == "name":
            folders.sort(key=lambda it: it["vod_name"].lower())
        elif nsort == "count":
            def count_key(it):
                m = re.search(r"[（(]\s*([\d,]+)\s*[）)]", it["vod_name"])
                if not m:
                    m = re.search(r"([\d,]+)\s*(?:部|作品|videos?)?\s*$",
                                  it["vod_name"], re.I)
                return int(m.group(1).replace(",", "")) if m else -1
            folders.sort(key=count_key, reverse=True)
        return {"list": folders, "page": page,
                "pagecount": page + (1 if folders else 0),
                "limit": len(folders), "total": len(folders)}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "latest")
        page = max(1, int(pg or 1))
        ext = self._extend_dict(extend)
        def pick(key, allowed, default=""):
            val = str(ext.get(key) or "").strip()
            return val if val in allowed else default
        params = {}
        cnsub = ""
        # 账号页不拿 ext 是否为空当门 (按站 cookie 脚本看不见):
        # 直接请求, 宿主注入优先、ext 次之, 没登录站方会回登录墙。
        if tid.startswith("list@"):
            lid = tid.split("@", 1)[1]
            return self._list_page(self._host + "/users/list_detail?id=" + lid + "&page=" + str(page), page)
        # 文件夹点入: actor@/series@/maker@/tag@ 直接拼网页路径
        if tid.startswith("search@"):
            parts = tid[len("search@"):].split(":", 2)
            if len(parts) == 3:
                return self._search_page(parts[0], parts[1],
                                         urllib.parse.unquote(parts[2]), page)
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        for prefix, base in (("actor@", "/actors/"), ("series@", "/series/"),
                             ("maker@", "/makers/"), ("director@", "/directors/")):
            if tid.startswith(prefix):
                slug, _, tid_sort = tid.split("@", 1)[1].partition("~")
                if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
                    return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
                f = pick("f", ("playable", "single", "download", "cnsub"))
                sort = tid_sort if tid_sort in ("date", "rating", "hot") \
                    else pick("sort", ("date", "rating", "hot"))
                return self._entity_page(prefix, base, slug, page,
                                         f=f, sort=sort)
        if tid.startswith("tag@"):
            for k, v in urllib.parse.parse_qsl(tid.split("@", 1)[1]):
                params[k] = v
            params["page"] = str(page)
            return self._list_page(self._host + "/tags?" +
                                   urllib.parse.urlencode(params), page)
        if tid in ("actor_zone", "new_actor"):
            opts = self._ACTOR_OPTS if tid == "actor_zone" else self._NEW_ACTOR_OPTS
            slug = pick("actor", tuple(v for _, v in opts))
            if slug:
                return self._entity_page(
                    "actor@", "/actors/", slug, page,
                    sort=pick("sort", ("date", "rating", "hot")))
            if page > 1:
                return {"list": [], "page": page, "pagecount": page,
                        "limit": 0, "total": 0}
            folders = [{"vod_id": "actor@" + v, "vod_name": n,
                        "vod_pic": "", "vod_remarks": "女优",
                        "vod_tag": "folder"} for n, v in opts]
            return {"list": folders, "page": 1, "pagecount": 1,
                    "limit": len(folders), "total": len(folders)}
        if tid == "tag_zone":
            tag = pick("tag", tuple(v for _, v in self._TAG_OPTS))
            if not tag:
                return self.categoryContent("latest", page, filter, {})
            # 网页 tags 参数按分组: c1主题 c2角色 c3服装 c4体型 c5行为
            # c6玩法 c7类型。_TAG_OPTS 沿 AVDB 分组顺序排列, 按区间取参数名;
            # 锚点已核实: 美少女 c2=5、LTX破解 c7=390。全用 c7 会让
            # 类型组以外的题材查错分组 (空/不对)。
            idx = [v for _, v in self._TAG_OPTS].index(tag)
            for end, param in ((60, "c1"), (113, "c2"), (152, "c3"),
                               (172, "c4"), (212, "c5"), (249, "c6"),
                               (len(self._TAG_OPTS), "c7")):
                if idx < end:
                    params[param] = tag
                    break
            vst = pick("vst", ("1", "2"))
            if vst:
                params["vst"] = vst
            params["page"] = str(page)
            return self._list_page(self._host + "/tags?" +
                                   urllib.parse.urlencode(params), page)
        if tid == "latest":
            zone = pick("type", ("censored", "uncensored", "western", "fc2"))
            if zone:
                return self.categoryContent(zone, page, filter,
                                            {"vft": ext.get("vft", ""),
                                             "vst": ext.get("vst", "")})
        path = dict((t, p) for t, _, p in self._CATS).get(tid)
        if path is None:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        if tid in ("actors", "series_list", "makers_list", "tags_list"):
            kind = {"actors": "actor", "series_list": "series",
                    "makers_list": "maker", "tags_list": "tag"}[tid]
            zone = pick("zone", ("censored", "uncensored", "western"))
            url = self._host + path + ("/" + zone if zone and tid != "tags_list" else "")
            url += "?page=" + str(page)
            return self._folder_page(url, page, kind,
                                     nsort=pick("nsort", ("name", "count")))
        if tid.startswith("rank_"):
            if tid != "rank_fanza":
                params["p"] = pick("period", ("daily", "weekly", "monthly"), "daily")
            cnsub = pick("cnsub", ("1", "0"))
            base, _, query = path.partition("?")
            for k, v in urllib.parse.parse_qsl(query):
                params[k] = v
            params["page"] = str(page)
            return self._list_page(self._host + base + "?" +
                                   urllib.parse.urlencode(params), page, cnsub=cnsub)
        elif tid == "hot":
            params["p"] = pick("period", ("daily", "weekly", "monthly"), "daily")
            cnsub = pick("cnsub", ("1", "0"))
            # 热播榜网页无分页参数, 只取第一页
            result = self._list_page(
                self._host + path + "?" + urllib.parse.urlencode(params),
                page, cnsub=cnsub, rank_kind="hot")
            result["pagecount"] = 1
            return result
        elif tid == "top250":
            year = pick("year", tuple(str(y) for y in range(2008, 2100)))
            zone = pick("zone", ("0", "1", "2", "3"))
            if year:
                params["t"] = "y" + year
            elif zone:
                params["t"] = zone
            cnsub = pick("cnsub", ("1", "0"))
        else:
            vft = pick("vft", ("1", "2", "3"))
            vst = pick("vst", ("1", "2"))
            if tid == "latest" and not vst:
                vst = "1"  # 最新默认按发布日期
            if vft:
                params["vft"] = vft
            if vst:
                params["vst"] = vst
        if tid in ("lists", "favlists"):
            page_html, _ = self._get_text(self._host + path, auth=True)
            folders = [{"vod_id": "list@" + lid, "vod_name": name,
                        "vod_pic": "", "vod_remarks": "清单",
                        "vod_tag": "folder"}
                       for lid, name, _c in
                       self._parse_user_lists_page(page_html)]
            return {"list": folders, "page": page, "pagecount": 1, "limit": len(folders), "total": len(folders)}
        if "?" in path:
            path, _, query = path.partition("?")
            for k, v in urllib.parse.parse_qsl(query):
                params.setdefault(k, v)
        params["page"] = str(page)
        return self._list_page(
            self._host + path + "?" + urllib.parse.urlencode(params),
            page, cnsub=cnsub,
            rank_kind="top250" if tid == "top250" else "")

    # 搜索分类 (网页 /search?f=, RSSHub/EmbySkin 实证): all 全部影片,
    # actor 演員, maker 片商, director 導演, series 系列, code 番號,
    # playable 可播放, single 單體, download 可下載, cnsub 字幕, preview 預覽圖。
    # 排序 sb: 0 相关度, 1 发布时间; 评分网页无参数, 本地按当前页评分重排并标明。
    _SEARCH_F = [("all", "影片"), ("actor", "演员"), ("maker", "片商"),
                 ("director", "导演"), ("series", "系列"), ("code", "番号"),
                 ("playable", "可播放"), ("single", "单体"),
                 ("download", "可下载"), ("cnsub", "含字幕"), ("preview", "预览图")]
    _SEARCH_PREFIX = {"影片": "all", "全部": "all", "演员": "actor", "女优": "actor",
                      "片商": "maker", "厂商": "maker", "导演": "director",
                      "系列": "series", "番号": "code", "可播放": "playable",
                      "单体": "single", "可下载": "download", "字幕": "cnsub"}

    def _parse_entities(self, page_html, kind):
        plural = {"actor": "actors", "maker": "makers",
                  "director": "directors", "series": "series"}[kind]
        label = {"actor": "演员", "maker": "片商",
                 "director": "导演", "series": "系列"}[kind]
        out, seen = [], set()
        for m in re.finditer(r'href="/%s/([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>' % plural,
                             page_html or "", re.S):
            slug, chunk = m.group(1), m.group(2)
            if slug in self._ZONE_SLUGS or slug in seen:
                continue
            name = _clean(chunk)
            if not name:
                continue
            seen.add(slug)
            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            out.append({"vod_id": kind + "@" + slug, "vod_name": name,
                        "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
                        "vod_remarks": label, "vod_tag": "folder"})
        return out

    def _search_page(self, f, sb, keyword, page):
        f = f if f in dict(self._SEARCH_F) else "all"
        sb = sb if sb in ("0", "1", "rating") else "0"
        params = {"q": keyword, "f": f, "page": str(page)}
        if sb in ("0", "1"):
            params["sb"] = sb
        url = self._host + "/search?" + urllib.parse.urlencode(params)
        page_html, _ = self._get_text(url)
        if f in ("actor", "maker", "director", "series"):
            items = self._parse_entities(page_html, f) or self._parse_list(page_html)
        else:
            items = self._parse_list(page_html)
        if sb == "rating":
            def score(it):
                m = re.search(r"(\d+(?:\.\d+)?)\s*分", it.get("vod_remarks") or "")
                return float(m.group(1)) if m else -1
            items = sorted(items, key=score, reverse=True)
        if page == 1:
            switchers = []
            for fv, label in self._SEARCH_F:
                if fv != f:
                    switchers.append({
                        "vod_id": "search@%s:%s:%s" % (fv, sb, urllib.parse.quote(keyword)),
                        "vod_name": "🔎 按%s搜「%s」" % (label, keyword),
                        "vod_pic": "", "vod_remarks": "搜索分类", "vod_tag": "folder"})
            for sv, label in (("0", "相关度"), ("1", "发布时间"), ("rating", "评分(当前页)")):
                if sv != sb:
                    switchers.append({
                        "vod_id": "search@%s:%s:%s" % (f, sv, urllib.parse.quote(keyword)),
                        "vod_name": "↕ 按%s排序「%s」" % (label, keyword),
                        "vod_pic": "", "vod_remarks": "搜索排序", "vod_tag": "folder"})
            items = switchers + items
        return {"list": items, "page": page,
                "pagecount": page + (1 if items else 0),
                "limit": len(items), "total": len(items)}

    def searchContent(self, key, quick=False, pg=1):
        keyword = str(key or "").strip()
        page = max(1, int(pg or 1))
        if not keyword:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        # 前缀语法: 演员:名 / 片商:名 / 系列:名 / 导演:名 / 番号:xx,
        # 尾缀排序: 关键词|最新 / |相关度 / |评分
        f, sb = "all", "0"
        m = re.match(r"^([^:：]{2,4})[:：]\s*(.+)$", keyword)
        if m and m.group(1) in self._SEARCH_PREFIX:
            f, keyword = self._SEARCH_PREFIX[m.group(1)], m.group(2).strip()
        m = re.match(r"^(.+?)[|｜]\s*(最新|发布时间|相关度|评分)\s*$", keyword)
        if m:
            keyword = m.group(1).strip()
            sb = {"最新": "1", "发布时间": "1", "相关度": "0", "评分": "rating"}[m.group(2)]
        return self._search_page(f, sb, keyword, page)


    @staticmethod
    def _parse_reviews(page_html):
        html_text = page_html or ""
        reviews = []
        def add(text):
            text = _clean(text)
            # 过滤「更多/加载」按钮与 VIP 提示等非正文
            if not text or len(text) < 2:
                return
            if re.fullmatch(r"(更多|加载.*|查看全部.*|短[評评]|.*(?:VIP|會員|会员).*(?:查看|解锁|解鎖|专享|專享).*)", text):
                return
            if text not in reviews:
                reviews.append(text)
        # 1) 真结构: dt.review-item (排除 more/list-more) 内的 .content p
        for cls, block in re.findall(
                r'<dt[^>]+class=["\']([^"\']*review-item[^"\']*)["\'][^>]*>(.*?)</dt>',
                html_text, re.S):
            if "more" in cls.split():
                continue
            # 正文可能多段 <p>, 全部拼上 (只取首段会截断)
            ps = re.findall(r"<p[^>]*>(.*?)</p>", block, re.S)
            if ps:
                add(" ".join(ps))
            else:
                body = re.search(r'class=["\'][^"\']*\bcontent\b[^"\']*["\'][^>]*>(.*?)</div>',
                                 block, re.S)
                if body:
                    add(body.group(1))
        if reviews:
            return reviews
        # 1b) 评论子页 /v/<id>/reviews/<hotly|lastest>: div.review-item[id^=review-item-]
        #     > div.content (无 <p>, RPbro/javdbapi fixture 实证)
        for block in re.findall(
                r'<div[^>]+class=["\'][^"\']*review-item[^"\']*["\'][^>]+id=["\']review-item-[^"\']*["\'][^>]*>(.*?)</div>\s*</div>',
                html_text, re.S):
            body = re.search(r'class=["\'][^"\']*\bcontent\b[^"\']*["\'][^>]*>(.*?)</div>',
                             block, re.S)
            if body:
                add(body.group(1))
        if not reviews:
            # 上面嵌套 div 正则对不上时, 直接抓 review-item 后的 .content
            for body in re.findall(
                    r'id=["\']review-item-[^"\']*["\'][\s\S]{0,2000}?class=["\'][^"\']*\bcontent\b[^"\']*["\'][^>]*>(.*?)</div>',
                    html_text):
                add(body)
        if reviews:
            return reviews
        # 2) 容器内所有 .content p (review-items/movie-review-list/review-list)
        for pat in (r'class=["\'][^"\']*review-items[^"\']*["\'][^>]*>(.*?)</dl>',
                    r'class=["\'][^"\']*(?:movie-review-list|review-list)[^"\']*["\'][^>]*>(.*?)</(?:dl|div|ul)>'):
            for container in re.findall(pat, html_text, re.S):
                for r in re.findall(r'class=["\'][^"\']*\bcontent\b[^"\']*["\'][^>]*>\s*<p[^>]*>(.*?)</p>',
                                    container, re.S):
                    add(r)
            if reviews:
                return reviews
        # 3) 旧兜底 class
        for pat in (r'class=["\'][^"\']*review-content[^"\']*["\'][^>]*>(.*?)</div>',
                    r'class=["\'][^"\']*review-body[^"\']*["\'][^>]*>(.*?)</div>',
                    r'class=["\'][^"\']*comment-content[^"\']*["\'][^>]*>(.*?)</div>',
                    r'class=["\'][^"\']*media-content[^"\']*["\'][^>]*>\s*<div class=["\']content["\'][^>]*>\s*<p[^>]*>(.*?)</p>'):
            for r in re.findall(pat, html_text, re.S):
                add(r)
            if reviews:
                break
        return reviews

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        if vid.startswith(("list@", "actor@", "series@", "maker@", "tag@", "director@", "search@")):
            return self.categoryContent(vid, 1, False, {})
        if not re.fullmatch(r"[A-Za-z0-9]{1,32}", vid):
            return {"list": []}
        page_html, _ = self._get_text(self._host + "/v/" + vid, auth=True)
        if not page_html:
            return {"list": []}
        title_m = re.search(r'<h2 class="title[^"]*"[^>]*>(.*?)</h2>', page_html, re.S)
        title = _clean(title_m.group(1)) if title_m else vid
        code_m = re.search(r"<strong>(.*?)</strong>", title_m.group(1) if title_m else "", re.S)
        code = _clean(code_m.group(1)) if code_m else ""
        if not code:
            cm = re.search(r"番[號号][^<]*</strong>\s*<span[^>]*>([^<]+)</span>", page_html)
            code = _clean(cm.group(1)) if cm else ""
        pic_m = re.search(r'class="video-cover"[^>]+src="([^"]+)"', page_html) or \
            re.search(r'property="og:image"[^>]+content="([^"]+)"', page_html)
        # 信息面板: <strong>标签:</strong> <span class="value">...</span> / 链接列
        info = {}
        for lm in re.finditer(r"<strong>([^<]{1,12})[:：]</strong>\s*<span[^>]*>(.*?)</span>",
                              page_html, re.S):
            info[_clean(lm.group(1))] = lm.group(2)
        def field(*names):
            for n in names:
                if n in info:
                    return _clean(info[n])
            return ""
        def entity_links(plural):
            out, seen = [], set()
            for slug, chunk in re.findall(
                    r'href="/%s/([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>' % plural,
                    page_html, re.S):
                name = _clean(chunk)
                if slug in self._ZONE_SLUGS or slug in seen or not name:
                    continue
                seen.add(slug); out.append((slug, name))
            return out
        actor_links = entity_links("actors")
        director_links = entity_links("directors")
        maker_links = entity_links("makers")
        series_links = entity_links("series")
        actors = [n for _, n in actor_links]
        tag_links = []
        for q, chunk in re.findall(r'href="/tags\?([^"]*)"[^>]*>(.*?)</a>',
                                   page_html, re.S):
            name = _clean(chunk)
            if name and (q, name) not in tag_links:
                tag_links.append((q, name))
        tags = [n for _, n in tag_links]
        # 存入清单弹窗里的现有清单 (id+名+是否已勾选), 收藏同步线用
        user_lists, lists_verified = self._all_user_lists_state(page_html)
        magnet_items = self._parse_magnets(page_html)
        magnets = len(magnet_items)
        magnet_login = (not magnet_items and "magnets-content" in page_html
                        and bool(re.search(r"请先登录|請先登入", page_html)))
        # 短评: 网页真结构 (EmbySkin F12 实证) dl.review-items >
        # dt.review-item > div.review-title + div.content > p;
        # 旧版只认 review-content 等不存在的 class, 故一直抓不到。
        reviews = self._parse_reviews(page_html)
        if not reviews:
            # 详情 HTML 不内嵌评论 (ji debug 实证 review-items:无)。
            # 网页评论子页只实证了 /v/<id>/reviews/lastest (站方拼写,
            # RPbro/javdbapi + 老司机源码); hotly 是 App API 的
            # /v1/reviews/hotly, 网页 /v/<id>/reviews/hotly 未实证。
            # ji 要热门: 先试 hotly, 一条都拿不到再退 lastest,
            # 保证至少有评论, 不再整页为空。App API 已 UpgradeRequired。
            try:
                for route in ("hotly", "lastest"):
                    for pg in (1, 2):
                        sub_html, _ = self._get_text(
                            self._host + "/v/" + vid + "/reviews/" + route +
                            ("?page=" + str(pg) if pg > 1 else ""))
                        got = self._parse_reviews(sub_html or "")
                        before = len(reviews)
                        for r in got:
                            if r not in reviews:
                                reviews.append(r)
                        if len(reviews) == before or len(reviews) >= 30:
                            break
                    if reviews:
                        break
            except Exception:
                pass
        reviews = reviews[:30]
        maker = field("片商", "メーカー")
        series = field("系列")
        head_bits = [b for b in [title,
                                 ("片商: " + maker) if maker else "",
                                 ("系列: " + series) if series else "",
                                 ("磁力 " + str(magnets)) if magnets else
                                 ("磁力需登录" if magnet_login else ""),
                                 field("評分", "评分")] if b]
        content = " · ".join(head_bits)
        if reviews:
            clean = [re.sub(r"magnet:\?\S+", "[磁力已隐藏]", r) for r in reviews]
            content += "\n短评:\n" + "\n".join(
                "%d. %s" % (i + 1, r) for i, r in enumerate(clean))
        if magnet_items:
            content += "\n磁力网盘: 点选集后等约10秒看弹窗进度; 未下完再点同一集续查; 容量不足会明确提示。"
        content += ("\n收藏同步: 切到「收藏同步」线点选集即推送到 JavDB 账号"
                    "(想看/看过/收藏演员/系列/片商/导演/存入清单), 结果看弹窗提示; "
                    "登录走映匣按站 Cookie (javdb.com) 优先, ext cookie 次之。"
                    "演员/导演名可点开其作品列表, 片商/系列/类别胶囊可点开对应列表。")
        content_bits = [content]
        sources = self._play_sources()
        lines = self._expanded_lines(sources, code)
        if magnet_items:
            eps = []
            for it in magnet_items[:12]:
                tag = "LTX " if it["ltx"] else ("UC " if it["uc"] else "")
                label = (tag + (it["size"] + " " if it["size"] else "") +
                         (it["name"] or code or "磁力"))[:60]
                label = label.replace("$", " ").replace("#", " ")
                eps.append("%s$%s|javdb_size=%d" % (label, it["uri"], int(it["size_bytes"] or 0)))
            lines = lines + [("磁力网盘", "#".join(eps))]
        # 收藏同步线: 点集即写账号 (playerContent sync:), 结果 msg 弹窗
        sync_eps = ["加入想看$sync:want:" + vid,
                    "标记看过$sync:watched:" + vid]
        for slug, name in actor_links[:8]:
            sync_eps.append(("收藏演员 " + name.replace("$", " ").replace("#", " "))
                            + "$sync:actor:" + slug + ":" + vid)
        for kind, label, links in (("series", "收藏系列", series_links),
                                   ("maker", "收藏片商", maker_links),
                                   ("director", "收藏导演", director_links)):
            for slug, name in links[:4]:
                sync_eps.append((label + " " + name.replace("$", " ").replace("#", " "))
                                + "$sync:" + kind + ":" + slug + ":" + vid)
        for lid, lname, checked in user_lists[:20]:
            sync_eps.append((("已在清单「" if checked else "存入已有清单「") +
                             lname.replace("$", " ").replace("#", " ") + "」")
                            + "$sync:list:" + vid + ":" + lid)
        # 可建多个清单: 预设名 + 按系列/演员自动命名 (映匣无文字输入)。
        # 已有同名清单不再给「新建」集 (ji 2026-12-24: 同名新建会报错),
        # 只留上面「存入已有清单「X」」; 比对归一化 (标签常带计数/空格,
        # 精确比对会漏判 -> 点新建撞名)。按全部清单判, 不只前 20 个。
        existing_norm = {self._norm_list_name(n) for _i, n, _c in user_lists}
        new_names = ["映匣收藏", "映匣收藏2", "映匣收藏3"]
        for _slug, nm in series_links[:1] + actor_links[:1]:
            nm = nm.replace("$", " ").replace("#", " ").strip()[:40]
            if nm and nm not in new_names:
                new_names.append(nm)
        if lists_verified:
            # 验到登录态/清单页且同名真不存在, 才给新建集
            for nm in new_names:
                if self._norm_list_name(nm) in existing_norm:
                    continue
                sync_eps.append(("新建清单「" + nm + "」并存入$sync:newlist:" + vid
                                 + ":" + urllib.parse.quote(nm, safe="")))
        else:
            # 枚举没验到: 不冒充不存在给新建 (已有清单会被误判),
            # 给可见未确认集, 点它重枚举并弹窗说明。
            sync_eps.append("⚠清单未确认(登录态未验到,点此重查)$sync:checklists:" + vid)
        lines = lines + [("收藏同步", "#".join(sync_eps))]
        def credit(kind, links, fallback=""):
            parts = []
            for slug, name in links:
                parts.append('[a=cr:{"id":"%s@%s","name":"%s"}/]%s[/a]'
                             % (kind, slug, name.replace('"', ""), name))
            return ", ".join(parts) or fallback
        tag_ids = []
        for kind, links in (("maker", maker_links), ("series", series_links)):
            for slug, name in links:
                if ":" not in name and "," not in name:
                    tag_ids.append("%s:%s@%s" % (name, kind, slug))
        for q, name in tag_links:
            if ":" not in name and "," not in name:
                tag_ids.append("%s:tag@%s" % (name, q))
        class_names = list(dict.fromkeys(
            [n for _, n in maker_links] + [n for _, n in series_links] + tags))
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": _html.unescape(pic_m.group(1)) if pic_m else "",
            "vod_remarks": code,
            "vod_year": field("日期")[:4],
            "vod_area": "",
            "vod_actor": credit("actor", actor_links),
            "vod_director": credit("director", director_links, field("導演", "导演")),
            "vod_class": ", ".join(class_names),
            "vod_tag_ids": ",".join(tag_ids),
            "vod_content": content_bits[0],
            "vod_play_from": "$$$".join(name for name, _ in lines),
            "vod_play_url": "$$$".join(ep for _, ep in lines),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").rsplit("$", 1)[-1].strip()
        if raw.startswith("dyn:"):
            parts = raw.split(":")
            if len(parts) >= 3:
                idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
                ep_idx = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else None
                return self._play_dynamic(parts[1], parts[2], idx, ep_idx)
        if raw.startswith("sync:"):
            return self._sync_action(raw[5:])
        if raw.lower().startswith(("magnet:", "ed2k:")):
            size = 0
            if "|javdb_size=" in raw:
                raw, _, tail = raw.partition("|javdb_size=")
                size = int(tail) if tail.strip().isdigit() else 0
            return self._play_magnet(raw, size)
        return {"parse": 0, "url": "", "header": {}, "msg": "无播放线"}

    # ---------- 收藏同步 (写 ji 账号, 按站 cookie 优先/ext 次之) ----------
    # 接口实证 (EmbySkin 源码): 演员收藏 POST /actors/<slug>/collect,
    # 想看 POST /v/<id>/reviews/want_to_watch, 看过 POST /v/<id>/reviews
    # video_review[status]=watched; 均带 authenticity_token + X-CSRF-Token。
    # 存入清单/新建清单走详情页原生弹窗表单发现 (action/隐藏字段/复选框
    # 从 HTML 解析, 不猜端点); 表单不存在就可见报错, 不假成功。
    @staticmethod
    def _csrf(page_html):
        m = re.search(r'name=["\']csrf-token["\'][^>]+content=["\']([^"\']+)', page_html or "") or \
            re.search(r'content=["\']([^"\']+)["\'][^>]+name=["\']csrf-token', page_html or "") or \
            re.search(r'name=["\']authenticity_token["\'][^>]+value=["\']([^"\']+)', page_html or "")
        return _html.unescape(m.group(1)) if m else ""

    @staticmethod
    def _norm_list_name(name):
        """清单名归一化比对: 去首尾/内部空白、尾部计数 (3)/(3 部),
        全半角括号统一, 大小写不敏感。详情标签常带计数, 精确比对
        会把已有清单误判不存在 -> 新建撞名报错 (ji 2026-12-24)。"""
        s = _html.unescape(str(name or "")).strip()
        s = re.sub(r"[（(]\s*\d+\s*(?:部|个|項|项)?\s*[）)]\s*$", "", s)
        s = re.sub(r"\s+", "", s)
        return s.casefold()

    @staticmethod
    def _find_list(lists, list_name):
        want = Spider._norm_list_name(list_name)
        for lid, name, _c in lists or []:
            if Spider._norm_list_name(name) == want:
                return lid
        return ""

    @staticmethod
    def _attr(tag, name):
        m = re.search(r'\b%s=["\']([^"\']*)' % re.escape(name), tag or "", re.I)
        return _html.unescape(m.group(1)) if m else ""

    @staticmethod
    def _checkbox_list_id(tag):
        for attr in ("data-list-id", "data-id", "data-list_id"):
            v = Spider._attr(tag, attr)
            if v:
                return v
        m = re.search(r'list[_-]([A-Za-z0-9_-]+)', Spider._attr(tag, "id"), re.I)
        if m:
            return m.group(1)
        m = re.search(r'\[([A-Za-z0-9_-]+)\]', Spider._attr(tag, "name"))
        if m and m.group(1) not in ("ids", "list_ids", "list_id"):
            return m.group(1)
        v = Spider._attr(tag, "value")
        return v if v and v not in ("on", "1", "0", "true", "false") else ""

    @staticmethod
    def _parse_modal_lists(page_html):
        """#modal-save-list 弹窗复选框 -> [(id, 名, 已勾选)]。
        弹窗可能不在 form 里, id 位置多变 (EmbySkin extractListIdFromCheckbox
        实证的几种), 名在包裹 label / label[for] / 紧随文本里。"""
        h = page_html or ""
        m = re.search(r'id=["\']modal-save-list["\']', h)
        scope = h[m.start():m.start() + 60000] if m else h
        labels_for = {}
        for lm in re.finditer(r'<label[^>]*\bfor=["\']([^"\']+)["\'][^>]*>(.*?)</label>',
                              scope, re.S | re.I):
            labels_for[lm.group(1)] = _clean(re.sub(r'<input[^>]*>', '', lm.group(2)))
        out, seen = [], set()
        for im in re.finditer(r'<input[^>]+type=["\']checkbox["\'][^>]*>', scope, re.I):
            tag = im.group(0)
            lid = Spider._checkbox_list_id(tag)
            if not lid or lid in seen:
                continue
            if not m and "list" not in (Spider._attr(tag, "name") + tag).lower():
                continue
            seen.add(lid)
            name = labels_for.get(Spider._attr(tag, "id"), "")
            if not name:
                tail = scope[im.end():im.end() + 400]
                lm = re.match(r'\s*(?:<[^>]+>\s*)*([^<]{1,60})', tail)
                name = _clean(lm.group(1)) if lm else ""
            if not name:
                head = scope[max(0, im.start() - 400):im.start()]
                lm = re.search(r'<label[^>]*>(?:(?!</label>).)*$', head, re.S | re.I)
                name = _clean(re.sub(r'<[^>]+>', ' ', lm.group(0))) if lm else ""
            out.append((lid, name or lid, bool(re.search(r'\bchecked\b', tag))))
        return out

    @staticmethod
    def _parse_user_lists_page(page_html):
        """/users/lists 索引页 -> [(id, 名, False)]; 链接 list_detail?id=
        或 /lists/<id> (含 &amp; 转义), 名取链接文本、空则 title/
        aria-label, 排除 remove/edit/favorite 动作链接与动作词。"""
        out, seen = [], set()
        for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', page_html or "",
                             re.S | re.I):
            attrs, chunk = m.group(1), m.group(2)
            href = _html.unescape(Spider._attr("<a" + attrs + ">", "href"))
            lm = re.search(r'(?:list_detail\?[^"\']*?\bid=|/lists/)'
                           r'([A-Za-z0-9_-]+)', href)
            if not lm:
                continue
            lid = lm.group(1)
            if lid in seen or re.search(
                    r'remove_list|edit_list|favorite_lists|/edit\b|/remove\b',
                    href):
                continue
            name = _clean(chunk)
            if not name:
                tag = "<a" + attrs + ">"
                name = _clean(Spider._attr(tag, "title")
                              or Spider._attr(tag, "aria-label"))
            name = re.sub(r'[\s·]*[（(]\d+\s*(?:部|个|項|项)?[）)]\s*$',
                          '', name).strip()
            if not name or name in ("编辑", "編輯", "删除", "刪除",
                                    "移除", "收藏", "取消收藏"):
                continue
            seen.add(lid)
            out.append((lid, name, False))
        return out

    def _fetch_user_lists_state(self):
        """枚举 /users/lists; 回 (lists, verified)。不拿 ext 是否为空
        当门: 宿主按站注入优先、ext 次之 (见 _get_text auth)。
        verified = 验到登录态的清单页 (有清单/登出/清单页标记且非
        登录墙/CF/空), 此时枚举为空才算真没有清单。"""
        out, seen, verified = [], set(), False
        for page in range(1, 6):
            try:
                page_html, _ = self._get_text(
                    self._host + "/users/lists" +
                    (("?page=" + str(page)) if page > 1 else ""),
                    auth=True)
            except Exception:
                break
            h = page_html or ""
            if not h or self._cf_blocked_text(h) or self._login_wall_text(h):
                break
            got = self._parse_user_lists_page(h)
            if got or self._logged_in_text(h) or re.search(
                    r"我的清单|我的清單|建立清单|建立清單|新建清单|新建清單", h):
                verified = True
            new = [x for x in got if x[0] not in seen]
            for x in new:
                seen.add(x[0]); out.append(x)
            has_next = bool(re.search(
                r'pagination-next|rel=["\']next|下一页|下一頁', h))
            if not new or not (has_next or len(got) >= 20):
                break
        return out, verified

    def _fetch_user_lists(self):
        return self._fetch_user_lists_state()[0]

    @staticmethod
    def _merge_lists(*groups):
        """按 id 合并, 同名 (归一化) 不同 id 也合并 (弹窗 id 与清单页
        id 形状可能不同, 同一清单不能出两集/误判不存在); 先到者
        id 优先 (表单/弹窗 id 是 save 接口要的), checked 取或。"""
        out, by_id, by_name = [], {}, {}
        for group in groups:
            for lid, name, checked in group or []:
                norm = Spider._norm_list_name(name) if name and name != lid else ""
                i = by_id.get(lid)
                if i is None and norm:
                    i = by_name.get(norm)
                if i is not None:
                    old_id, old_name, old_checked = out[i]
                    keep_name = name if (name and name != lid) else old_name
                    out[i] = (old_id, keep_name,
                              bool(checked or old_checked))
                    by_id[lid] = i
                    if norm:
                        by_name[norm] = i
                else:
                    by_id[lid] = len(out)
                    if norm:
                        by_name[norm] = len(out)
                    out.append((lid, name, bool(checked)))
        return out

    def _all_user_lists_state(self, page_html):
        """详情弹窗/表单 + /users/lists 合并; 回 (lists, verified)。
        弹窗/表单/save 接口在详情页出现即验到登录态; 否则看清单页。"""
        form_lists = self._parse_save_list_form(page_html)[1]
        modal_lists = self._parse_modal_lists(page_html)
        fetched, verified = self._fetch_user_lists_state()
        lists = self._merge_lists(form_lists, modal_lists, fetched)
        if lists or verified or re.search(
                r"modal-save-list|save_video_to_list", page_html or ""):
            verified = True
        return lists, verified

    def _all_user_lists(self, page_html):
        return self._all_user_lists_state(page_html)[0]

    @staticmethod
    def _discover_save_list_url(page_html):
        """详情/弹窗里发现 save_video_to_list 地址 (data-*-url-value/href/
        action 等属性值), 不猜路径; 无发现回 ''。"""
        for v in re.findall(r'["\']([^"\']*save_video_to_list[^"\']*)["\']',
                            page_html or ""):
            v = _html.unescape(v).strip()
            if v and " " not in v:
                return v
        return ""

    @staticmethod
    def _parse_save_list_form(page_html):
        """回 (form dict|None, [(list_id, 名, 已勾选)]); form 含 action/隐藏字段/复选框名。"""
        lists = []
        for fm in re.finditer(r'<form[^>]+action=["\']([^"\']*)["\'][^>]*>(.*?)</form>',
                              page_html or "", re.S | re.I):
            action, body = _html.unescape(fm.group(1)), fm.group(2)
            boxes = []
            for im in re.finditer(r'<input[^>]+type=["\']checkbox["\'][^>]*>', body, re.I):
                tag = im.group(0)
                nm = re.search(r'name=["\']([^"\']+)', tag)
                vm = re.search(r'value=["\']([^"\']+)', tag)
                if nm and vm and "list" in nm.group(1):
                    boxes.append((nm.group(1), _html.unescape(vm.group(1)),
                                  bool(re.search(r'\bchecked\b', tag))))
            if not boxes:
                continue
            hidden = []
            for im in re.finditer(r'<input[^>]+type=["\']hidden["\'][^>]*>', body, re.I):
                nm = re.search(r'name=["\']([^"\']+)', im.group(0))
                vm = re.search(r'value=["\']([^"\']*)', im.group(0))
                if nm:
                    hidden.append((nm.group(1), _html.unescape(vm.group(1)) if vm else ""))
            labels = {}
            for lm in re.finditer(r'<label[^>]*>(.*?)</label>', body, re.S):
                chunk = lm.group(1)
                vm = re.search(r'value=["\']([^"\']+)', chunk)
                name = _clean(re.sub(r'<input[^>]*>', '', chunk))
                if vm and name:
                    labels[_html.unescape(vm.group(1))] = name
            for _n, val, checked in boxes:
                lists.append((val, labels.get(val, val), checked))
            return {"action": action, "hidden": hidden,
                    "box_name": boxes[0][0], "boxes": boxes}, lists
        return None, lists

    @staticmethod
    def _parse_new_list_form(page_html):
        for fm in re.finditer(r'<form[^>]+action=["\']([^"\']*)["\'][^>]*>(.*?)</form>',
                              page_html or "", re.S | re.I):
            action, body = _html.unescape(fm.group(1)), fm.group(2)
            if "list" not in action:
                continue
            tm = re.search(r'<input[^>]+type=["\']text["\'][^>]*name=["\']([^"\']+)', body, re.I) or \
                re.search(r'<input[^>]+name=["\']([^"\']*(?:name|title)[^"\']*)["\'][^>]*>', body, re.I)
            if not tm:
                continue
            hidden = []
            for im in re.finditer(r'<input[^>]+type=["\']hidden["\'][^>]*>', body, re.I):
                nm = re.search(r'name=["\']([^"\']+)', im.group(0))
                vm = re.search(r'value=["\']([^"\']*)', im.group(0))
                if nm:
                    hidden.append((nm.group(1), _html.unescape(vm.group(1)) if vm else ""))
            return {"action": action, "hidden": hidden, "name_field": tm.group(1)}
        return None

    @staticmethod
    def _parse_collect_action(page_html, plural, slug):
        """实体页收藏按钮发现: 回 ('collect'|'uncollect', path) 或 (None, '')。
        系列/片商/导演收藏端点无公开源码实证, 不猜 /<plural>/<slug>/collect:
        只认实体页 HTML 里真实出现的 collect/uncollect 链接或表单 action
        (演员页实证结构 <a id=button-collect-actor href=/actors/<slug>/collect>)。"""
        pat = r'["\'](/(?:%s)/%s/(uncollect|collect))["\']' % (
            re.escape(plural), re.escape(slug))
        found = {}
        for path, action in re.findall(pat, page_html or ""):
            found.setdefault(action, path)
        if "collect" in found:
            return "collect", found["collect"]
        if "uncollect" in found:
            return "uncollect", found["uncollect"]
        return None, ""

    def _post(self, url, headers, post_type, data, pairs=None):
        """POST: 先宿主 cookie:True 无显式 Cookie 头 (按站注入优先),
        明确未登录/CF/无响应且 ext 有 cookie 时才带 ext 重试一次
        (想看/看过/收藏/存入均幂等, 新建撞名有同名回收), 最后
        requests 带 ext。回 (code, text)。"""
        ext = self._ext_cookie()
        attempts = ["", ext] if ext else [""]
        last = None
        for ck in attempts:
            hdrs = dict(headers)
            if ck:
                hdrs["Cookie"] = ck
            got = self._host_req(url, {"headers": hdrs, "cookie": True,
                                       "timeout": 30000, "method": "post",
                                       "postType": post_type, "data": data})
            if got is None:
                break
            last = got
            code, text = got
            auth_fail = (code in (0, 401, 403)
                         or self._login_wall_text(text)
                         or self._cf_blocked_text(text)
                         or bool(re.search(r"sign_in", text or "")))
            if not auth_fail or not ext or ck == ext:
                return got
        if last is not None and last[0] != 0:
            return last
        # 宿主不可用/无响应: requests 只能带 ext cookie
        hdrs = dict(headers)
        if ext:
            hdrs["Cookie"] = ext
        try:
            import requests
            if pairs is not None:
                r = requests.post(url, headers=hdrs, data=pairs, timeout=20,
                                  allow_redirects=False)
            else:
                r = requests.post(url, headers=hdrs, json=data, timeout=20,
                                  allow_redirects=False)
            return r.status_code, r.text or ""
        except Exception as e:
            return last if last is not None else (0, str(e))

    def _post_form(self, url, pairs, referer):
        """POST 表单 (pairs 可重复键)。回 (code, text)。"""
        headers = {"User-Agent": UA, "Referer": referer, "Origin": self._host,
                   "X-Requested-With": "XMLHttpRequest",
                   "Accept": "*/*;q=0.5, text/javascript, application/javascript",
                   "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        csrf = dict(pairs).get("authenticity_token", "")
        if csrf:
            headers["X-CSRF-Token"] = csrf
        keys = [k for k, _ in pairs]
        if len(set(keys)) != len(keys):
            # 重复键宿主 dict data 装不下, 直接 requests (带 ext);
            # 按站 cookie 出不了宿主, 这条路只剩 ext, 明说在案。
            hdrs = dict(headers)
            if self._ext_cookie():
                hdrs["Cookie"] = self._ext_cookie()
            try:
                import requests
                r = requests.post(url, headers=hdrs, data=pairs, timeout=20,
                                  allow_redirects=False)
                return r.status_code, r.text or ""
            except Exception as e:
                return 0, str(e)
        return self._post(url, headers, "form",
                          {k: str(v) for k, v in pairs}, pairs=pairs)

    def _post_json(self, url, obj, referer, csrf):
        headers = {"User-Agent": UA, "Referer": referer, "Origin": self._host,
                   "X-Requested-With": "XMLHttpRequest",
                   "Accept": "application/json, text/javascript, */*; q=0.01",
                   "Content-Type": "application/json; charset=UTF-8"}
        if csrf:
            headers["X-CSRF-Token"] = csrf
        return self._post(url, headers, "json", obj)

    def _save_to_list(self, vid, target, page_html, csrf, detail_url,
                      form, lists, via_existing):
        """存入已有清单: 先弹窗发现的 save_video_to_list JSON 接口
        (body 形状 EmbySkin 实证), 无发现回落旧表单; 都没有可见报错。"""
        name = next((n for lid, n, _c in lists if lid == target), target)
        ok = ("已存入已有清单「%s」" % name) if via_existing else \
            ("已存入清单「%s」" % name)
        save_url = self._discover_save_list_url(page_html)
        if save_url:
            if save_url.startswith("/"):
                save_url = self._host + save_url
            code, text = self._post_json(
                save_url, {"video_id": vid, "checked": True, "list_id": target},
                detail_url, csrf)
            return self._sync_result(code, text, ok)
        if form:
            pairs = list(form["hidden"])
            if not dict(pairs).get("authenticity_token"):
                pairs.append(("authenticity_token", csrf))
            for _n, val, checked in form["boxes"]:
                if checked or val == target:
                    pairs.append((form["box_name"], val))
            action = form["action"]
            if action.startswith("/"):
                action = self._host + action
            code, text = self._post_form(action, pairs, detail_url)
            return self._sync_result(code, text, ok)
        return {"parse": 0, "url": "", "header": {},
                "msg": ("存入清单失败: 详情页没找到存入清单接口/表单 "
                        "(弹窗结构可能又变了), 没有提交, 截图回来")}

    def _sync_result(self, code, text, ok_msg):
        if code in (200, 201, 204, 302, 303) and not re.search(
                r"sign_in|請先登入|请先登录", text or ""):
            return {"parse": 0, "url": "", "header": {}, "msg": "✅ " + ok_msg}
        if code in (401, 403) or re.search(r"sign_in|請先登入|请先登录", text or ""):
            msg = ("同步失败: 登录态失效, 检查映匣按站 Cookie (javdb.com) "
                   "是否过期, 或 ext cookie, 更新后重试")
        else:
            msg = "同步失败: JavDB 回 HTTP %s, 稍后重试这一集" % code
        return {"parse": 0, "url": "", "header": {}, "msg": msg}

    def _sync_action(self, spec):
        parts = spec.split(":")
        kind = parts[0] if parts else ""
        # 不拿 ext 是否为空当门: 按站 cookie 由宿主注入、脚本看不见,
        # 直接走宿主请求验登录态, ext 只作次选 (见 _get_text/_post)。
        vid = parts[1] if kind in ("want", "watched", "list", "newlist",
                                   "checklists") and len(parts) > 1 else \
            (parts[2] if kind in ("actor", "series", "maker", "director")
             and len(parts) > 2 else "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", vid or ""):
            return {"parse": 0, "url": "", "header": {}, "msg": "同步失败: 影片 id 无效"}
        detail_url = self._host + "/v/" + vid
        page_html, _ = self._get_text(detail_url, auth=True)
        csrf = self._csrf(page_html)
        if kind == "checklists":
            lists, verified = self._all_user_lists_state(page_html)
            if lists:
                names = "、".join(n for _i, n, _c in lists[:10])
                msg = "✅ 已验到 %d 个清单: %s; 重进详情点存入已有" % (len(lists), names)
            elif verified:
                msg = "✅ 登录态已验到, 账号里还没有清单; 重进详情点新建清单"
            else:
                msg = ("⚠ 清单仍未确认: 没验到登录态 (按站 Cookie 可能过期/"
                       "域名不对, 或被盾), 没给新建集免得误判已有清单; "
                       "检查映匣按站 Cookie (javdb.com) 后重进详情")
            return {"parse": 0, "url": "", "header": {}, "msg": msg}
        if not csrf:
            return {"parse": 0, "url": "", "header": {},
                    "msg": ("同步失败: 详情页没拿到 CSRF (登录态未验到或被盾), "
                            "检查映匣按站 Cookie (javdb.com)/ext cookie 后重进详情")}
        if kind == "want":
            code, text = self._post_form(detail_url + "/reviews/want_to_watch",
                                         [("authenticity_token", csrf)], detail_url)
            return self._sync_result(code, text, "已加入想看, 账号「想看」里可见")
        if kind == "watched":
            code, text = self._post_form(
                detail_url + "/reviews",
                [("authenticity_token", csrf), ("video_review[status]", "watched"),
                 ("video_review[score]", ""), ("video_review[content]", "")], detail_url)
            return self._sync_result(code, text, "已标记看过, 账号「看过」里可见")
        if kind == "actor":
            slug = parts[1]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", slug):
                return {"parse": 0, "url": "", "header": {}, "msg": "同步失败: 演员 id 无效"}
            code, text = self._post_form(self._host + "/actors/" + slug + "/collect",
                                         [("authenticity_token", csrf)], detail_url)
            return self._sync_result(code, text, "已收藏该演员, 账号收藏演员里可见")
        if kind in ("series", "maker", "director"):
            plural = {"series": "series", "maker": "makers",
                      "director": "directors"}[kind]
            label = {"series": "系列", "maker": "片商", "director": "导演"}[kind]
            slug = parts[1]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", slug):
                return {"parse": 0, "url": "", "header": {},
                        "msg": "同步失败: %s id 无效" % label}
            entity_url = self._host + "/" + plural + "/" + slug
            entity_html, _ = self._get_text(entity_url, auth=True)
            action, path = self._parse_collect_action(entity_html, plural, slug)
            if action == "uncollect":
                return {"parse": 0, "url": "", "header": {},
                        "msg": "✅ 该%s已在账号收藏里, 不重复提交" % label}
            if action != "collect":
                return {"parse": 0, "url": "", "header": {},
                        "msg": ("收藏%s失败: %s页上没找到收藏按钮 "
                                "(JavDB 网页可能不支持收藏%s, 或未登录), "
                                "没有提交任何请求" % (label, label, label))}
            ecsrf = self._csrf(entity_html) or csrf
            code, text = self._post_form(self._host + path,
                                         [("authenticity_token", ecsrf)],
                                         entity_url)
            return self._sync_result(
                code, text, "已收藏该%s, 账号收藏%s里可见" % (label, label))
        if kind in ("list", "newlist"):
            form, form_lists = self._parse_save_list_form(page_html)
            lists, lists_verified = self._all_user_lists_state(page_html)
            target = parts[2] if kind == "list" and len(parts) > 2 else ""
            via_existing = kind == "list"
            if kind == "newlist":
                list_name = (urllib.parse.unquote(parts[2])[:40].strip()
                             if len(parts) > 2 else "") or "映匣收藏"
                # 已有同名 (弹窗+/users/lists 枚举, 归一化比对): 不新建,
                # 直接存入已有清单。详情已隐藏这类新建集, 这里兜旧详情。
                target = self._find_list(lists, list_name)
                via_existing = bool(target)
                if not target and not lists_verified:
                    # 没验到清单页就新建, 可能撞已有同名; 先明说不提交
                    return {"parse": 0, "url": "", "header": {},
                            "msg": ("新建清单未提交: 清单枚举没验到登录态, "
                                    "不能确认「%s」不存在; 检查按站 Cookie 后"
                                    "重进详情再点" % list_name)}
                if not target:
                    nf = self._parse_new_list_form(page_html)
                    if not nf:
                        return {"parse": 0, "url": "", "header": {},
                                "msg": "新建清单失败: 详情页未找到新建清单表单, 先在网页建好清单再回来存入"}
                    pairs = list(nf["hidden"]) + [(nf["name_field"], list_name)]
                    if not dict(pairs).get("authenticity_token"):
                        pairs.append(("authenticity_token", csrf))
                    action = nf["action"]
                    if action.startswith("/"):
                        action = self._host + action
                    code, text = self._post_form(action, pairs, detail_url)
                    dup = bool(re.search(
                        r"已存在|已经存在|重複|重复|名稱已被|名称已被|"
                        r"has already been taken|already exists",
                        text or "", re.I))
                    res = self._sync_result(code, text, "已新建清单「%s」" % list_name)
                    # 无论新建成功/撞名, 都重枚举 /users/lists 找 id 再存入
                    # (详情弹窗未必刷出, 旧版只重抓详情恒找不到)。
                    page_html, _ = self._get_text(detail_url, auth=True)
                    csrf = self._csrf(page_html) or csrf
                    form, form_lists = self._parse_save_list_form(page_html)
                    lists, _verified = self._all_user_lists_state(page_html)
                    target = self._find_list(lists, list_name)
                    if not target:
                        if dup or "✅" not in res["msg"]:
                            return res
                        return {"parse": 0, "url": "", "header": {},
                                "msg": "清单已建但清单页还没刷出, 重进详情点「存入已有清单「%s」」" % list_name}
                    via_existing = dup
            if not target:
                return {"parse": 0, "url": "", "header": {},
                        "msg": "存入清单失败: 没找到目标清单, 重进详情再点"}
            return self._save_to_list(vid, target, page_html, csrf,
                                      detail_url, form, lists, via_existing)
        return {"parse": 0, "url": "", "header": {}, "msg": "未知同步动作"}

    # ---------- 磁力解析 + 网盘离线 ----------
    @staticmethod
    def _parse_magnets(page_html):
        h = page_html or ""
        m = re.search(r'id=["\']magnets-content["\']', h)
        scope = h[m.start():] if m else h
        starts = [mm.start() for mm in re.finditer(
            r'<div[^>]+class=["\'][^"\']*\bitem\b[^"\']*["\'][^>]*>', scope)]
        chunks = [scope[s:(starts[i + 1] if i + 1 < len(starts) else len(scope))]
                  for i, s in enumerate(starts)] or [scope]
        out, seen = [], set()
        for ch in chunks:
            if "magnet-name" not in ch and "magnet:" not in ch and "ed2k:" not in ch:
                continue
            mm = (re.search(r'class=["\'][^"\']*magnet-name[^"\']*["\'][\s\S]*?'
                            r'<a[^>]+href=["\']((?:magnet|ed2k):[^"\']+)["\']', ch, re.I)
                  or re.search(r'href=["\']((?:magnet|ed2k):[^"\']+)["\']', ch, re.I)
                  or re.search(r'data-clipboard-text=["\']((?:magnet|ed2k):[^"\']+)["\']', ch, re.I))
            if not mm:
                continue
            uri = _html.unescape(mm.group(1)).strip()
            hm = (re.search(r'urn:btih:([A-Za-z0-9]+)', uri, re.I)
                  or re.search(r'ed2k://\|file\|[^|]*\|\d+\|([A-Fa-f0-9]{32})\|', uri))
            key = hm.group(1).lower() if hm else uri.lower()
            if key in seen:
                continue
            seen.add(key)
            name_m = re.search(r'class=["\'][^"\']*\bname\b[^"\']*["\'][^>]*>(.*?)</span>', ch, re.S)
            name = _clean(name_m.group(1)) if name_m else ""
            if not name:
                dn = re.search(r'[?&]dn=([^&]+)', uri)
                name = re.sub(r'^\[javdb\.com\]', '',
                              urllib.parse.unquote(dn.group(1)) if dn else "")
            meta_m = re.search(r'class=["\'][^"\']*\bmeta\b[^"\']*["\'][^>]*>(.*?)</span>', ch, re.S)
            meta = _clean(meta_m.group(1)) if meta_m else ""
            size_m = re.search(r'([\d.,]+)\s*(TiB|GiB|MiB|KiB|TB|GB|MB|KB|B)\b', meta, re.I)
            mult = {'B': 1, 'KB': 1024, 'KIB': 1024, 'MB': 1024 ** 2, 'MIB': 1024 ** 2,
                    'GB': 1024 ** 3, 'GIB': 1024 ** 3, 'TB': 1024 ** 4, 'TIB': 1024 ** 4}
            size_bytes = (float(size_m.group(1).replace(',', ''))
                          * mult[size_m.group(2).upper()]) if size_m else 0
            tags = [_clean(t) for t in re.findall(
                r'class=["\'][^"\']*\btag\b[^"\']*["\'][^>]*>(.*?)</span>', ch, re.S)]
            probe = re.sub(r'【[^】]*】', ' ', name + " " + uri + " " + " ".join(tags))
            is_ltx = bool(re.search(r'(?<![A-Za-z])LTX(?![A-Za-z])|流出', probe, re.I))
            is_uc = bool(re.search(r'(?<![A-Za-z0-9])UC(?![A-Za-z0-9])', probe, re.I))
            rank = 0 if is_ltx else (1 if (is_uc or re.search(r'破解|uncensored', probe, re.I)) else 2)
            out.append({"name": name, "uri": uri, "hash": key,
                        "size": size_m.group(0) if size_m else "",
                        "size_bytes": size_bytes, "ltx": is_ltx, "uc": is_uc,
                        "rank": rank})
        out.sort(key=lambda x: (x["rank"], -x["size_bytes"]))
        return out

    def _drive_login(self, env_key, cloud_field):
        ext = (getattr(self, "_drive_ext", None) or {}).get(env_key) or ""
        if ext:
            return ext
        env = getattr(self, "env", None)
        if env is not None:
            try:
                v = env.get(env_key, "") or ""
                if v:
                    return str(v)
            except Exception:
                pass
        cd = getattr(self, "cloudDrive", None)
        try:
            if isinstance(cd, dict):
                return str(cd.get(cloud_field) or "")
            return str(getattr(cd, cloud_field, "") or "")
        except Exception:
            return ""

    @staticmethod
    def _drive_req(method, url, cookie, data=None, json_body=None, ua=None,
                   referer=None, timeout=5, raw=None, extra=None):
        import requests
        headers = {"User-Agent": ua or ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                        "AppleWebKit/537.36 Chrome/124.0 Safari/537.36")}
        if cookie:
            headers["Cookie"] = cookie
        if referer:
            headers["Referer"] = referer
        if extra:
            headers.update(extra)
        resp = requests.request(method, url, headers=headers,
                                data=raw if raw is not None else data,
                                json=json_body, timeout=timeout)
        try:
            return resp.status_code, resp.json()
        except Exception:
            return resp.status_code, {"_text": (resp.text or "")[:300]}

    @staticmethod
    def _fmt_size(n):
        n = float(n or 0)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or unit == "TB":
                return "%.1f%s" % (n, unit)
            n /= 1024.0

    def _drive_free(self, name, cookie):
        # best-effort 剩余容量 (字节), 查不到返回 None 不拦截
        try:
            if name == "百度":
                _, r = self._drive_req("GET", "https://pan.baidu.com/api/quota?checkfree=1&checkexpire=1", cookie, ua="netdisk;11.0.0;android-android;13")
                if r.get("free") is not None:
                    return int(r["free"])
                if r.get("total") is not None:
                    return int(r["total"]) - int(r.get("used") or 0)
            elif name in ("夸克", "UC"):
                api = "https://drive-pc.quark.cn/1/clouddrive" if name == "夸克" else "https://pc-api.uc.cn/1/clouddrive"
                _, r = self._drive_req("GET", api + "/member?pr=ucpro&fr=pc", cookie, referer="https://pan.quark.cn" if name == "夸克" else "https://drive.uc.cn")
                d = r.get("data") or {}
                total = d.get("total_capacity") or d.get("capacity") or d.get("total")
                used = d.get("used_capacity") or d.get("used") or 0
                if total:
                    return int(total) - int(used)
            elif name == "115":
                _, r = self._drive_req("GET", "https://webapi.115.com/files/index_info?count_space=1", cookie, referer="https://115.com/")
                d = r.get("data") or r
                total = d.get("total") or d.get("space_total") or d.get("capacity")
                used = d.get("used") or d.get("space_used") or 0
                free = d.get("free") or d.get("space_free")
                if free is not None:
                    return int(free)
                if total:
                    return int(total) - int(used)
        except Exception:
            pass
        return None

    def _play_magnet(self, uri, size_bytes=0):
        # ji 定序: 夸克 > 115 > 百度 > UC (串行, 首个 pending 锁定不并行)
        drives = (("夸克", "quark_cookie", "quarkCookie", self._magnet_quark_uc),
                  ("115", "pan115_cookie", "pan115Cookie", self._magnet_115),
                  ("百度", "baidu_cookie", "baiduCookie", self._magnet_baidu),
                  ("UC", "uc_cookie", "ucCookie", self._magnet_quark_uc))
        errors, tried = [], []
        deadline = time.time() + 25
        for name, env_key, field, fn in drives:
            if tried and time.time() > deadline:
                errors.append("网盘接口超时, 已试" + "/".join(tried) + ", 再点同一集重试")
                break
            cookie = self._drive_login(env_key, field)
            if not cookie:
                continue
            tried.append(name)
            if size_bytes:
                free = self._drive_free(name, cookie)
                if free is not None and free < size_bytes:
                    errors.append("%s 容量不足: 需 %s, 剩余 %s, 已跳过该盘"
                                  % (name, self._fmt_size(size_bytes), self._fmt_size(free)))
                    continue
            try:
                got = fn(uri, cookie, name)
            except Exception as e:
                got = {"msg": "%s 异常: %s" % (name, e)}
            if got.get("url"):
                return {"parse": 0, "url": got["url"],
                        "header": got.get("header") or {}, "msg": ""}
            errors.append(got.get("msg") or (name + " 未取到直链"))
            if got.get("pending"):
                break
        if not tried:
            msg = ("磁力需网盘离线: 先在映匣 设置>网盘账号 登录 夸克/115/百度/UC "
                   "任一, 再允许本订阅使用该登录信息, 然后重试这一集。"
                   "阿里/123/天翼/139 无磁力离线接口。")
        else:
            msg = "；".join(errors)
        return {"parse": 0, "url": "", "header": {}, "msg": msg}

    # ---------- 磁力离线: 夸克 wg 两步 / 115 ct=offline / 百度两步 ----------
    # 2026-12-17 真机四盘全挂后按公开实现重写 (此前三盘路径/参数均为猜测):
    # 夸克 offline/task/create 不存在 (404), 真流程 drive.quark.cn
    # offline/download/parse -> system_path -> submit, body wg 加密信封
    # (qrypt/QuarkPlusPlus/Cloudn 实测); UC 无已验证同形接口, 诚实跳过。
    # 115 space 在根路径 ct=offline (旧 web/lixian/?ct=lixian 无 sign)。
    # 百度须先 query_magnetinfo 再 add_task 带 selected_idx (旧单发
    # add_task 报 source url not support)。

    @staticmethod
    def _aes128_cbc_encrypt(key, iv, data):
        # 纯 Python AES-128-CBC (映匣运行时无 cryptography), data 已 PKCS7
        sbox = (
            0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
            0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
            0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
            0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
            0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
            0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
            0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
            0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
            0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
            0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
            0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
            0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
            0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
            0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
            0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
            0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16)
        rcon = (0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36)
        w = [list(key[i:i+4]) for i in range(0, 16, 4)]
        for i in range(4, 44):
            t = list(w[i-1])
            if i % 4 == 0:
                t = [sbox[t[1]] ^ rcon[i//4-1], sbox[t[2]], sbox[t[3]], sbox[t[0]]]
            w.append([w[i-4][j] ^ t[j] for j in range(4)])
        def xtime(a):
            return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else a << 1
        out, prev = bytearray(), list(iv)
        for off in range(0, len(data), 16):
            s = [data[off+i] ^ prev[i] for i in range(16)]  # column-major state
            for rnd in range(11):
                s = [s[i] ^ w[rnd*4 + i//4][i % 4] for i in range(16)]
                if rnd == 10:
                    break
                s = [sbox[b] for b in s]
                s = [s[(i % 4) + 4*((i//4 + i % 4) % 4)] for i in range(16)]  # ShiftRows
                if rnd < 9:
                    m = []
                    for c in range(4):
                        a = s[c*4:c*4+4]
                        m += [xtime(a[0]) ^ xtime(a[1]) ^ a[1] ^ a[2] ^ a[3],
                              a[0] ^ xtime(a[1]) ^ xtime(a[2]) ^ a[2] ^ a[3],
                              a[0] ^ a[1] ^ xtime(a[2]) ^ xtime(a[3]) ^ a[3],
                              xtime(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ xtime(a[3])]
                    s = m
            prev = s
            out += bytes(s)
        return bytes(out)

    @classmethod
    def _wg_encode(cls, obj):
        # 夸克 wg 信封: base64(secureNo 2字节大端 + AES-128-CBC(key=iv, PKCS7(JSON)))
        # secureNo 14100 -> key e21247a68938d36f (公开协议常量)
        raw = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
        pad = 16 - len(raw) % 16
        raw += bytes([pad]) * pad
        key = b"e21247a68938d36f"
        enc = cls._aes128_cbc_encrypt(key, key, raw)
        return base64.b64encode((14100).to_bytes(2, "big") + enc).decode()

    # 115 云播/复用 (2026-12-21 对照 AVDB-Rex v1.2.0 机制补):
    # 提交前先按 info_hash 查已有离线任务 (完成直接播/进行中 pending,
    # 不重复提交烧额度); add_task 回任务已存在 (errno 10008) 同样恢复
    # 已有任务; 任务列表多页查; 完成文件经 get_info/目录深层定位;
    # 播放先 files/video 云播 HLS (转码流畅), 失败回落 proapi
    # chrome/downurl 加密取原画直链 (pickcode RSA 加密信封, 公开
    # 115 协议常量), 再回落旧明文 downurl。登录态仍读映匣
    # ENV/cloudDrive 的 pan115_cookie, 不要求用户另填 Cookie。
    _P115_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 "
                "115Browser/36.0.0 Chromium/125.0")
    _P115_MOD = int("8686980c0f5a24c4b9d43020cd2c22703ff3f450756529058b1cf88f09b8602136477198a6e2683149659bd122c33592fdb5ad47944ad1ea4d36c6b172aad6338c3bb6ac6227502d010993ac967d1aef00f0c8e038de2e4d3bc2ec368af2e9f10a6f1eda4f7262f136420c07c331b871bf139f74f3010e3c4fe57df3afb71683", 16)
    _P115_KTS = [240,229,105,174,191,220,191,138,26,69,232,190,125,166,115,184,222,143,231,196,69,218,134,196,155,100,139,20,106,180,241,170,56,1,53,158,38,105,44,134,0,107,79,165,54,52,98,166,42,150,104,24,242,74,253,189,107,151,143,77,143,137,19,183,108,142,147,237,14,13,72,62,215,47,136,216,254,254,126,134,80,149,79,209,235,131,38,52,219,102,123,156,126,157,122,129,50,234,182,51,222,58,169,89,52,102,59,170,186,129,96,72,185,213,129,156,248,108,132,119,255,84,120,38,95,190,232,30,54,159,52,128,92,69,44,155,118,213,27,143,204,195,184,245]

    @staticmethod
    def _115_hash(uri):
        m = re.search(r"btih:([0-9a-fA-F]{40}|[A-Za-z2-7]{32})", uri or "")
        if not m:
            m2 = re.search(r"^ed2k://\|file\|[^|]*\|\d+\|([0-9a-fA-F]{32})\|", uri or "")
            return m2.group(1).lower() if m2 else ""
        h = m.group(1)
        if len(h) == 40:
            return h.lower()
        try:
            return base64.b32decode(h.upper()).hex()
        except Exception:
            return ""

    @staticmethod
    def _115_xor(src, key):
        out = bytearray(len(src))
        i = len(src) & 3
        for j in range(i):
            out[j] = src[j] ^ key[j]
        pos = i
        while pos < len(src):
            for k in range(pos, min(pos + len(key), len(src))):
                out[k] = src[k] ^ key[k - pos]
            pos += len(key)
        return bytes(out)

    @classmethod
    def _115_encrypt(cls, text):
        data = text.encode()
        step1 = cls._115_xor(data, bytes([0x8d, 0xa5, 0xa5, 0x8d]))
        inner = cls._115_xor(step1[::-1], bytes(
            [0x78, 0x06, 0xad, 0x4c, 0x33, 0x86, 0x5d, 0x18, 0x4c, 0x01, 0x3f, 0x46]))
        xor_text = bytes(16) + inner
        cipher = bytearray()
        for off in range(0, max(1, len(xor_text)), 117):
            chunk = xor_text[off:off + 117]
            block = bytearray(128)
            for j in range(1, 127 - len(chunk)):
                block[j] = 0x02
            block[128 - len(chunk):] = chunk
            cipher += pow(int.from_bytes(block, "big"), 65537,
                          cls._P115_MOD).to_bytes(128, "big")
        return base64.b64encode(bytes(cipher)).decode()

    @classmethod
    def _115_decrypt(cls, b64):
        raw = base64.b64decode(b64)
        data = bytearray()
        for off in range(0, len(raw), 128):
            chunk = raw[off:off + 128]
            b = pow(int.from_bytes(chunk, "big"), 65537, cls._P115_MOD)
            bb = b.to_bytes((b.bit_length() + 7) // 8 or 1, "big")
            zi = bb.find(b"\x00")
            data += bb[zi + 1:] if zi >= 0 else bb
        key = bytearray(12)
        length, index = 12 * 11, 0
        for i in range(12):
            x = (data[i] + cls._P115_KTS[index]) & 0xff
            key[i] = cls._P115_KTS[length] ^ x
            length -= 12
            index += 12
        tmp = cls._115_xor(bytes(data[16:]), bytes(key))
        return cls._115_xor(tmp[::-1], bytes([0x8d, 0xa5, 0xa5, 0x8d])).decode(
            "utf-8", "replace")

    def _115_find_task(self, cookie, hdr, uid, sign, tm, info_hash):
        if not info_hash:
            return None
        for page in range(1, 6):
            try:
                _, lst = self._drive_req(
                    "POST", "https://115.com/web/lixian/?ct=lixian&ac=task_lists",
                    cookie, data={"page": str(page), "uid": uid,
                                  "sign": sign, "time": tm},
                    referer="https://115.com/?cid=0&offset=0&mode=wangpan",
                    extra=hdr)
            except Exception:
                return None
            tasks = lst.get("tasks") or []
            for t in tasks:
                if str(t.get("info_hash") or "").lower() == info_hash:
                    return t
                if ("btih:" + info_hash) in str(t.get("url") or "").lower():
                    return t
            if not tasks or page >= int(lst.get("page_count") or 1):
                break
        return None

    def _115_task_result(self, task, cookie):
        status = int(task.get("status") or 0)
        if status == 2 or float(task.get("percentDone") or 0) >= 100:
            return self._115_direct(task, cookie)
        if status in (-1, 3):
            return {"msg": "115 离线任务已失败 (无源/被屏蔽), 请到 115 "
                           "离线列表删除该任务后重试, 或换一条磁力"}
        return {"pending": True,
                "msg": "115 离线下载中, 进度 %s%%。关掉弹窗, 过一会再点"
                       "同一集查看进度/续播 (不会重复提交)"
                       % task.get("percentDone", "?")}

    def _magnet_115(self, uri, cookie, _name="115"):
        hdr = {"Origin": "https://115.com",
               "X-Requested-With": "XMLHttpRequest"}
        _, space = self._drive_req(
            "GET", "https://115.com/?ct=offline&ac=space&_=%d" % (time.time()*1000),
            cookie, referer="https://115.com/?cid=0&offset=0&mode=wangpan",
            extra=hdr)
        d = space.get("data") if isinstance(space.get("data"), dict) else {}
        sign = str(space.get("sign") or d.get("sign") or "")
        tm = str(space.get("time") or d.get("time") or "")
        if not sign:
            err = space.get("error_msg") or space.get("errno") or str(space)[:120]
            return {"msg": "115 取离线 sign 失败 (%s); errno 99=登录失效需在映匣重登 115, 911=需网页过验证" % err}
        uid = ""
        m = re.search(r"UID=(\d+)", cookie or "")
        if m:
            uid = m.group(1)
        if not uid:
            _, up = self._drive_req("GET", "https://proapi.115.com/app/uploadinfo",
                                    cookie, referer="https://115.com/", extra=hdr)
            uid = str(up.get("user_id") or (up.get("data") or {}).get("user_id") or "")
        info_hash = self._115_hash(uri)
        existing = self._115_find_task(cookie, hdr, uid, sign, tm, info_hash)
        if existing is not None:
            return self._115_task_result(existing, cookie)
        _, added = self._drive_req(
            "POST", "https://115.com/web/lixian/?ct=lixian&ac=add_task_url", cookie,
            data={"url": uri, "wp_path_id": "0", "uid": uid, "sign": sign, "time": tm},
            referer="https://115.com/?cid=0&offset=0&mode=wangpan", extra=hdr)
        info_hash = str(added.get("info_hash") or "").lower() or info_hash
        for r in (added.get("result") or []):
            info_hash = info_hash or str(r.get("info_hash") or "").lower()
        if not added.get("state") and not info_hash:
            err = str(added.get("error_msg") or added.get("error")
                      or added.get("errno") or added)[:160]
            if str(added.get("errno")) == "10008" or re.search(
                    r"任务已存在|重复的链接|task.{0,12}exist", err, re.I):
                task = self._115_find_task(cookie, hdr, uid, sign, tm,
                                           self._115_hash(uri))
                if task is not None:
                    return self._115_task_result(task, cookie)
                return {"pending": True,
                        "msg": "115 任务已存在但列表未匹配到, 过一会再点同一集续播"}
            if re.search(r"space|容量|空间|quota", err, re.I):
                err = "115 容量不足或离线空间已满: " + err
            return {"msg": "115 离线添加失败: " + err}
        deadline = time.time() + 12
        while True:
            task = self._115_find_task(cookie, hdr, uid, sign, tm, info_hash)
            if task is not None:
                got = self._115_task_result(task, cookie)
                if not got.get("pending") or time.time() >= deadline:
                    return got
            elif time.time() >= deadline:
                return {"pending": True, "msg": "已推到 115 离线 (任务列表未匹配到该磁力)。关掉弹窗, 过一会再点同一集查看进度"}
            time.sleep(3)

    def _115_pick(self, task, cookie):
        pick = str(task.get("pick_code") or "")
        if pick:
            return pick
        file_id = str(task.get("file_id") or "")
        exts = ("mp4", "mkv", "avi", "mov", "ts", "m2ts", "webm", "wmv",
                "rmvb", "flv", "mpg", "mpeg", "m4v")
        def vid_pick(items):
            vids = [f for f in (items or []) if f.get("fid") and
                    str(f.get("n") or "").rsplit(".", 1)[-1].lower() in exts]
            vids.sort(key=lambda f: -int(f.get("s") or 0))
            return str(vids[0].get("pc") or "") if vids else ""
        if file_id:
            try:
                _, info = self._drive_req(
                    "GET", "https://webapi.115.com/files/get_info?fid=" + file_id,
                    cookie, referer="https://115.com/")
                recs = info.get("data") if isinstance(info.get("data"), list) else []
                pick = vid_pick(recs)
                if pick:
                    return pick
            except Exception:
                pass
            for cid in (file_id, str(task.get("wp_path_id") or "")):
                if not cid:
                    continue
                try:
                    _, lst = self._drive_req(
                        "GET", "https://webapi.115.com/files?aid=1&cid=" + cid +
                        "&offset=0&limit=100&show_dir=1&format=json",
                        cookie, referer="https://115.com/")
                    pick = vid_pick(lst.get("data"))
                    if pick:
                        return pick
                except Exception:
                    pass
        return ""

    def _115_direct(self, task, cookie):
        pick = self._115_pick(task, cookie)
        if not pick:
            return {"msg": "115 离线完成但没定位到视频文件 (可能被移动/改名), "
                           "请到 115 云下载目录直接播放"}
        ua = self._P115_UA
        # 云播优先: 115 转码 HLS, 流畅且不吃原画直链限制
        try:
            _, v = self._drive_req(
                "GET", "https://webapi.115.com/files/video?pickcode=" + pick,
                cookie, ua=ua, referer="https://115.com/")
            if v.get("state") and v.get("video_url"):
                return {"url": str(v["video_url"]),
                        "header": {"User-Agent": ua,
                                   "Referer": "https://115.com/",
                                   "Cookie": cookie}}
        except Exception:
            pass
        # 原画直链: 加密 downurl (AVDB 同形), auth_cookie 一并带回
        try:
            enc = self._115_encrypt(json.dumps({"pickcode": pick}))
            _, down = self._drive_req(
                "POST", "https://proapi.115.com/app/chrome/downurl?t=%d"
                % int(time.time()), cookie, data={"data": enc},
                ua=ua, referer="https://115.com/")
            if down.get("state") and isinstance(down.get("data"), str):
                dec = json.loads(self._115_decrypt(down["data"]))
                for node in (dec or {}).values():
                    if not isinstance(node, dict):
                        continue
                    u = node.get("url")
                    url = u.get("url") if isinstance(u, dict) else u
                    if url:
                        header = {"User-Agent": ua,
                                  "Referer": "https://115.com/"}
                        auth = node.get("auth_cookie") or (
                            u.get("auth_cookie") if isinstance(u, dict) else None)
                        if isinstance(auth, dict) and auth.get("name"):
                            header["Cookie"] = "%s=%s" % (auth["name"],
                                                          auth.get("value", ""))
                        return {"url": str(url), "header": header}
        except Exception:
            pass
        _, down = self._drive_req(
            "POST", "https://proapi.115.com/app/chrome/downurl", cookie,
            data={"pick_code": pick}, ua=ua, referer="https://115.com/")
        node = ((down.get("data") or {}).get(pick) or {})
        url = ((node.get("url") or {}).get("url") if isinstance(node.get("url"), dict)
               else node.get("url")) or ""
        if not url:
            return {"msg": "115 取链失败 (云播 HLS 与原画直链均不可用): "
                           + str(down)[:120]}
        return {"url": url, "header": {"User-Agent": ua, "Referer": "https://115.com/"}}

    def _magnet_quark_uc(self, uri, cookie, name):
        if name == "UC":
            # UC 无已验证的网页磁力离线接口 (夸克 wg 协议不可套用), 不再猜路径
            return {"msg": "UC 暂不支持网页磁力离线 (无公开接口), 已跳过"}
        api = "https://drive.quark.cn/1/clouddrive"
        referer = "https://pan.quark.cn/"
        wg_hdr = {"Origin": "https://pan.quark.cn",
                  "Content-Type": "application/json",
                  "X-U-Content-Encoding": "wg"}
        # 1) parse 解析磁力
        token, files, last = "", [], ""
        for _ in range(3):
            code, resp = self._drive_req(
                "POST", api + "/offline/download/parse?pr=ucpro&fr=pc&api_ver=2",
                cookie, raw=self._wg_encode({
                    "url": uri, "parse_mode": 0, "entry": "download",
                    "auto_download": False, "cookie": "", "referer": "",
                    "page_url": "", "req_info": {"method": "", "body": "",
                    "is_multipart": False}, "conflict_mode": 4,
                    "support_v2_play": True}),
                referer=referer, extra=wg_hdr)
            data = resp.get("data") or {}
            token = str(data.get("token") or "")
            files = data.get("files") or []
            last = "%s code=%s %s" % (code, resp.get("code"),
                                      str(resp.get("message") or "")[:60])
            if token and data.get("finished", True):
                break
            if not token:
                break
            time.sleep(2)
        if not token:
            return {"msg": "夸克离线解析失败 (%s); 31001=登录失效需重登夸克, 32005=离线配额超限" % last}
        selected = []
        for f in files:
            for part in str(f.get("file_no", "")).split(","):
                if part.strip().isdigit():
                    selected.append(int(part))
        # 2) 落盘目录 fid
        _, sp = self._drive_req(
            "POST", api + "/file/system_path?pr=ucpro&fr=pc", cookie,
            json_body={"scene": "offline_bt", "init": True},
            referer=referer, extra={"Origin": "https://pan.quark.cn"})
        pdir = str((sp.get("data") or {}).get("fid") or
                   (sp.get("data") or {}).get("dir_fid") or "0")
        # 2b) 已离线过就复用, 不重复 submit 撞 32005 配额
        exist = self._quark_find_existing(uri, files, cookie)
        if exist:
            return self._quark_play(exist, cookie)
        # 3) submit 创建任务
        code, resp = self._drive_req(
            "POST", api + "/offline/download/submit?pr=ucpro&fr=pc&api_ver=2",
            cookie, raw=self._wg_encode({
                "token": token, "entry": "download", "parse_mode": 0,
                "pdir_fid": pdir, "auto_select": False,
                "selected_files": selected}),
            referer=referer, extra=wg_hdr)
        data = resp.get("data") or {}
        task_id = str(data.get("task_id") or "")
        if not task_id:
            # 32005 配额/32007 重复时文件可能已在盘里, 再搜一次复用
            exist = self._quark_find_existing(uri, files, cookie)
            if exist:
                return self._quark_play(exist, cookie)
            return {"msg": "夸克离线提交失败 (%s code=%s %s); 32003=空间不足, 32005=离线次数配额超限, 32007=任务重复"
                           % (code, resp.get("code"), str(resp.get("message") or "")[:60])}
        # 4) 轮询 (submit 后立刻查一次, status=3 是假成功)
        deadline = time.time() + 12
        while True:
            _, resp = self._drive_req(
                "GET", api + "/task?pr=ucpro&fr=pc&task_id=" + task_id,
                cookie, referer=referer, extra={"Origin": "https://pan.quark.cn"})
            data = resp.get("data") or {}
            status = int(data.get("status") or 0)
            if status == 2:
                break
            if status in (3, 4):
                return {"msg": "夸克离线失败 (status=%s, 无源/被屏蔽), 换一条磁力试" % status}
            if time.time() >= deadline:
                return {"pending": True,
                        "msg": "夸克离线下载中, 进度 %s%%。关掉弹窗, 过一会再点同一集查看进度/续播"
                               % (int(data.get("progress") or 0) // 10)}
            time.sleep(3)
        lst = ((data.get("offdl_result") or {}).get("list") or [])
        vids = [f for f in lst if re.search(r"\.(mp4|mkv|avi|mov|wmv|ts|m4v)$",
                                            str(f.get("file_name") or ""), re.I)]
        vids.sort(key=lambda f: -int(f.get("size") or 0))
        if not vids:
            return {"msg": "夸克离线完成但没找到视频文件"}
        return self._quark_play(str(vids[0].get("fid") or ""), cookie)

    def _quark_find_existing(self, uri, files, cookie):
        # 提交前先搜盘里已有文件复用: 重复 submit 撞 32005 离线次数配额,
        # 已离线成功的文件直接转码播, 不再消耗配额 (真机实证)
        referer = "https://pan.quark.cn/"
        targets = []
        for f in (files or []):
            nm = str(f.get("file_name") or f.get("name") or "")
            if nm and re.search(r"\.(mp4|mkv|avi|mov|wmv|ts|m4v)$", nm, re.I):
                targets.append((nm, int(f.get("size") or f.get("file_size") or 0)))
        targets.sort(key=lambda x: -x[1])
        if not targets:
            m = re.search(r"[?&]dn=([^&]+)", uri or "")
            if m:
                from urllib.parse import unquote
                dn = unquote(m.group(1)).strip()
                if dn:
                    targets.append((dn, 0))
        if not targets:
            return ""
        name, size = targets[0]
        code_m = re.search(r"[A-Za-z]{2,6}-\d{2,5}", name)
        keywords = [name]
        if code_m and code_m.group(0) not in keywords:
            keywords.append(code_m.group(0))
        from urllib.parse import quote
        for kw in keywords:
            _, resp = self._drive_req(
                "GET", "https://drive-pc.quark.cn/1/clouddrive/file/search"
                       "?pr=ucpro&fr=pc&uc_param_str=&q=" + quote(kw) +
                       "&_page=1&_size=50&_fetch_total=1"
                       "&_sort=file_type:desc,updated_at:desc&_is_hl=1",
                cookie, referer=referer, extra={"Origin": "https://pan.quark.cn"})
            lst = ((resp.get("data") or {}).get("list") or [])
            exact, coded = "", ""
            for f in lst:
                if f.get("dir"):
                    continue
                fn = re.sub(r"</?em>", "", str(f.get("file_name") or ""))
                if not re.search(r"\.(mp4|mkv|avi|mov|wmv|ts|m4v)$", fn, re.I):
                    continue
                fsize = int(f.get("size") or 0)
                size_ok = (not size) or (fsize and abs(fsize - size) <= max(1024*1024, size // 100))
                if fn.lower() == name.lower() and size_ok:
                    exact = str(f.get("fid") or "")
                    break
                if code_m and code_m.group(0).lower() in fn.lower() and size and size_ok and not coded:
                    coded = str(f.get("fid") or "")
            if exact or coded:
                return exact or coded
        return ""

    def _quark_play(self, fid, cookie):
        api = "https://drive.quark.cn/1/clouddrive"
        referer = "https://pan.quark.cn/"
        ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "Chrome/124.0 Safari/537.36 quark-cloud-drive/3.20.0")
        hdr = {"Referer": referer, "Cookie": cookie, "User-Agent": ua}
        # 转码播放优先: 非 VIP 大文件 file/download 报 23018 size limit
        # (真机 6.87GB 实证), /file/v2/play 的 m3u8 不受此限
        rank = {"4k": 6, "2k": 5, "super": 4, "high": 3, "normal": 2, "low": 1}
        play_err = ""
        for base in (api, "https://drive-pc.quark.cn/1/clouddrive"):
            _, play = self._drive_req(
                "POST", base + "/file/v2/play?pr=ucpro&fr=pc&uc_param_str=",
                cookie, json_body={"fid": fid,
                                   "resolutions": "normal,low,high,super,2k,4k",
                                   "supports": "fmp4,m3u8"},
                referer=referer, extra={"Origin": "https://pan.quark.cn"})
            vlist = ((play.get("data") or {}).get("video_list") or [])
            cands = []
            for v in vlist:
                u = str(((v.get("video_info") or {}).get("url")) or "")
                if u:
                    cands.append((rank.get(str(v.get("resolution") or "").lower(), 0), u))
            if cands:
                cands.sort(key=lambda x: -x[0])
                return {"url": cands[0][1], "header": hdr}
            play_err = str(play.get("message") or play.get("code") or "")[:60]
        _, down = self._drive_req(
            "POST", api + "/file/download?pr=ucpro&fr=pc", cookie,
            json_body={"fids": [fid], "support_error_code": ["41060"]},
            referer=referer, extra={"Origin": "https://pan.quark.cn"})
        arr = down.get("data") or []
        url = (arr[0].get("download_url") or "") if arr else ""
        if not url:
            return {"msg": "夸克已离线完成, 转码播放失败 (%s), 直链失败: %s"
                           % (play_err, str(down)[:120])}
        return {"url": url, "header": hdr}

    def _magnet_baidu(self, uri, cookie, _name="百度"):
        # 两步: query_magnetinfo 解析 -> add_task 带 selected_idx; 参数分
        # query (bdstoken/channel/clienttype/web/app_id) 与 body 两处
        ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "Chrome/124.0 Safari/537.36")
        referer = "https://pan.baidu.com/disk/home"
        bdstoken = ""
        try:
            import requests
            r = requests.get(referer, headers={"User-Agent": ua, "Cookie": cookie},
                             timeout=5)
            m = re.search(r'bdstoken["\']?\s*[:=]\s*["\']([0-9a-f]+)', r.text or "")
            bdstoken = m.group(1) if m else ""
            if not bdstoken:
                r2 = requests.get(
                    "https://pan.baidu.com/api/gettemplatevariable"
                    "?fields=%5B%22bdstoken%22%5D",
                    headers={"User-Agent": ua, "Cookie": cookie}, timeout=5)
                bdstoken = str(((r2.json().get("result") or {})
                                .get("bdstoken")) or "")
        except Exception:
            pass
        api = ("https://pan.baidu.com/rest/2.0/services/cloud_dl"
               "?bdstoken=%s&channel=chunlei&clienttype=0&web=1&app_id=250528"
               % bdstoken)
        # 磁力收敛最小形式 (去 dn/tr, 服务端对附加参数敏感)
        m = re.search(r"btih:([0-9a-fA-F]{40})", uri)
        magnet = "magnet:?xt=urn:btih:" + m.group(1) if m else uri
        _, resp = self._drive_req(
            "POST", api, cookie, ua=ua, referer=referer,
            data={"method": "query_magnetinfo", "app_id": "250528",
                  "source_url": magnet, "save_path": "/", "type": "4"})
        info = resp.get("magnet_info") or []
        if not info:
            err = str(resp.get("error_msg") or resp.get("error_code") or resp)[:80]
            return {"msg": "百度离线解析失败 (%s); -19=需验证码请网页端操作" % err}
        # add_task param error 真机仍报: 补全公开实现参数 (source_path/
        # rate_limit/timeout/callback), selected_idx 空/0基/1基 与
        # save_path 根目录/我的资源 组合试 (限 4 次防超时)
        task_id, last = "", ""
        attempts = [("", "/"),
                    (",".join(str(i) for i in range(len(info))), "/"),
                    ("", "/我的资源"),
                    (",".join(str(i + 1) for i in range(len(info))), "/我的资源")]
        for selected, save_path in attempts:
            _, resp = self._drive_req(
                "POST", api, cookie, ua=ua, referer=referer,
                data={"method": "add_task", "app_id": "250528", "file_sha1": "",
                      "save_path": save_path, "selected_idx": selected,
                      "source_path": "", "rate_limit": "0", "timeout": "3600",
                      "callback": "", "t": str(int(time.time() * 1000)),
                      "source_url": magnet, "type": "4"})
            task_id = str(resp.get("task_id") or "")
            last = "%s %s" % (resp.get("error_code"),
                              str(resp.get("error_msg") or "")[:60])
            if task_id:
                break
        if not task_id:
            return {"msg": "百度离线添加失败 (%s)" % last}
        deadline = time.time() + 12
        while time.time() < deadline:
            _, resp = self._drive_req(
                "POST", api, cookie, ua=ua, referer=referer,
                data={"method": "query_task", "app_id": "250528",
                      "task_ids": task_id, "op_type": "1"})
            tinfo = ((resp.get("task_info") or {}).get(task_id) or {})
            if str(tinfo.get("status")) == "0":
                break
            if str(tinfo.get("status")) in ("-1", "5"):
                return {"msg": "百度离线失败 (无源/被屏蔽), 换一条磁力试"}
            time.sleep(3)
        else:
            return {"pending": True, "msg": "已推到百度离线下载中。关掉弹窗, 过一会再点同一集查看进度/续播"}
        _, lst = self._drive_req(
            "GET", "https://pan.baidu.com/api/list?dir=/&order=time&desc=1&num=50",
            cookie, ua=ua, referer=referer)
        vids = [f for f in (lst.get("list") or [])
                if not f.get("isdir") and int(f.get("category") or 0) == 1]
        if not vids:
            return {"msg": "百度离线完成但根目录没找到视频 (可能在 /JavDB 子目录)"}
        fs_id = str(vids[0].get("fs_id") or "")
        _, meta = self._drive_req(
            "GET", "https://pan.baidu.com/api/filemetas?fsids=[" + fs_id +
            "]&dlink=1", cookie, ua=ua, referer=referer)
        arr = meta.get("info") or []
        url = (arr[0].get("dlink") or "") if arr else ""
        if not url:
            return {"msg": "百度取直链失败: " + str(meta)[:120]}
        return {"url": url, "header": {"User-Agent": "netdisk;11.0.0;android-android;13",
                                       "Cookie": cookie}}


    def _fetch_plain(self, url):
        # GitHub 目录/源文件: 宿主 net.req 优先 (与 _get_text 同路), 不带 JavDB cookie/Referer
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}
        net = getattr(self, "net", None)
        if net is not None:
            try:
                r = net.req(url, {"headers": headers, "cookie": True, "timeout": 55000})
                if isinstance(r, dict):
                    code = r.get("code") or r.get("status") or 200
                    text = r.get("content") or ""
                    if isinstance(text, bytes):
                        text = text.decode("utf-8", "ignore")
                    # 403 限流等错误体不能当成功返回, 否则目录解析为空还被缓存
                    if text and int(code) < 400:
                        return text
            except Exception:
                pass
        try:
            import requests
            resp = requests.get(url, headers=headers, timeout=15)
            return resp.text if resp.status_code == 200 else ""
        except Exception:
            return ""

    def _play_sources(self):
        if self._play_sources_cache:
            return [(n, f) for n, f in self._play_sources_cache
                    if f.lower() not in self._HIDDEN_SOURCES]
        sources = []  # 只列仓库 py/18/jav 真实文件, 无兜底假线
        parts = self._github_dir.split("/")
        owner, repo, sub = parts[0], parts[1], parts[2:]
        # 首选 GitHub 网页目录: jsDelivr 分支树是搬家前旧快照 (无
        # jav 子目录, 读出空), api.github.com 未登录限流 60次/时/IP
        # 共享出口极易 403, 两路同空就只能走写死回落清单 (改名即
        # 404, getav 实证)。网页 HTML 内嵌 JSON 有真实文件名,
        # 不限流; 解析不到再走下面两路。
        try:
            page = self._fetch_plain(
                "https://github.com/%s/%s/tree/main/%s"
                % (owner, repo, "/".join(sub)))
            seen = set()
            for g in re.findall(r'"name"\s*:\s*"((?:[^"\\]|\\.)*\.py)"',
                                page or ""):
                try:
                    name = json.loads('"' + g + '"')
                except Exception:
                    name = g
                if name in seen or "/" in name:
                    continue
                seen.add(name)
                if name not in ("javdb_tg.py", "javdb_web.py") \
                        and name.lower() not in self._HIDDEN_SOURCES:
                    sources.append((name[:-3], name))
            if len(sources) < 5:  # 页面结构变了/被挡, 不认半截清单
                sources = []
        except Exception:
            sources = []
        if not sources:
            try:
                tree = json.loads(self._fetch_plain(
                    "https://data.jsdelivr.com/v1/packages/gh/%s/%s@main" % (owner, repo)) or "{}")
                node = tree.get("files") or []
                for seg in sub:
                    nxt = []
                    for it in node:
                        if it.get("type") == "directory" and it.get("name") == seg:
                            nxt = it.get("files") or []
                            break
                    node = nxt
                    if not node:
                        break
                for item in node:
                    name = str(item.get("name") or "")
                    if item.get("type") == "file" and name.endswith(".py") \
                            and name not in ("javdb_tg.py", "javdb_web.py") \
                            and name.lower() not in self._HIDDEN_SOURCES:
                        sources.append((name[:-3], name))
            except Exception:
                sources = []
        if not sources:
            api = "https://api.github.com/repos/%s/%s/contents/%s" % (owner, repo, "/".join(sub))
            try:
                items = json.loads(self._fetch_plain(api) or "[]")
            except Exception:
                items = []
            for item in items if isinstance(items, list) else []:
                name = str(item.get("name") or "")
                if name.endswith(".py") and name not in ("javdb_tg.py", "javdb_web.py") \
                        and name.lower() not in self._HIDDEN_SOURCES:
                    sources.append((name[:-3], name))
        if not sources and self._github_dir.endswith("py/18/jav"):
            names = ("123AV18.py", "18av.py", "51chigua.py", "7mmtv.py",
                     "91porna.py", "AV0118.py", "AV星球18.py",
                     "AdultAV18.py", "FCJAV.py", "Jable.py", "JavDay.py",
                     "Javmenu.py", "Javtiful.py", "ThisAV18.py",
                     "avtoday.py", "getav.py", "insav.py", "javcosmos.py",
                     "javfuz.py", "javmost.py", "javrate.py", "javyw.py",
                     "manko.py", "missav.py", "sextb.py", "supjav.py",
                     "tbjav.py", "topjav.py")
            return sorted(((n[:-3], n) for n in names
                           if n.lower() not in self._HIDDEN_SOURCES),
                          key=lambda x: x[1].lower())
        # 别名去重: 仓库新旧名并存时只留现名一份, 防同源双线
        dedup = {}
        for n, f in sources:
            if f.lower() in self._HIDDEN_SOURCES:
                continue
            canon = self._canon_source(f)
            if canon.lower() not in dedup or f == canon:
                dedup[canon.lower()] = (canon[:-3], canon)
        sources = list(dedup.values())
        sources.sort(key=lambda x: x[1].lower())
        if sources:  # 空结果不缓存, 下次详情重试, 避免一次限流永久无线
            self._play_sources_cache = sources
        return sources

    def _load_spider(self, fname):
        if fname in self._spider_cache:
            return self._spider_cache[fname]
        with self._load_lock:
            if fname in self._spider_cache:
                return self._spider_cache[fname]
            return self._load_spider_locked(fname)

    def _load_spider_locked(self, fname):
        import types
        parts = self._github_dir.split("/")
        raw = "https://raw.githubusercontent.com/%s/%s/main/%s/%s" % (parts[0], parts[1], "/".join(parts[2:]), fname)
        code_text = self._fetch_plain(raw)
        if "class Spider" not in code_text:
            # 改名兜底: 旧缓存/回落清单带旧名时按别名现名重试一次
            canon = self._canon_source(fname)
            if canon != fname:
                code_text = self._fetch_plain(
                    "https://raw.githubusercontent.com/%s/%s/main/%s/%s"
                    % (parts[0], parts[1], "/".join(parts[2:]), canon))
            if "class Spider" not in code_text:
                raise RuntimeError("源文件读取失败: " + fname)
        mod = types.ModuleType("dyn_" + fname[:-3])
        exec(compile(code_text, fname, "exec"), mod.__dict__)
        spider = mod.Spider()
        # 必须强制共享宿主组件 (同 base.spider loadSpider): 基类 net/local
        # 是 property, hasattr(spider, "net") 恒真, 旧写法从不共享, 子源
        # 自建 Net 且无本源 profile 的 cookie jar —— supjav 这类 CF 站
        # 每次展开都要重新过盾, 易超 25s 展开预算而只回落单线/被截掉,
        # 独立源里明明能搜到、JavDB 里却进不了优先档。_tvbox_runtime
        # 一并共享, 子源 getProxyUrl/cloudDrive 才对得上本源会话。
        runtime = getattr(self, "_tvbox_runtime", None)
        if runtime is not None:
            try:
                spider._tvbox_runtime = runtime
            except Exception:
                pass
        for attr in ("net", "local", "js", "dialog", "siteKey"):
            try:
                if hasattr(self, attr):
                    setattr(spider, attr, getattr(self, attr))
            except Exception:
                pass
        ext_map = {"missav.py": '{"host":"https://missav.media"}', "18av.py": '{"host":"https://mjv015.com"}'}
        try:
            spider.init(ext_map.get(fname, "{}"))
        except Exception:
            try:
                spider.init("")
            except Exception:
                pass
        self._spider_cache[fname] = spider
        return spider

    @staticmethod
    def _has_ltx(text):
        return "ltx" in str(text or "").lower()

    _CRACK_RE = re.compile(
        r"reducing[\s_-]*mosaic|reduce[\s_-]*mosaic|decensor|"
        r"uncensored[\s_-]*leak|mosaic[\s_-]*reduc|"
        r"破解|减码|減碼|减少马赛克|減少馬賽克|马赛克减少|馬賽克減少|"
        r"薄马赛克|薄馬賽克|无码流出|無碼流出|流出|薄码|薄碼|"
        r"马赛克破坏|馬賽克破壞|モザイク破壊|无修正|無修正|"
        r"去码|去碼|去马|去馬|骑兵|騎兵|"
        r"(?<![A-Za-z])LADA(?![A-Za-z])|"
        r"(?<![A-Za-z])RM(?![A-Za-z])", re.I)

    @classmethod
    def _version_category(cls, text):
        """版本分类: 0 LTX, 1 破解/减码, 2 普通。"""
        if cls._has_ltx(text):
            return 0
        if cls._CRACK_RE.search(str(text or "")):
            return 1
        return 2

    @staticmethod
    def _has_code(text, code):
        norm = lambda t: re.sub(r"[^a-z0-9]", "", str(t or "").lower())
        return bool(norm(code)) and norm(code) in norm(text)

    @staticmethod
    def _has_code_exact(text, code):
        """番号精确命中: SNOS-334 不误命中 SNOS-3340, 允许 -LTX 后缀。"""
        parts = re.findall(r"[A-Za-z]+|\d+", str(code or ""))
        if not parts:
            return False
        pat = r"[-_ ]?".join(re.escape(x) for x in parts)
        return bool(re.search(r"(?<![A-Za-z0-9])" + pat + r"(?![0-9])",
                              str(text or ""), re.I))

    def _source_rank(self, fname, code):
        """该源对该番号的 LTX 排名: 0 标题含 LTX+番号, 1 LTX 且验到番号, 2 其余/未知。"""
        key = (fname, str(code or "").upper())
        priority = getattr(self, "_vod_priority", None) or {}
        if key in priority:
            return priority[key]
        vod = (getattr(self, "_vod_cache", None) or {}).get(key) or {}
        title = " ".join(str(vod.get(k) or "") for k in ("vod_name", "vod_remarks"))
        # 只有详情标题可查时最高按 1: rank 0 只给搜索标题 LTX+番号
        if self._has_ltx(title):
            return 1
        return 2

    def _resolve_source_vod(self, fname, code):
        """通用搜索->详情, 拿到该源对该番号的 vod (含内部线路)。成功才缓存。

        选片顺序: 标题 LTX+番号 > LTX 且详情验到番号 (如 sextb 英文
        标题只有 [LTX] 无番号) > 标题/ID 含番号 > 详情验到番号 > 首条。
        同时记 _vod_priority, 供 _expanded_lines 把 LTX 源排到最前。
        """
        key = (fname, code.upper())
        vod_cache = getattr(self, "_vod_cache", None)
        if vod_cache is None:
            vod_cache = self._vod_cache = {}
        if key in vod_cache:
            return vod_cache[key]
        spider = self._load_spider(fname)
        search = spider.searchContent(code, False, "1") or {}
        # 子源搜索首屏可能带排序/分类文件夹 (javcosmos search@番号~date,
        # vod_tag=folder): vod_id 含番号会被误选为目标片, 详情必空。
        items = [it for it in list(search.get("list") or [])
                 if str(it.get("vod_tag") or "") != "folder"
                 and not str(it.get("vod_id") or "").startswith("search@")]

        def item_rank(it):
            name = " ".join(str(it.get(k) or "") for k in
                            ("vod_name", "vod_remarks", "vod_class", "type_name", "vod_tag", "vod_id"))
            cat = self._version_category(name)
            has = self._has_code(name, code) or self._has_code(it.get("vod_id"), code)
            return cat * 2 + (0 if has else 1)

        items = sorted(items, key=item_rank)  # 稳定排序, 同级保持站方原序
        target = None
        prefetched = None  # 详情校验时已取到的 vod, 免得再取一次
        prefetched_id = None
        detail_cache = {}

        def get_detail(item):
            vid = str(item.get("vod_id") or "")
            if vid not in detail_cache:
                d = spider.detailContent([item.get("vod_id")]) or {}
                detail_cache[vid] = (d.get("list") or [{}])[0]
            return detail_cache[vid]

        def verify(candidates):
            nonlocal prefetched, prefetched_id
            for item in candidates:
                try:
                    v = get_detail(item)
                    blob = " ".join(str(v.get(k) or "") for k in
                                    ("vod_name", "vod_content", "vod_class", "vod_remarks", "type_name", "vod_tag"))
                    if self._has_code(blob, code):
                        prefetched = v
                        prefetched_id = str(item.get("vod_id") or "")
                        return item
                except Exception:
                    continue
            return None

        if items and item_rank(items[0]) == 0:
            target = items[0]
        if target is None:
            # LTX/破解标题不带番号: 逐条开详情验番号, 验到才算该版命中
            target = verify([it for it in items if item_rank(it) in (1, 3)][:5])
        if target is None:
            target = next((it for it in items if item_rank(it) in (2, 4)), None)
        if target is None and items:
            target = verify(items[:5]) or items[0]
        if target is None:
            return None
        if prefetched is not None and prefetched_id == str(target.get("vod_id") or "") \
                and str(prefetched.get("vod_play_url") or ""):
            vod = prefetched
        else:
            vod = get_detail(target)
        if not str(vod.get("vod_play_url") or ""):
            # 最佳类条目详情无线 (javyw/7mmtv 诚实空 play_url) 时
            # 试其余 exact/已验番号项, 不直接放弃整源让低类可播版陪葬
            for it in items[:6]:
                if it is target:
                    continue
                blob = " ".join(str(it.get(k) or "") for k in
                                ("vod_name", "vod_remarks", "vod_id"))
                if not self._has_code_exact(blob, code):
                    continue
                try:
                    v = get_detail(it)
                except Exception:
                    continue
                if str(v.get("vod_play_url") or ""):
                    target, vod = it, v
                    break
            if not str(vod.get("vod_play_url") or ""):
                return None
        # 多版本搜索项合并: 同一番号 LTX/破解/普通可能是多个搜索项
        # (javfuz/javyw/123AV 实证), 旧版只取选中一项详情, 同类另一
        # 项里更高画质线永远看不到。合并 exact 番号且类不差于选中项
        # 的至多 4 项线路, flag 前缀标版本类供候选分类; 选中项只有
        # 预览时放宽到下一类, 免得 LTX 预览沉底、破解正片被丢。
        def item_cat(it):
            return self._version_category(" ".join(
                str(it.get(k) or "") for k in
                ("vod_name", "vod_remarks", "vod_class", "type_name", "vod_tag", "vod_id")))
        target_cat = item_cat(target)
        _flags0 = str(vod.get("vod_play_from") or "").split("$$$")
        _urls0 = str(vod.get("vod_play_url") or "").split("$$$")
        target_preview_only = all(
            self._flag_is_preview(_flags0[i], _urls0[i])
            for i in range(min(len(_flags0), len(_urls0)))) if _flags0 else True
        cat_cap = target_cat + (1 if target_preview_only else 0)
        exact_items = [target]
        seen_ids = {str(target.get("vod_id") or "")}
        for it in items:
            vid = str(it.get("vod_id") or "")
            if vid in seen_ids or item_cat(it) > cat_cap:
                continue
            blob = " ".join(str(it.get(k) or "") for k in
                            ("vod_name", "vod_remarks", "vod_id"))
            verified = False
            if vid in detail_cache:
                dv = detail_cache[vid] or {}
                verified = self._has_code(" ".join(
                    str(dv.get(k) or "") for k in
                    ("vod_name", "vod_content", "vod_remarks")), code)
            if self._has_code_exact(blob, code) or verified:
                seen_ids.add(vid)
                exact_items.append(it)
            if len(exact_items) >= 6:
                break
        merged_cats = [target_cat]
        if len(exact_items) > 1:
            cat_names = ("LTX", "破解", "普通")
            merged_flags, merged_urls, seen_lines = [], [], set()
            for it in exact_items:
                try:
                    v = vod if it is target else get_detail(it)
                except Exception:
                    continue
                if not str(v.get("vod_play_url") or ""):
                    continue
                merged_cats.append(item_cat(it))
                vflags = str(v.get("vod_play_from") or "").split("$$$")
                vurls = str(v.get("vod_play_url") or "").split("$$$")
                for fi in range(min(len(vflags), len(vurls))):
                    flag = cat_names[item_cat(it)] + "·" + (
                        vflags[fi].strip() or ("线路%d" % (fi + 1)))
                    if (flag, vurls[fi]) in seen_lines:
                        continue
                    seen_lines.add((flag, vurls[fi]))
                    merged_flags.append(flag)
                    merged_urls.append(vurls[fi])
            if len(merged_flags) > min(len(_flags0), len(_urls0)):
                vod = dict(vod)
                vod["vod_play_from"] = "$$$".join(merged_flags)
                vod["vod_play_url"] = "$$$".join(merged_urls)
        search_title = str(target.get("vod_name") or "")
        detail_title = " ".join(str(vod.get(k) or "") for k in ("vod_name", "vod_remarks"))
        if self._has_ltx(search_title) and self._has_code(search_title, code):
            rank = 0  # 搜索标题直接 LTX+番号, 最优先
        elif self._has_ltx(search_title) or self._has_ltx(detail_title):
            # 能走到这里且带 LTX: 要么详情已验到番号, 要么是兜底首条;
            # 兜底首条也排前无妨——它本就是该源对该番号的默认结果。
            rank = 1
        else:
            rank = 2
        priority = getattr(self, "_vod_priority", None)
        if priority is None:
            priority = self._vod_priority = {}
        priority[key] = rank
        cat_map = getattr(self, "_vod_category", None)
        if cat_map is None:
            cat_map = self._vod_category = {}
        # 分类字段必须含搜索结果项的备注/类别/标签: 7mmtv 的
        # 「無碼破解」、supjav 译后「减少马赛克」只出现在搜索备注里,
        # 详情标题没有, 漏看就把破解版误判普通。LTX 仍最优先
        # (_version_category 先判 LTX, min 取最靠前类)。
        cat_map[key] = min(self._version_category(search_title),
                           self._version_category(detail_title),
                           self._version_category(vod.get("vod_class")),
                           self._version_category(vod.get("type_name")),
                           self._version_category(vod.get("vod_tag")),
                           self._version_category(target.get("vod_remarks")),
                           self._version_category(target.get("vod_class")),
                           self._version_category(target.get("type_name")),
                           self._version_category(target.get("vod_tag")),
                           min(merged_cats))
        vod_cache[key] = vod
        return vod

    # 已知 LTX/破解强源: 展开调度最前 (冷缓存首波 5 线程全给它们,
    # 否则 javfuz 排调度第 13、其余更后, 25s 预算到点一个 LTX 都
    # 没展开)。序: javfuz/javyw (LTX 在线量最大) > sextb > tbjav
    # (LTX) > topjav (破解量大)。
    # GetAV 单 flag 集内含 uc-ltx_* 集 (SNOS-334 实证), 也是 LTX 强源,
    # 排 sextb 前 (API 快); 123AV 有 uncensored-leaked 版, 排强源末。
    _STRONG_SOURCES = ("javfuz.py", "javyw.py", "getav.py", "javcosmos.py",
                       "sextb.py", "tbjav.py", "topjav.py", "123av18.py")
    # ji 2026-12-25: MissAV/GetAV/SupJav/Jable 放最前面 (展开调度
    # 也最先跑, 免得冷缓存预算里被慢源饿死), 其内 LTX 优先、再
    # 画质; 其余源仍 LTX > 破解 > 普通。_PREFERRED 保留作别名。
    _FRONT_SOURCES = ("missav.py", "getav.py", "supjav.py", "jable.py")
    _PREFERRED = _FRONT_SOURCES
    # 单源搜索->详情封顶 (分级): ThisAV 实测 84s 占死一个展开
    # 线程, 普通源 12s 封顶早放行给排队源; 强源/优先源是首波
    # 重点, 给 22s 余量 (真机慢站搜索+详情两次请求), 不为腾位
    # 给普通源而砍掉 LTX。超时先回落沉底, 后台线程继续跑完写
    # vod 缓存, 下次打开直接命中。
    _EXPAND_RESOLVE_TIMEOUT = 12.0
    _EXPAND_RESOLVE_TIMEOUT_STRONG = 22.0

    def _preferred_index(self, fname):
        try:
            return self._PREFERRED.index(
                str(self._canon_source(fname) or "").lower())
        except ValueError:
            return len(self._PREFERRED)

    def _resolve_timeout(self, fname):
        if self._schedule_key(fname, 0)[0] < 2:
            return self._EXPAND_RESOLVE_TIMEOUT_STRONG
        return self._EXPAND_RESOLVE_TIMEOUT

    def _front_index(self, fname):
        try:
            return self._FRONT_SOURCES.index(
                str(self._canon_source(fname) or "").lower())
        except ValueError:
            return len(self._FRONT_SOURCES)

    def _schedule_key(self, fname, idx):
        """展开调度序: 置顶四源 (0) > LTX/破解强源 (1) > 其余 (2)。"""
        pref = self._front_index(fname)
        if pref < len(self._FRONT_SOURCES):
            return 0, pref, idx
        low = str(self._canon_source(fname) or "").lower()
        if low in self._STRONG_SOURCES:
            return 1, self._STRONG_SOURCES.index(low), idx
        return 2, 0, idx

    def _record_elapsed(self, key, started):
        elapsed = getattr(self, "_expand_elapsed", None)
        if elapsed is None:
            elapsed = self._expand_elapsed = {}
        # 只记首次真实展开耗时: 缓存命中接近 0 秒, 覆盖会毁掉速度排序
        if key not in elapsed:
            elapsed[key] = max(0.0, time.time() - started)

    def _expand_one(self, name, fname, code):
        """展开单源内部线路 -> [(线名, 线序号)]; 失败返回 None (调用方回落单线)。"""
        key = (fname, code.upper())
        expand_cache = getattr(self, "_expand_cache", None)
        if expand_cache is None:
            expand_cache = self._expand_cache = {}
        if key in expand_cache:
            return expand_cache[key]
        lock = getattr(self, "_expand_lock", None)
        if lock is None:
            lock = self._expand_lock = threading.Lock()
            self._expand_inflight = set()
        with lock:
            if key in self._expand_inflight:
                return None
            self._expand_inflight.add(key)
        started = time.time()
        started_map = getattr(self, "_expand_started", None)
        if started_map is None:
            started_map = self._expand_started = {}
        started_map[key] = started
        try:
            return self._expand_one_inner(name, fname, code, key, expand_cache)
        finally:
            self._record_elapsed(key, started)
            with lock:
                self._expand_inflight.discard(key)

    @staticmethod
    def _is_preview_label(text):
        t = str(text or "").lower()
        return any(m in t for m in ("预览", "预告", "preview", "trailer", "sample",
                                    "暂无可用", "暫無可用", "暂无线路", "暫無線路",
                                    "no available", "unavailable"))

    @staticmethod
    def _is_related_label(text):
        """相关推荐线 (挂的是别的番号): 不得探测/选线, 否则探到
        别的片更高画质会被选为本源最高画质线, 点开播错片 (123AV
        第二条线即此例)。只认明确复合词, 不认单独「相关/推荐」
        (可能是本片推荐线)。"""
        t = str(text or "").lower()
        return any(m in t for m in (
            "相关推荐", "相關推薦", "相关影片", "相關影片",
            "推荐影片", "推薦影片", "猜你喜欢", "猜你喜歡",
            "为你推荐", "為你推薦", "热门推荐", "熱門推薦",
            "热门影片", "熱門影片", "人气推荐", "人氣推薦",
            "related", "recommend"))

    def _flag_is_preview(self, flag, url_group):
        """单条内部线是否只有预览: 线名标预览, 或线名没标但集名全是
        预览/音频 (ONE 把预览 MP4 和音频塞在「正片」一条线下就是这种)。"""
        if self._is_preview_label(flag):
            return True
        ep_names = [ep.rsplit("$", 1)[0] if "$" in ep else ep
                    for ep in str(url_group or "").split("#") if ep.strip()]
        if not ep_names or not any(self._is_preview_label(n) for n in ep_names):
            return False
        return all(self._is_preview_label(n) or "音频" in n or "audio" in n.lower()
                   for n in ep_names)

    @classmethod
    def _explicit_category(cls, text, allow_ordinary=False):
        """显式版本类: LTX=0 破解=1; allow_ordinary 时普通/原版/raw_=2。
        无显式标记返回 None (由调用方继承标题类), 不把无标记误判普通
        后再覆盖标题 LTX。"""
        t = str(text or "")
        if cls._has_ltx(t):
            return 0
        if cls._CRACK_RE.search(t):
            return 1
        if re.search(r"uncensored|无码|無碼|(?<![A-Za-z])uc[\s_-]", t, re.I):
            return 1
        if allow_ordinary and re.search(
                r"普通|原版|(?<![A-Za-z])raw[\s_-]", t, re.I):
            return 2
        return None

    @staticmethod
    def _parse_episodes(url_group):
        eps = []
        for raw in str(url_group or "").split("#"):
            if not raw.strip():
                continue
            if "$" in raw:
                name, ep_id = raw.rsplit("$", 1)
            else:
                name, ep_id = "", raw
            eps.append((name.strip(), ep_id.strip(), raw))
        return eps

    def _ep_usable(self, ep_name, ep_id):
        if "@@@" in str(ep_id or "") or str(ep_id or "").startswith("rel:"):
            return False  # 相关推荐集 (GetAV @@@ / 123AV·FCJAV·AV星球 rel:) 是别的片
        if self._is_preview_label(ep_name) or self._is_related_label(ep_name):
            return False
        low = str(ep_name or "").lower()
        return "音频" not in ep_name and "audio" not in low

    _EP_MARKER_RE = re.compile(
        r"ltx|reducing|decensor|uncensored|破解|减码|減碼|流出|无码|無碼|"
        r"中字|字幕|原版|普通|正片|原画|蓝光|超清|高清|标清|流畅|"
        r"(?:2160|1440|1080|720|540|480|360|240)\s*p?|4k|2k|uhd|"
        r"(?<![A-Za-z])raw[\s_-]|(?<![A-Za-z])uc[\s_-]|"
        r"线路|線路|服务器|服務器|server|fhd|full[\s_-]*hd|"
        r"(?<![A-Za-z])hd(?![A-Za-z])|(?<![A-Za-z])sd(?![A-Za-z])|"
        r"voe|streamtape|dood|filemoon|vidara", re.I)
    _EP_PART_RE = re.compile(
        r"第\s*\d+\s*[集话話部段]|part\s*\d|cd\s*\d|segment|"
        r"分段|片段\s*\d|上集|下集|上篇|下篇", re.I)

    def _line_candidates(self, fname, flags, urls, preview_flags, vod_cat):
        """展开候选: 版本/画质集逐集候选, 分段集整线候选。

        GetAV 单 flag 集名: 正片1080/720/480、uc-u_4k、uc-ltx_1080p
        等是同一片的替代版本, 必须逐集比类+画质; javfuz/javyw 的
        正片+分段是同一线的前后段, 只能整线取正片集, 逐集比会
        选到后段。判别: 可用集>=2、带版本/画质/线路标记>=2、
        且无分集/分段/纯序号集名时才逐集。"""
        candidates = []
        for i in range(min(len(flags), len(urls))):
            flag = str(flags[i] or "").strip()
            eps = self._parse_episodes(urls[i])
            usable = [j for j, (n, eid, _r) in enumerate(eps)
                      if self._ep_usable(n, eid)]
            names = [eps[j][0] for j in usable]
            sequential = bool(names) and all(
                re.fullmatch(r"\d{1,3}", n or "") for n in names)
            related_flag = self._is_related_label(flag)
            # 他片标题集 (相关/热门推荐) 标题里满是版本/画质词,
            # 绝不能逐集化 (123AV/AV01/AV星球实证播错片); 集名带
            # 别的番号同样是他片标题, 不逐集。
            foreign_title = any(
                re.search(r"(?<![A-Za-z0-9])[A-Za-z]{2,6}[- ]?\d{3,4}(?![0-9])",
                          n or "") for n in names)
            # 单 flag 多服务器集 (FCJAV 正片下 F4/SW/DD…): 集名是
            # 短服务器名、无标记, 旧门槛不逐集 -> 只探/播首集,
            # 最佳线在后面永远选不到。短名+互异+非标题即替代线。
            server_eps = (
                len(usable) >= 2 and len(set(names)) == len(names)
                and all(0 < len(n or "") <= 14 for n in names)
                and not foreign_title)
            alternatives = (
                not related_flag and not preview_flags[i]
                and len(usable) >= 2 and not sequential
                and not any(self._EP_PART_RE.search(n or "") for n in names)
                and (sum(1 for n in names
                         if self._EP_MARKER_RE.search(n or "")) >= 2
                     or server_eps))
            flag_cat = self._explicit_category(flag, allow_ordinary=True)
            if alternatives:
                for j in usable:
                    ep_name, ep_id, raw = eps[j]
                    ep_cat = self._explicit_category(
                        ep_name, allow_ordinary=True)
                    cat = ep_cat if ep_cat is not None else (
                        flag_cat if flag_cat is not None else vod_cat)
                    candidates.append({
                        "key": "%d:%d" % (i, j), "flag_i": i, "ep_j": j,
                        "flag": flag, "ep_name": ep_name, "ep_id": ep_id,
                        "kind": "ep", "cat": cat,
                        "preview": bool(preview_flags[i]),
                        "related": related_flag, "segmented": False,
                        "name_score": max(
                            self._line_quality_score(fname, ep_name, raw),
                            self._line_quality_score(fname, flag, "")),
                    })
                continue
            part_eps = any(self._EP_PART_RE.search(eps[j][0] or "")
                           for j in usable)
            has_full = any("正片" in (eps[j][0] or "") for j in usable)
            # 分段 flag 无合并正片集 (7mmtv CD1/CD2): 首集只是
            # 前半段, 选线时降权于单集全片线, 不靠画质抢位。
            segmented = len(usable) >= 2 and part_eps and not has_full
            if usable and not part_eps and not sequential and not related_flag:
                # 非分段多集未逐集化时也选最佳集播, 不播首集却
                # 按后面集的画质标线 (旧版 name_score 取 max)。
                def _ep_rank(j):
                    c = self._explicit_category(eps[j][0], allow_ordinary=True)
                    return (-(c if c is not None else vod_cat),
                            self._line_quality_score(fname, eps[j][0], eps[j][2]),
                            -j)
                ep_j = max(usable, key=_ep_rank)
            else:
                # 分段取合并正片集优先, 否则首集
                ep_j = next((j for j in usable
                             if "正片" in (eps[j][0] or "")),
                            usable[0] if usable else 0)
            ep_name = eps[ep_j][0] if eps else ""
            ep_id = eps[ep_j][1] if eps else ""
            explicit = [c for c in (
                self._explicit_category(ep_name),
                flag_cat if (flag_cat is not None and flag_cat < 2
                             or re.match(r"普通|原版", flag)) else None)
                if c is not None]
            cat = min(explicit) if explicit else vod_cat
            ep_scores = [self._line_quality_score(fname, eps[j][0], eps[j][2])
                         for j in usable]
            candidates.append({
                "key": "%d:%d" % (i, ep_j), "flag_i": i, "ep_j": ep_j,
                "flag": flag, "ep_name": ep_name, "ep_id": ep_id,
                "kind": "flag", "cat": cat,
                "preview": bool(preview_flags[i]) or not usable,
                "related": related_flag, "segmented": segmented,
                "name_score": max(
                    [self._line_quality_score(fname, flag, urls[i])]
                    + ep_scores),
            })
        return candidates

    def _line_quality_score(self, fname, flag, url_group=""):
        """单条内部线的可播画质分 (选线比类+画质, >=1080 档多线全留)。

        显式分辨率 (线名/集名/播放地址的 numresolution 等) 优先;
        无标记时 0 分, 同分保持源内原序 —— 原序是源作者排的可播
        优先序 (如 Jable 快速在稳定前、两者同画质)。预览/音频线
        直接垫底, 有正片线时永不选中。supjav 线名无分辨率, 按已知
        画质/可播性给分: VOE 720/1080 稳定转流, TV 1080 但 PNG
        剥头开销大, ST 直链画质未知, FST 只有 480。
        """
        flag = str(flag or "")
        # 只看首集名: 有些源一条线下挂相关推荐等一串集名, 里面的
        # 数字会误报画质 (如 Jable 快速线下挂相关影片标题)
        ep_names = [ep.rsplit("$", 1)[0] if "$" in ep else ep
                    for ep in str(url_group or "").split("#") if ep.strip()]
        text = flag + " " + (ep_names[0] if ep_names else "")
        if self._is_preview_label(text) or "音频" in text \
                or "audio" in text.lower() or self._is_related_label(flag):
            return -10000
        text = re.sub(r"(超清|高清|蓝光)正片", "正片", text)
        low = text.lower()
        score = 0
        if "fhd" in low or re.search(r"full[\s_-]*hd", low):
            score = max(score, 1080)
        elif re.search(r"(?<![a-z])hd(?![a-z])", low):
            score = max(score, 720)
        elif re.search(r"(?<![a-z])sd(?![a-z])", low):
            score = max(score, 480)
        for m in re.finditer(r"(2160|1440|1080|720|540|480|360|240)",
                             low):
            score = max(score, int(m.group(1)))
        for m in re.finditer(
                r"(?:numresolution|resolution|quality)[=/_-]"
                r"(2160|1440|1080|720|540|480|360|240)", str(url_group or "")):
            score = max(score, int(m.group(1)))
        if "4k" in low or "uhd" in low:
            score = max(score, 2160)
        elif "2k" in low:
            score = max(score, 1440)
        for word, val in (("原画", 1440), ("蓝光", 1440), ("超清", 1080),
                          ("高清", 720), ("标清", 480), ("流畅", 360),
                          ("低清", 360)):
            if word in text:
                score = max(score, val)
        fname_low = str(fname or "").lower()
        if fname_low == "supjav.py":
            tokens = set(re.split(r"[^A-Za-z]+", flag.upper()))
            for token, val in (("VOE", 1080), ("TV", 1000),
                               ("ST", 720), ("FST", 480)):
                if token in tokens:
                    score = max(score, val)
                    break
        elif fname_low == "javfuz.py":
            # 线名无分辨率, 按源内实测: Vidara 含 1080p, F4 720p
            if "vidara" in low:
                score = max(score, 1080)
            elif re.search(r"(?<![A-Za-z0-9])F4(?![A-Za-z0-9])", flag):
                score = max(score, 720)
        elif fname_low == "javyw.py":
            # vidhigh/earnvid embed 的 hls master 实测含 1080p;
            # 其它 embed 族画质未实测, 不编, 保持未知
            if re.search(r"vidhigh|earnvid", str(url_group or ""), re.I):
                score = max(score, 1080)
        if "备用" in text or "backup" in low:
            score -= 30
        return score

    # ---------- 真实画质探测 (ji 2026-12-18) ----------
    # 线名标记会撒谎/缺失: 展开时调子源 playerContent 拿真实播放
    # 地址再探分辨率。预算: 每源总 10s、全部非预览候选都探 (安全
    # 上限 16, 按版本类/标记画质排序, join 切片随剩余候选动态分,
    # 单线至多 7s; daemon 线程 join 超时先放行, 后台探到仍写
    # 缓存/qmap, 下次打开排序即按实探值)。旧版至多探标记画质
    # 前 3 条: 无标记真 1080 线排第 4 就永远探不到、也选不上。
    # 探不到不编: 回落线名标记标「未验」。
    _PROBE_SOURCE_BUDGET = 10.0
    _PROBE_LINE_BUDGET = 7.0
    _PROBE_MAX_LINES = 20

    @staticmethod
    def _quality_tier(width, height):
        """分辨率 -> 画质分: 取短边 (1920x1080/1080x1920 都是 1080)。"""
        try:
            w, h = int(width or 0), int(height or 0)
        except Exception:
            return 0
        if w > 0 and h > 0:
            return min(w, h)
        return max(w, h)

    def _probe_fetch(self, url, headers, timeout, max_bytes,
                     range_spec=None, allow_host=False):
        """限量取播放地址头部: (status, headers小写dict, body, final_url)。

        一律带 Range + 限读, 防 MP4 直链把整片 (数 GB) 拉下来;
        urllib 失败且 allow_host (清单类小文件) 才回落宿主 net.req,
        MP4 不走宿主 —— 宿主 buffer 会整文件回传, 服务器忽略 Range
        时能把详情拖死/耗流量。
        """
        timeout = max(0.5, float(timeout or 0))
        hdrs = {}
        for k, v in (headers or {}).items():
            if v:
                hdrs[str(k)] = str(v)
        hdrs.setdefault("User-Agent", UA)
        if range_spec:
            hdrs["Range"] = range_spec
        status, resp_headers, body, final_url = 0, {}, b"", url
        try:
            import ssl
            import urllib.request
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers=hdrs)
            try:
                resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
            except Exception as e:
                resp = getattr(e, "fp", None)
                if resp is None:
                    raise
            with resp:
                status = int(getattr(resp, "status", 0) or resp.getcode() or 0)
                final_url = resp.geturl() or url
                info = resp.info()
                if info:
                    resp_headers = {str(k).lower(): str(v)
                                    for k, v in info.items()}
                body = resp.read(max_bytes) or b""
            if body and status < 400:
                return status, resp_headers, body, final_url
        except Exception:
            pass
        if allow_host:
            net = getattr(self, "net", None)
            if net is not None:
                try:
                    r = net.req(url, {"headers": hdrs, "cookie": True,
                                      "timeout": int(timeout * 1000),
                                      "buffer": 3})
                    if isinstance(r, dict):
                        code = int(r.get("code") or r.get("status") or 0)
                        content = r.get("content") or b""
                        if isinstance(content, str):
                            content = content.encode("latin1", "ignore")
                        if content and code < 400:
                            return code, {}, content[:max_bytes], url
                except Exception:
                    pass
        return status, resp_headers, body, final_url

    @staticmethod
    def _unwrap_proxy_url(url, headers):
        """localProxy 地址解包回上游真实地址 (type=m3u8&url=..&ref=..,
        合并正片 type=merge&urls=<b64 parts> 取首段)。解不出原样返回。"""
        hdrs = dict(headers or {})
        try:
            parts = urllib.parse.urlsplit(str(url or ""))
            qs = urllib.parse.parse_qs(parts.query)
            host = (parts.hostname or "").lower()
            if host not in ("127.0.0.1", "localhost") and "proxy" not in parts.path:
                return url, hdrs
            ref = (qs.get("ref") or qs.get("referer") or [""])[0]
            org = (qs.get("org") or qs.get("origin") or [""])[0]
            if ref:
                hdrs.setdefault("Referer", ref)
            if org:
                hdrs.setdefault("Origin", org)
            for key in ("url", "u"):
                cand = (qs.get(key) or [""])[0]
                if cand.startswith("http"):
                    return cand, hdrs
            enc = (qs.get("urls") or [""])[0]
            if enc:
                raw = enc + "=" * (-len(enc) % 4)
                items = json.loads(base64.urlsafe_b64decode(raw))
                for it in items or []:
                    if isinstance(it, dict):
                        cand = str(it.get("u") or it.get("url") or "")
                        if it.get("ref"):
                            hdrs.setdefault("Referer", str(it["ref"]))
                    else:
                        cand = str(it or "")
                    if cand.startswith("http"):
                        return cand, hdrs
        except Exception:
            pass
        return url, hdrs

    @staticmethod
    def _sane_dims(w, h):
        return 16 <= w <= 7680 and 16 <= h <= 4320 and \
            0.2 <= (w / float(h)) <= 5.0

    @classmethod
    def _parse_mp4_dims(cls, data):
        """MP4/MOV/fMP4 init: tkhd 末尾宽高 / avc1 等 sample entry。"""
        data = bytes(data or b"")
        best = (0, 0)
        pos = 0
        while True:
            pos = data.find(b"tkhd", pos)
            if pos < 4:
                break
            size = int.from_bytes(data[pos - 4:pos], "big")
            end = pos - 4 + size
            if 32 <= size <= len(data) and end <= len(data):
                w = int.from_bytes(data[end - 8:end - 4], "big") >> 16
                h = int.from_bytes(data[end - 4:end], "big") >> 16
                if cls._sane_dims(w, h) and \
                        cls._quality_tier(w, h) > cls._quality_tier(*best):
                    best = (w, h)
            pos += 4
        if best[0]:
            return best
        for tag in (b"avc1", b"hvc1", b"hev1", b"mp4v", b"av01"):
            pos = 0
            while True:
                pos = data.find(tag, pos)
                if pos < 0 or pos + 36 > len(data):
                    break
                w = int.from_bytes(data[pos + 32:pos + 34], "big")
                h = int.from_bytes(data[pos + 34:pos + 36], "big")
                if cls._sane_dims(w, h) and \
                        cls._quality_tier(w, h) > cls._quality_tier(*best):
                    best = (w, h)
                pos += 4
        return best

    @classmethod
    def _parse_sps_dims(cls, data):
        """TS/fMP4 分片里找 H.264 SPS (Annex B NAL type 7) 解宽高。"""
        data = bytes(data or b"")
        starts = []
        for m in re.finditer(rb"\x00\x00\x00\x01|\x00\x00\x01", data):
            starts.append((m.start(), m.end()))
            if len(starts) > 400:
                break
        for idx, (_s, e) in enumerate(starts):
            if e >= len(data) or (data[e] & 0x1F) != 7:
                continue
            end = starts[idx + 1][0] if idx + 1 < len(starts) else min(len(data), e + 256)
            dims = cls._decode_h264_sps(data[e:end])
            if dims and cls._sane_dims(*dims):
                return dims
        return (0, 0)

    @staticmethod
    def _decode_h264_sps(nal):
        try:
            rbsp = bytearray()
            i = 1  # 跳 NAL header
            while i < len(nal):
                if i + 2 < len(nal) and nal[i:i + 3] == b"\x00\x00\x03":
                    rbsp += b"\x00\x00"
                    i += 3
                else:
                    rbsp.append(nal[i])
                    i += 1
            bits = [0]  # 位指针

            def u(n):
                val = 0
                for _ in range(n):
                    byte = rbsp[bits[0] // 8]
                    val = (val << 1) | ((byte >> (7 - bits[0] % 8)) & 1)
                    bits[0] += 1
                return val

            def ue():
                zeros = 0
                while u(1) == 0:
                    zeros += 1
                    if zeros > 31:
                        raise ValueError("ue")
                return (1 << zeros) - 1 + (u(zeros) if zeros else 0)

            def se():
                v = ue()
                return (v + 1) // 2 if v % 2 else -(v // 2)

            profile = u(8)
            u(8)
            u(8)
            ue()  # sps id
            chroma = 1
            if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138,
                           139, 134, 135):
                chroma = ue()
                if chroma == 3:
                    u(1)
                ue()
                ue()
                u(1)
                if u(1):  # seq_scaling_matrix_present
                    count = 12 if chroma == 3 else 8
                    for _ in range(count):
                        if u(1):
                            size = 16
                            last = nxt = 8
                            for _ in range(size):
                                if nxt:
                                    nxt = (last + se() + 256) % 256
                                last = nxt if nxt else last
            ue()  # log2_max_frame_num
            poc = ue()
            if poc == 0:
                ue()
            elif poc == 1:
                u(1)
                se()
                se()
                for _ in range(ue()):
                    se()
            ue()  # max_num_ref_frames
            u(1)  # gaps
            width_mbs = ue() + 1
            height_map = ue() + 1
            frame_mbs_only = u(1)
            if not frame_mbs_only:
                u(1)
            u(1)  # direct_8x8
            crop_l = crop_r = crop_t = crop_b = 0
            if u(1):  # frame_cropping
                crop_l, crop_r, crop_t, crop_b = ue(), ue(), ue(), ue()
            if chroma == 0:
                sub_w, sub_h = 1, 2 - frame_mbs_only
            elif chroma == 1:
                sub_w, sub_h = 2, 2 * (2 - frame_mbs_only)
            elif chroma == 2:
                sub_w, sub_h = 2, 1 * (2 - frame_mbs_only)
            else:
                sub_w, sub_h = 1, 2 - frame_mbs_only
            width = width_mbs * 16 - (crop_l + crop_r) * sub_w
            height = (2 - frame_mbs_only) * height_map * 16 - \
                (crop_t + crop_b) * sub_h
            return int(width), int(height)
        except Exception:
            return None

    def _probe_hls(self, text, base_url, headers, deadline, depth=0):
        """HLS 清单 -> (宽, 高, 码率, 已实探) 或 None。"""
        variants = []  # (tier, bw, w, h, uri)
        pending = None
        segments, map_uri = [], ""
        encrypted = False  # EXT-X-KEY AES-128: 分片密文探不到 SPS
        for raw in str(text or "").splitlines():
            line = raw.strip()
            if line.startswith("#EXT-X-STREAM-INF:"):
                res = re.search(r"RESOLUTION=(\d+)x(\d+)", line)
                bw = re.search(r"(?:AVERAGE-)?BANDWIDTH=(\d+)", line)
                pending = (int(res.group(1)) if res else 0,
                           int(res.group(2)) if res else 0,
                           int(bw.group(1)) if bw else 0)
            elif line.startswith("#EXT-X-KEY:"):
                if re.search(r"METHOD=(AES-128|SAMPLE-AES)", line):
                    encrypted = True
            elif line.startswith("#EXT-X-MAP:"):
                m = re.search(r'URI="([^"]+)"', line)
                if m and not map_uri:
                    map_uri = urllib.parse.urljoin(base_url, m.group(1))
            elif line and not line.startswith("#"):
                uri = urllib.parse.urljoin(base_url, line)
                if pending is not None:
                    w, h, bw = pending
                    variants.append((self._quality_tier(w, h), bw, w, h, uri))
                    pending = None
                else:
                    segments.append(uri)
        if variants:
            with_res = [v for v in variants if v[0] > 0]
            if with_res:
                _t, bw, w, h, _u = max(with_res, key=lambda v: (v[0], v[1]))
                return w, h, bw, True
            # master 无 RESOLUTION: 钻最高码率变体清单继续探
            if depth < 2:
                _t, bw, _w, _h, uri = max(variants, key=lambda v: v[1])
                got = self._probe_media_url(uri, headers, deadline, depth + 1)
                if got:
                    return got[0], got[1], got[2] or bw, got[3]
            # 变体 URI 里的分辨率标记 (如 /1080/index.m3u8) 只能算未验
            marker = 0
            for _t, _bw, _w, _h, uri in variants:
                for m in re.finditer(r"(2160|1440|1080|720|540|480|360)",
                                     uri):
                    marker = max(marker, int(m.group(1)))
            if marker:
                return 0, marker, max(v[1] for v in variants), False
            return None
        # 媒体清单: fMP4 init (tkhd) 优先, 否则首分片 SPS。
        # AES-128 加密清单 (getav/Jable 实证) 首分片是密文, SPS
        # 必然探不到, 直接放弃分片探测回落未验, 省预算; init
        # 段通常未加密, 仍可探 tkhd。
        for uri, is_init in ((map_uri, True),
                             (segments[0] if segments else "", False)):
            if not uri or time.time() >= deadline:
                continue
            if encrypted and not is_init:
                continue
            _st, _hd, body, _fu = self._probe_fetch(
                uri, headers, min(4.0, deadline - time.time()),
                512 * 1024, range_spec="bytes=0-524287")
            if not body:
                continue
            dims = self._parse_mp4_dims(body) if is_init else \
                (self._parse_mp4_dims(body) if body[4:8] == b"ftyp"
                 else self._parse_sps_dims(body))
            if dims[0]:
                return dims[0], dims[1], 0, True
        return None

    def _probe_media_url(self, url, headers, deadline, depth=0):
        """真实播放地址 -> (宽, 高, 码率, 已实探) 或 None。"""
        if depth > 3 or time.time() >= deadline:
            return None
        url = str(url or "").strip()
        # TVBox 个别源 url 带 @Headers={...} 后缀
        if "@Headers=" in url:
            url, _sep, tail = url.partition("@Headers=")
            try:
                extra = json.loads(urllib.parse.unquote(tail))
                headers = dict(headers or {}, **extra)
            except Exception:
                pass
        url, headers = self._unwrap_proxy_url(url, headers)
        if not url.startswith("http"):
            return None
        path = urllib.parse.urlsplit(url).path.lower()
        timeout = min(4.0, max(0.5, deadline - time.time()))
        if re.search(r"\.(mp4|mov|m4v)$", path):
            _st, hd, body, _fu = self._probe_fetch(
                url, headers, timeout, 2 * 1024 * 1024,
                range_spec="bytes=0-2097151")
            dims = self._parse_mp4_dims(body)
            if dims[0]:
                return dims[0], dims[1], 0, True
            # moov 在文件尾 (未 faststart): 按总长取尾部再探
            total = 0
            m = re.search(r"/(\d+)$", hd.get("content-range", ""))
            if m:
                total = int(m.group(1))
            elif hd.get("content-length", "").isdigit() and _st == 200:
                total = int(hd["content-length"])
            if total > 2 * 1024 * 1024 and time.time() < deadline:
                _st, _hd, tail, _fu = self._probe_fetch(
                    url, headers, min(4.0, deadline - time.time()),
                    2 * 1024 * 1024,
                    range_spec="bytes=%d-%d" % (total - 2 * 1024 * 1024,
                                                total - 1))
                dims = self._parse_mp4_dims(tail)
                if dims[0]:
                    return dims[0], dims[1], 0, True
            return None
        if re.search(r"\.(ts|flv|mkv|webm)$", path):
            _st, _hd, body, _fu = self._probe_fetch(
                url, headers, timeout, 512 * 1024,
                range_spec="bytes=0-524287")
            dims = self._parse_sps_dims(body) if body else (0, 0)
            return (dims[0], dims[1], 0, True) if dims[0] else None
        # 清单类 (m3u8/mpd/txt/无后缀): 小文件, 可回落宿主取
        _st, _hd, body, final_url = self._probe_fetch(
            url, headers, timeout, 512 * 1024, allow_host=True)
        if not body:
            return None
        if body[4:8] == b"ftyp":
            dims = self._parse_mp4_dims(body)
            return (dims[0], dims[1], 0, True) if dims[0] else None
        text = body.decode("utf-8", "ignore")
        if "#EXTM3U" in text:
            return self._probe_hls(text, final_url, headers, deadline, depth)
        if "<MPD" in text:
            best = None
            for m in re.finditer(r"<Representation\b[^>]*>", text):
                tag = m.group(0)
                w = re.search(r'\bwidth="(\d+)"', tag)
                h = re.search(r'\bheight="(\d+)"', tag)
                bw = re.search(r'\bbandwidth="(\d+)"', tag)
                if w and h:
                    cand = (int(w.group(1)), int(h.group(1)),
                            int(bw.group(1)) if bw else 0, True)
                    if best is None or self._quality_tier(cand[0], cand[1]) \
                            > self._quality_tier(best[0], best[1]):
                        best = cand
            return best
        return None

    def _probe_one_line(self, spider, flag, url_group, deadline, ep_id=None):
        """调子源 playerContent 取指定集 (或首个非预览集) 真实地址并探测。"""
        if ep_id is None:
            eps = [ep for ep in str(url_group or "").split("#") if ep.strip()]
            if not eps:
                return None
            chosen = eps[0]
            for ep in eps:
                name = ep.rsplit("$", 1)[0] if "$" in ep else ep
                if not self._is_preview_label(name) and "音频" not in name:
                    chosen = ep
                    break
            ep_id = chosen.rsplit("$", 1)[-1] if "$" in chosen else chosen
        result = spider.playerContent(flag, ep_id, [])
        if not isinstance(result, dict):
            return None
        url = result.get("url") or result.get("playUrl") or ""
        if isinstance(url, (list, tuple)):
            # TVBox 多地址格式 [名, 地址, 名, 地址...] 或纯地址列表
            cands = [str(u) for u in url if str(u).startswith("http")]
            url = cands[0] if cands else ""
        headers = result.get("header") or result.get("headers") or {}
        if not isinstance(headers, dict):
            headers = {}
        url = str(url or "").strip()
        if not url.startswith("http"):
            return None
        if str(result.get("parse")) == "1":
            # 嗅探页: 抓页找明文媒体地址再探, 找不到诚实放弃
            _st, _hd, body, _fu = self._probe_fetch(
                url, headers, min(4.0, max(0.5, deadline - time.time())),
                256 * 1024, allow_host=True)
            m = re.search(r"https?://[^\s\"'<>\\]+\.(?:m3u8|mp4|mpd)"
                          r"[^\s\"'<>\\]*", body.decode("utf-8", "ignore"))
            if not m:
                return None
            headers = dict(headers, Referer=url)
            url = m.group(0)
        return self._probe_media_url(url, headers, deadline)

    def _probe_candidates(self, fname, code, candidates, budget=None):
        """全部非预览候选都探 (上限16) -> {候选key: (宽,高,码率,已实探)}。

        排序先版本类再标记画质: LTX 集先探, 普通 4K 集后探 (选线
        类优先, 普通画质再高也不抢 LTX)。join 切片 = 剩余预算/
        剩余候选, 保证每个候选都被启动探测; 切片内没探完的后台
        继续并写缓存/qmap, 本次选线用标记画质 (标未验), 下次打开
        按实探值。旧版只探标记前 3 条, 第 4 条起真高画质永不入选。"""
        cache = getattr(self, "_quality_probe_cache", None)
        if cache is None:
            cache = self._quality_probe_cache = {}
        order = sorted(
            (c for c in candidates
             if not c["preview"] and not c["related"]),
            key=lambda c: (c["cat"], -c["name_score"],
                           c["flag_i"], c["ep_j"]))
        probed, todo = {}, []
        for cand in order[:self._PROBE_MAX_LINES]:
            hit = cache.get((fname, code.upper(), cand["key"]))
            if hit:
                probed[cand["key"]] = hit
            else:
                todo.append(cand)
        if not todo:
            return probed
        try:
            spider = self._load_spider(fname)
        except Exception:
            return probed
        deadline = time.time() + (self._PROBE_SOURCE_BUDGET
                                  if budget is None else max(0.5, budget))
        # 并行探 (每源至多 3 路): 顺序探 12 个集候选时, 加密清单
        # 每条都要等 fetch 超时, 切片 join 累计烧满整个预算把展开
        # 拖过 25s 总期限 (GetAV 实测单源 12.5s)。并行后总等待
        # 只剩预算本身, 探不到的后台继续写缓存。
        semaphore = threading.Semaphore(3)
        boxes = {}

        def run(cand):
            with semaphore:
                try:
                    got = self._probe_one_line(
                        spider, cand["flag"], "",
                        time.time() + self._PROBE_LINE_BUDGET,
                        ep_id=cand["ep_id"])
                except Exception:
                    got = None
            if got and self._quality_tier(got[0], got[1]) > 0:
                boxes[cand["key"]] = got
                cache[(fname, code.upper(), cand["key"])] = got
                qmap = getattr(self, "_line_quality", None)
                if qmap is not None and got[3]:
                    qmap[(fname, code.upper(), cand["key"])] = (
                        self._quality_tier(got[0], got[1]), True, got[2])

        threads = []
        for cand in todo:
            thread = threading.Thread(target=run, args=(cand,), daemon=True)
            thread.start()
            threads.append(thread)
        for thread in threads:
            thread.join(max(0, deadline - time.time()))
        probed.update(boxes)
        return probed

    # >=1080 档门槛: 实探短边/标记分 >=1000 即 1080 档 (supjav TV
    # 内部 1000 分实为 1080, 实探 1000 高同属此档), 不冒充更高档。
    _HIGH_QUALITY_MIN = 1000

    def _collapse_preferred(self, fname, expanded, code=""):
        """多线结果保留规则 (ji 2026-12-25): 最佳一条 (先版本类,
        LTX 集胜普通高画质, 再画质) + 其余全部 >=1080 档线;
        1080 以下只留最佳一条。相关推荐线永不保留。

        _expand_one_inner 已按此选线; 这里兜住旧缓存/外部注入的
        多线结果。"""
        if not expanded or len(expanded) <= 1:
            return expanded
        kept = [pair for pair in expanded
                if not self._is_related_label(pair[0])]
        if kept:
            expanded = kept
            if len(expanded) <= 1:
                return expanded
        line_cat = getattr(self, "_line_category", None) or {}
        qmap = getattr(self, "_line_quality", None) or {}

        def info(i):
            label, cand_key = expanded[i]
            cat = line_cat.get((fname, str(code or "").upper(), cand_key))
            if cat is None:
                cat = self._version_category(label)
            got = qmap.get((fname, str(code or "").upper(), cand_key))
            q = got[0] if isinstance(got, (list, tuple)) and got else (
                got or self._line_quality_score(fname, label))
            return cat, q or 0

        order = sorted(range(len(expanded)),
                       key=lambda i: (info(i)[0], -info(i)[1], i))
        best_i = order[0]
        return [expanded[i] for i in order
                if i == best_i or info(i)[1] >= self._HIGH_QUALITY_MIN]

    def _expand_one_inner(self, name, fname, code, key, expand_cache):
        # 搜索->详情封顶 (见 _EXPAND_RESOLVE_TIMEOUT): daemon 线程
        # join 超时先放行, 后台继续写 vod 缓存供下次打开。
        box = {}

        def _resolve():
            try:
                box["vod"] = self._resolve_source_vod(fname, code)
            except Exception:
                box["vod"] = None

        thread = threading.Thread(target=_resolve, daemon=True)
        thread.start()
        thread.join(self._resolve_timeout(fname))
        if thread.is_alive():
            return None
        vod = box.get("vod")
        if not vod:
            return None
        # 响应速度到此为止 (搜索->详情), 后面的画质探测不计入,
        # 否则探得越认真、类内速度排序越靠后
        started = (getattr(self, "_expand_started", None) or {}).get(key)
        if started:
            self._record_elapsed(key, started)
        flags = str(vod.get("vod_play_from") or "").split("$$$")
        urls = str(vod.get("vod_play_url") or "").split("$$$")
        count = min(len(flags), len(urls))
        if count <= 0:
            return None
        preview_flags = [self._flag_is_preview(flags[i], urls[i])
                         for i in range(count)]
        cat_map = getattr(self, "_vod_category", None) or {}
        vod_cat = cat_map.get(key)
        if vod_cat is None:
            vod_cat = min(self._version_category(vod.get(k))
                          for k in ("vod_name", "vod_remarks", "vod_class",
                                    "type_name", "vod_tag"))
        candidates = self._line_candidates(
            fname, flags, urls, preview_flags, vod_cat)
        if not candidates:
            return None
        # 真实画质探测: 全部非预览候选, 预算随展开已耗时收紧
        # (合计约 20s 封顶, 下限 3s)。
        probe_budget = self._PROBE_SOURCE_BUDGET
        if started:
            probe_budget = min(probe_budget,
                               max(3.0, 20.0 - (time.time() - started)))
        try:
            probed = self._probe_candidates(
                fname, code, candidates, budget=probe_budget)
        except Exception:
            probed = {}
        title_blob = " ".join(str(vod.get(k) or "") for k in
                              ("vod_name", "vod_remarks"))

        def line_quality(cand):
            """-> (画质分, 已实探, 码率): 实探优先, 否则集/线标记。"""
            got = probed.get(cand["key"])
            if got and self._quality_tier(got[0], got[1]) > 0:
                return self._quality_tier(got[0], got[1]), bool(got[3]), got[2]
            score = cand["name_score"]
            if score <= 0 and cand["kind"] == "flag":
                score = self._line_quality_score(fname, title_blob, "")
            return score, False, 0

        def best_key(cand):
            # 先非预览, 再版本类 (LTX 集胜普通 4K 集), 再画质
            # (实探优先/码率), 最后源内原序。
            q, verified, bw = line_quality(cand)
            return (0 if (cand["preview"] or cand["related"]) else 1,
                    -cand["cat"],
                    0 if cand.get("segmented") else 1,
                    q, 1 if verified else 0, bw,
                    -cand["flag_i"], -cand["ep_j"])
        best = max(candidates, key=best_key)
        # ji 2026-12-25: 一源多条 >=1080 档线全放, 1080 以下只留
        # 最佳一条。额外高清线不得是预览/相关推荐/分段 (分段只是
        # 前半段, 画质再高也不冒充全片线; 分段为唯一最佳时仍保留
        # 并在排序时降权, 见 best_key)。
        selected = [best]
        if not best["preview"] and not best["related"]:
            for cand in sorted(candidates, key=best_key, reverse=True):
                if cand is best or cand["preview"] or cand["related"] \
                        or cand.get("segmented"):
                    continue
                if line_quality(cand)[0] >= self._HIGH_QUALITY_MIN:
                    selected.append(cand)

        def cand_label(cand):
            if cand["kind"] == "ep":
                return name + "·" + (cand["ep_name"] or cand["flag"]
                                     or ("线路%d" % (cand["flag_i"] + 1)))
            if count == 1 and len(selected) == 1 \
                    and not cand["preview"] and not cand["related"]:
                return name
            line = cand["flag"] or ("线路%d" % (cand["flag_i"] + 1))
            if cand["preview"] and not self._is_preview_label(line):
                line = line + "（预览）" if count > 1 else "预览（非完整版）"
            return name + "·" + line

        lines, seen_labels = [], {}
        for cand in selected:
            label = cand_label(cand)
            if label in seen_labels:
                seen_labels[label] += 1
                label = "%s#%d" % (label, seen_labels[label])
            else:
                seen_labels[label] = 1
            lines.append((label, cand["key"]))
        qmap = getattr(self, "_line_quality", None)
        if qmap is None:
            qmap = self._line_quality = {}
        line_cat = getattr(self, "_line_category", None)
        if line_cat is None:
            line_cat = self._line_category = {}
        for cand in candidates:
            qmap[(fname, code.upper(), cand["key"])] = line_quality(cand)
            line_cat[(fname, code.upper(), cand["key"])] = cand["cat"]
        if not best["preview"] and not best["related"]:
            cat_all = getattr(self, "_vod_category", None)
            if cat_all is None:
                cat_all = self._vod_category = {}
            cat_all[key] = best["cat"]
        expand_cache[key] = lines
        return lines

    def _expanded_lines(self, sources, code):
        """详情播放线: 各源内部线路展开为 源·线; 并行+总预算, 超时/失败回落单线。"""
        sources = [(n, f) for n, f in (sources or [])
                   if str(f or "").lower() not in self._HIDDEN_SOURCES]
        def single(name, fname):
            return [(name, "播放$dyn:%s:%s:0" % (fname, code))]
        if not code or not sources:
            ordered = sorted(enumerate(sources),
                               key=lambda pair: self._schedule_key(pair[1][1], pair[0]))
            return [("[普通·画质未知] " + line[0], line[1])
                    for _, (name, fname) in ordered
                    for line in single(name, fname)][:10]
        results = {}
        # 展开调度顺序: 置顶四源先跑, 再 LTX/破解强源, 其余保持
        # 目录序。旧版强源按目录
        # 序排在 13 名后, 冷缓存 25s 预算里被慢源饿死, 详情里一个
        # LTX 都没有 (SNOS-334 实测), 第二次打开靠缓存才出现。
        schedule = [pair[1] for pair in sorted(
            enumerate(sources),
            key=lambda pair: self._schedule_key(pair[1][1], pair[0]))]
        # 不用 ThreadPoolExecutor: 映匣宿主给 executor 提交挂了请求所有权,
        # 详情返回后宿主 drain 会等未完成的 future, 25s 预算形同虚设,
        # 慢源能把详情拖到一分钟以上。daemon 线程不挂所有权, 超时先回
        # 单线, 后台跑完进缓存, 下次打开直接展开。
        try:
            queue_lock = threading.Lock()
            queue_pos = [0]

            def worker():
                while True:
                    with queue_lock:
                        if queue_pos[0] >= len(schedule):
                            return
                        name, fname = schedule[queue_pos[0]]
                        queue_pos[0] += 1
                    started = time.time()
                    try:
                        results[(name, fname)] = self._expand_one(name, fname, code)
                    except Exception:
                        results[(name, fname)] = None
                    finally:
                        # _expand_one 已记真实耗时; 这里兜住被替换/异常路径,
                        # 且不覆盖缓存命中的原始耗时
                        self._record_elapsed((fname, code.upper()), started)

            threads = [threading.Thread(target=worker, daemon=True)
                       for _ in range(min(5, len(schedule)))]
            for t in threads:
                t.start()
            deadline = time.time() + 25
            for t in threads:
                t.join(max(0, deadline - time.time()))
        except Exception:
            deadline = time.time() + 25
            for name, fname in schedule:
                if time.time() > deadline:
                    break
                if (name, fname) not in results:
                    started = time.time()
                    try:
                        results[(name, fname)] = self._expand_one(name, fname, code)
                    finally:
                        self._record_elapsed((fname, code.upper()), started)
        # 排序 (ji 2026-12-25): 置顶四源 MissAV/GetAV/SupJav/Jable
        # 最前, 其内 LTX(0) > 破解(1) > 普通(2) 再画质; 其余源同
        # 类序再画质; 磁力在详情组装处恒排最后不变。每类最多 10
        # 个源, 一源多条 >=1080 档线全放且额外线不占 cap 名额
        # (同源同类只计一次), 1080 以下每源一条。预览-only 与
        # 没找到/超时回落沉普通类末尾, 置顶源也不例外, 不抢正片
        # 名额。
        elapsed_map = getattr(self, "_expand_elapsed", None) or {}
        cat_map = getattr(self, "_vod_category", None) or {}
        qmap = getattr(self, "_line_quality", None) or {}
        line_cat_map = getattr(self, "_line_category", None) or {}
        CAT_NAMES = ("LTX", "破解", "普通")

        def quality_of(fname, cand_key):
            """-> (画质分, 已实探, 码率); 兼容旧缓存的纯 int 分。"""
            got = qmap.get((fname, code.upper(), cand_key))
            if isinstance(got, (list, tuple)) and got:
                return (got[0] or 0,
                        bool(got[1]) if len(got) > 1 else False,
                        got[2] if len(got) > 2 else 0)
            return got or 0, False, 0

        entries = []
        for idx, (name, fname) in enumerate(sources):
            expanded = self._collapse_preferred(
                fname, results.get((name, fname)), code)
            elapsed = elapsed_map.get((fname, code.upper()),
                                      float("inf"))
            front = self._front_index(fname)
            base = {"idx": idx, "name": name, "fname": fname,
                    "elapsed": elapsed,
                    "front_tier": 0 if front < len(self._FRONT_SOURCES) else 1,
                    "front_idx": front,
                    "sink_tier": self._schedule_key(fname, idx)[0]}
            playable = [pair for pair in (expanded or [])
                        if not self._is_preview_label(pair[0])
                        and not self._is_related_label(pair[0])]
            if playable:
                for line_no, (label, cand_key) in enumerate(playable):
                    cat = line_cat_map.get(
                        (fname, code.upper(), cand_key))
                    if cat is None:
                        cat = cat_map.get((fname, code.upper()))
                    if cat is None:
                        cat = 0 if self._source_rank(fname, code) < 2 else 2
                    entries.append(dict(
                        base, cat=cat, sink=0, label=label,
                        cand_key=cand_key, line_no=line_no,
                        quality=quality_of(fname, cand_key)))
            else:
                # 预览-only / 没找到 / 超时: 普通类末尾补位单线。
                # 沉底组里加载瞬间失败 (耗时约 0) 不得排第一。
                if elapsed < 0.5:
                    base["elapsed"] = float("inf")
                label, cand_key = (expanded[0] if expanded
                                   else (name, "0"))
                entries.append(dict(
                    base, cat=2, sink=1, label=label, cand_key=cand_key,
                    line_no=0, quality=quality_of(fname, cand_key)))
        # 正片组: 置顶四源 > 版本类 (LTX>破解>普通) > 画质高->低
        # (同分实探优先/码率) > 响应速度; 沉底组恒在正片之后,
        # 组内调度层级/速度序 (强源回落单线优先占位, javyw 实测)。
        entries.sort(key=lambda e: (
            e["sink"],
            e["front_tier"] if not e["sink"] else 0,
            e["cat"] if not e["sink"] else 0,
            -e["quality"][0] if not e["sink"] else 0,
            0 if e["quality"][1] else 1,
            -e["quality"][2],
            e["sink_tier"] if e["sink"] else 0,
            e["elapsed"], e["idx"], e["line_no"]))
        lines, per_cat, counted = [], [0, 0, 0], set()
        for e in entries:
            # cap 按源计: 同源同类额外 >=1080 线不占名额、不挤掉
            # 其他源; 该源在该类首线才计一个名额。
            count_key = (e["cat"], str(
                self._canon_source(e["fname"]) or "").lower())
            if count_key not in counted:
                if per_cat[e["cat"]] >= 10:
                    continue
                counted.add(count_key)
                per_cat[e["cat"]] += 1
            q, verified, _bw = e["quality"]
            if q > 0 and verified:
                qlabel = "%dp" % q  # 实探实际短边, 如 1080p/720p
            elif q > 0:
                # 未验标记档位归一 (supjav TV 内部 1000 分实为 1080,
                # 备用 -30 同理), 并标未验与实探区分
                tier = next((t for t in (2160, 1440, 1080, 720, 540, 480, 360)
                             if q >= (1000 if t == 1080 else t - 40)), q)
                qlabel = "%dp未验" % tier
            else:
                qlabel = "画质未知"
            prefix = "[%s·%s] " % (CAT_NAMES[e["cat"]], qlabel)
            lines.append((prefix + e["label"],
                          "播放$dyn:%s:%s:%s" % (e["fname"], code,
                                                 e["cand_key"])))
        return lines
    def _play_dynamic(self, fname, code, idx=0, ep_idx=None):
        known = {"missav.py": self._play_missav, "Jable.py": self._play_jable, "18av.py": self._play_av18}
        # 已知源单线且未展开缓存时直连, 不必先通用搜索
        if fname in known and idx == 0 and ep_idx in (None, 0) and (fname, code.upper()) not in getattr(self, "_vod_cache", {}):
            return known[fname](code)
        try:
            spider = self._load_spider(fname)
            vod = self._resolve_source_vod(fname, code)
            if not vod:
                if fname in known:
                    return known[fname](code)
                return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未找到该番号"}
            flags = str(vod.get("vod_play_from") or "").split("$$$")
            urls = str(vod.get("vod_play_url") or "").split("$$$")
            idx = min(max(idx, 0), min(len(flags), len(urls)) - 1)
            eps = self._parse_episodes(urls[idx])
            if ep_idx is not None:
                # 集级候选 (如 GetAV uc-ltx_1080p 集) 必须播指定集;
                # 集号对不上诚实报错, 不回落首集播错版本。
                if not 0 <= ep_idx < len(eps):
                    return {"parse": 0, "url": "", "header": {},
                            "msg": fname + " 集号对不上, 请重新打开详情"}
                ep_id = eps[ep_idx][1]
            else:
                chosen = next((e for e in eps
                               if self._ep_usable(e[0], e[1])),
                              eps[0] if eps else ("", "", ""))
                ep_id = chosen[1]
            result = spider.playerContent(flags[idx], ep_id, [])
            if isinstance(result, dict) and result.get("url"):
                return result
            if fname in known and idx == 0 and ep_idx in (None, 0):
                return known[fname](code)
            return {"parse": 0, "url": "", "header": {}, "msg": fname + " 未取到播放地址"}
        except Exception as e:
            if fname in known and idx == 0 and ep_idx in (None, 0):
                return known[fname](code)
            return {"parse": 0, "url": "", "header": {}, "msg": fname + " 播放失败: %s" % e}

    def _play_missav(self, code):
        code = code.strip().lower()
        for host in ("https://missav.media", "https://missav.fans", "https://missav.ws"):
            try:
                for slug in (code, code + "-uncensored-leak", code + "-chinese-subtitle"):
                    detail, _ = self._get_text(host + "/cn/" + slug)
                    pm = re.search(r"eval\(function\(p,a,c,k,e,d\)\{(.*?)\}\('(.*?)',\s*(\d+),\s*(\d+),\s*'(.*?)'\.split\('\|'\)", detail, re.S)
                    if pm:
                        dec = _unpack_packer(pm.group(2), int(pm.group(3)), int(pm.group(4)), pm.group(5).split('|')).replace(chr(92)+chr(39), chr(39))
                        sm = re.search(r"source1280\s*=\s*['\"]([^'\"]+)['\"]", dec) or re.search(r"source\s*=\s*['\"]([^'\"]+)['\"]", dec)
                        if sm and 'sample' not in sm.group(1):
                            return {"parse": 0, "url": sm.group(1), "header": {"Referer": host + "/"}}
                    mm = re.search(r'hls\.loadSource\(["\']https?://[^/]+/([a-f0-9-]{36})/playlist\.m3u8["\']\)', detail) or re.search(r'https?://(?:[a-z0-9-]+\.)?(?:surrit\.com|sixyik\.com)/([a-f0-9-]{36})/(?:playlist\.m3u8)?', detail)
                    if mm:
                        return {"parse": 0, "url": "https://surrit.com/%s/playlist.m3u8" % mm.group(1), "header": {"Referer": host + "/"}}
                html_text, _ = self._get_text(host + "/cn/search/" + urllib.parse.quote(code))
                m = re.search(r'href="[^"]*/cn/([a-z0-9-]+)"[^>]*>[^<]*' , html_text)
                links = re.findall(r'href="((?:https?://[^"]+)?/cn/[a-z0-9-]+)"', html_text)
                target = ""
                for link in links:
                    if code.replace("-", "") in link.replace("-", ""):
                        target = link
                        break
                if not target and links:
                    continue
                if target.startswith("/"):
                    target = host + target
                detail, _ = self._get_text(target)
                mm = re.search(r'hls\.loadSource\(["\']https?://[^/]+/([a-f0-9-]{36})/playlist\.m3u8["\']\)', detail) or re.search(r'https?://(?:[a-z0-9-]+\.)?(?:surrit\.com|sixyik\.com)/([a-f0-9-]{36})/(?:playlist\.m3u8)?', detail)
                if mm:
                    return {"parse": 0, "url": "https://surrit.com/%s/playlist.m3u8" % mm.group(1), "header": {"Referer": host + "/"}}
            except Exception:
                continue
        return {"parse": 0, "url": "", "header": {}, "msg": "MissAV 未找到该番号"}

    def _play_jable(self, code):
        code = code.strip()
        for host in ("https://jable.sbs", "https://91jable.sbs", "https://jable01.net"):
            try:
                html_text, _ = self._get_text(host + "/search/" + urllib.parse.quote(code) + "/")
                target = ""
                for link in re.findall(r'href="([^"]+/videos/[^"]+/)"', html_text):
                    if code.lower().replace("-", "") in link.lower().replace("-", ""):
                        target = link
                        break
                if not target:
                    continue
                if target.startswith("/"):
                    target = host + target
                detail, _ = self._get_text(target)
                m = re.search(r"hlsUrl\s*=\s*['\"](https?://[^'\"]+\.m3u8[^'\"]*)['\"]", detail)
                if m:
                    return {"parse": 0, "url": m.group(1), "header": {"Referer": host + "/"}}
            except Exception:
                continue
        return {"parse": 0, "url": "", "header": {}, "msg": "Jable 未找到该番号"}

    def _play_av18(self, code):
        host = "https://mjv015.com"
        cookie = "YES_Eighteen=IamOverEighteenYearsOld"
        try:
            html_text, _ = self._get_text(host + "/zh/chinese_search/all/" + urllib.parse.quote(code) + "/1.html", cookie)
            links = re.findall(r'href="([^"]+\.html)"', html_text)
            target = ""
            for link in links:
                if code.lower().replace("-", "") in link.lower().replace("-", ""):
                    target = link
                    break
            if not target:
                return {"parse": 0, "url": "", "header": {}, "msg": "18AV 未找到该番号"}
            if target.startswith("/"):
                target = host + target
            elif not target.startswith("http"):
                target = host + "/" + target
            detail, _ = self._get_text(target, cookie)
            m = re.search(r"mvarr\['[^']+'\]=\[\['[^']*','([^']+)','[^']*','([^']*)'", detail)
            if not m:
                return {"parse": 0, "url": "", "header": {}, "msg": "18AV 详情无播放线路"}
            decoded = self._decode_mvarr_id(m.group(1), detail)
            play_url = urllib.parse.urljoin(target, m.group(2) + decoded)
            play_html, _ = self._get_text(play_url, cookie)
            mm = re.search(r'https?://[^"\' ]+\.m3u8[^"\' ]*', play_html)
            if mm:
                return {"parse": 0, "url": mm.group(0), "header": {"Referer": host + "/"}}
            return {"parse": 1, "url": play_url, "header": {"Referer": host + "/"}}
        except Exception as e:
            return {"parse": 0, "url": "", "header": {}, "msg": "18AV 读取失败: %s" % e}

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

    @classmethod
    def _decode_mvarr_id(cls, encoded, html_text):
        text = html_text or ""
        def global_int(name, default):
            m = re.search(r"\b%s\s*=\s*0*(\d+)\s*;" % name, text)
            return int(m.group(1)) if m else default
        def global_str(name, default):
            m = re.search(r"\b%s\s*=\s*'([^']+)'" % name, text)
            return m.group(1) if m else default
        radix = global_int("hcdeedg252", 2)
        xor_value = global_int("hadeedg252", 13)
        key = global_str("argdeqweqweqwe", "ace1d36a9034bdfa").encode()
        iv = global_str("hdddedg252", "c990f3915245acfc").encode()
        if radix > 25:
            radix = radix % 25
        if radix < 2:
            radix = 21
        separator = chr(radix + 97)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        chars = []
        for group in encoded.split(separator):
            if not group:
                continue
            value = 0
            bad = False
            for ch in group:
                idx = digits.find(ch)
                if idx < 0 or idx >= radix:
                    bad = True
                    break
                value = value * radix + idx
            if not bad:
                chars.append(chr((value ^ xor_value) & 0xFF))
        cipher_b64 = urllib.parse.unquote("".join(chars))
        cipher = base64.b64decode(cipher_b64 + "=" * (-len(cipher_b64) % 4))
        return cls._aes_cbc_decrypt(cipher, key, iv).decode("utf-8", "ignore")

