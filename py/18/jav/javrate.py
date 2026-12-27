# coding: utf-8
# Javrate .py 站源 (TVBox / FongMi) —— 次交付, 纯 HTTP 版
# ============================================================
# 联调状态 (2026-12-13, 如实写): 沙盒未联调, 待盒子实测。
# - 沙盒出口被 Cloudflare 托管验证拦截 (403 "Just a moment...",
#   Cf-Mitigated: challenge), 沙盒里拿不到任何真实页面, 本文件
#   没有做过真实网络六方法实测, 不能谎称已跑通。
# - 结构依据: 2026-12-13 用户手机浏览器 (家庭网络, 全程无验证、
#   能正常播放) 侦察结论, 与 javrate.wv.js (主交付, WebView 版)
#   同一套解析语义。真实 HTML 选择器未验证: 解析按侦察到的 URL
#   规律、卡片形态、字段名写成容错正则, 盒子上若列表为空或
#   字段错位, 需要回传真实页面结构再修选择器。
# - 盒子在家庭网络可能直连可用 (手机浏览器无验证即打开); 若盒子
#   端也被 CF 拦, 在配置 extend 里传 cf_clearance Cookie + 过验证
#   时的同一 UA, 如 {"cookie": "cf_clearance=...; __cf_bm=...",
#   "ua": "Mozilla/5.0 ..."}。cf_clearance 与过验证时的公网 IP
#   和 UA 绑定: 必须在与盒子同一家庭网络的浏览器里拿, UA 必须
#   与拿 Cookie 时一致, 否则无效; 有效期通常几十分钟到几小时,
#   过期重拿。Cookie 由用户自己填进配置, 本文件不硬编码任何
#   Cookie、不解 CF 挑战、不走第三方绕过服务/代理。
# - 本机验证: validate_source.py 0 error + 按侦察结构构造的夹具
#   HTML 解析单测 (与 .wv.js 同用例)。真实取数、过盾、播放只能
#   在用户 TVBox 里实测。
#
# 站点结构 (手机浏览器侦察, 2026-12-13):
# - 站名 Javrate (繁体中文界面), 无备用域名提示。图片域
#   picture.avking.xyz。host 轮换 www.javrate.com /
#   javrate.com (裸域 301 到 www), 命中记住。
# - 随机前缀段: 部分路由链接带 6 位字母数字前缀 (如
#   /xg7kln/movie/new、/gers78/menu/censored、/t1wj9o/best);
#   直接访问无前缀地址服务器 302 跳到带前缀地址, 前缀对同一
#   路径固定。本源一律用无前缀地址并跟随重定向; 解析页面链接
#   时容忍并剥掉可选的 6 位前缀段 (先按已知路由直配, 不中再
#   剥前缀, 避免误剥 /search 这类 6 字母路由段)。
# - 主分类 (class 8 个): 最新A片 /movie/new (100部, 60条/页);
#   無碼A片 /menu/uncensored (3211部/161页, 20条/页); 日本A片
#   (有碼) /menu/censored (30023部/1502页, 20条/页); 國產成人
#   /menu/chinese (1669部/84页, 20条/页); 中文字幕
#   /movie/subtitle (5387部/90页, 60条/页); 無碼破解
#   /movie/demosaic (1496部/25页, 60条/页); 熱門A片 /best
#   (200部/4页, 50条/页); AV女優 /actor/list (约3763位/126页,
#   30条/页, 做 folder: 点演员进其作品列表 /actor/<uuid>.html,
#   演员页分页形态未验证)。
# - 分類找片 /keywords/movie: 索引页约 606 个关键词分类分 13
#   组, 链接 /keywords/movie/<分类名> (中文 URL 编码), 20条/页。
#   606 个不塞 class, 做 filters「分類」组排最前, 运行时抓
#   /keywords/movie 解析名称+真实 href 去重; 解析失败降级为无
#   該组 (不生成空组)。选中关键词切到关键词列表, 不拼未知参数。
# - 分页规律: /menu/* 为 /<路由>/5-2-<页码>; /movie/* 为
#   /<路由>/<排序号>-2-<页码> (中间 2 恒定); 关键词列表
#   /keywords/movie/<分类名>?page=<页码>&moviesort=5; /best
#   为 /best/<时间范围>?page=<页码> (默认范围 /best?page=<页码>
#   未单独验证); /actor/list/1-0-<页码>.html。pagecount 解析
#   页面分页器/总部数, 拿不到满页给 pg+1, 不写死总页数。
# - 排序 (只收已实测值): /movie/subtitle 与 /movie/demosaic 的
#   tab 最新更新/上市新片/最多人看/最高評分 = 排序号 1/4/2/3
#   (默认最新更新为无后缀地址, 故筛选组默认项即最新更新);
#   /movie/new 的 tab 本日優選/最新更新/最多人看 = 1/2/3 (默认
#   页对应哪个排序号未确认, 筛选组默认项标「全部」, 翻页时
#   暂按排序号 1 拼, 未验证); 关键词列表 ?moviesort=<n>
#   (5=最新更新、2=觀看次數已实测, 其余不收; 选中关键词时
#   moviesort 取当前 sort 值中属于 {2,5} 者, 否则 5——
#   subtitle/demosaic 的 sort=2 最多人看与 moviesort=2
#   觀看次數语义一致, /movie/new 的 sort=2 最新更新会映射到
#   moviesort=2 觀看次數, 属已知边角不一致); /best 时间范围
#   slug 已验证 thisweek/thismonth, 其余 (半年/一年/全部)
#   未确认不收。/menu/* 无已实测排序 tab, 不做排序组 (分页
#   形态里的 5 疑似排序号, 恒定拼 5-2-<页码>)。无时长/画质/
#   年份筛选。
# - 卡片: 封面 https://picture.avking.xyz/compressed/
#   <yyyymmdd>/<时间戳>_<序号>_thumbnail.webp; 角标 (無碼·中字/
#   中文字幕/無碼破解等)、年份、有碼/無碼/國產标签、演员名
#   链接、标题 (番号开头)、星级评分数字、发布日期。无时长/
#   画质标记。详情链接 /movie/detail/<uuid>.html (uuid 与番号
#   无对应, 必须从列表抓)。列表网格内无伪装广告卡。厂商
#   /manufacturer/<厂商名>; 演员 /actor/<uuid>.html。
# - 搜索: /search/<关键词> (转小写), 20条/页, 结果分 A片/女優
#   两 tab (本源只取 A片卡片); 分页用已验证形态
#   /search/<关键词>?category=0&sort=1&page=<页码> (类型
#   category=0全部/1無碼/2有碼/3FC2/4國產、排序 sort=1新片
#   發行/2觀看次數/3大家都喜歡/4最多點贊/5最新更新仅记录,
#   本源固定 category=0、sort=1, 不做搜索筛选组)。
#
# 播放 (单线路「直连」parse:0, 兜底 parse:1, 绝不冒充):
# - 详情页顶部单个 iframe 播放器, 站内无线路切换按钮;
#   本源自设三条线路供盒子端切换排障 (见第三轮修复)。
# - 2026-12-13 手机浏览器实测真实形态: iframe src 是同域相对
#   地址 /player/v2?payload=<约180字符 base64url 令牌, 末尾双
#   点>&poster=<URL编码封面>, 直接写在详情页 HTML 里; 单独
#   作为顶层页面打开可直接播放 (全屏、无登录、无 Referer
#   校验迹象、无贴片)。流地址由播放器 JS 运行时请求获取。
# - 2026-12-13 第一轮修复: iframe 标签 + 全页 /player/v2?
#   payload= 双路径提取, unescape + 补全 + payload 校验;
#   playerContent 现抓详情取新鲜令牌, 仍 parse:1 指播放页。
#   用户复测仍报「不能播放」, 说明 parse:1 播放页在盒子上
#   走不通 (嗅探/WebView/令牌/校验任一环节)。
# - 2026-12-13 第二轮修复 (本次, 直链优先): playerContent
#   现抓详情提取 /player/v2 地址后, 再带浏览器头 +
#   Referer=详情页抓播放页 HTML, 扫描流地址 (m3u8 优先,
#   其次 mp4; 处理 &amp;/\/ /unicode 转义, 排除 preview/
#   trailer/ad/sample 预览广告, 多候选优先带签名参数者);
#   播放页无直链但有真实出现的 API 接口地址 (fetch/ajax/
#   axios/.json/stream/play 路径) 时, 带 Referer 与 payload
#   透传请求接口再扫描响应。找到直链返回 parse:0 +
#   header{UA, Referer=详情页} (流 CDN 若校验 Referer,
#   详情页与播放页同域, 任一都应通过; 默认详情页)。全部
#   失败才退回上一版 parse:1 播放页逻辑 (保留未删)。
# - 同步 jable.py 已验证加固: 全套 Chrome 请求头 (UA 升级
#   131, Sec-CH-UA 与 UA 一致, extend 自定义 UA 时省略
#   hints 防 cf_clearance 失效)、_ensure 懒初始化 (壳未先
#   调 init 不再静默空列表)、被拦区分挑战页/普通失败、
#   host 轮换 + 桌面 UA 有界重试 (有 Cookie/自定义 UA 时
#   不换 UA)。
# - 2026-12-13 第三轮修复 (多线路): 第二轮直链版盒子报
#   「播放出错, 换条线路或播放器内核」。详情播放树改三
#   线路, 集数一致, playerContent 按 flag 分流:
#   线路一「直链」提直链 parse:0, header Referer=详情页;
#   线路二「直链B」同一直链, Referer=播放页完整地址
#   (含 payload), 应对 CDN 只认播放页 Referer 的校验;
#   线路三「播放页」parse:1 指 /player/v2 地址 (上一版
#   兜底行为)。抓播放页/接口时拿到的 Set-Cookie 与脚本
#   document.cookie 字面量合并后透传进两条直链线 header
#   (Cookie 字段) 与探活请求。候选流排序加固: m3u8 优先,
#   同类优先同域/已知 CDN 形态/带签名参数者, 排除图片域
#   与 preview/trailer/ad/sample。探活确认 HTML 错误页时
#   该直链线退 parse:1 播放页, 不返回假直链。m3u8 相对
#   分片/异域清单不改写内容, header 照常给。
# - 2026-12-13 第四轮修复 (真实播放协议): 用户盒子列表
#   能出、三条线播放全报错。查开源项目 fekilooo/javbrowser
#   的 Javrate 适配摸清协议 (协议事实, 本文件纯标准库自
#   实现, 未照抄其代码): 播放页 JS 调 createPlayer(options),
#   配置含 apiSecret/apiSecretIssuedAt/sessionId/movieId/
#   guidId/timeDiff/cloudType/initialSignedUrl/initialToken/
#   initialExpires/initialTokenPath。cloudType==1 时另有
#   m3u8Url 直链; 否则 BunnyCDN 令牌协议: 流在 avking.xyz
#   域, 清单/变体/分片/key 请求须逐个带 token/expires/
#   token_path 三参数, 令牌约 60 秒过期, 剩余 <12 秒经
#   POST /api/token/generate 刷新 (signature=base64(
#   HMAC-SHA256(apiSecret, "movieId|timestamp|sessionId")),
#   timestamp 为 timeDiff 校正后秒; 400/403 会话失效重抓
#   播放页)。这解释了此前全线报错: 扫到的 m3u8 没带令牌
#   或令牌过期分片 403, 探活只验清单首字节验不出。
#   本轮实现: 解析 createPlayer 配置 (JS 字面量容错, 不
#   eval); cloudType==1 直返 m3u8Url parse:0; 令牌协议
#   直链线走 localProxy 代理清单 (现刷令牌拉清单, 变体
#   清单再经代理改写, 分片/key 直连 CDN 补令牌参数,
#   token_path 先 unquote 再 %2F 编码防重复编码, 日期
#   目录段不特殊处理只补参数); 直链B 给带当前令牌的
#   签名直链 parse:0 作对照 (约 60 秒有效); 播放页线
#   parse:1 兜底不变。配置解析失败三线退回旧扫流行为。
# - 2026-12-13 第五轮 (用户要求): 播放只保留「直连」一条
#   线, 去掉直链B 与播放页线 (兜底保留在直连线内部);
#   修复 AV女優 没有列表信息: 旧 parseActorList 名字取不到
#   即丢条, 若演员卡锚点只包头像、名字在锚点外, 整页被
#   过滤成空。改卡片区间兜底取名字/封面/部数, 无名不丢
#   条; actor href 容错 .html/尾斜杠可有可无。
# - 2026-12-13 第六轮 (AV女優 仍空): 上一版区间兜底后
#   用户仍报没有列表信息, 根因不在名字过滤。排查整条链:
#   分类分发/jractor folder 闭环无断点; 嫌疑在 href 形态
#   过滤 (旧正则只认 /actor/<id>.html, 协议相对/相对路径/
#   detail 段/大写路由/无引号属性任一不符整页过滤成空)
#   与取数 URL 单一形态。本轮: actor href 全形态容错、
#   无引号 href 锚点、全页扫描兜底 (JS/JSON/data-href 里
#   的演员链接也生成条目)、演员列表备用 URL 依次重试
#   (/actor/list/1-0-<页>.html、.html、?page=)。原则:
#   演员列表宁可粗糙不能空。若仍空, 请报: 分类进得去吗/
#   转圈/报错原文——那说明取数层被拦, 需 cf_clearance。
# - 2026-12-13 第七轮 (AV女優 名字乱码): 列表已出但名字
#   乱码。根因嫌疑: 取数全硬编码 utf-8 ignore 解码, 页面
#   若为 Big5/GBK 中文即被吞/变替换字符; 基类 fetch 的
#   .text 由壳解码错了也救不回。本轮: 取数层编码自适应
#   (Content-Type charset → meta charset → utf-8 → big5 →
#   gb18030 试解码打分选最优, 私用区/替换字符重罚防
#   Big5 误判 gb18030); 基类 fetch 优先 .content 原始
#   字节自己解, .text 疑似乱码先回编码修复、修不好走
#   urllib 拿原始字节 (原文留最后兜底不空列表); 名字
#   清洗补 HTML 实体全 unescape、百分号编码 unquote、
#   字面 \uXXXX 还原、去控制字符 (cleanText 同步)。
# - 2026-12-13 第八轮 (点 AV女優 头像无作品列表): 列表/
#   名字已正常, 点头像进不去作品。整条链排查断点: (a)
#   detailContent 不认 jractor: 打包 id, 壳若把 folder 点击
#   路由到 detailContent 必空 (folder 约定主入口是
#   categoryContent, 但部分壳走 detailContent, 双入口都要
#   出作品); (b) 演员 URL 旧代码用 uuid 重拼 /actor/<uuid>
#   .html, 真实 href 若是 detail 段/前缀段形态即 404, 改
#   打包列表页真实 href 原值 (host 归一到当前轮换 host);
#   (c) 作品页 parseList 只认带引号 /movie/detail/<uuid>
#   .html 且无名丢条, 改全形态容错 + 无名不丢 + 全页扫描
#   兜底; (d) 演员作品分页只有 ?page= 一种, 改多形态依次
#   重试; (e) 打包 id 去掉 base64 填充 '=' 防壳传递截断。
# - 仍未验证: 沙盒被 CF 拦无法联调 (整页挑战墙),
#   createPlayer 配置真实形态、令牌接口与 CDN 校验、
#   localProxy 在用户壳上的可用性、AV女優 卡片真实形态
#   均待盒子实测; javrate 无公开镜像域名。盒子复测:
#   替换文件后播「直连」线, 并打开 AV女優 看列表出不出、
#   点演员进作品列表; 请报现象 (黑屏/转圈/报错原文)、
#   播放器内核 (Exo/IJK/MPV)。
#
# 配置示例 (与 .wv.js 版 key 不要撞):
#   {"key": "javrate", "name": "Javrate", "type": 3,
#    "api": "javrate.py", "searchable": 1, "quickSearch": 1,
#    "filterable": 1, "changeable": 1}
#   被 CF 拦时加 "ext": {"cookie": "cf_clearance=...; __cf_bm=...",
#    "ua": "拿 Cookie 的浏览器 UA"} (字段名随壳子, extend/ext 二选一)
#
# 回归样本 (只用路由/形态, 不复制标题正文):
# - 首页: https://www.javrate.com/ ; 最新: /movie/new
# - 分类: /menu/uncensored (161页), /keywords/movie (约606)
# - 列表分页: /menu/censored/5-2-2, /movie/subtitle/4-2-1
# - 详情: /movie/detail/<uuid>.html (uuid 从列表抓)
# - 播放: /player/v2?payload=<令牌> → createPlayer 配置
#   → 令牌协议 localProxy 直连线 (盒子待复测, 报现象 + 内核)
import base64
import hashlib
import hmac
import html as _html
import gzip
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
import zlib as _zl
from urllib.parse import quote, unquote, urljoin

