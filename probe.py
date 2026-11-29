import os, json, time, re
from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL = os.getenv("GREATHOST_EMAIL", "")
PASSWORD = os.getenv("GREATHOST_PASSWORD", "")
PROXY_URL = os.getenv("PROXY_URL", "")
TARGET = os.getenv("TARGET_NAME", "nhb789")

opts = Options()
opts.add_argument("--headless=new")
opts.add_argument("--no-sandbox")
opts.add_argument("--window-size=1600,1400")
proxy = {'proxy': {'http': PROXY_URL, 'https': PROXY_URL}} if PROXY_URL else None
d = webdriver.Chrome(options=opts, seleniumwire_options=proxy)
w = WebDriverWait(d, 30)
SKIP = ('.css', '.js', '.png', '.jpg', '.jpeg', '.svg', '.woff', '.ico',
        'cloudflare', 'google', 'gstatic', 'fonts', 'beacon')

def dump(tag):
    print(f"\n===== REQUESTS [{tag}] =====", flush=True)
    seen = set()
    for r in d.requests:
        u = r.url
        if any(x in u for x in SKIP) or u in seen:
            continue
        seen.add(u)
        body = ''
        try:
            if r.response and r.response.body:
                b = r.response.body
                body = (b[:260].decode('utf-8', 'ignore') if isinstance(b, bytes) else str(b)[:260])
        except Exception:
            pass
        code = r.response.status_code if r.response else '?'
        print(f"{r.method} {u} -> {code} | {body[:220]}", flush=True)

def buttons(tag):
    print(f"\n===== BUTTONS [{tag}] =====", flush=True)
    for el in d.find_elements(By.CSS_SELECTOR, "button, a.btn, [role='button'], .btn-start, .action-start"):
        try:
            t = (el.text or '').strip().replace('\n', ' ')
            i = el.get_attribute('id') or ''
            c = (el.get_attribute('class') or '')[:60]
            h = el.get_attribute('href') or ''
            if t or i or c:
                print(f"  <{el.tag_name}> id='{i}' class='{c}' text='{t[:50]}' href='{h[:80]}'", flush=True)
        except Exception:
            pass

d.get("https://greathost.es/login")
w.until(EC.presence_of_element_located((By.NAME, "email"))).send_keys(EMAIL)
d.find_element(By.NAME, "password").send_keys(PASSWORD)
d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
w.until(EC.url_contains("/dashboard"))
print("LOGIN OK", flush=True)
time.sleep(3)

dump("dashboard")
buttons("dashboard")
print("\n===== BODY dashboard =====", flush=True)
print(d.find_element(By.TAG_NAME, "body").text[:2500], flush=True)

servers = d.execute_script("return fetch('/api/servers').then(r=>r.json()).catch(e=>({err:e.toString()}))")
print("\n===== /api/servers =====", flush=True)
print(json.dumps(servers)[:2000], flush=True)

sid = None
for s in (servers or {}).get('servers', []):
    if s.get('name') == TARGET:
        sid = s.get('id')
print("SID:", sid, flush=True)

if sid:
    info = d.execute_script(f"return fetch('/api/servers/{sid}/information').then(r=>r.json()).catch(e=>({{err:e.toString()}}))")
    print("\n===== information =====", flush=True)
    print(json.dumps(info)[:1500], flush=True)

    for path in [f"/contracts/{sid}", f"/servers/{sid}", f"/services/{sid}", f"/dashboard/servers/{sid}"]:
        try:
            d.get("https://greathost.es" + path)
            time.sleep(3)
            print(f"\n##### PAGE {path} -> {d.current_url}", flush=True)
            buttons(path)
            print("TEXT:", d.find_element(By.TAG_NAME, "body").text[:1200], flush=True)
        except Exception as e:
            print("ERR", path, e, flush=True)

# 安全探测：GET 候选端点，404=不存在，405/200=存在
print("\n===== ENDPOINT PROBE =====", flush=True)
cands = []
if sid:
    for suffix in ["start", "stop", "restart", "cancel", "terminate", "delete",
                   "power", "power/start", "power/stop", "suspend", "resume", "status"]:
        cands.append(f"/api/servers/{sid}/{suffix}")
    cands += [f"/api/servers/{sid}", f"/api/renewal/contracts/{sid}/cancel"]
for ep in cands:
    r = d.execute_script(
        "const u=arguments[0];"
        "return fetch(u,{method:'GET'}).then(r=>r.status+' '+u).catch(e=>'ERR '+e.toString()+' '+u)", ep)
    print("PROBE", r, flush=True)

dump("all")
d.quit()
print("DONE", flush=True)
