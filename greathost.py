##### greathost.py api后台协议抓取，指定名续期 ######
##### 流程：① 续期前先看有没有在跑 → 没跑就点启动
#####       ② 到点就续期（冷却/上限时只记录，不强续）
#####       ③ 续期后再确认一次运行状态，没跑再点启动
##### 说明：不再自动取消服务器。取消/重建请在网页后台手动操作。

import os, re, time, json, requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL = os.getenv("GREATHOST_EMAIL", "")
PASSWORD = os.getenv("GREATHOST_PASSWORD", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
PROXY_URL = os.getenv("PROXY_URL", "")            # =====sock5代理可留空=====
TARGET_NAME = os.getenv("TARGET_NAME", "nhb789")  # =====目标服务器名=====
START_WAIT = int(os.getenv("START_WAIT", "60"))   # 每次启动后等待秒数
START_TRIES = int(os.getenv("START_TRIES", "2"))  # 每次启动尝试次数
ADDR_TRIES = int(os.getenv("ADDR_TRIES", "5"))    # 地址 Pending 时最多等几轮
ADDR_INTERVAL = int(os.getenv("ADDR_INTERVAL", "20"))  # 每轮间隔秒数

# 地址（Address）字段的判定词：Pending=还在创建，需要等；下面这些=真不可用
PENDING_WORDS = ("pending",)
UNAVAILABLE_WORDS = ("unavailable", "no disponible", "not available", "不可用", "n/a", "error", "failed")

STATUS_MAP = {
    "running": ["🟢", "Running"],
    "starting": ["🟡", "Starting"],
    "stopped": ["🔴", "Stopped"],
    "offline": ["⚪", "Offline"],
    "suspended": ["🚫", "Suspended"]
}


def now_shanghai():
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%Y/%m/%d %H:%M:%S')


def calculate_hours(date_str):
    try:
        if not date_str:
            return 0
        clean = re.sub(r'\.\d+Z$', 'Z', date_str)
        expiry = datetime.fromisoformat(clean.replace('Z', '+00:00'))
        diff = (expiry - datetime.now(timezone.utc)).total_seconds() / 3600
        return max(0, int(diff))
    except Exception as e:
        print(f"⚠️ 时间解析失败: {e}")
        return 0


def send_notice(kind, fields):
    titles = {
        "renew_success": "🎉 <b>GreatHost 续期成功</b>",
        "maxed_out": "🈵 <b>GreatHost 已达上限</b>",
        "cooldown": "⏳ <b>GreatHost 还在冷却中</b>",
        "renew_failed": "⚠️ <b>GreatHost 续期未生效</b>",
        "started": "▶️ <b>GreatHost 已补启动</b>",
        "no_server": "🕳️ <b>GreatHost 找不到服务器</b>",
        "error": "🚨 <b>GreatHost 脚本报错</b>"
    }
    body = "\n".join([f"{e} {k}: {v}" for e, k, v in fields])
    msg = f"{titles.get(kind, '📢 通知')}\n\n{body}\n📅 时间: {now_shanghai()}"

    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                data={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"},
                proxies={"http": None, "https": None},  # 强制直连
                timeout=10
            )
        except Exception:
            pass

    try:
        md = msg.replace("<b>", "**").replace("</b>", "**").replace("<code>", "`").replace("</code>", "`")
        with open("README.md", "w", encoding="utf-8") as f:
            f.write(f"# GreatHost 自动续期状态\n\n{md}\n\n> 最近更新: {now_shanghai()}")
    except Exception:
        pass


class GH:
    def __init__(self):
        opts = Options()
        opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        proxy = {'proxy': {'http': PROXY_URL, 'https': PROXY_URL}} if PROXY_URL else None
        self.d = webdriver.Chrome(options=opts, seleniumwire_options=proxy)
        self.w = WebDriverWait(self.d, 25)

    # ---------- 底层 ----------
    def api(self, url, method="GET", payload=None):
        """同源 fetch，返回解析后的 JSON；非 JSON 响应也不会抛异常"""
        print(f"📡 API 调用 [{method}] {url}" + (f" body={payload}" if payload else ""))
        if payload is None:
            script = ("return fetch(arguments[0],{method:arguments[1],credentials:'include'})"
                      ".then(r=>r.text())"
                      ".then(t=>{try{return JSON.parse(t)}catch(e){return {success:false,message:t.slice(0,200)}}})"
                      ".catch(e=>({success:false,message:'JSERR '+e.toString()}))")
            return self.d.execute_script(script, url, method)
        script = ("return fetch(arguments[0],{method:arguments[1],credentials:'include',"
                  "headers:{'Content-Type':'application/json'},body:arguments[2]})"
                  ".then(r=>r.text())"
                  ".then(t=>{try{return JSON.parse(t)}catch(e){return {success:false,message:t.slice(0,200)}}})"
                  ".catch(e=>({success:false,message:'JSERR '+e.toString()}))")
        return self.d.execute_script(script, url, method, json.dumps(payload))

    def get_ip(self):
        try:
            self.d.get("https://api.ipify.org?format=json")
            ip = json.loads(self.d.find_element(By.TAG_NAME, "body").text).get("ip", "Unknown")
            print(f"🌐 落地 IP: {ip}")
            return ip
        except Exception:
            print("🌐 落地 IP: 无法获取")
            return "Unknown"

    def login(self):
        print(f"🔑 正在登录: {EMAIL[:3]}***...")
        self.d.get("https://greathost.es/login")
        self.w.until(EC.presence_of_element_located((By.NAME, "email"))).send_keys(EMAIL)
        self.d.find_element(By.NAME, "password").send_keys(PASSWORD)
        self.d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        self.w.until(EC.url_contains("/dashboard"))

    def get_server(self):
        servers = self.api("/api/servers").get("servers", []) or []
        print(f"📦 账号下共 {len(servers)} 台服务器: {[s.get('name') for s in servers]}")
        for s in servers:
            ri = s.get("renewalInfo") or {}
            print(f"   · {s.get('name')} | status={s.get('status')} | "
                  f"面板实例={'有' if s.get('pterodactyl') else '无'} | "
                  f"cancelledAt={ri.get('cancelledAt')} | lastRenewal={ri.get('lastRenewalDate')}")
        return next((s for s in servers if s.get("name") == TARGET_NAME), None)

    # ---------- 状态 ----------
    def get_detail(self, sid):
        return self.api(f"/api/servers/{sid}").get("server", {}) or {}

    def status(self, sid, quiet=False):
        detail = self.get_detail(sid)
        st = (detail.get("status") or "unknown").lower()
        icon, name = STATUS_MAP.get(st, ["❓", st])
        if not quiet:
            print(f"📋 状态核对: {TARGET_NAME} | {icon} {name} | 面板实例={'有' if detail.get('pterodactyl') else '无'}")
        return st, icon, name, detail

    # ---------- 地址 ----------
    def read_address(self, sid=None):
        """从 dashboard 卡片读 Address 字段（站点没给 API，只能读页面）"""
        try:
            if "dashboard" not in self.d.current_url:
                self.d.get("https://greathost.es/dashboard")
                time.sleep(3)
            for card in self.d.find_elements(By.CSS_SELECTOR, ".server-card"):
                try:
                    name = card.find_element(By.CSS_SELECTOR, ".server-name").text.strip()
                except Exception:
                    continue
                if name != TARGET_NAME:
                    continue
                for item in card.find_elements(By.CSS_SELECTOR, ".info-item"):
                    try:
                        label = item.find_element(By.CSS_SELECTOR, ".info-label").text.strip().lower()
                        if label == "address":
                            return item.find_element(By.CSS_SELECTOR, ".info-value").text.strip()
                    except Exception:
                        continue
        except Exception as e:
            print(f"⚠️ 读取地址失败: {e}")
        return ""

    def wait_address(self, tries=None, interval=None):
        """Pending 时等它变成真实域名；返回 (地址文本, 是否可用)"""
        tries = tries or ADDR_TRIES
        interval = interval or ADDR_INTERVAL
        addr = ""
        for i in range(1, tries + 1):
            addr = self.read_address()
            low = (addr or "").lower()
            if addr and not any(w in low for w in PENDING_WORDS):
                break
            print(f"🌐 地址还是 '{addr}'，等待创建（{i}/{tries}）...")
            time.sleep(interval)
        low = (addr or "").lower()
        if not addr:
            return addr, False
        if any(w in low for w in UNAVAILABLE_WORDS):
            return addr, False
        if any(w in low for w in PENDING_WORDS):
            return addr, False
        return addr, True

    # ---------- 电源 ----------
    def power(self, sid, action):
        print(f"🔌 电源操作: {action}")
        return self.api(f"/api/servers/{sid}/power", "POST", {"action": action})

    # ---------- 续期 ----------
    def get_renew_info(self, sid):
        data = self.api(f"/api/renewal/contracts/{sid}")
        return data.get("contract", {}).get("renewalInfo") or data.get("renewalInfo", {})

    def get_btn(self, sid):
        self.d.get(f"https://greathost.es/contracts/{sid}")
        btn = self.w.until(EC.presence_of_element_located((By.ID, "renew-free-server-btn")))
        self.w.until(lambda d: btn.text.strip() != "")
        btn_text = btn.text.strip()
        print(f"🔘 按钮状态: '{btn_text}'")
        return btn_text

    def renew(self, sid):
        print("🚀 正在执行续期 POST...")
        return self.api(f"/api/renewal/contracts/{sid}/renew-free", "POST", {})

    def close(self):
        self.d.quit()


def check_and_start(gh, sid, tag="", patient=False):
    """检查状态；没在跑就点启动。patient=True 时被拒也会等一轮再试（续期后实例可能刚重建）"""
    st, icon, name, detail = gh.status(sid)
    if st == "running":
        return True, st

    for i in range(1, START_TRIES + 1):
        print(f"▶️{tag} 当前 {st}，第 {i}/{START_TRIES} 次点击启动...")
        res = gh.power(sid, "start")
        print(f"   启动响应: success={res.get('success')} msg={res.get('message', '')}")
        if not res.get("success"):
            if patient and i < START_TRIES:
                print(f"   ⏳ 启动被拒，{START_WAIT}s 后再试一次...")
                time.sleep(START_WAIT)
                st, icon, name, detail = gh.status(sid)
                if st == "running":
                    return True, st
                continue
            # 面板里没实例，再点也是白点
            print("   ⚠️ 启动接口拒绝，停止重试")
            break
        print(f"   ⏳ 等待 {START_WAIT}s 观察状态...")
        time.sleep(START_WAIT)
        st, icon, name, detail = gh.status(sid)
        if st == "running":
            return True, st

    return st == "running", st


def run():
    gh = GH()
    try:
        ip = gh.get_ip()
        gh.login()
        srv = gh.get_server()
        if not srv:
            print(f"⚠️ 账号里没有名为 {TARGET_NAME} 的服务器（可能已被取消/删除）")
            send_notice("no_server", [
                ("📛", "目标名称", TARGET_NAME),
                ("💡", "提示", "账号下找不到该服务器，可能已取消或删除；请先在后台重新创建"),
                ("🌐", "落地 IP", f"<code>{ip}</code>"),
            ])
            return
        sid = srv["id"]
        print(f"✅ 已锁定目标服务器: {TARGET_NAME} (ID: {sid})")

        notes = []

        # ================= 阶段 1：续期前先确认是否在跑 =================
        print("\n===== 阶段 1：续期前状态检查 =====")
        addr, addr_ok = gh.wait_address()
        print(f"🌐 地址: '{addr}' | 可用={addr_ok}")
        if not addr_ok:
            notes.append(("🌐", "地址状态", f"'{addr}'（Pending 会等，显示不可用即为不可用）"))

        st0, icon0, name0, _ = gh.status(sid)
        alive, st = check_and_start(gh, sid, tag="[续期前]")
        if alive and st0 != "running":
            notes.append(("▶️", "续期前处理", f"{icon0} {name0} → 已点启动，现在 🟢 Running"))
        elif not alive:
            notes.append(("⚠️", "续期前处理", f"{icon0} {name0} 启动未成功，继续走续期"))

        # ================= 阶段 2：续期 =================
        print("\n===== 阶段 2：续期 =====")
        info = gh.get_renew_info(sid)
        before = calculate_hours(info.get("nextRenewalDate"))
        btn = gh.get_btn(sid)
        print(f"🔘 按钮状态: '{btn}' | 剩余: {before}h")

        if "Wait" in btn:
            m = re.search(r"Wait\s+(\d+\s+\w+)", btn)
            kind = "cooldown"
            fields = [
                ("📛", "服务器名称", TARGET_NAME),
                ("🆔", "ID", f"<code>{sid}</code>"),
                ("⏳", "冷却时间", m.group(1) if m else btn),
                ("📊", "当前累计", f"{before}h"),
            ]
        else:
            res = gh.renew(sid)
            ok = res.get("success", False)
            msg = res.get("message", "无返回消息")
            after = calculate_hours(res.get("details", {}).get("nextRenewalDate")) if ok else before
            print(f"📡 续期响应: {ok} | next={res.get('details',{}).get('nextRenewalDate')} | msg={msg}")

            if ok and after > before:
                kind = "renew_success"
                fields = [
                    ("📛", "服务器名称", TARGET_NAME),
                    ("🆔", "ID", f"<code>{sid}</code>"),
                    ("⏰", "增加时间", f"{before} ➔ {after}h"),
                    ("💡", "提示", msg),
                    ("🌐", "落地 IP", f"<code>{ip}</code>"),
                ]
            elif "5 d" in msg or "5 días" in msg or "5 dias" in msg or before > 108:
                kind = "maxed_out"
                fields = [
                    ("📛", "服务器名称", TARGET_NAME),
                    ("🆔", "ID", f"<code>{sid}</code>"),
                    ("⏰", "剩余时间", f"{after}h"),
                    ("💡", "提示", msg),
                    ("🌐", "落地 IP", f"<code>{ip}</code>"),
                ]
            else:
                kind = "renew_failed"
                fields = [
                    ("📛", "服务器名称", TARGET_NAME),
                    ("🆔", "ID", f"<code>{sid}</code>"),
                    ("⏰", "剩余时间", f"{before}h"),
                    ("💡", "提示", msg),
                    ("🌐", "落地 IP", f"<code>{ip}</code>"),
                ]

        # ================= 阶段 3：续期后再确认一次 =================
        print("\n===== 阶段 3：续期后状态确认 =====")
        # 续期成功后站点要重建面板实例，地址从 Pending 变成真实域名通常要几分钟，
        # 这里给更长的等待窗口，避免刚续完就去点启动而拿到 "Failed to send power action"
        if kind == "renew_success":
            print("⏳ 续期成功，等待面板实例重建（地址变成真实域名）...")
            addr2, addr_ok2 = gh.wait_address(tries=ADDR_TRIES * 3, interval=ADDR_INTERVAL)
        else:
            addr2, addr_ok2 = gh.wait_address()
        print(f"🌐 地址: '{addr2}' | 可用={addr_ok2}")
        st1, icon1, name1, _ = gh.status(sid)
        alive2, st2 = check_and_start(gh, sid, tag="[续期后]", patient=(kind == "renew_success"))
        if alive2 and st1 != "running":
            notes.append(("▶️", "续期后处理", f"{icon1} {name1} → 已点启动，现在 🟢 Running"))
        elif not alive2:
            notes.append(("⚠️", "续期后处理", f"{icon1} {name1} 启动未成功，请到后台手动处理"))
        if addr2 and addr2 != addr:
            notes.append(("🌐", "续期后地址", addr2))

        # ================= 汇总通知 =================
        _, iconF, nameF, _ = gh.status(sid)
        fields = fields + notes + [("🚀", "最终状态", f"{iconF} {nameF}")]

        if any(n[0] == "▶️" for n in notes):
            kind = "started"
        send_notice(kind, fields)

    except Exception as e:
        print(f"🚨 运行异常: {e}")
        send_notice("error", [
            ("📛", "服务器名称", TARGET_NAME),
            ("❌", "故障", f"<code>{str(e)[:100]}</code>"),
            ("🌐", "代理状态", "已尝试直连")
        ])

    finally:
        if 'gh' in locals():
            try:
                gh.close()
            except Exception:
                pass


if __name__ == "__main__":
    run()