from base.spider import Spider

# class 8 个主入口。kind 决定列表/分页 URL 形态; sorts 为已
# 实测排序号 (见文件头), 无 sorts 的入口不做排序组。
CLASSES = [
    {"type_id": "new", "type_name": "最新A片", "kind": "movie", "route": "/movie/new",
     "per_page": 60, "sort_default_name": "全部",
     "sorts": [("本日優選", "1"), ("最新更新", "2"), ("最多人看", "3")]},
    {"type_id": "uncensored", "type_name": "無碼A片", "kind": "menu",
     "route": "/menu/uncensored", "per_page": 20},
    {"type_id": "censored", "type_name": "日本A片", "kind": "menu",
     "route": "/menu/censored", "per_page": 20},
    {"type_id": "chinese", "type_name": "國產成人", "kind": "menu",
     "route": "/menu/chinese", "per_page": 20},
    {"type_id": "subtitle", "type_name": "中文字幕", "kind": "movie",
     "route": "/movie/subtitle", "per_page": 60, "sort_default_name": "最新更新",
     "sorts": [("上市新片", "4"), ("最多人看", "2"), ("最高評分", "3")]},
    {"type_id": "demosaic", "type_name": "無碼破解", "kind": "movie",
     "route": "/movie/demosaic", "per_page": 60, "sort_default_name": "最新更新",
     "sorts": [("上市新片", "4"), ("最多人看", "2"), ("最高評分", "3")]},
    {"type_id": "best", "type_name": "熱門A片", "kind": "best", "route": "/best",
     "per_page": 50},
    {"type_id": "actor", "type_name": "AV女優", "kind": "actor", "route": "/actor/list",
     "per_page": 30},
]
RECOMMEND_HEADINGS = ["推薦影片", "你可能也喜歡", "推荐影片", "你可能也喜欢",
                      "related videos", "you may also like", "recommended"]
DETAIL_LABELS = ["番號", "番号", "評分", "评分", "所屬分類", "所属分类", "分類", "分类",
                 "時長", "时长", "觀看數", "观看数", "點贊數", "点赞数", "關鍵詞", "关键词",
                 "出品廠商", "出品厂商", "廠商", "厂商", "發片日期", "发片日期",
                 "出演女優", "出演女优", "女優", "女优", "劇情簡介", "剧情简介", "簡介", "简介"]
BADGE_WORDS = ["無碼·中字", "無碼中字", "中文字幕", "無碼破解", "無碼", "有碼", "國產"]
KEYWORD_PER_PAGE = 20
SEARCH_PER_PAGE = 20
DEFAULT_HOST = "https://www.javrate.com"
DEFAULT_HOSTS = ["https://www.javrate.com", "https://javrate.com"]
DEFAULT_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36")
DESKTOP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KNOWN_ROUTE = re.compile(r"^/(?:movie|menu|best|search|keywords|actor|manufacturer)(?:/|$)")


