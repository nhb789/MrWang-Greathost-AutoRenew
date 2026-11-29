import os, json, time, re
from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL=os.getenv("GREATHOST_EMAIL",""); PASSWORD=os.getenv("GREATHOST_PASSWORD","")
opts=Options(); opts.add_argument("--headless=new"); opts.add_argument("--no-sandbox")
d=webdriver.Chrome(options=opts); w=WebDriverWait(d,30)
d.get("https://greathost.es/login")
w.until(EC.presence_of_element_located((By.NAME,"email"))).send_keys(EMAIL)
d.find_element(By.NAME,"password").send_keys(PASSWORD)
d.find_element(By.CSS_SELECTOR,"button[type='submit']").click()
w.until(EC.url_contains("/dashboard")); time.sleep(4)
print("LOGIN OK", flush=True)

def jsget(p):
    return d.execute_script("return fetch(arguments[0],{credentials:'include'}).then(r=>r.text()).catch(e=>'ERR '+e.toString())", p)

print("\n===== /api/servers RAW =====", flush=True)
print(jsget("/api/servers"), flush=True)

sid="12bc87d3-c9ce-41b2-b589-633cebcd60ed"
for ep in [f"/api/servers/{sid}", f"/api/servers/{sid}/connection", f"/api/renewal/contracts/{sid}"]:
    print(f"\n===== {ep} =====", flush=True)
    print(jsget(ep)[:1500], flush=True)

src=d.page_source
print("\n===== createServerCard =====", flush=True)
for m in list(re.finditer(r'function createServerCard[\s\S]{0,3000}', src))[:1]:
    print(re.sub(r'\s+',' ',m.group(0))[:3000], flush=True)

print("\n===== ADDRESS 片段 =====", flush=True)
for m in list(re.finditer(r'.{250}ADDRESS.{600}', src, re.I))[:2]:
    print(re.sub(r'\s+',' ',m.group(0))[:900], flush=True); print("-----", flush=True)

print("\n===== 卡片实际文本 =====", flush=True)
try:
    print(d.find_element(By.CSS_SELECTOR,".server-card").text[:800], flush=True)
except Exception as e:
    print("no card", e, flush=True)
d.quit(); print("DONE", flush=True)
