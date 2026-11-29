import os, json, time, re, requests
from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL = os.getenv("GREATHOST_EMAIL", "")
PASSWORD = os.getenv("GREATHOST_PASSWORD", "")
TARGET = os.getenv("TARGET_NAME", "nhb789")

opts = Options()
opts.add_argument("--headless=new"); opts.add_argument("--no-sandbox")
opts.add_argument("--window-size=1600,1400")
d = webdriver.Chrome(options=opts)
w = WebDriverWait(d, 30)

d.get("https://greathost.es/login")
w.until(EC.presence_of_element_located((By.NAME, "email"))).send_keys(EMAIL)
d.find_element(By.NAME, "password").send_keys(PASSWORD)
d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
w.until(EC.url_contains("/dashboard"))
time.sleep(4)
print("LOGIN OK", flush=True)

token = d.execute_script("return localStorage.getItem('token')||localStorage.getItem('authToken')||sessionStorage.getItem('token')||''")
print("TOKEN FOUND:", bool(token), flush=True)
H = {"Authorization": "Bearer " + token} if token else {}

srv = requests.get("https://greathost.es/api/servers", headers=H, timeout=20).json()
print("\n=== /api/servers ===", flush=True)
print(json.dumps(srv, ensure_ascii=False)[:2500], flush=True)

sid = None
for s in srv.get('servers', []):
    if s.get('name') == TARGET: sid = s.get('id')
print("SID:", sid, flush=True)

if sid:
    for ep in [f"/api/servers/{sid}", f"/api/servers/{sid}/information"]:
        r = requests.get("https://greathost.es"+ep, headers=H, timeout=20)
        print(f"\n=== GET {ep} -> {r.status_code} ===", flush=True)
        print(r.text[:1200], flush=True)

print("\n=== BODY TEXT ===", flush=True)
print(d.find_element(By.TAG_NAME, "body").text[:3000], flush=True)

src = d.page_source
print("\n=== SRC LEN ===", len(src), flush=True)
keys = ["power-action-btn", "btn-start", "btn-stop", "power", "cancelServer", "cancel-server", "Show Cancelled", "showCancelled"]
for k in keys:
    for m in list(re.finditer(re.escape(k), src))[:3]:
        seg = src[max(0, m.start()-500): m.start()+700]
        seg = re.sub(r'\s+', ' ', seg)
        print(f"\n--- [{k}] ---\n{seg[:1100]}", flush=True)

# 点击 start 按钮观察请求
before = len(d.requests)
try:
    btn = d.find_element(By.CSS_SELECTOR, "button.btn-start, .power-action-btn.btn-start")
    print("\nSTART BTN found, clicking...", flush=True)
    d.execute_script("arguments[0].click();", btn)
    time.sleep(5)
    for r in d.requests[before:]:
        u = r.url
        if any(x in u for x in ('.css','.js','.png','.svg','cloudflare','google')):
            continue
        body = ''
        try:
            if r.response and r.response.body:
                b = r.response.body
                body = b[:300].decode('utf-8','ignore')
        except Exception: pass
        print(f"REQ {r.method} {u} -> {r.response.status_code if r.response else '?'} | {body[:250]}", flush=True)
except Exception as e:
    print("no start btn:", e, flush=True)

d.quit()
print("DONE", flush=True)