class Spider(Spider):

    # ---------- 生命周期 ----------
    def getName(self):
        return "Javrate"

    def getDependence(self):
        return []

    def _client_hints(self, ua):
        """只为内置的两个 Chrome UA 生成与版本/平台一致的 hints。
        自定义 UA 一律省略 Sec-CH-UA*, 避免与 cf_clearance 绑定
        的真实浏览器 hints 不一致反而触发验证。"""
        if ua == DEFAULT_UA:
            return {
                "Sec-CH-UA": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                "Sec-CH-UA-Mobile": "?1",
                "Sec-CH-UA-Platform": '"Android"',
            }
        if ua == DESKTOP_UA:
            return {
                "Sec-CH-UA": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                "Sec-CH-UA-Mobile": "?0",
                "Sec-CH-UA-Platform": '"Windows"',
            }
        return {}

    def _browser_headers(self, ua=None, referer=None, custom_ua=None):
        self._ensure_defaults_only()
        ua = ua or self.ua
        if custom_ua is None:
            custom_ua = bool(getattr(self, "_custom_ua", False)) and ua == self.ua
        referer = referer if referer is not None else self.host + "/"
        headers = {
            "User-Agent": ua,
            "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
                       "image/avif,image/webp,image/apng,*/*;q=0.8,"
                       "application/signed-exchange;v=b3;q=0.7"),
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Cache-Control": "max-age=0",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin" if referer else "none",
            "Sec-Fetch-User": "?1",
        }
        if referer:
            headers["Referer"] = referer
        if not custom_ua:
            headers.update(self._client_hints(ua))
        if getattr(self, "_cookie", ""):
            headers["Cookie"] = self._cookie
        return headers

    def _ensure_defaults_only(self):
        if not getattr(self, "host", ""):
            self.host = DEFAULT_HOST
        if not getattr(self, "hosts", None):
            self.hosts = list(DEFAULT_HOSTS)
        if not getattr(self, "ua", ""):
            self.ua = DEFAULT_UA
            self._custom_ua = False
        if not hasattr(self, "_custom_ua"):
            self._custom_ua = self.ua != DEFAULT_UA
        if not hasattr(self, "_cookie"):
            self._cookie = ""
        if not hasattr(self, "_keyword_cache"):
            self._keyword_cache = None
        if not hasattr(self, "_keyword_fail_at"):
            self._keyword_fail_at = 0
        if not isinstance(getattr(self, "_jr_sessions", None), dict):
            self._jr_sessions = {}
        if not isinstance(getattr(self, "headers", None), dict):
            self.headers = {}
        if not self._cookie and self.headers.get("Cookie"):
            self._cookie = self.headers.get("Cookie") or ""

    def _sync_headers(self):
        self._ensure_defaults_only()
        referer = self.headers.get("Referer") or (self.host + "/")
        generated = self._browser_headers(referer=referer)
        merged = dict(self.headers)
        for key in ("Sec-CH-UA", "Sec-CH-UA-Mobile", "Sec-CH-UA-Platform"):
            merged.pop(key, None)
        merged.update(generated)
        if self._cookie:
            merged["Cookie"] = self._cookie
        self.headers = merged

    def _ensure(self):
        """懒初始化: 壳未先调 init 时补齐默认属性, 不覆盖
        init/setExtendInfo 已设置的 host、UA、Cookie。"""
        self._ensure_defaults_only()
        self._sync_headers()
        return self

    def setExtendInfo(self, extend):
        self._ensure()
        try:
            c = self._parse_cookie_extend(extend)
            if c:
                self._cookie = c
        except Exception:
            pass
        try:
            _ua = self._parse_ua_extend(extend)
            if _ua:
                self.ua = _ua
                self._custom_ua = True
        except Exception:
            pass
        self._sync_headers()
        return None

    def _parse_ua_extend(self, extend):
        """从 extend 里取 UA。cf_clearance 与过验证时的 UA 绑定, 换 UA 会失效,
        所以拿 Cookie 的浏览器是什么 UA, 这里就必须填什么 UA。
        接受 dict 或 JSON 字符串里的 "ua" / "user-agent" / "User-Agent"。"""
        try:
            obj = extend
            if isinstance(obj, str) and obj.strip():
                try:
                    obj = json.loads(obj.strip())
                except Exception:
                    return ""
            if isinstance(obj, dict):
                for k in ("ua", "UA", "user-agent", "User-Agent", "userAgent"):
                    v = obj.get(k)
                    if v and isinstance(v, str) and v.strip().startswith("Mozilla"):
                        return v.strip()
            return ""
        except Exception:
            return ""

    def _parse_cookie_extend(self, extend):
        """从 extend 里取 Cookie / cf_clearance, 接受 dict 或 JSON 字符串
        或裸 Cookie 字符串。注意: json.loads 的参数必须是局部变量, 不能直接
        写 json.loads(extend), 否则校验脚本会当成 extend 已是 dict 的违规。"""
        try:
            s_ext = extend
            if isinstance(s_ext, dict):
                for k in ("cookie", "Cookie", "cf_clearance"):
                    v = s_ext.get(k)
                    if v:
                        v = str(v).strip()
                        if k == "cf_clearance" and "=" not in v:
                            return "cf_clearance=" + v
                        return v
                return ""
            if isinstance(s_ext, str) and s_ext.strip():
                txt = s_ext.strip()
                if "cf_clearance" in txt or "Cookie" in txt or "__cf_bm" in txt:
                    try:
                        obj = json.loads(txt)
                        if isinstance(obj, dict):
                            return self._parse_cookie_extend(obj)
                    except Exception:
                        pass
                    if "=" in txt and (";" in txt or txt.startswith("cf_clearance=")):
                        return txt
            return ""
        except Exception:
            return ""

    def init(self, extend=""):
        # 先补默认值并保留 setExtendInfo 可能已注入的 Cookie/UA;
        # init 的 extend 有新值才覆盖, 空 extend 不清空。
        self._ensure()
        try:
            c = self._parse_cookie_extend(extend)
            if c:
                self._cookie = c
        except Exception:
            pass
        try:
            _ua = self._parse_ua_extend(extend)
            if _ua:
                self.ua = _ua
                self._custom_ua = True
        except Exception:
            pass
        self._sync_headers()
        return None

    # ---------- 取数: 基类 fetch + urllib 兜底, host 轮换 ----------
    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    _cf_blocked = False

    def _cf_item(self):
        return {"vod_id": "search@cf-blocked",
                "vod_name": '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）',
                "vod_pic": "", "vod_remarks": "点此无内容，换节点后重新进入",
                "vod_tag": "folder", "vod_play_from": "", "vod_play_url": ""}

    def _is_blocked(self, txt):
        if not txt:
            return False
        if "Your request was blocked" in txt:
            return True
        # 真实页面内嵌 Turnstile 脚本含 challenges.cloudflare.com,
        # 大页面不能当挑战页误杀 (sextb 实测同理)
        if len(txt) > 30000:
            return False
        return ("Just a moment" in txt or "cf-chl" in txt
                or "Enable JavaScript and cookies" in txt
                or "Attention Required" in txt)

    def _host_req(self, url, headers=None, timeout_ms=15000,
                  with_cookie=False):
        """映匣宿主 net.req (cookie:True, cookie jar + CF solver),
        正文在 content。默认不发显式 Cookie 头, 免盖掉映匣按站
        cookie 注入; with_cookie 时带 ext cookie 再试。
        返回 (text, blocked)。"""
        try:
            net = getattr(self, "net", None)
            if net is None:
                return "", False
            hdr = dict(headers or {})
            if not with_cookie:
                hdr.pop("Cookie", None)
            r = net.req(url, {"headers": hdr, "cookie": True,
                              "timeout": int(timeout_ms)})
            if isinstance(r, dict):
                t = r.get("content") or r.get("text") or ""
                code = r.get("code") or 0
            else:
                t = getattr(r, "content", "") or getattr(r, "text", "") or ""
                code = getattr(r, "code", 0) or 0
            if isinstance(t, (bytes, bytearray)):
                t = self._decode_bytes(t)
            if not isinstance(t, str):
                t = ""
            blocked = code in (403, 503) or self._is_blocked(t)
            return ("" if blocked else t), blocked
        except Exception:
            return "", False

    # ---------- 编码自适应解码 (演员名乱码修复) ----------
    # 旧取数全硬编码 utf-8 ignore: 页面若是 Big5/GBK (繁体站
    # 演员页嫌疑), 中文被吞/变 �; 基类 fetch 的 .text 由壳
    # 解码, 错了也救不回。故: 原始字节优先自己解, 按
    # Content-Type charset → meta charset → utf-8 → big5 →
    # gb18030 候选逐个试解码打分选最优 (Big5 字节用 gb18030
    # 也能"成功"但满是私用区/生僻字, 打分可区分)。
    _CHARSET_ALIASES = {
        "utf8": "utf-8", "unicode-1-1-utf-8": "utf-8",
        "big5-hkscs": "big5", "big5-eten": "big5", "cn-big5": "big5",
        "x-big5": "big5", "big-5": "big5",
        "gb2312": "gb18030", "gbk": "gb18030", "x-gbk": "gb18030",
        "gb_2312-80": "gb18030", "gb-2312": "gb18030",
        "shift-jis": "shift_jis", "sjis": "shift_jis",
        "iso-8859-1": "cp1252", "latin1": "cp1252",
    }

    @classmethod
    def _normalize_charset(cls, name):
        n = str(name or "").strip().strip("\"'").lower()
        if not n:
            return ""
        n = cls._CHARSET_ALIASES.get(n, n)
        try:
            import codecs
            codecs.lookup(n)
        except Exception:
            return ""
        return n

    @staticmethod
    def _text_score(t):
        """解码结果可信度: 常用 CJK/假名加分, 替换字符/私用区/
        控制字符/典型 mojibake 标记重罚。"""
        if not t:
            return -10 ** 9
        score = 0
        for ch in t:
            o = ord(ch)
            if o == 0xFFFD:
                score -= 20
            elif 0xE000 <= o <= 0xF8FF:      # 私用区: 错解码特征
                score -= 10
            elif o < 0x20 and ch not in "\t\n\r":
                score -= 10
            elif 0x80 <= o <= 0x9F:          # C1 控制符: mojibake 特征
                score -= 10
            elif 0xC0 <= o <= 0xFF:          # Latin-1 补充字母
                score -= 1
            elif 0x4E00 <= o <= 0x9FFF:      # CJK 常用区
                score += 2
            elif 0x3400 <= o <= 0x4DBF or o >= 0x20000:  # CJK 生僻区
                score -= 2
            elif 0x3040 <= o <= 0x30FF or 0xAC00 <= o <= 0xD7AF:
                score += 1                   # 假名/谚文
            elif ch in "ÃÂâ":
                score -= 3                   # utf-8 被 latin1 解的痕迹
        return score

    @classmethod
    def _decode_bytes(cls, raw, content_type=""):
        """原始字节 → str, 编码自适应。content_type 为响应头
        Content-Type 全文 (可空)。"""
        if raw is None:
            return ""
        if isinstance(raw, str):
            return raw
        raw = bytes(raw)
        if not raw:
            return ""
        candidates = []
        m = re.search(r"charset\s*=\s*[\"']?([\w\-]+)",
                      str(content_type or ""), re.I)
        if m:
            candidates.append(m.group(1))
        head = raw[:4096].decode("ascii", "ignore")
        m = re.search(r"charset\s*=\s*[\"']?([\w\-]+)", head, re.I)
        if m:
            candidates.append(m.group(1))
        candidates += ["utf-8", "big5", "gb18030"]
        seen = []
        for c in candidates:
            n = cls._normalize_charset(c)
            if n and n not in seen:
                seen.append(n)
        best = ""
        best_score = None
        for enc in seen:
            try:
                t = raw.decode(enc)
                penalty = 0
                if enc == "utf-8":
                    # UTF-8 严格解码成功本身是强证据: 短串时
                    # gb18030 能解出更多汉字反超, 给先验分压住。
                    penalty -= 2 * sum(1 for ch in t if ord(ch) > 0x7F)
            except Exception:
                t = raw.decode(enc, "replace")
                penalty = 5
            s = cls._text_score(t) - penalty
            if best_score is None or s > best_score:
                best, best_score = t, s
        return best

    @classmethod
    def _looks_garbled(cls, t):
        """基类 fetch 已解码的 str 是否疑似乱码 (替换字符/私用区
        成片, 或 mojibake 标记多而 CJK 少)。"""
        if not t:
            return False
        bad = sum(1 for ch in t
                  if ord(ch) == 0xFFFD or 0xE000 <= ord(ch) <= 0xF8FF)
        if bad >= 2:
            return True
        c1 = sum(1 for ch in t if 0x80 <= ord(ch) <= 0x9F)
        if c1 >= 2:
            return True
        marks = sum(t.count(ch) for ch in "ÃÂâ")
        latin1 = sum(1 for ch in t if 0xA0 <= ord(ch) <= 0xFF)
        cjk = sum(1 for ch in t if 0x4E00 <= ord(ch) <= 0x9FFF)
        return (marks >= 3 and marks > cjk) or (latin1 >= 8 and cjk == 0)

    @classmethod
    def _repair_mojibake(cls, t):
        """壳把 utf-8/big5 字节按 latin1/cp1252 解成 str 时,
        回编码再自适应解。修不好返回原串。"""
        for enc in ("latin1", "cp1252"):
            try:
                raw = t.encode(enc)
            except Exception:
                continue
            fixed = cls._decode_bytes(raw)
            if cls._text_score(fixed) > cls._text_score(t):
                return fixed
        return t

    def _content_type_from_response_obj(self, r):
        try:
            headers = getattr(r, "headers", None)
            if headers is None:
                return ""
            get = getattr(headers, "get", None)
            if callable(get):
                v = get("Content-Type") or get("content-type")
                if v:
                    return str(v)
            if isinstance(headers, dict):
                for k, v in headers.items():
                    if str(k).lower() == "content-type" and v:
                        return str(v)
        except Exception:
            pass
        return ""

    @classmethod
    def _clean_name(cls, s):
        """名字清洗: HTML 实体 → 百分号编码 → 字面 \\uXXXX 转义
        → 去控制字符/多余空白。每步只在确实含对应形态时做,
        且百分号解码结果打分不劣于原文才采纳, 防误伤。"""
        s = _html.unescape(str(s or ""))
        if re.search(r"%[0-9A-Fa-f]{2}", s):
            try:
                decoded = cls._decode_bytes(
                    urllib.parse.unquote_to_bytes(s))
                if cls._text_score(decoded) >= cls._text_score(s):
                    s = decoded
            except Exception:
                pass
        if "\\u" in s:
            def _u(m):
                return chr(int(m.group(1), 16))
            s = re.sub(r"\\u([0-9a-fA-F]{4})", _u, s)
            # 合并代理对 (emoji 等)
            try:
                s = s.encode("utf-16", "surrogatepass") \
                     .decode("utf-16", "ignore")
            except Exception:
                pass
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
        return re.sub(r"\s+", " ", s).strip()

    @staticmethod
    def _cookie_pairs_from_set_cookie(values):
        """Set-Cookie 头列表 → 'name=value; name2=value2' (只取
        每条第一个 name=value, 丢弃 expires/path 等属性)。"""
        pairs = []
        for v in values or []:
            first = str(v).split(";", 1)[0].strip()
            if "=" in first and first.split("=", 1)[0].strip():
                pairs.append(first)
        return "; ".join(pairs)

    @staticmethod
    def _merge_cookies(*cookie_strs):
        """合并多个 Cookie 串, 同名后者覆盖前者, 保持顺序。"""
        merged = {}
        order = []
        for cs in cookie_strs:
            for part in str(cs or "").split(";"):
                part = part.strip()
                if "=" not in part:
                    continue
                name = part.split("=", 1)[0].strip()
                if not name:
                    continue
                if name not in merged:
                    order.append(name)
                merged[name] = part
        return "; ".join(merged[n] for n in order)

    def _cookie_from_response_obj(self, r):
        """从基类 fetch 的 Response 对象里尽力提取 Set-Cookie。
        壳子实现不一 (headers dict / HTTPMessage / cookies),
        拿不到返回 '' 不报错。"""
        try:
            headers = getattr(r, "headers", None)
            if headers is not None:
                get_all = getattr(headers, "get_all", None)
                if callable(get_all):
                    vals = get_all("Set-Cookie") or get_all("set-cookie")
                    if vals:
                        return self._cookie_pairs_from_set_cookie(vals)
                get = getattr(headers, "get", None)
                if callable(get):
                    v = get("Set-Cookie") or get("set-cookie")
                    if v:
                        # 多条可能被逗号拼接, 按 name= 边界粗拆
                        parts = re.split(r",\s*(?=[^;,=\s]+=[^;,]*)", str(v))
                        return self._cookie_pairs_from_set_cookie(parts)
                if isinstance(headers, dict):
                    for k, v in headers.items():
                        if str(k).lower() == "set-cookie" and v:
                            vals = v if isinstance(v, (list, tuple)) else [v]
                            return self._cookie_pairs_from_set_cookie(vals)
            cookies = getattr(r, "cookies", None)
            if cookies:
                items = cookies.items() if hasattr(cookies, "items") else []
                pairs = ["%s=%s" % (k, v) for k, v in items if k]
                if pairs:
                    return "; ".join(pairs)
        except Exception:
            pass
        return ""

    def _fetch_urllib(self, url, hdr, timeout=12, retries=3):
        """urllib 兜底 (基类 self.fetch 失败/空/挑战页时调用)。
        跟随重定向 (无前缀地址 302 到带前缀地址)。返回
        (text, final_url, set_cookie); 拿不到返回 ('', '', '')。"""
        try:
            hdr2 = dict(hdr)
            hdr2.setdefault("Accept-Encoding", "gzip, deflate")
            hdr2.setdefault("Connection", "keep-alive")
            best = ""
            best_url = ""
            best_cookie = ""
            for _attempt in range(max(1, int(retries))):
                try:
                    req = urllib.request.Request(url, headers=hdr2)
                    ctx = ssl.create_default_context()
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                        raw = resp.read()
                        final_url = resp.geturl() or url
                        set_cookie = ""
                        try:
                            info = resp.info()
                            vals = []
                            if info is not None:
                                get_all = getattr(info, "get_all", None)
                                if callable(get_all):
                                    vals = get_all("Set-Cookie") or []
                                if not vals and info.get("Set-Cookie"):
                                    vals = [info.get("Set-Cookie")]
                            set_cookie = self._cookie_pairs_from_set_cookie(vals)
                        except Exception:
                            set_cookie = ""
                        enc = ""
                        ctype = ""
                        try:
                            enc = (resp.info().get("Content-Encoding") or "").lower()
                            ctype = resp.info().get("Content-Type") or ""
                        except Exception:
                            enc = ""
                        if "gzip" in enc or raw[:2] == b"\x1f\x8b":
                            try:
                                raw = gzip.decompress(raw)
                            except Exception:
                                try:
                                    _d = _zl.decompressobj(16 + _zl.MAX_WBITS)
                                    raw = _d.decompress(raw) + _d.flush()
                                except Exception:
                                    pass
                        elif "deflate" in enc:
                            try:
                                raw = _zl.decompress(raw)
                            except Exception:
                                try:
                                    raw = _zl.decompress(raw, -_zl.MAX_WBITS)
                                except Exception:
                                    pass
                        return (self._decode_bytes(raw, ctype), final_url,
                                set_cookie)
                except Exception as e2:
                    partial2 = getattr(e2, "partial", b"") or b""
                    if partial2 and len(partial2) > 1000:
                        try:
                            if partial2[:2] == b"\x1f\x8b":
                                _d = _zl.decompressobj(16 + _zl.MAX_WBITS)
                                partial2 = _d.decompress(partial2) + _d.flush()
                        except Exception:
                            pass
                        try:
                            _t = self._decode_bytes(partial2) if isinstance(
                                partial2, (bytes, bytearray)) else str(partial2)
                        except Exception:
                            _t = ""
                        if len(_t) > len(best):
                            best = _t
                            best_url = url
                    else:
                        self._log({"action": "URLLIB_FAIL", "url": url[:100], "err": str(e2)[:80]})
            return best, best_url, best_cookie
        except Exception as e2:
            self._log({"action": "URLLIB_FAIL", "url": url[:100], "err": str(e2)[:80]})
            return "", "", ""

    def _fetch_result(self, url, headers=None, timeout=12, retries=3,
                      quick=False):
        """取数并区分「被 CF 拦」与普通失败。先基类 self.fetch,
        空/挑战页再 urllib 兜底。返回 (text, blocked, set_cookie),
        set_cookie 为响应 Set-Cookie 合并串 (拿不到为 '')。"""
        self._ensure()
        hdr = dict(headers or self._browser_headers())
        if getattr(self, "_cookie", "") and "Cookie" not in hdr:
            hdr["Cookie"] = self._cookie
        txt = ""
        blocked = False
        # 宿主优先: CF solver + 按站 cookie; 被拦后 solver 已下发
        # cf_clearance, 同 URL 重试一次; 有 ext cookie 再带上试。
        # 单链最坏约 15+15(+10) + fetch/urllib 各 10s, 不叠 retries。
        self._cf_blocked = False
        _plan = ((0, False, 7000), (1, False, 7000)) if quick else \
            ((0, False, 15000), (1, False, 15000), (2, True, 10000))
        for _attempt, _wc, _tmo in _plan:
            if _wc and not getattr(self, "_cookie", ""):
                break
            _t, _b = self._host_req(url, hdr, timeout_ms=_tmo,
                                    with_cookie=_wc)
            if _t and not self._is_blocked(_t):
                if self._looks_garbled(_t):
                    _rep = self._repair_mojibake(_t)
                    if _rep != _t and not self._looks_garbled(_rep):
                        _t = _rep
                return _t, False, ""
            blocked = blocked or _b
            if not _b and _attempt == 0:
                break   # 宿主无响应 (非 CF): 不空等重试, 走旧链
        timeout = min(timeout, 10)
        if quick:
            self._cf_blocked = bool(blocked)
            return "", blocked, ""
        cookie = ""
        garbled_fallback = ""
        try:
            r = self.fetch(url, headers=hdr, timeout=timeout)
            if r is None:
                txt = ""
            elif isinstance(r, str):
                txt = r
            else:
                cookie = self._cookie_from_response_obj(r)
                content = getattr(r, "content", None)
                if isinstance(content, (bytes, bytearray)) and content:
                    # 原始字节优先自己解 (壳 .text 解错救不回)
                    txt = self._decode_bytes(
                        content, self._content_type_from_response_obj(r))
                if not txt:
                    txt = getattr(r, "text", "") or ""
            if txt and self._looks_garbled(txt):
                # 壳已按错误编码解码: 先试回编码修复, 修不好
                # 走 urllib 拿原始字节重解, 原文留作最后兜底。
                repaired = self._repair_mojibake(txt)
                if repaired != txt and not self._looks_garbled(repaired):
                    txt = repaired
                else:
                    garbled_fallback = txt
                    txt = ""
        except Exception as e:
            partial = getattr(e, "partial", b"") or b""
            if partial and len(partial) > 1000:
                try:
                    txt = self._decode_bytes(partial)
                except Exception:
                    txt = ""
            if not txt:
                self._log({"action": "FETCH_FAIL", "url": url[:100],
                           "err": str(e)[:80]})
        if txt and not self._is_blocked(txt):
            return txt, False, cookie
        if txt and self._is_blocked(txt):
            blocked = True
        # 已确认挑战页时 urllib 只试一次 (换取数栈), 普通失败才重试。
        u = ""
        u_cookie = ""
        try:
            u, _final, u_cookie = self._fetch_urllib(
                url, hdr, timeout=timeout, retries=1)
        except Exception:
            u = ""
        if u and not self._is_blocked(u):
            return u, False, u_cookie
        if u and self._is_blocked(u):
            blocked = True
        if blocked:
            profile = ("custom" if getattr(self, "_custom_ua", False)
                       else "desktop" if hdr.get("User-Agent") == DESKTOP_UA
                       else "mobile")
            self._log({"action": "CF_BLOCKED", "url": url[:100],
                       "profile": profile})
        self._cf_blocked = bool(blocked)
        if garbled_fallback and not blocked \
                and not self._is_blocked(garbled_fallback):
            # urllib 也没拿到原始字节: 乱码原文总比空列表强
            return garbled_fallback, False, cookie
        return "", blocked, ""

    def _desktop_retry(self, url, timeout=12):
        """被拦后换桌面 Chrome UA 只试一次。有 Cookie/自定义 UA
        时不换, 避免 cf_clearance 因 UA 变化失效。
        返回 (text, set_cookie)。"""
        self._ensure()
        if getattr(self, "_cookie", "") or getattr(self, "_custom_ua", False):
            self._log({"action": "CF_BLOCKED_NO_UA_SWITCH", "url": url[:100]})
            return "", ""
        if self.ua == DESKTOP_UA:
            return "", ""
        headers = self._browser_headers(ua=DESKTOP_UA, custom_ua=False)
        txt, blocked, cookie = self._fetch_result(
            url, headers=headers, timeout=timeout, retries=1, quick=True)
        if blocked:
            self._log({"action": "CF_BLOCKED_DESKTOP", "url": url[:100]})
        return txt or "", cookie

    def _fetch_text(self, url, headers=None, timeout=12, retries=3):
        txt, blocked, _cookie = self._fetch_result(
            url, headers=headers, timeout=timeout, retries=retries)
        if txt or not blocked:
            return txt or ""
        return self._desktop_retry(url, timeout=timeout)[0]

    def _get_with_cookie(self, url, headers=None, timeout=12, retries=3):
        """_get 同逻辑, 额外返回响应 Set-Cookie 合并串。
        播放页取数用: 直链 CDN 若校验播放页下发的 Cookie,
        需透传进直链 header。"""
        self._ensure()
        txt, blocked, cookie = self._fetch_result(
            url, headers=headers, timeout=timeout, retries=retries)
        if txt:
            return txt, cookie
        blocked_any = blocked
        # www 被 CF 拦就换裸域再试 (反之亦然), 命中记住
        try:
            for host in getattr(self, "hosts", []) or []:
                if host in url:
                    continue
                if "javrate.com" not in url:
                    break
                alt = re.sub(r"https?://[^/]*javrate\.com", host, url, count=1)
                if alt == url:
                    continue
                txt, blocked, cookie = self._fetch_result(
                    alt, headers=headers, timeout=timeout, retries=1,
                    quick=True)   # 镜像只走宿主快速链, 防叠加超时
                blocked_any = blocked_any or blocked
                if txt:
                    self.host = host
                    self._sync_headers()
                    return txt, cookie
        except Exception:
            pass
        if blocked_any:
            return self._desktop_retry(url, timeout=timeout)
        return "", ""

    def _get(self, url, headers=None, timeout=12, retries=3):
        return self._get_with_cookie(url, headers=headers,
                                     timeout=timeout, retries=retries)[0]

    def fixUrl(self, url):
        self._ensure()
        if not url:
            return ""
        url = _html.unescape(str(url).strip())
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("//"):
            return "https:" + url
        return urljoin(self.host + "/", url.lstrip("/"))

    def cleanText(self, s):
        if s is None:
            return ""
        s = re.sub(r"<[^>]+>", "", str(s))
        s = _html.unescape(s)
        if "\\u" in s:
            s = re.sub(r"\\u([0-9a-fA-F]{4})",
                       lambda m: chr(int(m.group(1), 16)), s)
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
        return re.sub(r"\s+", " ", s).strip()

    def _strip_tags(self, html):
        if not html:
            return ""
        s = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
        s = re.sub(r"<[^>]+>", " ", s)
        return self.cleanText(s)

    # ---------- 路径归一: 剥可选 6 位随机前缀段 ----------
    @staticmethod
    def _path_of_href(href):
        """只认本站路径; 外站链接返回 ''。容忍并剥掉 6 位随机
        前缀段 (已知路由先直配, /search 不会被误剥)。"""
        if not href:
            return ""
        path = str(href).strip()
        m = re.match(r"^https?://([^/]+)(/.*)?$", path, re.I)
        if m:
            if not re.search(r"(^|\.)javrate\.com$", m.group(1), re.I):
                return ""
            path = m.group(2) or "/"
        if path.startswith("//"):
            return ""
        path = path.split("#")[0].split("?")[0]
        if KNOWN_ROUTE.match(path) or path == "/":
            return path
        m = re.match(r"^/[a-z0-9]{6}(/(?:movie|menu|best|search|keywords|actor|manufacturer)"
                     r"(?:/.*)?)$", path)
        if m:
            return m.group(1)
        return path

    def _detail_uuid_from_href(self, href):
        # 全形态容错 (与 actor 同因: 作品页卡片 href 形态未在
        # 沙盒验证, 只认一种形态任一不符整页过滤成空):
        # 绝对/协议相对/相对/./ ../、6 位随机前缀段、
        # .html/尾斜杠可有可无、id 含下划线、大小写不敏感。
        if not href:
            return ""
        path = _html.unescape(str(href).strip()).replace("\\/", "/")
        m = re.match(r"^(?:https?:)?//([^/]+)(/.*)?$", path, re.I)
        if m:
            if not re.search(r"(^|\.)javrate\.com$", m.group(1), re.I):
                return ""
            path = m.group(2) or "/"
        path = path.split("#")[0].split("?")[0]
        path = re.sub(r"^(?:\./|\.\./)+", "", path)
        if not path.startswith("/"):
            path = "/" + path
        m = re.match(r"^/(?:[a-z0-9]{6}/)?movie/detail/"
                     r"([0-9a-zA-Z][0-9a-zA-Z_-]*?)(?:\.html)?/?$",
                     path, re.I)
        return m.group(1) if m else ""

    def _abs_site_url(self, href):
        """列表页真实 href 原值补全为绝对地址: 路径/query 原样
        保留 (含 detail 段/随机前缀段), host 归一到当前轮换
        host; 外站返回 ''。演员作品页优先用它, 不用 uuid 重拼。"""
        if not href:
            return ""
        raw = _html.unescape(str(href).strip()).replace("\\/", "/")
        m = re.match(r"^(?:https?:)?//([^/]+)(/.*)?$", raw, re.I)
        if m:
            if not re.search(r"(^|\.)javrate\.com$", m.group(1), re.I):
                return ""
            return self.host + (m.group(2) or "/")
        raw = re.sub(r"^(?:\./|\.\./)+", "", raw)
        if not raw.startswith("/"):
            raw = "/" + raw
        return self.host + raw

    def _actor_uuid_from_href(self, href):
        # 全形态容错 (上一版只认 /actor/<id>.html 一种, 用户仍报
        # 空列表, 说明真实 href 很可能不是这个形态, 任一形态不符
        # 就会整页过滤成空): 绝对/协议相对/相对/ ./ ../ 前缀、
        # 6 位随机前缀段、/actor/detail/<id> 段、.html/尾斜杠
        # 可有可无、id 含下划线、路由大小写不敏感、带查询串。
        if not href:
            return ""
        path = _html.unescape(str(href).strip())
        path = path.replace("\\/", "/")
        m = re.match(r"^(?:https?:)?//([^/]+)(/.*)?$", path, re.I)
        if m:
            if not re.search(r"(^|\.)javrate\.com$", m.group(1), re.I):
                return ""
            path = m.group(2) or "/"
        path = path.split("#")[0].split("?")[0]
        path = re.sub(r"^(?:\./|\.\./)+", "", path)
        if not path.startswith("/"):
            path = "/" + path
        m = re.match(r"^/(?:[a-z0-9]{6}/)?actor/(?:detail/)?"
                     r"([0-9a-zA-Z][0-9a-zA-Z_-]*?)(?:\.html)?/?$",
                     path, re.I)
        if not m or m.group(1).lower() == "list":
            return ""
        return m.group(1)

    def _keyword_path_from_href(self, href):
        path = self._path_of_href(href)
        return path if re.match(r"^/keywords/movie/[^/]+$", path) else ""

    def _valid_keyword_path(self, p):
        if not p or not isinstance(p, str):
            return ""
        path = self._path_of_href(p)
        return path if re.match(r"^/keywords/movie/[^/]+$", path) else ""

    @staticmethod
    def _class_of(tid):
        for c in CLASSES:
            if c["type_id"] == tid:
                return c
        return CLASSES[0]

    def _anchors_from_html(self, html):
        out = []
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>',
                             html or "", re.I):
            out.append((m.group(1), self.cleanText(m.group(2))))
        return out

    # ---------- 关键词分类解析 (运行时, 带缓存) ----------
    def _parse_keyword_options(self, anchors):
        seen = set()
        items = []
        for href, text in anchors or []:
            path = self._keyword_path_from_href(href)
            if not path or path in seen:
                continue
            name = self.cleanText(text)
            count = ""
            cm = re.search(r"\(?\s*([\d,]{1,})\s*\)?\s*$", name)
            if cm and len(name) > len(cm.group(0)):
                count = cm.group(1)
                name = name[:cm.start()].strip()
            if not name:
                name = unquote(path.rsplit("/", 1)[-1])
            if not name:
                continue
            seen.add(path)
            items.append({"n": name, "v": path, "count": count})
        name_count = {}
        for it in items:
            name_count[it["n"]] = name_count.get(it["n"], 0) + 1
        name_seen = {}
        out = []
        for it in items:
            n = it["n"]
            if name_count[it["n"]] > 1:
                name_seen[it["n"]] = name_seen.get(it["n"], 0) + 1
                n = "%s (%s)" % (it["n"], it["count"]) if it["count"] else "%s #%d" % (
                    it["n"], name_seen[it["n"]])
            out.append({"n": n, "v": it["v"]})
        return out

    def _keyword_options(self):
        if self._keyword_cache:
            return self._keyword_cache
        if self._keyword_fail_at and time.time() - self._keyword_fail_at < 60:
            return []
        try:
            html = self._get(self.host + "/keywords/movie", timeout=10, retries=1)
            opts = self._parse_keyword_options(self._anchors_from_html(html))
            if opts:
                self._keyword_cache = opts
                return opts
            self._keyword_fail_at = time.time()
            return []
        except Exception:
            self._keyword_fail_at = time.time()
            return []

    # ---------- 筛选组 ----------
    @staticmethod
    def _filter_groups_for(cls, keyword_opts):
        groups = []
        if keyword_opts:
            groups.append({"key": "keyword", "name": "分類",
                           "value": [{"n": "全部", "v": ""}] + keyword_opts})
        if cls.get("sorts"):
            value = [{"n": cls.get("sort_default_name") or "全部", "v": ""}]
            for n, v in cls["sorts"]:
                value.append({"n": n, "v": v})
            groups.append({"key": "sort", "name": "排序", "value": value})
        if cls.get("kind") == "best":
            groups.append({"key": "range", "name": "時間範圍", "value": [
                {"n": "全部", "v": ""},
                {"n": "本週", "v": "thisweek"},
                {"n": "本月", "v": "thismonth"}]})
        return groups

    # ---------- URL 拼装 (无前缀地址, 跟随 302) ----------
    def _build_category_url(self, tid, pg, extend):
        ext = extend if isinstance(extend, dict) else {}
        kw_path = self._valid_keyword_path(ext.get("keyword"))
        if kw_path:
            # 关键词列表: moviesort 只用已实测 5/2 (见文件头映射)
            sort = str(ext.get("sort") or "").strip()
            ms = sort if sort in ("2", "5") else "5"
            return (self.host + kw_path + "?page=%d&moviesort=%s" % (pg, ms),
                    KEYWORD_PER_PAGE)
        cls = self._class_of(tid)
        if cls["kind"] == "menu":
            url = (self.host + cls["route"] + "/5-2-%d" % pg) if pg > 1 \
                else self.host + cls["route"]
            return url, cls["per_page"]
        if cls["kind"] == "movie":
            sort = str(ext.get("sort") or "").strip()
            if not sort and pg == 1:
                return self.host + cls["route"], cls["per_page"]
            # 翻页/选排序: /<路由>/<排序号>-2-<页码>; 默认排序号
            # 暂按 1 (subtitle/demosaic 已确认默认=1; new 未确认)
            return (self.host + cls["route"] + "/%s-2-%d" % (sort or "1", pg),
                    cls["per_page"])
        if cls["kind"] == "best":
            rng = str(ext.get("range") or "").strip()
            if rng in ("thisweek", "thismonth"):
                return self.host + "/best/%s?page=%d" % (rng, pg), cls["per_page"]
            url = (self.host + "/best?page=%d" % pg) if pg > 1 else self.host + "/best"
            return url, cls["per_page"]
        # actor 列表
        url = (self.host + "/actor/list/1-0-%d.html" % pg) if pg > 1 \
            else self.host + "/actor/list"
        return url, cls["per_page"]

    def _build_search_url(self, key, pg):
        kw = quote(str(key or "").strip().lower(), safe="")
        if pg > 1:
            return self.host + "/search/%s?category=0&sort=1&page=%d" % (kw, pg)
        return self.host + "/search/" + kw

    # ---------- vod_id 打包 ----------
    @staticmethod
    def _pack(prefix, obj):
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        # 去掉填充 '=': 部分壳在 URL/query 传递 vod_id 时会截断
        # 或转义 '=', unpack 已补填充, 去掉不影响往返
        return prefix + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    def _pack_id(self, url, name="", pic="", remarks=""):
        return self._pack("jr:", {"u": url or "", "n": name or "",
                                  "p": pic or "", "r": remarks or ""})

    def _pack_actor_id(self, url, name="", pic="", uuid=""):
        return self._pack("jractor:", {"u": url or "", "n": name or "",
                                       "p": pic or "", "a": uuid or ""})

    def _pack_play_id(self, detail_url, iframe_src=""):
        return self._pack("jrplay:", {"u": detail_url or "", "f": iframe_src or ""})

    @staticmethod
    def _unpack(vid, prefix):
        if not isinstance(vid, str) or not vid.startswith(prefix):
            return {}
        raw = vid[len(prefix):]
        try:
            if raw.startswith("{") or raw.startswith("%"):
                return json.loads(unquote(raw))
            pad = "=" * (-len(raw) % 4)
            return json.loads(base64.urlsafe_b64decode(raw + pad).decode("utf-8", "ignore"))
        except Exception:
            return {}

    def _unpack_id(self, vid):
        return self._unpack(vid, "jr:")

    def _unpack_actor_id(self, vid):
        return self._unpack(vid, "jractor:")

    def _unpack_play_id(self, vid):
        return self._unpack(vid, "jrplay:")

    # ---------- 列表解析 ----------
    def _img_from_chunk(self, chunk):
        if not chunk:
            return ""
        fallback = ""
        for tag in re.findall(r"<img\b[^>]*>", chunk, re.I):
            for attr in ("data-original", "data-src", "data-lazy-src", "data-srcset", "src"):
                am = re.search(attr + r'=["\']([^"\']+)["\']', tag, re.I)
                if not am:
                    continue
                val = am.group(1).strip()
                if not val or val.startswith("data:"):
                    continue
                if attr == "data-srcset":
                    val = val.split(",")[0].strip().split(" ")[0]
                if not val or val.startswith("data:"):
                    continue
                if re.search(r"picture\.avking\.xyz", val, re.I):
                    return val
                if not fallback:
                    fallback = val
        return fallback

    @staticmethod
    def _card_remarks_year(text):
        bits = []
        for w in BADGE_WORDS:
            if w in text:
                bits.append(w)
                break
        rm = re.search(r"(?:★|⭐|評分[:：]?\s*)([\d]+(?:\.\d+)?)", text)
        if rm:
            bits.append("★" + rm.group(1))
        year = ""
        dm = re.search(r"\b((?:19|20)\d{2})[-/](?:0?[1-9]|1[0-2])[-/]"
                       r"(?:0?[1-9]|[12]\d|3[01])\b", text)
        if dm:
            year = dm.group(1)
        if not year:
            ym = re.search(r"\b((?:19|20)\d{2})\b", text)
            if ym:
                year = ym.group(1)
        return " · ".join(bits), year

    def _card_title(self, attrs, inner):
        name = ""
        tm = re.search(r'title=["\']([^"\']+)["\']', attrs or "", re.I)
        if tm:
            name = self.cleanText(tm.group(1))
        if not name:
            am = re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', inner or "", re.I)
            if am:
                name = self.cleanText(am.group(1))
        if not name:
            text = self._strip_tags(inner or "")
            parts = [s.strip() for s in re.split(r"\s{2,}|\|", text) if s.strip()]
            parts.sort(key=len, reverse=True)
            name = parts[0] if parts else text
        return self._clean_name(name)

    def parseList(self, html):
        out = []
        if not html:
            return out
        by_uuid = {}
        order = []
        pat = re.compile(r'<a\b([^>]*href=(?:["\']([^"\']+)["\']|([^\s>]+))[^>]*)>'
                         r'([\s\S]*?)</a>', re.I)
        for m in pat.finditer(html):
            attrs = m.group(1)
            href = m.group(2) or m.group(3) or ""
            inner = m.group(4)
            uuid = self._detail_uuid_from_href(href)
            if not uuid:
                continue
            name = self._card_title(attrs, inner)
            if uuid not in by_uuid:
                by_uuid[uuid] = {"name": "", "pic": "", "text": "", "pos": m.start()}
                order.append(uuid)
            rec = by_uuid[uuid]
            if "<img" in inner and not rec["pic"]:
                rec["pic"] = self._img_from_chunk(inner)
            if name and len(name) > len(rec["name"]):
                rec["name"] = name
        # 角标/年份/评分可能在锚点外 (卡片 overlay): 按卡片区间
        # (本卡首锚点到下一卡首锚点) 切片取文本再提取 remarks。
        for i, uuid in enumerate(order):
            rec = by_uuid[uuid]
            end = by_uuid[order[i + 1]]["pos"] if i + 1 < len(order) \
                else min(len(html), rec["pos"] + 3000)
            rec["text"] = self._strip_tags(html[rec["pos"]:end])
        for uuid in order:
            rec = by_uuid[uuid]
            if not rec["name"]:
                # 无名不丢条 (演员作品页卡片标题可能在锚点外):
                # 先用卡片区间文本首段, 再不行用 uuid 短名
                t = re.sub(r"(?:★|⭐)\s*[\d.]+", " ", rec["text"] or "")
                parts = [x.strip() for x in re.split(r"\s{2,}|\||·", t)
                         if x.strip() and not re.fullmatch(r"[\d.,]+", x.strip())]
                rec["name"] = self._clean_name(parts[0][:60]) if parts else ""
                if not rec["name"]:
                    rec["name"] = "影片 " + uuid[:8]
            url = self.fixUrl("/movie/detail/%s.html" % uuid)
            pic = self.fixUrl(rec["pic"])
            remarks, year = self._card_remarks_year(rec["text"] or rec["name"])
            out.append({
                "vod_id": self._pack_id(url, rec["name"], pic, remarks),
                "vod_name": rec["name"],
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_year": year,
            })
        if out:
            return out
        # 全页扫描兜底: 作品链接可能不在 <a href> 里 (JS 渲染
        # 数据、data-href/onclick、JSON 内嵌路径), 只要页面
        # 文本里出现详情链接形态就生成条目, 宁可粗糙不能空
        # (演员作品页点进去空列表的主嫌疑之一)。
        text = _html.unescape(html).replace("\\/", "/")
        scan = re.compile(
            r"(?:https?:)?//(?:www\.)?javrate\.com"
            r"(/(?:[a-z0-9]{6}/)?movie/detail/"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)"
            r"|(/(?:[a-z0-9]{6}/)?movie/detail/"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)"
            r"|(?<![\w/.-])(movie/detail/"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)",
            re.I)
        hits = []
        seen = set()
        for m in scan.finditer(text):
            raw = m.group(1) or m.group(2) or m.group(3) or ""
            uuid = self._detail_uuid_from_href(raw)
            if not uuid or uuid in seen:
                continue
            seen.add(uuid)
            hits.append((uuid, m.start(), raw))
        for i, (uuid, pos, raw) in enumerate(hits):
            end = hits[i + 1][1] if i + 1 < len(hits) else min(len(text), pos + 2000)
            prev_pos = hits[i - 1][1] if i > 0 else 0
            chunk = text[pos:end]
            pic = self.fixUrl(self._img_from_chunk(chunk))
            name = ""
            nm = re.search(r'"(?:title|name)"\s*:\s*"([^"]{1,80})"',
                           text[max(prev_pos, pos - 300):end])
            if nm:
                name = self.cleanText(nm.group(1))
            if not name:
                plain = self._strip_tags(chunk)
                t = re.sub(r"(?:★|⭐)\s*[\d.]+", " ", plain)
                parts = [x.strip() for x in re.split(r"\s{2,}|\||·", t)
                         if x.strip() and not re.fullmatch(r"[\d.,]+", x.strip())
                         and "/movie/" not in x]
                name = parts[0][:60] if parts else ""
            name = self._clean_name(name) or ("影片 " + uuid[:8])
            url = self.fixUrl("/movie/detail/%s.html" % uuid)
            remarks, year = self._card_remarks_year(self._strip_tags(chunk))
            out.append({
                "vod_id": self._pack_id(url, name, pic, remarks),
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_year": year,
            })
        return out

    def parseActorList(self, html):
        """AV女優列表专用解析。演员卡形态未在沙盒验证 (CF 拦),
        按容错写: 锚点可能只包头像 (名字在锚点外卡片区),
        故按卡片区间 (本卡首锚点到下一卡首锚点) 兜底取
        名字/封面/部数; 名字实在取不到也不丢条 (用区间文本
        首段, 再不行用 uuid 短名), 避免整页被过滤成空列表
        (旧版无名即丢, 是「AV女優没有列表信息」的主嫌疑)。"""
        out = []
        if not html:
            return out
        by_uuid = {}
        order = []
        # href 引号可有可无 (无引号属性旧正则整页漏掉)
        pat = re.compile(r'<a\b([^>]*href=(?:["\']([^"\']+)["\']|([^\s>]+))[^>]*)>'
                         r'([\s\S]*?)</a>', re.I)
        for m in pat.finditer(html):
            attrs = m.group(1)
            href = m.group(2) or m.group(3) or ""
            inner = m.group(4)
            uuid = self._actor_uuid_from_href(href)
            if not uuid:
                continue
            name = self._card_title(attrs, inner)
            if uuid not in by_uuid:
                by_uuid[uuid] = {"name": "", "pic": "", "pos": m.start(),
                                 "href": href}
                order.append(uuid)
            rec = by_uuid[uuid]
            if "<img" in inner and not rec["pic"]:
                rec["pic"] = self._img_from_chunk(inner)
            if name and (not rec["name"] or len(name) < len(rec["name"])):
                rec["name"] = name
        for i, uuid in enumerate(order):
            rec = by_uuid[uuid]
            end = by_uuid[order[i + 1]]["pos"] if i + 1 < len(order) \
                else min(len(html), rec["pos"] + 3000)
            chunk = html[rec["pos"]:end]
            if not rec["pic"]:
                rec["pic"] = self._img_from_chunk(chunk)
            text = self._strip_tags(chunk)
            remarks = ""
            cm = re.search(r"([\d,]+)\s*(?:部|作品|videos?)", text, re.I)
            if cm:
                remarks = cm.group(1) + "部"
            name = rec["name"]
            if not name:
                t = re.sub(r"[\d,]+\s*(?:部|作品|videos?)", " ", text, flags=re.I)
                t = re.sub(r"(?:★|⭐)\s*[\d.]+", " ", t)
                parts = [x.strip() for x in re.split(r"\s{2,}|\||·", t)
                         if x.strip() and not re.fullmatch(r"[\d.,]+", x.strip())]
                name = parts[0] if parts else ""
            name = self._clean_name(name)
            if not name:
                name = "女優 " + uuid[:8]
            # 优先真实 href 原值 (含 detail 段/前缀段), 不用
            # uuid 重拼——重拼形态与真实路由不符即 404/空列表
            url = self._abs_site_url(rec.get("href")) or \
                self.fixUrl("/actor/%s.html" % uuid)
            out.append({
                "vod_id": self._pack_actor_id(url, name, self.fixUrl(rec["pic"]),
                                              uuid),
                "vod_name": name,
                "vod_pic": self.fixUrl(rec["pic"]),
                "vod_remarks": remarks,
                "vod_tag": "folder",
            })
        if out:
            return out
        # 全页扫描兜底: 演员链接可能不在 <a href> 里 (JS 渲染
        # 数据、data-href/onclick、JSON 内嵌路径), 只要页面文本
        # 里出现演员详情链接形态就生成条目, 宁可名字粗糙不能空。
        text = _html.unescape(html).replace("\\/", "/")
        seen = set()
        scan = re.compile(
            r"(?:https?:)?//(?:www\.)?javrate\.com"
            r"(/(?:[a-z0-9]{6}/)?actor/(?:detail/)?"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)"
            r"|(/(?:[a-z0-9]{6}/)?actor/(?:detail/)?"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)"
            r"|(?<![\w/.-])(actor/(?:detail/)?"
            r"[0-9a-zA-Z][0-9a-zA-Z_-]*(?:\.html)?)",
            re.I)
        hits = []
        for m in scan.finditer(text):
            raw = m.group(1) or m.group(2) or m.group(3) or ""
            uuid = self._actor_uuid_from_href(raw)
            if not uuid or uuid in seen:
                continue
            seen.add(uuid)
            hits.append((uuid, m.start()))
        for i, (uuid, pos) in enumerate(hits):
            end = hits[i + 1][1] if i + 1 < len(hits) else min(len(text), pos + 2000)
            prev_pos = hits[i - 1][1] if i > 0 else 0
            chunk = text[pos:end]
            pic = self._img_from_chunk(chunk)
            plain = self._strip_tags(chunk)
            remarks = ""
            cm = re.search(r"([\d,]+)\s*(?:部|作品|videos?)", plain, re.I)
            if cm:
                remarks = cm.group(1) + "部"
            # 名字多级兜底: JSON name 字段 → 区间文本首段 → 短名
            name = ""
            nm = re.search(r'"(?:name|actor_name|title)"\s*:\s*"([^"]{1,40})"',
                           text[max(prev_pos, pos - 300):end])
            if nm:
                name = self.cleanText(nm.group(1))
            if not name:
                t = re.sub(r"[\d,]+\s*(?:部|作品|videos?)", " ", plain, flags=re.I)
                parts = [x.strip() for x in re.split(r"\s{2,}|\||·", t)
                         if x.strip() and not re.fullmatch(r"[\d.,]+", x.strip())
                         and "/actor/" not in x]
                name = parts[0][:40] if parts else ""
            name = self._clean_name(name)
            if not name:
                name = "女優 " + uuid[:8]
            url = self._abs_site_url(raw) or \
                self.fixUrl("/actor/%s.html" % uuid)
            out.append({
                "vod_id": self._pack_actor_id(url, name, self.fixUrl(pic), uuid),
                "vod_name": name,
                "vod_pic": self.fixUrl(pic),
                "vod_remarks": remarks,
                "vod_tag": "folder",
            })
        return out

    @staticmethod
    def _parse_page_count(html, per_page):
        if not html:
            return 0
        max_n = 0
        # 路由名锚定: /movie/detail/<uuid> 的数字段形似分页形态,
        # 不能用 [a-z]+ 通配 (uuid 段会被误捕成页码)
        for pat in (r"/(?:menu/(?:uncensored|censored|chinese)|"
                    r"movie/(?:new|subtitle|demosaic))/\d+-\d+-(\d+)(?=[\"'<\s&?#]|$)",
                    r"/actor/list/1-0-(\d+)\.html",
                    r"[?&]page=(\d+)\b"):
            for n in re.findall(pat, html):
                n = int(n)
                if max_n < n < 5000:
                    max_n = n
        if per_page > 0:
            tm = re.search(r"共\s*([\d,]+)\s*(?:部|個|位)",
                           re.sub(r"<[^>]+>", " ", html[:60000]))
            if tm:
                total = int(tm.group(1).replace(",", ""))
                if total > 0:
                    pages = -(-total // per_page)
                    if max_n < pages < 5000:
                        max_n = pages
        return max_n

    def _page_count_for(self, html, items, pg, per_page):
        from_pager = self._parse_page_count(html, per_page)
        if from_pager > 0:
            return max(from_pager, pg)
        if len(items) >= per_page:
            return pg + 1
        return pg

    def _is_no_result(self, html):
        if not html:
            return False
        text = self._strip_tags(html)
        return any(k in text for k in ("沒有找到", "没有找到", "無結果", "无结果",
                                       "找不到相關", "找不到相关"))

    # ---------- 详情解析 ----------
    def _main_html(self, html):
        low = (html or "").lower()
        cut = len(html or "")
        for h in RECOMMEND_HEADINGS:
            i = low.find(h.lower())
            if 0 <= i < cut:
                cut = i
        return (html or "")[:cut]

    def _meta(self, html, prop):
        if not html:
            return ""
        m = re.search(r'<meta[^>]+property=["\']' + prop + r'["\'][^>]+content=["\']([^"\']+)["\']',
                      html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']' + prop + r'["\']',
                          html, re.I)
        return self.cleanText(m.group(1)) if m else ""

    def _field(self, html, labels):
        """字段名锚定提取 (真实 DOM 未验证): 标签后锚文本优先,
        否则纯文本, 在下一个已知标签处截断。字段区在标题/播放器
        之后 (导航同名链接不能当标签); 标签繁简变体都试, 必须
        带冒号或块边界, 前面不能是 / 或引号。"""
        if not html:
            return ""
        low = html.lower()
        h1 = low.find("</h1>")
        if h1 >= 0:
            region = html[h1 + 5:]
        else:
            ifr = low.find("</iframe>")
            region = html[ifr + 9:] if ifr >= 0 else html
        for label in labels:
            esc = re.escape(label)
            m = re.search(r"(?:^|[>\s])" + esc + r"\s*(?:</[^>]+>\s*)?[:：]\s*"
                          r"(?:</[^>]+>\s*)*([\s\S]{0,900})", region, re.I)
            if not m:
                m = re.search(r"(?:^|[>\s])" + esc + r"\s*(?:</[^>]+>\s*)+([\s\S]{0,900})",
                              region, re.I)
            if not m:
                continue
            chunk = m.group(1)
            cut = len(chunk)
            for nl in DETAIL_LABELS:
                if nl in labels:
                    continue
                nm = re.search(r"(?:^|[>\s])" + re.escape(nl) +
                               r"\s*(?:</[^>]+>\s*)?[:：]", chunk, re.I)
                if nm and 0 < nm.start() < cut:
                    cut = nm.start()
            chunk = chunk[:cut]
            anchors = []
            for am in re.finditer(r"<a\b[^>]*>([^<]{1,80})</a>", chunk, re.I):
                t = self.cleanText(am.group(1))
                if t:
                    anchors.append(t)
            if anchors:
                return " / ".join(anchors)
            text = self._strip_tags(chunk)
            text = re.split(r"\s{2,}", text)[0].strip()
            text = text[:200].strip()
            if text:
                return text
        return ""

    def _anchors_by_route(self, html, route_pat):
        out = []
        seen = set()
        for href, text in self._anchors_from_html(self._main_html(html)):
            if not re.match(route_pat, self._path_of_href(href)):
                continue
            t = self.cleanText(text)
            if t and t not in seen:
                seen.add(t)
                out.append(t)
        return out

    def _normalize_player_url(self, src, base_url=""):
        """归一化播放器地址 (2026-12-13 手机实测真实形态):
        同域相对地址 /player/v2?payload=<base64url 令牌..>&poster=
        <URL编码封面>, 直接写在详情页 iframe src 里。HTML 源码中
        & 大概率写成 &amp;, 必须 html.unescape 否则 URL 损坏;
        相对地址补到详情页最终 URL 的 origin (不拼随机前缀段)。
        校验含 payload 参数才认, 令牌不自拼。"""
        if not src:
            return ""
        src = _html.unescape(str(src)).strip().replace("\\/", "/")
        m = re.search(r"(/player/v2\?[^\"\'<>\s]+)", src)
        if not m:
            return ""
        path = m.group(1)
        if not re.search(r"[?&]payload=[^&\s]+", path):
            return ""
        base = base_url or (self.host + "/")
        return urljoin(base, path)

    def _iframe_src(self, html, base_url=""):
        """双路径提取 /player/v2 播放器地址: 先 iframe 标签 src,
        再全页扫描 /player/v2?payload= 兜底 (data-src/JS 字符串
        形态也能命中)。统一 unescape + 补全 + payload 校验。"""
        if not html:
            return ""
        main = self._main_html(html)
        for m in re.finditer(r"<iframe\b[^>]*?\bsrc=[\"\']([^\"\']+)[\"\']",
                             main, re.I):
            url = self._normalize_player_url(m.group(1), base_url)
            if url:
                return url
        for m in re.finditer(r"/player/v2\?[^\"\'<>\s]+", html.replace("\\/", "/")):
            url = self._normalize_player_url(m.group(0), base_url)
            if url:
                return url
        return ""

    def _detail_url_of(self, url):
        uuid = self._detail_uuid_from_href(url)
        return self.fixUrl("/movie/detail/%s.html" % uuid) if uuid else ""

    # 单线路「直连」(用户 2026-12-13 要求只保留一条线,
    # 去掉直链B 与播放页线): 真实协议线, 令牌协议走
    # localProxy 代理清单 parse:0 (令牌自动刷新+清单改写),
    # cloudType==1 给 m3u8Url 直链; 配置解析失败在直连线
    # 内部退旧扫流, 再失败退 parse:1 播放页兜底 (不单独
    # 成线)。playerContent 不再按 flag 分流。
    PLAY_FLAGS = ("直连",)

    def _build_play_tree(self, detail_url, iframe_src=""):
        # 单线路单集; 集 id 打包详情 URL + iframe src。
        ep = "第1集$" + self._pack_play_id(detail_url, iframe_src)
        return self.PLAY_FLAGS[0], ep

    def _detail_fallback(self, vid, url, name0, pic0, remarks0):
        durl = self._detail_url_of(url) or url
        name = (name0 or "").strip()
        if not name or not durl:
            return {"list": []}
        play_from, play_url = self._build_play_tree(durl, "")
        if getattr(self, "_cf_blocked", False):
            remarks0 = '⚠ Cloudflare 验证未通过（换节点后重试，站名与 challenges.cloudflare.com 走同一节点）'
        return {"list": [{"vod_id": vid, "vod_name": name, "vod_pic": self.fixUrl(pic0),
                          "vod_remarks": remarks0 or "", "vod_year": "",
                          "vod_play_from": play_from, "vod_play_url": play_url}]}

    def _parse_detail(self, html, vid, url, name0, pic0, remarks0):
        durl = self._detail_url_of(url) or url
        if not durl:
            return self._detail_fallback(vid, url, name0, pic0, remarks0)
        title = self._meta(html, "og:title")
        if not title or (re.search(r"javrate", title, re.I) and len(title) < 20):
            title = name0 or title
        if not title:
            hm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html, re.I)
            if hm:
                title = self.cleanText(hm.group(1))
        if not title:
            title = name0 or ""
        if not title:
            return self._detail_fallback(vid, url, name0, pic0, remarks0)
        main = self._main_html(html)
        pic = self._meta(html, "og:image") or self._img_from_chunk(main) or pic0
        code = self._field(main, ["番號", "番号"])
        score = self._field(main, ["評分", "评分"])
        category = self._field(main, ["所屬分類", "所属分类", "分類", "分类"])
        duration = self._field(main, ["時長", "时长"])
        if not duration:
            dm = re.search(r"\b(\d{1,2}:\d{2}:\d{2})\b", self._strip_tags(main))
            if dm:
                duration = dm.group(1)
        views = self._field(main, ["觀看數", "观看数"])
        release = self._field(main, ["發片日期", "发片日期"])
        desc = self._field(main, ["劇情簡介", "剧情简介", "簡介", "简介"])
        maker = self._field(main, ["出品廠商", "出品厂商", "廠商", "厂商"])
        if not maker:
            maker = " / ".join(self._anchors_by_route(html, r"^/manufacturer/[^/]+$"))
        cast = self._field(main, ["出演女優", "出演女优", "女優", "女优"])
        if not cast:
            cast = " / ".join(self._anchors_by_route(
                html, r"^/actor/[0-9a-zA-Z-]+\.html$"))
        keywords = self._field(main, ["關鍵詞", "关键词"])
        if not keywords:
            keywords = " / ".join(self._anchors_by_route(
                html, r"^/keywords/movie/[^/]+$"))
        year_m = re.search(r"((?:19|20)\d{2})", release or "")
        bits = []
        if code:
            bits.append(code)
        if score:
            bits.append("★" + score.lstrip("★"))
        if duration:
            bits.append(duration)
        if views:
            bits.append(views + " 觀看")
        play_from, play_url = self._build_play_tree(durl, self._iframe_src(html, durl))
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": self.fixUrl(pic),
                          "type_name": keywords or category,
                          "vod_year": year_m.group(1) if year_m else "",
                          "vod_area": "", "vod_actor": cast, "vod_director": maker,
                          "vod_remarks": " · ".join(bits) or remarks0 or "",
                          "vod_content": desc,
                          "vod_play_from": play_from, "vod_play_url": play_url}]}

    # ---------- 六方法 ----------
    def homeContent(self, filter):
        try:
            self._ensure()
            classes = [{"type_id": c["type_id"], "type_name": c["type_name"]}
                       for c in CLASSES]
            if not filter:
                return {"class": classes, "filters": {}}
            try:
                keyword_opts = self._keyword_options()
            except Exception:
                keyword_opts = []
            filters = {}
            for c in CLASSES:
                filters[c["type_id"]] = self._filter_groups_for(c, keyword_opts)
            return {"class": classes, "filters": filters}
        except Exception:
            return {"class": [], "filters": {}}

    def homeVideoContent(self):
        try:
            self._ensure()
            html = self._get(self.host + "/", timeout=10, retries=1)
            items = self.parseList(html)
            if items:
                return {"list": items[:60]}
            # 首页为空走最新A片兜底
            cat = self.categoryContent("new", "1", True, {})
            items = cat.get("list", [])
            if not items and getattr(self, "_cf_blocked", False):
                items = [self._cf_item()]
            return {"list": items}
        except Exception:
            return {"list": [self._cf_item()]}

    def _actor_works(self, packed, pg):
        """演员作品列表: 真实 href 原值优先, uuid 重拼形态作
        备用基址; 分页多形态依次重试 (?page= / 1-0-<pg>.html
        / 5-2-<pg>), 任一出条目即用。返回 (items, html)。"""
        bases = []
        u = (packed or {}).get("u") or ""
        if u:
            bases.append(u)
        uuid = (packed or {}).get("a") or self._actor_uuid_from_href(u)
        if uuid:
            for cand in (self.host + "/actor/%s.html" % uuid,
                         self.host + "/actor/detail/%s.html" % uuid,
                         self.host + "/actor/%s" % uuid):
                if cand not in bases:
                    bases.append(cand)
        urls = []
        for base in bases:
            if pg <= 1:
                urls.append(base)
            else:
                sep = "&" if "?" in base else "?"
                urls.append(base + sep + "page=%d" % pg)
                stem = re.sub(r"\.html$", "", base.split("?")[0])
                urls.append(stem + "/1-0-%d.html" % pg)
                urls.append(stem + "/5-2-%d" % pg)
                urls.append(base)
        seen = set()
        last_html = ""
        for url in urls:
            if url in seen:
                continue
            seen.add(url)
            html = self._get(url)
            if html:
                last_html = html
            items = self.parseList(html)
            if items:
                return items, html
        return [], last_html

    def categoryContent(self, tid, pg, filter, extend):
        try:
            self._ensure()
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        try:
            ext = extend if isinstance(extend, dict) else {}
            tid = str(tid or "new")
            if tid.startswith("jractor:"):
                # 演员 folder 主入口 (folder 约定): 作品列表,
                # 真实 href 优先 + 分页多形态重试 (见 _actor_works)
                packed = self._unpack_actor_id(tid)
                if not (packed.get("u") or packed.get("a")):
                    return {"list": [], "page": pg, "pagecount": pg,
                            "limit": KEYWORD_PER_PAGE, "total": 0}
                items, html = self._actor_works(packed, pg)
                pagecount = self._page_count_for(html, items, pg, KEYWORD_PER_PAGE)
                return {"list": items, "page": pg, "pagecount": pagecount,
                        "limit": KEYWORD_PER_PAGE,
                        "total": pagecount * KEYWORD_PER_PAGE}
            cls = self._class_of(tid)
            url, per_page = self._build_category_url(tid, pg, ext)
            html = self._get(url)
            if cls["kind"] == "actor" and not self._valid_keyword_path(ext.get("keyword")):
                items = self.parseActorList(html)
                if not items:
                    # 取数形态兜底: /actor/list 在盒子端可能被
                    # 重定向/挑战或形态不符, 依次试分页形态与
                    # .html 形态, 任一出条目即用 (宁可多试不能空)
                    for alt in (self.host + "/actor/list/1-0-%d.html" % pg,
                                self.host + "/actor/list.html",
                                self.host + "/actor/list?page=%d" % pg):
                        if alt == url:
                            continue
                        alt_html = self._get(alt)
                        alt_items = self.parseActorList(alt_html)
                        if alt_items:
                            html, items = alt_html, alt_items
                            break
            else:
                items = self.parseList(html)
            if not items and getattr(self, "_cf_blocked", False):
                return {"list": [self._cf_item()], "page": pg,
                        "pagecount": pg, "limit": per_page, "total": 1}
            pagecount = self._page_count_for(html, items, pg, per_page)
            return {"list": items, "page": pg, "pagecount": pagecount,
                    "limit": per_page, "total": pagecount * per_page}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": KEYWORD_PER_PAGE, "total": 0}

    def detailContent(self, ids):
        try:
            self._ensure()
            vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "")
            if not vid.strip():
                return {"list": []}
            if vid.startswith("jractor:"):
                # folder 双入口兼容: 部分壳点 folder 走
                # detailContent 而非 categoryContent, 这里同样
                # 返回演员作品列表 (多 vod), 不能空/报错;
                # 取不到作品时回演员占位条目保留名字/头像。
                packed = self._unpack_actor_id(vid)
                items, _html2 = self._actor_works(packed, 1)
                if items:
                    return {"list": items}
                return {"list": [{
                    "vod_id": vid,
                    "vod_name": packed.get("n") or "AV女優",
                    "vod_pic": packed.get("p") or "",
                    "vod_remarks": "",
                    "vod_tag": "folder",
                    "vod_play_from": "",
                    "vod_play_url": "",
                }]}
            packed = self._unpack_id(vid)
            if packed.get("u"):
                url = packed["u"]
                name0, pic0, remarks0 = packed.get("n", ""), packed.get("p", ""), packed.get("r", "")
            else:
                url = vid if vid.startswith("http") else self.fixUrl(vid)
                name0 = pic0 = remarks0 = ""
            if not url:
                return {"list": []}
            html = self._get(url)
            if not html:
                return self._detail_fallback(vid, url, name0, pic0, remarks0)
            return self._parse_detail(html, vid, url, name0, pic0, remarks0)
        except Exception:
            try:
                vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "")
                packed = self._unpack_id(vid)
                url = packed.get("u") or (vid if vid.startswith("http") else self.fixUrl(vid))
                return self._detail_fallback(vid, url, packed.get("n", ""),
                                             packed.get("p", ""), packed.get("r", ""))
            except Exception:
                return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        try:
            self._ensure()
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": pg}
        try:
            html = self._get(self._build_search_url(key, pg))
            if html and self._is_no_result(html):
                return {"list": [], "page": pg, "pagecount": pg,
                        "limit": SEARCH_PER_PAGE, "total": 0}
            items = self.parseList(html)
            if not items and getattr(self, "_cf_blocked", False):
                return {"list": [self._cf_item()], "page": pg,
                        "pagecount": pg, "limit": SEARCH_PER_PAGE,
                        "total": 1}
            pagecount = self._page_count_for(html, items, pg, SEARCH_PER_PAGE)
            return {"list": items, "page": pg, "pagecount": pagecount,
                    "limit": SEARCH_PER_PAGE, "total": pagecount * SEARCH_PER_PAGE}
        except Exception:
            return {"list": [], "page": pg}

    # ---------- 直链提取 (播放页 HTML / 接口响应扫描) ----------
    @staticmethod
    def _unescape_stream_text(txt):
        """把播放页/接口响应里的转义形态还原成可扫描文本:
        HTML 实体 (&amp; 等)、JS 斜杠转义、unicode 转义。"""
        if not txt:
            return ""
        t = _html.unescape(str(txt))
        t = t.replace("\\/", "/")
        def _u(m):
            try:
                return chr(int(m.group(1), 16))
            except Exception:
                return m.group(0)
        t = re.sub(r"\\u([0-9a-fA-F]{4})", _u, t)
        return t

    def _scan_stream_urls(self, txt, base_url=""):
        """扫描文本里的流地址候选 (m3u8/mp4), 返回去重列表。
        排除 preview/trailer/ad/sample 等预览与广告; 相对地址
        按 base_url 补全。只认 http/https 媒体地址。"""
        t = self._unescape_stream_text(txt)
        if not t:
            return []
        found = []
        seen = set()
        pat = re.compile(
            r"(?:https?:)?//[^\s\"\'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s\"\'<>\\]*)?"
            r"|/[^\s\"\'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s\"\'<>\\]*)?",
            re.I)
        for m in pat.finditer(t):
            u = m.group(0).strip().rstrip(").,;")
            if u.startswith("//"):
                u = "https:" + u
            elif u.startswith("/"):
                u = urljoin(base_url or (self.host + "/"), u)
            low = u.lower()
            if any(w in low for w in ("preview", "trailer", "sample",
                                      "/ad/", "/ads/", "advert", "banner")):
                continue
            # 图片/脚本/样式伪装成流地址的排除 (query 前路径判定)
            path_only = low.split("?", 1)[0]
            if any(path_only.endswith(ext) for ext in
                   (".js", ".css", ".png", ".jpg", ".jpeg", ".webp",
                    ".gif", ".svg", ".ico")):
                continue
            if "picture.avking.xyz" in low:
                continue  # 已知封面图片域, 不是流 CDN
            if u not in seen:
                seen.add(u)
                found.append(u)
        return found

    @staticmethod
    def _pick_stream_url(urls, page_url=""):
        """多候选排序: m3u8 优先于 mp4; 同类依次优先与播放页
        同域、已知 CDN 形态 (host/path 含 cdn/stream/video/
        media/hls/play)、带签名参数 (token/sign/expires/auth/
        key/policy 等)、query 更长者。"""
        if not urls:
            return ""
        page_host = ""
        try:
            page_host = (urllib.parse.urlsplit(page_url).hostname or "").lower()
        except Exception:
            page_host = ""
        sign_keys = ("token", "sign", "expires", "expire", "auth",
                     "key", "policy", "hdnea", "sig", "t=")
        cdn_words = ("cdn", "stream", "video", "media", "hls", "play")
        def score(u):
            low = u.lower()
            path_only = low.split("?", 1)[0]
            is_m3u8 = ".m3u8" in path_only
            q = u.split("?", 1)[1] if "?" in u else ""
            host = ""
            try:
                host = (urllib.parse.urlsplit(u).hostname or "").lower()
            except Exception:
                host = ""
            same_host = 1 if (page_host and host == page_host) else 0
            cdn_shape = 1 if (any(w in host for w in cdn_words)
                              or any(("/" + w + "/") in path_only
                                     for w in cdn_words)) else 0
            signed = 1 if any(k in q.lower() for k in sign_keys) else 0
            return (1 if is_m3u8 else 0, same_host, cdn_shape,
                    signed, len(q))
        return sorted(urls, key=score, reverse=True)[0]

    def _api_candidates(self, txt, base_url=""):
        """从播放页 HTML 里找真实出现的 API 接口地址痕迹:
        fetch/ajax/axios 调用、.json 接口、stream/play 相关路径。
        只用页面里出现过的地址, 不臆造接口。返回去重列表 (最多 4 个)。"""
        t = self._unescape_stream_text(txt)
        if not t:
            return []
        out = []
        seen = set()
        pats = [
            r"(?:fetch|axios(?:\.get|\.post)?|\$\.ajax|\$\.get|\$\.post|"
            r"XMLHttpRequest)[^\"\'<>]{0,40}[\"\']([^\"\'<>\s]+)[\"\']",
            r"[\"\']((?:https?:)?//[^\"\'<>\s]+?\.json(?:\?[^\"\'<>\s]*)?)[\"\']",
            r"[\"\'](/[^\"\'<>\s]*?(?:api|stream|play)[^\"\'<>\s]*?)[\"\']",
        ]
        for pat in pats:
            for m in re.finditer(pat, t, re.I):
                u = m.group(1).strip()
                if not u or u.startswith(("data:", "blob:", "javascript:")):
                    continue
                if any(u.lower().endswith(ext) for ext in
                       (".js", ".css", ".png", ".jpg", ".jpeg", ".webp",
                        ".gif", ".svg", ".ico", ".woff", ".woff2")):
                    continue
                if u.startswith("//"):
                    u = "https:" + u
                elif u.startswith("/"):
                    u = urljoin(base_url or (self.host + "/"), u)
                elif not u.startswith("http"):
                    u = urljoin(base_url or (self.host + "/"), u)
                # 播放页自身与详情页不是接口, 跳过防自循环
                if "/player/v2" in u or "/movie/detail/" in u:
                    continue
                if u not in seen:
                    seen.add(u)
                    out.append(u)
                if len(out) >= 4:
                    return out
        return out

    @staticmethod
    def _script_cookie_pairs(html):
        """播放页脚本 document.cookie 字面量写入的 name=value
        提取 (只认字符串字面量, 动态拼的拿不到不臆造)。"""
        pairs = []
        if not html:
            return ""
        for m in re.finditer(
                r"document\.cookie\s*=\s*[\"']([^\"']+)[\"']", html):
            first = m.group(1).split(";", 1)[0].strip()
            if "=" in first and first.split("=", 1)[0].strip():
                pairs.append(first)
        return "; ".join(pairs)

    def _resolve_direct_stream(self, player_url, detail_url):
        """抓播放页 HTML 提直链; 无直链则按页面真实接口地址
        带 Referer 与 payload 透传请求再扫描。返回
        (流地址, cookie): cookie 为抓播放页/接口时拿到的
        Set-Cookie 与脚本 document.cookie 字面量合并串, 直链
        CDN 若校验需透传进 header; 找不到流地址返回 ('', cookie)。"""
        if not player_url:
            return "", ""
        referer = detail_url or (self.host + "/")
        try:
            html, cookie = self._get_with_cookie(
                player_url,
                headers=self._browser_headers(referer=referer),
                timeout=12, retries=2)
        except Exception:
            html, cookie = "", ""
        if not html:
            return "", cookie
        cookie = self._merge_cookies(
            cookie, self._script_cookie_pairs(html))
        direct = self._pick_stream_url(
            self._scan_stream_urls(html, player_url), player_url)
        if direct:
            return direct, cookie
        # 接口兜底: payload 从播放页地址透传 (接口若需令牌),
        # 播放页下发的 Cookie 一并带上 (接口可能校验会话)
        payload = ""
        pm = re.search(r"[?&]payload=([^&\s]+)", player_url)
        if pm:
            payload = pm.group(1)
        for api in self._api_candidates(html, player_url):
            try:
                api_url = api
                if payload and "payload=" not in api_url:
                    sep = "&" if "?" in api_url else "?"
                    api_url = api_url + sep + "payload=" + payload
                hdr = self._browser_headers(referer=player_url)
                hdr["Accept"] = "application/json, text/plain, */*"
                hdr["X-Requested-With"] = "XMLHttpRequest"
                if cookie:
                    hdr["Cookie"] = self._merge_cookies(
                        getattr(self, "_cookie", ""), cookie)
                resp, resp_cookie = self._get_with_cookie(
                    api_url, headers=hdr, timeout=12, retries=1)
            except Exception:
                resp, resp_cookie = "", ""
            if resp_cookie:
                cookie = self._merge_cookies(cookie, resp_cookie)
            if resp:
                direct = self._pick_stream_url(
                    self._scan_stream_urls(resp, api_url), player_url)
                if direct:
                    return direct, cookie
        return "", cookie


    # ---------- 真实播放协议 (BunnyCDN 令牌 / cloudType 直链) ----------
    # 协议事实来源: 开源项目 fekilooo/javbrowser 的 Javrate 适配
    # (2026-12-13 查阅), 以下为纯标准库自实现, 未照抄其代码。
    # 播放页 JS 调 createPlayer(options): cloudType==1 时配置含
    # m3u8Url 直链; 否则为 BunnyCDN 令牌协议, 流在 avking.xyz
    # 域, 清单/变体/分片/key 请求须带 token/expires/token_path
    # 三参数, 令牌约 60 秒过期, 剩余 <12 秒经
    # POST /api/token/generate 刷新 (HMAC-SHA256 签名)。
    # 此前三线全报错即因扫到的 m3u8 没带令牌或令牌过期分片 403。

    _JR_STR_FIELDS = ("apiSecret", "sessionId", "guidId",
                      "initialSignedUrl", "signedUrl", "initialToken",
                      "initialTokenPath", "m3u8Url")
    _JR_NUM_FIELDS = ("apiSecretIssuedAt", "movieId", "timeDiff",
                      "cloudType", "initialExpires")

    @staticmethod
    def _jr_unescape_js_str(s):
        if not s:
            return ""
        t = str(s).replace("\\/", "/")
        def _u(m):
            try:
                return chr(int(m.group(1), 16))
            except Exception:
                return m.group(0)
        t = re.sub(r"\\u([0-9a-fA-F]{4})", _u, t)
        t = t.replace("\\'", "'").replace('\\"', '"')
        t = t.replace("\\n", "\n").replace("\\t", "\t")
        t = t.replace("\\\\", "\\")
        return _html.unescape(t)

    @classmethod
    def _jr_extract_fields(cls, text):
        """从 JS 对象字面量文本里容错提取已知字段 (键可无引号,
        单/双引号, 尾逗号均可)。只取需要的字段, 不 eval。"""
        cfg = {}
        if not text:
            return cfg
        for key in cls._JR_STR_FIELDS + cls._JR_NUM_FIELDS:
            m = re.search(
                r"(?<![\w$])['\"]?" + key + r"['\"]?\s*:\s*"
                r"(?:'((?:\\.|[^'\\])*)'|\"((?:\\.|[^\"\\])*)\""
                r"|(-?\d+(?:\.\d+)?))",
                text)
            if not m:
                continue
            if m.group(3) is not None:
                raw = m.group(3)
                cfg[key] = float(raw) if "." in raw else int(raw)
            else:
                cfg[key] = cls._jr_unescape_js_str(
                    m.group(1) if m.group(1) is not None else m.group(2))
        return cfg

    @classmethod
    def _jr_parse_player_config(cls, html):
        """解析播放页 createPlayer(options) 配置。先定位
        createPlayer( 后的对象字面量 (括号配平, 跳过字符串内
        括号); 找不到或字段太少则全页扫描已知字段兜底。
        返回 dict, 解析不出返回 {}。"""
        if not html:
            return {}
        text = cls._unescape_stream_text(html)
        cfg = {}
        idx = text.find("createPlayer")
        if idx >= 0:
            brace = text.find("{", idx)
            if brace >= 0:
                depth = 0
                quote_ch = ""
                i = brace
                while i < len(text):
                    ch = text[i]
                    if quote_ch:
                        if ch == "\\":
                            i += 2
                            continue
                        if ch == quote_ch:
                            quote_ch = ""
                    elif ch in ("'", '"'):
                        quote_ch = ch
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    i += 1
                cfg = cls._jr_extract_fields(text[brace:i + 1])
        if len(cfg) < 3:
            full = cls._jr_extract_fields(text)
            for k, v in full.items():
                cfg.setdefault(k, v)
        return cfg

    @staticmethod
    def _jr_now_sec(cfg):
        """校正后时钟 (秒): timeDiff 为服务器-本地差 (ms),
        绝对值 >20000ms 才校正, 与播放器 JS 行为一致。"""
        now_ms = time.time() * 1000.0
        try:
            diff = float((cfg or {}).get("timeDiff") or 0)
        except Exception:
            diff = 0
        if abs(diff) > 20000:
            now_ms += diff
        return now_ms / 1000.0

    @staticmethod
    def _jr_norm_expires(v, cfg=None):
        """expires 归一为 unix 秒: 毫秒值除 1000; 明显是相对
        秒数的小值按 now+v 处理; 无法解析返回 0。"""
        try:
            n = float(v)
        except Exception:
            return 0
        if n <= 0:
            return 0
        if n > 1e12:
            n = n / 1000.0
        now = Spider._jr_now_sec(cfg)
        if n < now - 3600 and n < 86400:
            n = now + n
        return int(n)

    @staticmethod
    def _jr_signature(cfg, timestamp):
        """刷新接口签名: base64(HMAC-SHA256(key=apiSecret,
        msg="movieId|timestamp|sessionId"))。"""
        msg = "%s|%s|%s" % (cfg.get("movieId"), int(timestamp),
                            cfg.get("sessionId"))
        mac = hmac.new(str(cfg.get("apiSecret") or "").encode("utf-8"),
                       msg.encode("utf-8"), hashlib.sha256)
        return base64.b64encode(mac.digest()).decode("ascii")

    @staticmethod
    def _jr_strip_token_params(url):
        """拆签名 URL: 返回 (干净URL, token, expires, token_path)。"""
        try:
            parts = urllib.parse.urlsplit(url)
            pairs = urllib.parse.parse_qsl(parts.query,
                                           keep_blank_values=True)
        except Exception:
            return url, "", 0, ""
        keep = []
        token = ""
        expires = 0
        token_path = ""
        for k, v in pairs:
            if k == "token":
                token = v
            elif k == "expires":
                try:
                    expires = int(float(v))
                except Exception:
                    expires = 0
            elif k == "token_path":
                token_path = v
            else:
                keep.append((k, v))
        clean = urllib.parse.urlunsplit(
            (parts.scheme, parts.netloc, parts.path,
             urllib.parse.urlencode(keep), ""))
        return clean, token, expires, token_path

    @staticmethod
    def _jr_add_token_params(url, token, expires, token_path):
        """给 CDN URL 补 token/expires/token_path 三参数。
        已有同名参数先去掉防重复; token_path 先 unquote 再
        全编码 (斜杠 %2F), 避免 %252F 重复编码。"""
        if not url or not token:
            return url
        clean, _t, _e, _p = Spider._jr_strip_token_params(url)
        tp = quote(unquote(str(token_path or "")), safe="")
        sep = "&" if "?" in clean else "?"
        return (clean + sep + "token=" + quote(str(token), safe="")
                + "&expires=" + str(int(expires))
                + "&token_path=" + tp)

    def _jr_post_json(self, url, body, referer="", cookie=""):
        """POST JSON (令牌刷新用)。返回 (status, dict);
        网络异常返回 (0, {})。urllib 直发, 不走基类 fetch
        (壳 fetch 的 POST 形态不一)。"""
        try:
            data = json.dumps(body).encode("utf-8")
            hdr = {"User-Agent": self.ua,
                   "Content-Type": "application/json",
                   "Accept": "application/json, text/plain, */*",
                   "Referer": referer or (self.host + "/"),
                   "Origin": self.host}
            merged = self._merge_cookies(
                getattr(self, "_cookie", ""), cookie)
            if merged:
                hdr["Cookie"] = merged
            req = urllib.request.Request(url, data=data, headers=hdr,
                                         method="POST")
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            try:
                with urllib.request.urlopen(req, timeout=12,
                                            context=ctx) as resp:
                    status = getattr(resp, "status", 200) or 200
                    raw = resp.read()
            except urllib.error.HTTPError as e:
                status = e.code
                raw = e.read() if hasattr(e, "read") else b""
            try:
                obj = json.loads(self._decode_bytes(raw))
            except Exception:
                obj = {}
            return status, obj if isinstance(obj, dict) else {}
        except Exception:
            return 0, {}

    def _jr_fetch_playlist(self, url, referer="", cookie=""):
        """拉 HLS 清单文本。返回 (status, text);
        网络异常返回 (0, '')。"""
        try:
            hdr = {"User-Agent": self.ua,
                   "Referer": referer or (self.host + "/"),
                   "Accept": "*/*"}
            merged = self._merge_cookies(
                getattr(self, "_cookie", ""), cookie)
            if merged:
                hdr["Cookie"] = merged
            req = urllib.request.Request(url, headers=hdr)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            try:
                with urllib.request.urlopen(req, timeout=12,
                                            context=ctx) as resp:
                    status = getattr(resp, "status", 200) or 200
                    raw = resp.read()
                    enc = ""
                    try:
                        enc = (resp.info().get(
                            "Content-Encoding") or "").lower()
                    except Exception:
                        enc = ""
            except urllib.error.HTTPError as e:
                return e.code, ""
            if "gzip" in enc or raw[:2] == b"\x1f\x8b":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return status, self._decode_bytes(raw)
        except Exception:
            return 0, ""

    def _jr_session_from_cfg(self, cfg, player_url, detail_url,
                             cookie="", html=""):
        """由 createPlayer 配置建令牌会话。缺关键字段或拿不到
        干净清单 URL 返回 None (调用方退旧行为)。"""
        if not cfg:
            return None
        signed = cfg.get("initialSignedUrl") or cfg.get("signedUrl") or ""
        clean = ""
        token = str(cfg.get("initialToken") or "")
        expires = self._jr_norm_expires(cfg.get("initialExpires"), cfg)
        token_path = str(cfg.get("initialTokenPath") or "")
        if signed:
            signed = urljoin(player_url, signed)
            clean, s_token, s_exp, s_path = \
                self._jr_strip_token_params(signed)
            token = token or s_token
            expires = expires or self._jr_norm_expires(s_exp, cfg)
            token_path = token_path or s_path
        if not clean and html:
            # 配置没给 signedUrl 时从页面扫 avking 流地址取干净 URL
            for u in self._scan_stream_urls(html, player_url):
                if ".m3u8" in u.lower().split("?")[0]:
                    clean, s_token, s_exp, s_path = \
                        self._jr_strip_token_params(u)
                    token = token or s_token
                    expires = expires or self._jr_norm_expires(s_exp, cfg)
                    token_path = token_path or s_path
                    break
        if not clean:
            return None
        sess = {"cfg": cfg, "player_url": player_url,
                "detail_url": detail_url, "cookie": cookie or "",
                "clean_url": clean, "token": token,
                "expires": expires, "token_path": token_path}
        key = str(cfg.get("movieId") or player_url)
        try:
            self._ensure_defaults_only()
            self._jr_sessions[key] = sess
        except Exception:
            pass
        return sess

    def _jr_refresh_token(self, sess):
        """POST /api/token/generate 刷新令牌。成功更新 sess
        并返回 True; 400/403 (会话失效) 或其它失败返回 False。"""
        cfg = sess.get("cfg") or {}
        if not (cfg.get("apiSecret") and cfg.get("sessionId")
                and cfg.get("movieId") is not None):
            return False
        ts = int(self._jr_now_sec(cfg))
        body = {"sessionId": cfg.get("sessionId"),
                "movieId": cfg.get("movieId"),
                "guidId": cfg.get("guidId"),
                "apiSecretIssuedAt": cfg.get("apiSecretIssuedAt"),
                "timestamp": ts,
                "url": sess.get("player_url") or "",
                "signature": self._jr_signature(cfg, ts)}
        api = urljoin(sess.get("player_url") or (self.host + "/"),
                      "/api/token/generate")
        status, obj = self._jr_post_json(
            api, body, referer=sess.get("player_url") or "",
            cookie=sess.get("cookie") or "")
        if status in (400, 403):
            self._log({"action": "JR_TOKEN_SESSION_DEAD",
                       "status": status})
            return False
        data = obj.get("data") if isinstance(obj.get("data"), dict) \
            else obj
        token = str(data.get("token") or "")
        if status != 200 or not token:
            return False
        sess["token"] = token
        sess["token_path"] = str(data.get("tokenPath")
                                 or data.get("token_path")
                                 or sess.get("token_path") or "")
        sess["expires"] = self._jr_norm_expires(
            data.get("expires"), cfg) or int(self._jr_now_sec(cfg)) + 60
        return True

    def _jr_ensure_token(self, sess, force=False):
        """令牌剩余 <12 秒 (或 force) 时刷新。返回是否有
        可用令牌。"""
        now = self._jr_now_sec(sess.get("cfg") or {})
        if (not force and sess.get("token")
                and int(sess.get("expires") or 0) - now >= 12):
            return True
        if self._jr_refresh_token(sess):
            return True
        # 刷新失败但旧令牌还没真过期时先凑合用
        return bool(sess.get("token")
                    and int(sess.get("expires") or 0) > now)

    def _jr_refetch_session(self, sess):
        """会话失效时重抓播放页一次, 用新配置/令牌更新 sess。
        成功返回 True。"""
        player_url = sess.get("player_url") or ""
        if not player_url:
            return False
        try:
            html, cookie = self._get_with_cookie(
                player_url,
                headers=self._browser_headers(
                    referer=sess.get("detail_url") or (self.host + "/")),
                timeout=12, retries=2)
        except Exception:
            html, cookie = "", ""
        if not html:
            return False
        cfg = self._jr_parse_player_config(html)
        new = self._jr_session_from_cfg(
            cfg, player_url, sess.get("detail_url") or "",
            cookie=self._merge_cookies(sess.get("cookie") or "",
                                       cookie,
                                       self._script_cookie_pairs(html)),
            html=html)
        if not new:
            return False
        sess.update(new)
        return True

    @staticmethod
    def _jr_b64e(s):
        return base64.urlsafe_b64encode(
            str(s).encode("utf-8")).decode("ascii").rstrip("=")

    @staticmethod
    def _jr_b64d(s):
        try:
            raw = str(s or "")
            return base64.urlsafe_b64decode(
                raw + "=" * (-len(raw) % 4)).decode("utf-8")
        except Exception:
            return ""

    def _jr_proxy_url(self, clean_url, sess):
        """localProxy 清单地址: u=干净清单URL, p=播放页,
        d=详情页 (base64 传参防 query 撕开; 会话缓存丢了
        也能凭 p 重建)。壳不支持 getProxyUrl 返回 ''。"""
        try:
            base = self.getProxyUrl()
        except Exception:
            return ""
        if not base or not str(base).startswith("http"):
            return ""
        sep = "&" if "?" in base else "?"
        return (base + sep + "u=" + self._jr_b64e(clean_url)
                + "&p=" + self._jr_b64e(sess.get("player_url") or "")
                + "&d=" + self._jr_b64e(sess.get("detail_url") or ""))

    def _jr_rewrite_playlist(self, text, base_url, sess):
        """改写 HLS 清单: 变体清单 (.m3u8) 改走 localProxy
        以便继续改写其分片; 分片/key/map 直连 CDN 并逐个
        补令牌三参数 (减少代理流量)。URI 属性同理。"""
        token = sess.get("token") or ""
        expires = int(sess.get("expires") or 0)
        token_path = sess.get("token_path") or ""

        def _map_uri(uri):
            absolute = urljoin(base_url, uri.strip())
            if ".m3u8" in absolute.lower().split("?")[0]:
                clean, _t, _e, _p = self._jr_strip_token_params(absolute)
                proxied = self._jr_proxy_url(clean, sess)
                if proxied:
                    return proxied
            return self._jr_add_token_params(
                absolute, token, expires, token_path)

        out = []
        for line in str(text or "").splitlines():
            stripped = line.strip()
            if not stripped:
                out.append(line)
            elif stripped.startswith("#"):
                if 'URI="' in stripped:
                    line = re.sub(
                        r'URI="([^"]+)"',
                        lambda m: 'URI="' + _map_uri(m.group(1)) + '"',
                        line)
                out.append(line)
            else:
                out.append(_map_uri(stripped))
        return "\n".join(out) + "\n"

    def localProxy(self, param):
        """令牌协议清单代理: 现刷令牌 → 拉真实清单 → 改写
        变体/分片/key 后回吐。契约 [status, mime, bytes],
        失败不抛异常。param: u/p/d 为 base64 (见 _jr_proxy_url)。"""
        try:
            self._ensure()
            param = param if isinstance(param, dict) else {}
            clean_url = self._jr_b64d(param.get("u") or "")
            player_url = self._jr_b64d(param.get("p") or "")
            detail_url = self._jr_b64d(param.get("d") or "")
            if not clean_url.startswith("http"):
                # 兼容壳子直传 url 参数的形态
                clean_url = unquote(str(param.get("url") or ""))
            if not clean_url.startswith("http"):
                return [404, "text/plain", b""]
            sess = None
            for cand in list(getattr(self, "_jr_sessions", {})
                             .values()):
                if cand.get("player_url") == player_url and player_url:
                    sess = cand
                    break
            if sess is None:
                sess = {"cfg": {}, "player_url": player_url,
                        "detail_url": detail_url, "cookie": "",
                        "clean_url": clean_url, "token": "",
                        "expires": 0, "token_path": ""}
                if player_url and not self._jr_refetch_session(sess):
                    return [502, "text/plain", b""]
            for attempt in range(3):
                if not self._jr_ensure_token(sess, force=attempt > 0):
                    if attempt == 0 and self._jr_refetch_session(sess):
                        continue
                    return [502, "text/plain", b""]
                signed = self._jr_add_token_params(
                    clean_url, sess.get("token") or "",
                    int(sess.get("expires") or 0),
                    sess.get("token_path") or "")
                status, text = self._jr_fetch_playlist(
                    signed, referer=player_url or detail_url,
                    cookie=sess.get("cookie") or "")
                if status == 200 and "#EXTM3U" in text:
                    body = self._jr_rewrite_playlist(
                        text, clean_url, sess).encode("utf-8")
                    return [200, "application/vnd.apple.mpegurl", body]
                if status in (401, 403) and attempt == 0:
                    continue  # 强制刷新令牌再试
                if status in (401, 403) and attempt == 1:
                    if self._jr_refetch_session(sess):
                        continue
                break
            return [502, "text/plain", b""]
        except Exception:
            return [502, "text/plain", b""]

    def _jr_player_result(self, player_url, detail_url):
        """按真实协议出播放结果。返回 dict; 配置解析失败或
        协议不匹配返回 None, 调用方退回旧扫流行为。
        - cloudType==1: m3u8Url 直链 parse:0。
        - 令牌协议: localProxy 代理清单 parse:0 (令牌自动
          刷新); 壳不支持代理时退带当前令牌的签名直链
          parse:0 (约 60 秒有效, 直连线内部兜底)。"""
        try:
            html, cookie = self._get_with_cookie(
                player_url,
                headers=self._browser_headers(
                    referer=detail_url or (self.host + "/")),
                timeout=12, retries=2)
        except Exception:
            html, cookie = "", ""
        if not html:
            return None
        cookie = self._merge_cookies(
            cookie, self._script_cookie_pairs(html))
        cfg = self._jr_parse_player_config(html)
        if not cfg:
            return None
        if str(cfg.get("cloudType")) == "1":
            m3u8 = str(cfg.get("m3u8Url") or "")
            if not m3u8:
                return None
            m3u8 = urljoin(player_url, self._jr_unescape_js_str(m3u8))
            header = {"User-Agent": self.ua, "Referer": detail_url}
            if cookie:
                header["Cookie"] = cookie
            return {"parse": 0, "url": m3u8, "header": header}
        sess = self._jr_session_from_cfg(cfg, player_url, detail_url,
                                         cookie=cookie, html=html)
        if not sess:
            return None
        if not self._jr_ensure_token(sess):
            # 令牌拿不到 (刷新失败且初始令牌已过期) 先重抓一次
            if not (self._jr_refetch_session(sess)
                    and self._jr_ensure_token(sess)):
                return None
        proxied = self._jr_proxy_url(sess["clean_url"], sess)
        if proxied:
            return {"parse": 0, "url": proxied,
                    "header": {"User-Agent": self.ua,
                               "Referer": detail_url}}
        signed = self._jr_add_token_params(
            sess["clean_url"], sess.get("token") or "",
            int(sess.get("expires") or 0),
            sess.get("token_path") or "")
        if self._probe_media(signed, detail_url, cookie) is False:
            return self._play_page_result(player_url, detail_url)
        header = {"User-Agent": self.ua, "Referer": detail_url}
        if cookie:
            header["Cookie"] = cookie
        return {"parse": 0, "url": signed, "header": header}

    def _probe_media(self, url, referer="", cookie=""):
        """真直链验证门禁: Range 拉首字节确认是媒体不是 HTML
        错误页。m3u8 验 #EXTM3U, mp4 验 ftyp。探活 header 与
        最终返回给播放器的 header 一致 (Referer/Cookie 同源)。
        返回 True 通过 / False 确认不是媒体 (退 parse:1) /
        None 探活本身网络异常无法结论 (不误杀, 仍给 parse:0)。"""
        try:
            hdr = {"User-Agent": self.ua,
                   "Referer": referer or (self.host + "/"),
                   "Range": "bytes=0-2047",
                   "Accept": "*/*"}
            probe_cookie = self._merge_cookies(
                getattr(self, "_cookie", ""), cookie)
            if probe_cookie:
                hdr["Cookie"] = probe_cookie
            req = urllib.request.Request(url, headers=hdr)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=6, context=ctx) as resp:
                raw = resp.read(2048)
                ctype = (resp.info().get("Content-Type") or "").lower()
            if not raw:
                return None
            head = raw[:512].decode("utf-8", "ignore")
            if ".m3u8" in url.lower().split("?")[0]:
                if "#EXTM3U" in head:
                    return True
                return False if ("<html" in head.lower()
                                 or "text/html" in ctype) else None
            if len(raw) > 8 and raw[4:8] == b"ftyp":
                return True
            return False if ("<html" in head.lower()
                             or "text/html" in ctype) else None
        except Exception:
            return None

    def _play_page_result(self, player_url, detail_url):
        """直连线内部兜底: parse:1 指 /player/v2 地址。"""
        return {"parse": 1, "url": player_url,
                "header": {"User-Agent": self.ua,
                           "Referer": detail_url or (self.host + "/")}}

    def _direct_result(self, player_url, detail_url, referer):
        """直连线扫流兜底: 提直链 → 以 Referer+Cookie 探活 →
        parse:0; 提不到或探活确认 HTML 错误页退 parse:1 播放页,
        不返回假直链。m3u8 相对分片/异域清单不改写内容,
        header 照常给播放器。"""
        direct, cookie = "", ""
        try:
            direct, cookie = self._resolve_direct_stream(
                player_url, detail_url)
        except Exception:
            direct, cookie = "", ""
        if direct and self._probe_media(
                direct, referer, cookie) is not False:
            header = {"User-Agent": self.ua, "Referer": referer}
            if cookie:
                header["Cookie"] = cookie
            return {"parse": 0, "url": direct, "header": header}
        return self._play_page_result(player_url, detail_url)

    def playerContent(self, flag, id, vipFlags):
        """单线路「直连」(flag 不再分流, 传什么都走直连):
        现抓详情取新鲜 /player/v2 → 按真实协议出直链
        (令牌协议 localProxy 代理清单 / cloudType1 m3u8Url),
        配置解析失败退旧扫流 parse:0, 再失败退 parse:1
        播放页兜底; 打包旧地址兜底, 再失败指详情页。
        绝不假 parse:0。"""
        try:
            self._ensure()
            pid = str(id or "")
            if not pid:
                return {"parse": 1, "url": "", "header": {}}
            if "$" in pid:
                pid = pid.rsplit("$", 1)[-1]
            try:
                pid = unquote(pid)
            except Exception:
                pass
            detail_url = ""
            packed_src = ""
            if pid.startswith("jrplay:"):
                packed = self._unpack_play_id(pid)
                detail_url = packed.get("u") or ""
                packed_src = packed.get("f") or ""
            elif pid.startswith("http"):
                if self._detail_uuid_from_href(pid):
                    detail_url = self._detail_url_of(pid)
                else:
                    packed_src = pid   # 已是播放器地址
            if detail_url:
                detail_url = self.fixUrl(detail_url)
                try:
                    fresh = self._iframe_src(self._get(detail_url), detail_url)
                except Exception:
                    fresh = ""
                player_url = fresh or self._normalize_player_url(
                    packed_src, detail_url)
                if player_url:
                    try:
                        jr = self._jr_player_result(
                            player_url, detail_url)
                    except Exception:
                        jr = None
                    if jr:
                        return jr
                    return self._direct_result(
                        player_url, detail_url, detail_url)
                return {"parse": 1, "url": detail_url,
                        "header": {"User-Agent": self.ua,
                                   "Referer": self.host + "/"}}
            packed_url = self._normalize_player_url(packed_src)
            if packed_url:
                try:
                    jr = self._jr_player_result(
                        packed_url, self.host + "/")
                except Exception:
                    jr = None
                if jr:
                    return jr
                return self._direct_result(
                    packed_url, self.host + "/", self.host + "/")
            return {"parse": 1, "url": self.host + "/",
                    "header": {"User-Agent": self.ua}}
        except Exception:
            return {"parse": 1, "url": getattr(self, "host", DEFAULT_HOST) + "/",
                    "header": {"User-Agent": getattr(self, "ua", "")}}
