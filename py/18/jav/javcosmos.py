# -*- coding: utf-8 -*-
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
# 映匣 / 蜂蜜（FongMi）Python Spider - JavCosmos (https://javcosmos.com)
# 零第三方依赖；列表走 SSR 页面，播放走官方 API（R2 直连 MP4 / HLS 线路）
import base64
import datetime
import html
import http.client
import json
import re
import ssl
import threading
import time
import urllib.parse

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def init(self, extend=""): pass
        def getName(self): return ""
        def getProxyUrl(self, local=False): return ""
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False
        def destroy(self): pass
        def localProxy(self, param): return [404, ("text"+"/plain"), b"", None]
        def proxy(self, param): return self.localProxy(param)

SITE_NAME = ('Ja'+'vCosmos')
HOST = ('https://'+'javcosmos.com')
DOMAIN = ("javcosm"+"os.com")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REFERER = HOST + "/"
# 未登录访客最多只能翻到第 5 页，第 6 页起会跳登录墙
MAX_GUEST_PAGE = 5
PAGE_LIMIT = 48
COOKIE_KEY = ('j'+'avcosmos:cookie')
MSG_KEY = ('j'+'avcosmos:lastmsg')
LOGIN_TID = "login"

# 首页分类：type_id -> 显示名
CATEGORIES = [
    ("works", "推荐"),
    ("latest", "最新"),
]

# 热门类别（/genre/<id>?playable=1）
GENRE_CATS = [
    ("4025", "单体作品"),
    ("5001", "中出"),
    ("2001", "巨乳"),
    ("1039", "人妻・主妇"),
    ("1014", "熟女"),
    ("4024", "素人"),
    ("5002", "口交"),
    ("1027", "美少女"),
    ("1031", "痴女"),
    ("2006", "苗条"),
    ("102", "美乳"),
    ("5016", "潮吹"),
    ("5019", "乳交"),
    ("4111", "NTR"),
    ("1018", "女子校生"),
    ("5008", "自慰"),
    ("5023", "颜射"),
    ("1033", "姐姐系"),
    ("1069", "出轨"),
    ("1034", "辣妹"),
    ("4013", "女同"),
    ("6968", "高潮"),
    ("1001", "OL"),
    ("4031", "Cosplay"),
    ("4124", "按摩"),
    ("48", "制服"),
    ("5068", "深喉"),
]

_SSL_CTX = ssl._create_unverified_context()


def _safe_tag(name):
    """A tag name that fits `vod_tag_ids`' `name:id` pairs."""
    return re.sub(r"[,，;；:：]", " ", str(name or "")).strip()
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍


class _Http(object):
    """http.client 封装：关键是不发送 Accept-Encoding。

    站点前面的 Cloudflare 规则会把带 `Accept-Encoding: identity` 的请求
    （urllib 默认就会加）判定成机器人并返回“浏览器验证”页；不带该头则直接放行。
    """

    def __init__(self, host_net=None):
        self.cookies = {}
        self._conn = None
        self.host_net = host_net

    def _get_conn(self):
        if self._conn is None:
            self._conn = http.client.HTTPSConnection(DOMAIN, 443, context=_SSL_CTX, timeout=18)
        return self._conn

    def close(self):
        try:
            if self._conn is not None:
                self._conn.close()
        except Exception:
            pass
        self._conn = None

    def request(self, method, path, headers=None, body=None, force_cookie=None, timeout_ms=25000, direct=False):
        if path.startswith(HOST):
            path = path[len(HOST):] or "/"
        h = {
            ('User-A'+'gent'): UA,
            ("A"+"ccept-Language"): ("zh-CN,"+"zh;q=0.9,en;q=0.8"),
        }
        if body is None:
            h["Accept"] = ("te"+"xt/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        else:
            h["Accept"] = "*/*"
        if self.cookies:
            h["Cookie"] = "; ".join("%s=%s" % (k, v) for k, v in self.cookies.items())
        if headers:
            for k, v in headers.items():
                h[k] = v
        json_body = body if isinstance(body, (dict, list)) else None
        if json_body is not None:
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            h[('Content-'+'Type')] = ('applicat'+'ion/json')
        # Yingxia host-first: per-site cookies injected by host (cookie:True),
        # no ext needed. Omit explicit Cookie so it doesn't override injection.
        net = None if direct else (self.host_net() if callable(self.host_net) else self.host_net)
        if net is not None:
            hh = {k: v for k, v in h.items() if k.lower() != 'cookie'}
            if force_cookie:
                hh["Cookie"] = force_cookie
            opts = {"headers": hh, "timeout": timeout_ms, "cookie": True, "buffer": 3}
            if method != "GET":
                opts["method"] = method
            if json_body is not None:
                # Yingxia host: JSON needs postType + dict data; a raw string
                # is form-encoded/dropped, server then sees no workId (400).
                opts["postType"] = "json"
                opts["data"] = json_body
            elif body is not None:
                opts["data"] = body.decode('utf-8','ignore') if isinstance(body,(bytes,bytearray)) else body
            try:
                resp = net.req(HOST + path, opts)
                raw = resp.get("content", b"")
                if isinstance(raw, str):
                    raw = raw.encode("utf-8", "ignore")
                code = resp.get("code", 0) or 0
                hs = {}
                for k, v in (resp.get("headers") or {}).items():
                    hs.setdefault(str(k).lower(), []).append(str(v))
                self._absorb_cookies(hs.get('set-cookie') or [])
                if code:
                    return int(code), hs, raw
            except Exception:
                pass
        last = None
        for attempt in range(2):
            try:
                conn = self._get_conn()
                conn.putrequest(method, path, skip_accept_encoding=True)
                for k, v in h.items():
                    conn.putheader(k, v)
                if body is not None:
                    conn.putheader(('Con'+'tent-Length'), str(len(body)))
                conn.endheaders()
                if body is not None:
                    conn.send(body)
                resp = conn.getresponse()
                data = resp.read()
                hs = {}
                for k, v in resp.getheaders():
                    hs.setdefault(k.lower(), []).append(v)
                self._absorb_cookies(hs.get(('se'+'t-cookie')) or [])
                return resp.status, hs, data
            except Exception as e:
                last = e
                self.close()
                if attempt == 1:
                    break
        raise last

    def _absorb_cookies(self, items):
        for sc in items:
            part = sc.split(";", 1)[0]
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if not k:
                continue
            if v == "" or ('max'+'-age=0') in sc.lower():
                self.cookies.pop(k, None)
            else:
                self.cookies[k] = v


class Spider(_BaseSpider):
    def __init__(self):
        super().__init__()
        self._http = _Http(host_net=lambda: getattr(self, 'net', None))
        self._lock = threading.Lock()
        self._cache = {}
        self._gate_ok = False
        self.options = {}
        self._login = False
        self._login_keys = []

    def getName(self):
        return SITE_NAME

    def init(self, extend=""):
        """支持登录 Cookie 配置。

        extend 可传 JSON（{"cookie": "k=v; k2=v2"} / {"cookieFile": "/path"}）
        或直接传整段 Cookie 字符串（可带 "Cookie:" 前缀）。
        """
        opts = {}
        raw = ""
        if isinstance(extend, dict):
            opts = dict(extend)
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("{") or text.startswith("["):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        opts = parsed
                except Exception:
                    opts = {}
            elif "=" in text:
                raw = text
        self.options = opts
        cookie = raw or opts.get("cookie") or opts.get("cookies") or opts.get("Cookie") or ""
        if not cookie and opts.get(('co'+'okieFile')):
            try:
                with open(str(opts.get(('cooki'+'eFile'))), "r", encoding="utf-8") as f:
                    cookie = f.read().strip()
            except Exception:
                cookie = ""
        if isinstance(cookie, dict):
            cookie = "; ".join("%s=%s" % (k, v) for k, v in cookie.items())
        cookie = cookie.strip() if isinstance(cookie, str) else ""
        if not cookie:
            saved = self._kv_get(COOKIE_KEY)
            if isinstance(saved, str) and saved.strip():
                cookie = saved.strip()
        self._login = True  # Yingxia per-site cookie (host-injected)
        self._login_keys = []
        if cookie:
            self._login = True
            self._set_cookie(cookie)
        return None

    def _set_cookie(self, raw):
        s = str(raw or "").strip()
        if s.lower().startswith("cookie:"):
            s = s[7:].strip()
        s = s.replace("\r", "").replace("\n", "")
        for part in s.split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if not k or k.lower() in ("path", "domain", "expires", "max-age", "samesite", "secure", "httponly"):
                continue
            self._http.cookies[k] = v
            self._login_keys.append(k)

    def _disable_login(self):
        for k in self._login_keys:
            self._http.cookies.pop(k, None)
        self._login = False
        self._login_keys = []

    # ---------------- 本地 KV（记住粘贴的 Cookie） ----------------
    def _kv_get(self, key):
        try:
            return self.local.get(key)
        except Exception:
            pass
        try:
            return self.local.get(key, "")
        except Exception:
            return None

    def _kv_set(self, key, value):
        try:
            if value is None or value == "":
                try:
                    self.local.delete(key)
                except Exception:
                    self.local.set(key, "")
            else:
                self.local.set(key, str(value))
            return True
        except Exception:
            return False

    def _cookie_string(self):
        parts = []
        for k in self._login_keys:
            v = self._http.cookies.get(k)
            if v:
                parts.append("%s=%s" % (k, v))
        return "; ".join(parts)

    def _verify_login(self):
        """用第 6 页验证登录态：游客看第 6 页会被登录墙挡住。"""
        try:
            status, _, data = self._request("GET", ('/discov'+'er?playable=1&page=6'))
        except Exception as e:
            return None, "网络错误：%s" % str(e)[:60]
        text = data.decode("utf-8", errors="ignore")
        if status == 200:
            if self._is_loginwall(text):
                return False, "站点返回登录墙"
            if self._parse_cards(text):
                return True, ""
            return None, "页面没有作品，无法确认"
        if status == 401 or "免费登录后继续浏览" in text:
            return False, "站点仍要求登录"
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
        return None, "HTTP %s" % status

    def _msg_result(self, title, body):
        self._last_vod = {"title": title, "body": body}
        try:
            payload = json.dumps(self._last_vod, ensure_ascii=False).encode("utf-8")
            token = base64.urlsafe_b64encode(payload).decode("ascii")
            vod_id = "jcmsg:" + token
        except Exception:
            vod_id = "jcmsg"
        return {
            "list": [
                {
                    "vod_id": vod_id,
                    "vod_name": title,
                    "vod_pic": "",
                    ("vod_"+"remarks"): SITE_NAME,
                }
            ],
            "page": 1,
            ('pa'+'gecount'): 1,
            "limit": 1,
            "total": 1,
        }

    def _parse_login_input(self, key):
        raw = str(key or "").strip()
        if not raw:
            return "", ""
        low = raw.lower()
        if low in (('jc logou'+'t'), "jc 退出", "jc 退出登录", "退出登录", "logout", "注销登录"):
            return "logout", ""
        if low in (("jc stat"+"us"), "jc 状态", "登录状态"):
            return "status", ""
        prefixes = (
            ('j'+'avcosmos cookie:'),
            "javcosmos cookie：",
            ('j'+'c cookie:'),
            "jc cookie：",
            ('jc:coo'+'kie:'),
            ("j"+"c cookie "),
            "设置cookie:",
            "设置cookie：",
            "cookie:",
            "cookie：",
            "cookie ",
        )
        for pre in prefixes:
            if low.startswith(pre):
                return "cookie", raw[len(pre):].strip()
        if "=" in raw and len(raw) > 24 and (";" in raw or low.startswith("__host-") or "session" in low):
            return "cookie", raw
        return "", ""

    def _login_command(self, cmd, payload):
        if cmd == "logout":
            self._disable_login()
            self._kv_set(COOKIE_KEY, "")
            return self._msg_result("已退出 JavCosmos 账号", "已清除本机保存的 Cookie，回到游客模式（最多只能翻 5 页）。")
        if cmd == "status":
            if self._login:
                ok, reason = self._verify_login()
                if ok is True:
                    return self._msg_result("JavCosmos 已登录", "Cookie 有效，可以翻到第 6 页及之后的全部页数。")
                if ok is False:
                    return self._msg_result("JavCosmos 登录已失效", "站点返回登录墙（%s），请重新获取 Cookie 后粘贴。" % reason)
                return self._msg_result("JavCosmos 已保存 Cookie", "状态校验失败：%s" % reason)
            return self._msg_result("JavCosmos 未登录", "当前为游客模式，只能浏览前 5 页。点击顶部搜索框输入 cookie:完整Cookie 完成登录。")

        # cmd == cookie
        if not payload:
            return self._msg_result("未识别到 Cookie", "请使用：cookie:粘贴完整Cookie（包含 name=value）。")
        old_cookie = self._kv_get(COOKIE_KEY) or ""
        self._disable_login()
        self._set_cookie(payload)
        self._login = True
        ok, reason = self._verify_login()
        if ok is True:
            saved = self._cookie_string() or payload
            self._kv_set(COOKIE_KEY, saved)
            return self._msg_result(
                "✅ Cookie 已保存：登录成功",
                "已识别到登录态，可翻到第 6 页及之后。返回首页重新进入分类即可。",
            )
        if ok is False:
            self._disable_login()
            if isinstance(old_cookie, str) and old_cookie.strip():
                self._set_cookie(old_cookie)
                self._login = True
            return self._msg_result(
                "❌ Cookie 校验失败",
                "站点仍要求登录（%s）。请确认复制的是登录成功后的完整 Cookie（Request Headers 里的 Cookie 整行），然后重新粘贴。" % reason,
            )
        # 网络原因无法校验，先保存
        saved = self._cookie_string() or payload
        self._kv_set(COOKIE_KEY, saved)
        return self._msg_result(
            "Cookie 已保存（暂未能校验）",
            "已保存 Cookie，但校验请求失败：%s。可稍后搜索 jc status 复查。" % reason,
        )

    def _login_detail(self, vid):
        lines = []
        if vid == "jcmsg" or vid.startswith("jcmsg:"):
            msg = getattr(self, ("_last_"+"vod"), None)
            if vid.startswith("jcmsg:") and len(vid) > 6:
                try:
                    raw_bytes = base64.urlsafe_b64decode(vid[6:] + "=" * (-len(vid[6:]) % 4))
                    decoded = json.loads(raw_bytes.decode("utf-8"))
                    if isinstance(decoded, dict):
                        msg = decoded
                except Exception:
                    pass
            if not isinstance(msg, dict):
                raw = self._kv_get(MSG_KEY)
                if isinstance(raw, str) and raw:
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        msg = None
            if isinstance(msg, dict) and msg.get("title"):
                name = str(msg["title"])
                detail_msg = str(msg.get("body") or "")
            else:
                name = "JavCosmos 提示"
                detail_msg = ""
        else:
            name = "JavCosmos 账号（已登录）" if self._login else "JavCosmos 账号（未登录）"
            detail_msg = ""

        lines.append("JavCosmos 账号")
        lines.append("状态：%s" % ("已登录（Cookie 已保存）" if self._login else "未登录（游客模式，最多 5 页）"))
        if detail_msg:
            lines.append("结果：" + detail_msg)
        lines.append("")
        lines.append("【粘贴 Cookie】")
        lines.append("1. 点本页面右上角/顶部的搜索框")
        lines.append("2. 输入 cookie: 后面紧贴着粘贴整段 Cookie，例如 cookie:__Host-xxx=...; 其他=...")
        lines.append("3. 回车搜索，看到“✅ Cookie 已保存：登录成功”即完成")
        lines.append("4. 返回首页重新进入分类，即可翻到第 6 页及之后")
        lines.append("也可以直接粘贴完整 Cookie（包含 = 和 ;）搜索，会自动识别")
        lines.append("退出登录：搜索框输入 jc logout；查看状态：输入 jc status")
        lines.append("")
        lines.append("【获取 Cookie 教程】")
        lines.append("1. 电脑 Chrome 打开 https://javcosmos.com/zh-CN 并登录账号（需过人机验证）")
        lines.append("2. 按 F12 打开开发者工具，切到 Network（网络）")
        lines.append("3. 刷新页面，点任意一条 javcosmos.com 的文档请求")
        lines.append("4. 在 Request Headers（请求标头）里找到 Cookie: 整行，右键复制值")
        lines.append("5. 回到映匣，用上面的 cookie: 方式粘贴并搜索")
        lines.append("注意：Cookie 就是账号登录态，不要发给别人或发到公开仓库；失效后重新获取即可。")

        title = name
        remarks = "已登录" if self._login else "未登录 · 游客5页"
        msg = detail_msg or ("已登录" if self._login else "请按详情教程粘贴 Cookie")
        play_url = "提示$notice@@" + urllib.parse.quote(msg, safe="")
        return {
            "list": [
                {
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": "",
                    ("vo"+"d_remarks"): remarks,
                    ('vod_cont'+'ent'): "\n".join(lines),
                    ('vod_play'+'_from'): SITE_NAME,
                    ('vod'+'_play_url'): play_url,
                }
            ]
        }

    def destroy(self):
        self._http.close()

    # ------------------------------------------------------------------
    # 网络层
    # ------------------------------------------------------------------
    def _is_gate(self, status, headers, body):
        if status == 403:
            return True
        if (headers.get(('x-'+'site-gate')) or [""])[0].lower() == "required":
            return True
        if len(body) < 20000 and (b"site-gate-try" in body or b"__Host-site-gate" in body):
            return True
        return False

    def _pass_gate(self):
        try:
            status, _, _ = self._http.request(
                "POST",
                ("/"+"_browse/gate"),
                headers={
                    ('x-site'+'-gate'): "1",
                    "Origin": HOST,
                    "Referer": REFERER,
                    "Accept": "*/*",
                },
                body=b"",
            )
            if status in (200, 204):
                return True
        except Exception:
            pass
        try:
            status, _, _ = self._http.request(
                "POST", ("/"+"_browse/gate"),
                headers={('x-site'+'-gate'): "1", "Origin": HOST, "Referer": REFERER, "Accept": "*/*"},
                body=b"", direct=True)
            return status in (200, 204)
        except Exception:
            return False

    def _request(self, method, path, headers=None, body=None):
        with self._lock:
            status, hs, data = self._http.request(method, path, headers=headers, body=body, timeout_ms=15000)
            if self._is_gate(status, hs, data):
                # gate cookie is set on the POST response; host jar may not
                # persist it, so escalate: host retry -> host+gate-cookie ->
                # direct http with absorbed cookies (list pages are guest-ok).
                self._pass_gate()
                status, hs, data = self._http.request(method, path, headers=headers, body=body, timeout_ms=15000)
                if self._is_gate(status, hs, data):
                    gate_ck = "; ".join("%s=%s" % (k, v) for k, v in self._http.cookies.items()
                                         if "site-gate" in k or "site-browse" in k)
                    if gate_ck:
                        status, hs, data = self._http.request(method, path, headers=headers, body=body,
                                                              force_cookie=gate_ck, timeout_ms=15000)
                if self._is_gate(status, hs, data):
                    try:
                        status, hs, data = self._http.request(method, path, headers=headers, body=body, direct=True)
                    except Exception:
                        pass
            self._last_status = status
            self._last_len = len(data or b"")
            return status, hs, data

    def _get_text(self, path, headers=None, cache_ttl=90, force=False):
        url = path if path.startswith("http") else HOST + path
        now = time.time()
        if not force:
            with self._lock:
                ent = self._cache.get(url)
                if ent and now - ent[0] < cache_ttl:
                    return ent[1]
        try:
            status, _, data = self._request("GET", path, headers=headers)
        except Exception:
            return ""
        text = data.decode("utf-8", errors="ignore")
        if status != 200:
            # 401 的登录墙页面需要保留正文，交给 _is_loginwall 判断
            if status == 401 and ("免费登录后继续浏览" in text or ('au'+'th/login') in text):
                return text
            return ""
        with self._lock:
            if len(self._cache) > 80:
                self._cache.clear()
            self._cache[url] = (now, text)
        return text

    def _post_json(self, path, payload, referer=None):
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
        try:
            status, _, data = self._request(
                "POST",
                path,
                headers={
                    "Origin": HOST,
                    "Referer": referer or REFERER,
                    "Accept": "*/*",
                },
                body=payload,
            )
            if status == 400:
                # host may have mangled the JSON body; direct http is proven
                # (anonymous r2/sessions return 200 with gate cookies only)
                try:
                    self._pass_gate()
                    status, _, data = self._http.request(
                        "POST", path,
                        headers={"Origin": HOST, "Referer": referer or REFERER,
                                 "Accept": "*/*"},
                        body=payload, direct=True)
                except Exception:
                    pass
            if not data:
                return status, {}
            try:
                return status, json.loads(data.decode("utf-8", errors="ignore"))
            except Exception:
                return status, {}
        except Exception:
            return 0, {}

    # ------------------------------------------------------------------
    # 页面解析
    # ------------------------------------------------------------------
    def _text(self, raw):
        if not raw:
            return ""
        s = re.sub(r"<[^>]+>", " ", raw)
        s = html.unescape(s)
        return re.sub(r"\s+", " ", s).strip()

    @staticmethod
    def _parse_date(raw):
        m=re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})",str(raw or ""))
        if not m: return None
        try: return datetime.date(int(m.group(1)),int(m.group(2)),int(m.group(3)))
        except Exception: return None
    @classmethod
    def _member_early(cls,date_raw,text="",is_ltx=False):
        t=str(text or "")
        if re.search(r"会员抢先|抢先\s*7\s*天|会员专享|early\s*access|member\s*early",t,re.I):
            return True
        ltx=is_ltx or bool(re.search(r"\bLTX\b|playbackEntry[^<]{0,80}ltx|ltx[^<]{0,80}playbackEntry",t,re.I))
        if not ltx: return False
        d=cls._parse_date(date_raw)
        if not d: return False
        age=(datetime.date.today()-d).days
        return age<7
    def _parse_cards(self, page, is_ltx=False):
        items = []
        seen = set()
        self._last_hidden = 0
        pat = re.compile(
            r'<a\b([^>]*class="[^"]*work-card[^"]*"[^>]*)>([\s\S]*?)</a>'
        )
        for m in pat.finditer(page or ""):
            attrs = m.group(1)
            inner = m.group(2)
            hm = re.search(r'href="[^"]*/work/(\d+)', attrs)
            if not hm:
                continue
            wid = hm.group(1)
            if wid in seen:
                continue
            seen.add(wid)

            cm = re.search(r'<span class="code-plate[^"]*"[^>]*aria-label="([^"]+)"', inner)
            code = html.unescape(cm.group(1)).strip() if cm else ""

            tm = re.search(r"<h3[^>]*>([\s\S]*?)</h3>", inner)
            title = self._text(tm.group(1)) if tm else ""

            wm = re.search(r'<p class="ready-who"[^>]*>([\s\S]*?)</p>', inner)
            who = self._text(wm.group(1)) if wm else ""

            im = re.search(r'<img[^>]*\bsrc="([^"]+)"', inner)
            pic = html.unescape(im.group(1)).split("?", 1)[0] if im else ""

            dm = re.search(
                r'class="work-card-bottom"[^>]*>\s*<span[^>]*>([\s\S]*?)</span>', inner
            )
            date = self._text(dm.group(1)).replace("发售", "").strip() if dm else ""

            pm2 = re.search(r"([\d,]+)\s*次播放", inner)
            plays = int(pm2.group(1).replace(",", "")) if pm2 else 0
            ready = ("is-ready" in inner) or ("有资源" in inner)
            ltx = bool(re.search(r"playbackEntry[^<]{0,80}ltx|\bLTX\b", inner, re.I))
            sub = (("has"+"-chinese-subtitles") in inner) or ("中文字幕" in inner)
            if self._member_early(date, inner, is_ltx=is_ltx):
                self._last_hidden = getattr(self, "_last_hidden", 0) + 1
                continue

            items.append(
                {
                    "id": wid,
                    "code": code,
                    "title": title,
                    "who": who,
                    "pic": pic,
                    "date": date,
                    "ready": ready, "ltx": ltx,
                    "sub": sub, "plays": plays,
                }
            )
        return items

    def _to_vod(self, it):
        code = it.get("code") or it.get("id") or ""
        title = it.get("title") or ""
        who = it.get("who") or ""
        if title and title.upper() == code.upper():
            title = ""
        name = code
        if title:
            name = "%s %s" % (code, title)
        elif who:
            name = "%s %s" % (code, who)
        tags = []
        if it.get("ltx"):
            tags.append("LTX")
        if it.get("sub"):
            tags.append("中字")
        if it.get("date"):
            tags.append(it["date"])
        return {
            "vod_id": it.get("id") or "",
            "vod_name": name.strip(),
            "vod_pic": it.get("pic") or "",
            ("vod_r"+"emarks"): " · ".join(tags),
        }

    def _is_loginwall(self, page):
        return ("免费登录后继续浏览" in (page or "")) or ("login" in (page or "").lower() and len(page or "") < 0x1f40)

    def _pagecount(self, page, pg):
        cap = 500 if self._login else MAX_GUEST_PAGE
        total = 0
        m = re.search(r'confirmedPage\\?":\s*"?(\d+)', page or "")
        if m:
            total = int(m.group(1))
        if not total:
            m = re.search(r'\\"pages\\":\s*(\d+)', page or "")
            if m:
                total = int(m.group(1))
        if total > 0:
            return max(pg, min(total, cap))
        has_next = (
            ('hasNext\\":true' in (page or ""))
            or ('"hasNext":true' in (page or ""))
            or ("page=%d" % (pg + 1) in (page or ""))
        )
        if has_next:
            return cap
        return min(pg, cap)

    def _result(self, items, pg, pagecount, limit=PAGE_LIMIT):
        vods = [self._to_vod(it) for it in items]
        return {
            "list": vods,
            "page": pg,
            ('pagecoun'+'t'): int(pagecount),
            "limit": int(limit),
            "total": len(vods) * max(1, int(pagecount)),
        }

    # ------------------------------------------------------------------
    # 列表 / 分类 / 搜索
    # ------------------------------------------------------------------
    def homeContent(self, filter=False):
        classes = [{
            "type_id": LOGIN_TID,
            ("type_na"+"me"): "🔑 账号（已登录）" if self._login else "🔑 登录/粘贴 Cookie",
        }]
        classes += [{"type_id": c[0], ('t'+'ype_name'): c[1]} for c in
                    [("all","全部"),("zones","专区"),("makers","片商"),("genres","类别"),("ltx","LTX")]]
        result = {"class": classes, "list": []}
        try:
            page = self._get_text("/works")
            items = [x for x in self._parse_cards(page) if x.get("ready")]
            if not items:
                page = self._get_text(('/disco'+'ver?playable=1&page=1'))
                items = [x for x in self._parse_cards(page) if x.get("ready")]
            result["list"] = [self._to_vod(it) for it in items]
        except Exception:
            pass
        return result

    def homeVideoContent(self):
        return self.homeContent(False)


    def _folders(self, pairs, remarks=""):
        return {"list":[{"vod_id":i,"vod_name":n,"vod_pic":"","vod_remarks":remarks,"vod_tag":"folder"} for i,n in pairs],
                "page":1,"pagecount":1,"limit":len(pairs),"total":len(pairs)}
    def _sorted_items(self, fetch, sort, want_pg=1):
        # 站方排序参数未实证 (discover/ltx 页被 gate 拦, 首页 chunk 只有
        # 筛选与排序文案无参数名), 不猜参数。本地扩扫+翻页续扫:
        # 第 N 页扫前 12*N 页 (上限 50 页) 后排序取第 N 段, 翻得越深扫得越全;
        # 全量排序需扫完整个专区, 单次请求做不到, 故不假装全量。
        items=[]; seen=set(); deadline=time.time()+35
        max_scan=min(50,12*max(1,want_pg)); target=120*max(1,want_pg)
        for pg in range(1,max_scan+1):
            if items and time.time()>deadline:
                break
            try:
                batch=fetch(pg)
            except Exception:
                batch=[]
            fresh=[it for it in batch if it.get("id") and it["id"] not in seen]
            for it in fresh:
                seen.add(it["id"]); items.append(it)
            if not batch and items:
                break  # 后面没了/抓失败, 用已收集的
            if len(items)>=target:
                break
        if sort=="date": items.sort(key=lambda x:x.get("date") or "",reverse=True)
        elif sort=="hot": items.sort(key=lambda x:x.get("plays") or 0,reverse=True)
        return items
    def _empty_notice(self, is_ltx, hidden):
        if is_ltx and hidden:
            why="前几页都是 7 天内会员抢先 LTX, 已按要求隐藏 (%d 部), 往后翻或等到期" % hidden
        elif is_ltx:
            why="LTX 列表没取到条目 (HTTP %s, %s字节, 抓站失败/被盾/登录态), 换节点重试" % (getattr(self,"_last_status","?"), getattr(self,"_last_len","?"))
        else:
            why="没取到条目 (抓站失败/被盾), 换节点重试"
        return {"list":[{"vod_id":"ltx" if is_ltx else "discover",
                          "vod_name":"⚠ "+why,"vod_pic":"",
                          "vod_remarks":"点此重试","vod_tag":"folder"}],
                "page":1,"pagecount":1,"limit":1,"total":1}
    def _list_path(self, path, pg, sort=""):
        is_ltx="/zones/ltx" in path
        hidden=[0]
        # evidenced variants only: zone page with/without playable filter
        variants=[path]
        if "playable=1&" in path:
            variants.append(path.replace("playable=1&",""))
        def fetch(p):
            for vp in variants:
                page=self._get_text(vp % p)
                cards=self._parse_cards(page, is_ltx=is_ltx)
                items=[x for x in cards if x.get("ready")] or cards
                hidden[0]+=getattr(self,"_last_hidden",0)
                if items:
                    return items
            return []
        if sort:
            items=self._sorted_items(fetch,sort,pg)
            if not items:
                return self._empty_notice(is_ltx,hidden[0])
            seg=60; part=items[(pg-1)*seg:pg*seg]
            if not part:
                return self._result([],pg,pg,limit=seg)
            more=len(items)>pg*seg or pg<4
            return self._result(part,pg,pg+1 if more else pg,limit=seg)
        # 单页取一次 (旧版同页抓两遍); 整页被会员抢先隐藏时自动向后扫页补,
        # 否则 LTX 首页只剩排序文件夹、看起来像没内容。
        page=self._get_text(path % pg)
        cards=self._parse_cards(page, is_ltx=is_ltx)
        items=[x for x in cards if x.get("ready")] or cards
        hidden[0]+=getattr(self,"_last_hidden",0)
        pagecount=self._pagecount(page,pg)
        if not items:
            items=fetch(pg)  # variant path / gate retry
            pagecount=max(pagecount,2) if items else pagecount
        scanned=0
        while not items and scanned<6 and pg+scanned<pagecount:
            scanned+=1
            items=fetch(pg+scanned)
        if not items and pg==1:
            return self._empty_notice(is_ltx,hidden[0])
        return self._result(items,pg,pagecount)
    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = str(tid or "")
        if tid == LOGIN_TID:
            if pg > 1:
                return {"list": [], "page": 1, ("p"+"agecount"): 1, "limit": 1, "total": 0}
            card = {
                "vod_id": "jclogin",
                "vod_name": "JavCosmos 账号（已登录）" if self._login else "JavCosmos 账号（未登录）",
                "vod_pic": "",
                ("vod_re"+"marks"): "获取 Cookie 教程 · 粘贴登录",
                "style": {"type": "rect", "ratio": 1.78},
            }
            return {"list": [card], "page": 1, ("pa"+"gecount"): 1, "limit": 1, "total": 1}
        cap = 500 if self._login else MAX_GUEST_PAGE
        try:
            if tid.startswith("search@"):
                kk,sort=tid[7:].rsplit("~",1)
                return self._list_path("/search?q="+kk+"&type=works&page=%d",pg,sort=sort)
            if tid=="all":
                return self._folders([("works","推荐"),("latest","最新"),("discover","发现·全部")],"全部")
            if tid=="zones":
                return self._folders([("ltx","LTX专区"),("discover","发现"),("works","推荐")],"专区")
            if tid=="genres":
                return self._folders([("g_"+g[0],g[1]) for g in GENRE_CATS],"类别")
            if tid=="makers":
                page=self._get_text("/works/makers")
                pairs=[]; seen=set()
                for m in re.finditer(r'href="/maker/([^"/]+)"[^>]*>([\s\S]*?)</a>',page or ""):
                    n=self._text(m.group(2))
                    if n and m.group(1) not in seen: seen.add(m.group(1)); pairs.append(("maker:"+m.group(1),n))
                return self._folders(pairs or [("discover","片商列表暂未取到·先看发现")],"片商")
            if tid=="discover" or tid=="latest":
                return self._list_path("/discover?playable=1&page=%d",pg)
            if tid.startswith("ltx~"):
                return self._list_path("/zones/ltx?playable=1&page=%d",pg,sort=tid.split("~",1)[1])
            if tid=="ltx":
                r=self._list_path("/zones/ltx?playable=1&page=%d",pg)
                if pg==1:
                    sw=[{"vod_id":"ltx~"+v,"vod_name":"↕ 按"+n+"排序","vod_pic":"","vod_remarks":"LTX排序·翻页扩扫","vod_tag":"folder"} for v,n in (("date","时间"),("hot","热度"))]
                    r["list"]=sw+r["list"]
                return r
            if tid == "works":
                if pg > 1:
                    return self._result([], 1, 1, limit=24)
                page = self._get_text("/works")
                items = [x for x in self._parse_cards(page) if x.get("ready")]
                return self._result(items, 1, 1, limit=24)

            if pg > cap:
                return self._result([], cap, cap)

            if tid.startswith("g_") or tid.startswith("genre:"):
                gid = tid[2:] if tid.startswith("g_") else tid.split(":", 1)[1]
                gid = urllib.parse.quote(gid, safe="")
                path = ('/genre/%'+'s?playable=1&page=%d') % (gid, pg)
            elif ":" in tid and tid.split(":", 1)[0] in ("actress", "director", "maker", "label", "series", "code"):
                kind, val = tid.split(":", 1)
                path = ('/%s/%s?p'+'age=%d') % (kind, urllib.parse.quote(val, safe=""), pg)
            else:
                path = ('/di'+'scover?playable=1&page=%d') % pg
            page = self._get_text(path)
            if self._is_loginwall(page) and self._login:
                self._disable_login()
                cap = MAX_GUEST_PAGE
                if pg > cap:
                    return self._result([], cap, cap)
                page = self._get_text(path, force=True)
            if self._is_loginwall(page):
                if pg > MAX_GUEST_PAGE:
                    return self._result([], MAX_GUEST_PAGE, MAX_GUEST_PAGE)
                return self._result([], max(1, pg - 1), max(1, pg - 1))
            items = [x for x in self._parse_cards(page) if x.get("ready")]
            pagecount = self._pagecount(page, pg)
            return self._result(items, pg, pagecount)
        except Exception:
            return self._result([], pg, pg)

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        cmd, payload = self._parse_login_input(key)
        if cmd:
            return self._login_command(cmd, payload)
        cap = 500 if self._login else MAX_GUEST_PAGE
        try:
            if pg > cap:
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
                return self._result([], cap, cap, limit=24)
            path = ('/s'+'earch?q=%s&type=works&page=%d') % (
                urllib.parse.quote(str(key or ""), safe=""),
                pg,
            )
            page = self._get_text(path, cache_ttl=30)
            if self._is_loginwall(page) and self._login:
                self._disable_login()
                cap = MAX_GUEST_PAGE
                if pg > cap:
                    return self._result([], cap, cap, limit=24)
                page = self._get_text(path, cache_ttl=30, force=True)
            if self._is_loginwall(page):
                if pg > MAX_GUEST_PAGE:
                    return self._result([], MAX_GUEST_PAGE, MAX_GUEST_PAGE, limit=24)
                return self._result([], max(1, pg - 1), max(1, pg - 1), limit=24)
            cards = self._parse_cards(page)
            items = [x for x in cards if x.get("ready")] or cards
            pagecount = self._pagecount(page, pg)
            r=self._result(items, pg, pagecount, limit=24)
            if pg==1:
                k=urllib.parse.quote(str(key or ""),safe="")
                sw=[{"vod_id":"search@"+k+"~"+v,"vod_name":"↕ 按"+n+"排序","vod_pic":"","vod_remarks":"搜索排序·翻页扩扫","vod_tag":"folder"} for v,n in (("date","时间"),("hot","热度"))]
                r["list"]=sw+r["list"]
            return r
        except Exception:
            return {"list": [], "page": pg}

    # ------------------------------------------------------------------
    # 详情 / 播放
    # ------------------------------------------------------------------
    def _fact(self, sec, label):
        m = re.search(
            r"<dt>\s*" + re.escape(label) + r"\s*</dt>\s*<dd>([\s\S]*?)</dd>",
            sec,
        )
        return m.group(1) if m else ""

    def _links(self, raw):
        out = []
        for m in re.finditer(r"<a[^>]*>([\s\S]*?)</a>", raw or ""):
            t = self._text(m.group(1))
            if t:
                out.append(t)
        return out

    def _fact_links(self, sec, label):
        """[(name, category_id)] for the links in one fact row (actress/maker/genre/...)."""
        raw = self._fact(sec, label)
        out = []
        for m in re.finditer(r'<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', raw or ""):
            name = self._text(m.group(2))
            cid = self._entity_id(html.unescape(m.group(1)))
            if name and cid:
                out.append((name, cid))
        return out

    @staticmethod
    def _entity_id(href):
        """Turn a site entity path into the synthetic category id our Spider lists."""
        m = re.match(r"^/(actress|director|maker|label|series|genre)/([^/?#]+)", href or "")
        if m:
            return m.group(1) + ":" + urllib.parse.unquote(m.group(2))
        m = re.match(r"^/code/([^/?#]+)", href or "")
        if m:
            return "code:" + urllib.parse.unquote(m.group(1))
        return ""

    def _parse_detail(self, page):
        d = {}
        hm = re.search(r'<h1[^>]*\btitle="([^"]*)"', page or "")
        h1 = html.unescape(hm.group(1)) if hm else ""
        if not h1:
            hm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", page or "")
            h1 = self._text(hm.group(1)) if hm else ""
        d["h1"] = h1

        pm = re.search(r'<meta property="og:image" content="([^"]+)"', page or "")
        d["pic"] = html.unescape(pm.group(1)).split("?", 1)[0] if pm else ""

        start = (page or "").find('<section class="detail-facts"')
        sec = page[start:] if start >= 0 else (page or "")
        if ('</s'+'ection>') in sec:
            sec = sec[: sec.find(('</'+'section>'))]

        d["code"] = (self._text(self._fact(sec, "番号")).split() or [""])[0]
        d["date"] = self._text(self._fact(sec, "发售日期"))
        d["duration"] = self._text(self._fact(sec, "时长"))
        d["maker"] = self._text(self._fact(sec, "制作片商"))
        d["series"] = self._text(self._fact(sec, "系列")) or self._text(self._fact(sec, "番号系列"))
        d[('code_'+'series')] = self._text(self._fact(sec, "番号系列"))
        d["label"] = self._text(self._fact(sec, "厂牌"))
        d["source"] = self._text(self._fact(sec, "来源编号")).split()[0] if self._text(self._fact(sec, "来源编号")) else ""
        cm = re.search(r'r2PilotCodec\\?":\\?"([^"\\]+)', page or "")
        d["codec"] = cm.group(1) if cm else ""
        d["genres"] = self._links(self._fact(sec, "类别"))
        d["actors"] = self._links(self._fact(sec, "出演者"))
        d["director"] = self._links(self._fact(sec, "导演"))
        d[('genre_r'+'efs')] = self._fact_links(sec, "类别")
        d[("acto"+"r_refs")] = self._fact_links(sec, "出演者")
        d[('di'+'rector_refs')] = self._fact_links(sec, "导演")
        d[('maker_re'+'f')] = (self._fact_links(sec, "制作片商") or [("", "")])[0][1]
        d[("label_r"+"ef")] = (self._fact_links(sec, "厂牌") or [("", "")])[0][1]
        d[('s'+'eries_ref')] = (self._fact_links(sec, "系列") or self._fact_links(sec, "番号系列") or [("", "")])[0][1]
        return d

    @staticmethod
    def _credit(name, cid):
        """FongMi credit markup: 映匣 renders it as a tappable chip that opens our category `cid`."""
        payload = json.dumps({"id": cid, "name": name}, ensure_ascii=False, separators=(",", ":"))
        return ('['+'a=cr:%s/]%s[/a]') % (payload, name)

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, list) else ids
        raw = str(raw or "")
        vid = raw.split("|", 1)[0]
        if vid == "jclogin" or vid == "jcmsg" or vid.startswith("jcmsg:"):
            return self._login_detail(vid)
        if not vid.isdigit():
            return {"list": []}
        try:
            page = self._get_text("/work/%s" % vid, cache_ttl=300)
            if not page:
                return {"list": []}
            d = self._parse_detail(page)
            code = d.get("code") or ""
            h1 = d.get("h1") or ""
            title = h1
            if code and title.startswith(code):
                title = title[len(code):].strip()
            if not title:
                title = code or vid
            name = ("%s %s" % (code, title)).strip() if code else title
            src = code or d.get("source") or vid
            lines = []
            if code:
                lines.append("番号: " + code)
            if d.get("date"):
                lines.append("发售: " + d["date"])
            if d.get("duration"):
                lines.append("时长: " + d["duration"])
            if d.get("maker"):
                lines.append("片商: " + d["maker"])
            series_note = ""
            if d.get("series"):
                lines.append("系列: " + d["series"])
                series_note = d["series"]
            elif d.get(('code_s'+'eries')):
                lines.append("番号系列: " + d[("c"+"ode_series")])
                series_note = d[("code_s"+"eries")]
            if d.get("genres"):
                lines.append("类别: " + " / ".join(d["genres"]))
            if d.get("actors"):
                lines.append("出演: " + " / ".join(d["actors"]))
            if d.get("director"):
                lines.append("导演: " + " / ".join(d["director"]))
            if d.get(("ac"+"tor_refs")) or d.get(('genre_re'+'fs')):
                lines.append("👉 点击上方「演员」人名或「类别」标签，可查看同演员作品 / 同类别影片")
            actor_field = ",".join([self._credit(n, c) for n, c in (d.get(('actor_re'+'fs')) or [])]) or ",".join(d.get("actors") or [])
            # 映匣详情页的演员栏支持 [a=cr:...] 可点标签；类别也放进这一栏，
            # 用「类别：」作分隔（应用没有独立的类别可点栏）
            genre_credits = [self._credit(n, c) for n, c in (d.get(('gen'+'re_refs')) or []) if c.startswith("genre:")]
            if genre_credits:
                actor_field = (actor_field + "," if actor_field else "") + "类别：," + ",".join(genre_credits)
            # 导演只作为简介文字，不做可点击标签
            director_field = ",".join(d.get("director") or [])
            tag_ids = ",".join(["%s:%s" % (_safe_tag(n), c) for n, c in (d.get(('ge'+'nre_refs')) or [])])
            early=self._member_early(d.get("date"), page)
            if early:
                lines.append("会员抢先: 新 LTX 7 天内仅会员可播，免费账号到期后可播")
            remarks = d.get("duration") or ""
            if re.search(r"playbackEntry[^<]{0,80}ltx", page or "", re.I):
                remarks = ("LTX · " + remarks) if remarks else "LTX"
            if early:
                remarks = ("会员抢先 · " + remarks) if remarks else "会员抢先"
            if "中文字幕" in page:
                remarks = ("中字 · " + remarks) if remarks else "中字"
            play_id = "%s|%s|%s" % (vid, src, d.get("codec") or "")
            return {
                "list": [
                    {
                        "vod_id": vid,
                        "vod_name": name,
                        "vod_pic": d.get("pic") or "",
                        ('typ'+'e_name'): ",".join(d.get("genres") or []),
                        "vod_year": (d.get("date") or "")[:4],
                        ('vo'+'d_actor'): actor_field,
                        ('vod_d'+'irector'): director_field,
                        ('vod_tag'+'_ids'): tag_ids,
                        ("vod_"+"remarks"): remarks,
                        ('vo'+'d_content'): "\n".join(lines),
                        ('vod_play'+'_from'): SITE_NAME,
                        ("vod_pla"+"y_url"): "正片$%s" % play_id,
                    }
                ]
            }
        except Exception:
            return {"list": []}

    def _resolve_code(self, vid):
        page = self._get_text("/work/%s" % vid, cache_ttl=300)
        if not page:
            return ""
        d = self._parse_detail(page)
        return d.get("code") or d.get("source") or ""

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        if raw.startswith("notice@@"):
            return {"parse": 0, "msg": urllib.parse.unquote(raw[len("notice@@"):])}
        if raw.startswith("http://") or raw.startswith("https://"):
            return {
                "parse": 0,
                "jx": 0,
                "url": raw,
                "header": {('U'+'ser-Agent'): UA, "Referer": REFERER},
            }
        parts = raw.split("|")
        vid = parts[0] if parts else ""
        code = parts[1] if len(parts) > 1 else ""
        codec = parts[2] if len(parts) > 2 else ""
        vid = vid.strip()
        code = code.strip()
        if not vid:
            return {"parse": 0, "jx": 0, "url": "", "header": {}}
        if not code:
            code = self._resolve_code(vid)
        work_id = int(vid) if vid.isdigit() else vid
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
        work_ref = HOST + "/work/" + vid
        attempts=[]

        # 线路 2：R2 直连 MP4（带签名，4 小时有效，无需 Cookie，优先）
        try:
            import uuid as _uuid
            r2_body = {"workId": work_id, "code": code,
                       "attempt": str(_uuid.uuid4()),
                       "avcPolicyVersion": 2, "startupVersion": 5}
            if codec:
                r2_body["codec"] = codec
            # browser order: prepare (logged-in only, 401 anon is fine) then r2
            self._post_json("/api/video/prepare",
                            {"workId": work_id, "code": code}, referer=work_ref)
            status, data = self._post_json(
                ('/'+'api/video/r2'), r2_body, referer=work_ref)
            attempts.append(("r2",status,data))
            if status == 200 and isinstance(data, dict):
                file_url = data.get("fileUrl") or ""
                if isinstance(file_url, str) and file_url.startswith("http"):
                    return {
                        "parse": 0,
                        "jx": 0,
                        "url": file_url,
                        "header": {('User-A'+'gent'): UA, "Referer": REFERER},
                        "format": ("v"+"ideo/mp4"),
                    }
        except Exception:
            pass

        # 线路 1：HLS（播放列表与分片校验 Cookie: site_video_key）
        try:
            status, data = self._post_json(
                ("/api/v"+"ideo/sessions"),
                {"workId": work_id, "code": code},
                referer=work_ref,
            )
            attempts.append(("sessions",status,data))
            if status == 200 and isinstance(data, dict):
                playlist = data.get(("pl"+"aylistUrl")) or ""
                file_url = data.get("fileUrl") or ""
                if isinstance(playlist, str) and playlist:
                    url = playlist if playlist.startswith("http") else HOST + playlist
                    jar = self._http.cookies
                    cookie_hdr = "; ".join("%s=%s" % (k, v) for k, v in jar.items())
                    header = {
                        ('User-Age'+'nt'): UA,
                        "Referer": REFERER,
                        "Origin": HOST,
                    }
                    if cookie_hdr:
                        header["Cookie"] = cookie_hdr
                    return {
                        "parse": 0,
                        "jx": 0,
                        "url": url,
                        "header": header,
                        "format": ('applicat'+'ion/x-mpegURL'),
                    }
                if isinstance(file_url, str) and file_url.startswith("http"):
                    return {
                        "parse": 0,
                        "jx": 0,
                        "url": file_url,
                        "header": {('Use'+'r-Agent'): UA, "Referer": REFERER},
                        "format": ('vi'+'deo/mp4'),
                    }
        except Exception:
            pass

        # Visible, honest failure: member-early LTX is not a generic error.
        early=False
        try:
            page=self._get_text("/work/%s" % vid, cache_ttl=300)
            d=self._parse_detail(page)
            early=self._member_early(d.get("date"), page)
        except Exception:
            pass
        blob=" ".join(str(x[2]) for x in attempts).lower()
        if early or any(k in blob for k in ("member","membership","premium","entitlement","会员","抢先")):
            return {"parse":0,"jx":0,"url":"","header":{},"msg":"会员抢先：新 LTX 7 天内仅会员可播，免费账号暂不能播，到期后或开通会员再试"}
        codes=",".join("%s HTTP %s" % (a[0],a[1]) for a in attempts) or "无响应"
        return {"parse":0,"jx":0,"url":"","header":{},"msg":"取流失败（%s），请稍后重试或换节点" % codes}

    # ------------------------------------------------------------------
    def isVideoFormat(self, url):
        if not url:
            return False
        u = str(url).lower()
        return any(x in u for x in (".m3u8", ".mp4", ('vid'+'eo/mp4'), "mpegurl"))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, ('te'+'xt/plain'), b"", None]

    def proxy(self, param):
        return self.localProxy(param)

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""
# --- System Signature ---
#‍​​‌‌​​​‌​​‌‌​‌​​​​‌‌‌​​‌​​‌‌​​​​​​‌‌​‌‌​​​‌‌​‌​​​​‌‌​‌‌​​​‌‌‌​​​​​‌‌​​​‌​​‌‌​‌‌‌‍
