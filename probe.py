import os, json, time, re
from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL = os.getenv("GREATHOST_EMAIL", ""); PASSWORD = os.getenv("GREATHOST_PASSWORD", "")
opts = Options(); opts.add_argument("--headless=new"); opts.add_argument("--no-sandbox")
d = webdriver.Chrome(options=opts); w = WebDriverWait(d, 30)
d.get("https://greathost.es/login")
w.until(EC.presence_of_element_located((By.NAME, "email"))).send_keys(EMAIL)
d.find_element(By.NAME, "password").send_keys(PASSWORD)
d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
w.until(EC.url_contains("/dashboard")); time.sleep(4)
print("LOGIN OK", flush=True)

def jsget(path):
    return d.execute_script("return fetch(arguments[0],{credentials:'include'}).then(r=>r.text()).catch(e=>'ERR '+e.toString())", path)

def show(label, pat, n=2, span=1400):
    src = d.page_source
    print(f"\n########## {label} ##########", flush=True)
    hits = list(re.finditer(pat, src, re.S))[:n]
    if not hits: print("(none)", flush=True)
    for m in hits:
        print(re.sub(r'\s+', ' ', m.group(0))[:span], flush=True); print("-----", flush=True)

show("sendPowerAction", r'sendPowerAction\s*[:(=][\s\S]{0,900}', 3)
show("createServerApi", r'[^;]{0,150}(?:method:\s*.POST.[^;]{0,150}/api/servers|/api/servers[^;]{0,200}method)[^;]{0,200}', 3)

print("\n########## GET /api/servers ##########", flush=True)
print(jsget("/api/servers")[:1500], flush=True)

sid = "12bc87d3-c9ce-41b2-b589-633cebcd60ed"
for ep in [f"/api/servers/{sid}", f"/api/renewal/contracts/{sid}", f"/api/servers/vps/{sid}/status"]:
    print(f"\n########## GET {ep} ##########", flush=True)
    print(jsget(ep)[:1200], flush=True)

print("\n########## CONTRACTS PAGE ##########", flush=True)
d.get(f"https://greathost.es/contracts/{sid}"); time.sleep(4)
print("URL:", d.current_url, flush=True)
print("TEXT:", d.find_element(By.TAG_NAME, "body").text[:1800], flush=True)
print("BUTTONS:", flush=True)
for el in d.find_elements(By.CSS_SELECTOR, "button, a.btn, [onclick]"):
    try:
        t = (el.text or '').strip().replace('\n', ' ')
        oc = (el.get_attribute('onclick') or '')[:80]
        i = el.get_attribute('id') or ''
        c = (el.get_attribute('class') or '')[:50]
        if t or oc or i:
            print(f"  id='{i}' class='{c}' text='{t[:40]}' onclick='{oc}'", flush=True)
    except Exception: pass
show("cancelOnContract", r'[^;]{0,120}cancel[^;]{0,200}', 6, 400)

print("\n########## CONTRACTS PAGE REQUESTS ##########", flush=True)
for r in d.requests:
    u = r.url
    if '/api/' in u and not any(x in u for x in ('.css', '.js', '.png', '.svg')):
        print(f"{r.method} {u}", flush=True)
d.quit(); print("DONE", flush=True)
