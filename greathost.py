##### greathost.py api后台协议抓取，指定名续期 ######
##### 流程：① 续期前先看有没有在跑 → 没跑就点启动
#####       ② 启动不起来（不可用）→ 取消 → 重新续期 → 启动
#####       ③ 正常续期
#####       ④ 续期后再确认一次运行状态，没跑再点启动，仍不行则再走一次取消重建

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
AUTO_RECOVER = os.getenv("AUTO_RECOVER", "1") != "0"  # 设 0 可关闭「取消→续期→启动」自愈
START_WAIT = int(os.getenv("START_WAIT", "60"))       # 每次启动后等待秒数
START_TRIES = int(os.getenv("START_TRIES", "2"))      # 每次启动尝试次数

STATUS_MAP = {
    "running": ["🟢", "Running"],
    "starting": ["🟡", "Starting"],
    "stopped": ["🔴", "Stopped"],
    "offline": ["⚪", "Offline"],
    "suspended": ["🚫", "Suspended"]
}
BAD_STATES = ("stopped", "offline", "suspended")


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
        "recovered": "🛠️ <b>GreatHost 已取消重建并启动</b>",
        "dead": "🚨 <b>GreatHost 服务器起不来</b>",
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

    # ---------- 电源 ----------
    def power(self, sid, action):
        print(f"🔌 电源操作: {action}")
        return self.api(f"/api/servers/{sid}/power", "POST", {"action": action})

    # ---------- 续期 / 取消 ----------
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

    def cancel(self, sid):
        print("🗑️ 正在取消服务器合同...")
        return self.api(f"/api/renewal/contracts/{sid}/cancel", "POST", {})

    def close(self):
        self.d.quit()


def check_and_start(gh, sid, tag=""):
    """检查状态；没在跑就点启动。返回 (是否 running, 状态, 是否判定为不可用)"""
    st, icon, name, detail = gh.status(sid)
    if st == "running":
        return True, st, False

    unusable = False
    for i in range(1, START_TRIES + 1):
        print(f"▶️{tag} 当前 {st}，第 {i}/{START_TRIES} 次点击启动...")
        res = gh.power(sid, "start")
        print(f"   启动响应: success={res.get('success')} msg={res.get('message', '')}")
        if not res.get("success"):
            # 接口直接拒绝（面板里没实例 / 已挂起），视为不可用，不再空等
            unusable = True
            break
        print(f"   ⏳ 等待 {START_WAIT}s 观察状态...")
        time.sleep(START_WAIT)
        st, icon, name, detail = gh.status(sid)
        if st == "running":
            return True, st, False

    if st in BAD_STATES:
        unusable = True
    return st == "running", st, unusable


def rebuild(gh, sid, tag=""):
    """不可用流程：取消 → 重新续期 → 启动"""
    print(f"\n===== {tag} 进入「取消 → 续期 → 启动」流程 =====")
    c = gh.cancel(sid)
    print(f"🗑️ 取消响应: success={c.get('success')} msg={c.get('message', '')}")
    if not c.get("success"):
        print("⚠️ 取消失败（面板里没有实例），跳过重建，需人工到后台处理")
        st, icon, name, _ = gh.status(sid)
        return False, st, icon, name, c, {"success": False, "message": "取消失败，已跳过续期"}
    time.sleep(15)

    r = gh.renew(sid)
    print(f"🚀 重新续期响应: success={r.get('success')} msg={r.get('message', '')}")
    time.sleep(10)

    p = gh.power(sid, "start")
    print(f"🔌 启动响应: success={p.get('success')} msg={p.get('message', '')}")
    time.sleep(START_WAIT)

    st, icon, name, _ = gh.status(sid)
    return (st == "running"), st, icon, name, c, r


def run():
    gh = GH()
    try:
        ip = gh.get_ip()
        gh.login()
        srv = gh.get_server()
        if not srv:
            raise Exception(f"未找到服务器 {TARGET_NAME}")
        sid = srv["id"]
        print(f"✅ 已锁定目标服务器: {TARGET_NAME} (ID: {sid})")

        notes = []   # 过程记录，最后一起发

        # ================= 阶段 1：续期前先确认是否在跑 =================
        print("\n===== 阶段 1：续期前状态检查 =====")
        st0, icon0, name0, _ = gh.status(sid)
        alive, st, unusable = check_and_start(gh, sid, tag="[续期前]")
        rebuilt = False

        if alive and st0 != "running":
            notes.append(("▶️", "续期前处理", f"{icon0} {name0} → 已补启动"))
        elif not alive:
            if not AUTO_RECOVER:
                send_notice("dead", [
                    ("📛", "服务器名称", TARGET_NAME),
                    ("🆔", "ID", f"<code>{sid}</code>"),
                    ("🚀", "服务器状态", st),
                    ("💡", "提示", "续期前启动失败，AUTO_RECOVER=0 未执行取消重建"),
                ])
                return
            ok, st, icon, name, c, r = rebuild(gh, sid, tag="续期前")
            rebuilt = True
            if c.get("success"):
                notes.append(("🗑️", "续期前处理", f"{st0} 起不来 → 已取消重建 → {icon} {name}"))
            else:
                notes.append(("🚨", "续期前处理", f"{st0} 起不来，且取消失败（面板无实例），需人工处理"))

        # ================= 阶段 2：正常续期 =================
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
        st1, icon1, name1, _ = gh.status(sid)
        alive2, st2, unusable2 = check_and_start(gh, sid, tag="[续期后]")

        if alive2 and st1 != "running":
            notes.append(("▶️", "续期后处理", f"{icon1} {name1} → 已补启动"))
        elif not alive2 and not rebuilt:
            if AUTO_RECOVER:
                ok, st2, icon2, name2, c, r = rebuild(gh, sid, tag="续期后")
                if c.get("success"):
                    notes.append(("🗑️", "续期后处理", f"{st1} 起不来 → 已取消重建 → {icon2} {name2}"))
                else:
                    notes.append(("🚨", "续期后处理", f"{st1} 起不来，且取消失败（面板无实例），需人工处理"))
            else:
                notes.append(("🚨", "续期后处理", f"{st1} 起不来，AUTO_RECOVER=0 未处理"))

        # ================= 汇总通知 =================
        _, iconF, nameF, _ = gh.status(sid)
        fields = fields + notes + [("🚀", "最终状态", f"{iconF} {nameF}")]

        if "Wait" not in btn and kind == "renew_success" and notes:
            kind = "started"
        if any(n[0] == "🗑️" for n in notes):
            kind = "recovered" if iconF == "🟢" else "dead"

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
