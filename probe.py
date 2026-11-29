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
src = d.page_source
print("LOGIN OK, SRC", len(src), flush=True)

def show(label, pat, n=2, span=1500):
    print(f"\n########## {label} ##########", flush=True)
    for m in list(re.finditer(pat, src, re.S))[:n]:
        seg = re.sub(r'\s+', ' ', m.group(0))[:span]
        print(seg, flush=True)
        print("-----", flush=True)

show("handleQuickPower", r'function handleQuickPower[\s\S]{0,1400}')
show("powerFetch", r'[^;]{0,300}/power[^;]{0,400}', 4)
show("cancelFunc", r'(?:function|const|async)\s+(?:cancelServer|cancelService|cancelContract)[\s\S]{0,900}', 3)
show("cancelApi", r'[^;]{0,200}(?:/cancel|cancel-)[^;]{0,300}', 4)
show("isServerCancelled", r'function isServerCancelled[\s\S]{0,400}', 1)

print("\n########## ALL /api/ PATHS ##########", flush=True)
for p in sorted(set(re.findall(r"['\"`](/api/[A-Za-z0-9_\-/${}.:]*?)['\"`]", src))):
    print(" ", p, flush=True)

print("\n########## SERVER CARD HTML ##########", flush=True)
m = re.search(r'<div class="server-card[\s\S]{0,3000}?</div>\s*</div>', src)
if m:
    t = re.sub(r'\s+', ' ', m.group(0))
    t = re.sub(r'<svg[\s\S]*?</svg>', '[svg]', t)
    print(t[:2500], flush=True)
d.quit(); print("DONE", flush=True)
