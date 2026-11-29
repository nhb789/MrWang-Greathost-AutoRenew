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
w.until(EC.url_contains("/dashboard")); time.sleep(3)
print("LOGIN OK", flush=True)

sid = "12bc87d3-c9ce-41b2-b589-633cebcd60ed"
d.get(f"https://greathost.es/contracts/{sid}"); time.sleep(4)
src = d.page_source

def show(label, pat, n=2, span=1600):
    print(f"\n########## {label} ##########", flush=True)
    hits = list(re.finditer(pat, src, re.S))[:n]
    if not hits: print("(none)", flush=True)
    for m in hits:
        print(re.sub(r'\s+', ' ', m.group(0))[:span], flush=True); print("-----", flush=True)

show("confirmCancel", r"confirm-cancel-btn[\s\S]{0,1200}", 2)
show("cancelFetch", r"[^;]{0,250}(?:/cancel|DELETE|method:\s*.DELETE.)[^;]{0,350}", 5)
show("createServerBody", r"fetch\('/api/servers'[\s\S]{0,1200}", 1)
show("createBody2", r"body:\s*JSON\.stringify\(\{[\s\S]{0,700}", 2)

print("\n########## DASHBOARD CREATE FLOW ##########", flush=True)
d.get("https://greathost.es/dashboard"); time.sleep(4)
src2 = d.page_source
for m in list(re.finditer(r"fetch\('/api/servers'[\s\S]{0,1500}", src2, re.S))[:1]:
    print(re.sub(r'\s+', ' ', m.group(0)), flush=True)
print("\n--- game select options ---", flush=True)
for m in list(re.finditer(r'<option[^>]*value="[^"]*"[^>]*>[^<]*</option>', src2))[:25]:
    print(m.group(0)[:120], flush=True)
d.quit(); print("DONE", flush=True)
