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
w.until(EC.url_contains("/dashboard")); time.sleep(5)
print("LOGIN OK", flush=True)
src=d.page_source

print("\n##### Pending 上下文 #####", flush=True)
for m in list(re.finditer(r'.{500}Pending.{500}', src, re.I))[:3]:
    print(re.sub(r'\s+',' ',m.group(0))[:1100], flush=True); print("-----", flush=True)

print("\n##### address 出现处 #####", flush=True)
for m in list(re.finditer(r'.{150}(address|Address|ADDRESS).{250}', src))[:12]:
    seg=re.sub(r'\s+',' ',m.group(0))
    if 'email' in seg.lower() and 'server' not in seg.lower(): continue
    print(seg[:420], flush=True); print("..", flush=True)

print("\n##### 卡片 innerHTML #####", flush=True)
try:
    c=d.find_element(By.CSS_SELECTOR,".server-card")
    html=c.get_attribute('innerHTML')
    html=re.sub(r'<svg[\s\S]*?</svg>','[svg]',html)
    print(re.sub(r'\s+',' ',html)[:2500], flush=True)
except Exception as e: print("no card", e, flush=True)

print("\n##### 卡片上 address 元素 #####", flush=True)
for sel in ['.server-address','[data-address]','.address','.info-value','.server-info-value']:
    try:
        for el in d.find_elements(By.CSS_SELECTOR, sel)[:6]:
            print(f"{sel} -> '{el.text.strip()[:60]}' | html={el.get_attribute('outerHTML')[:200]}", flush=True)
    except Exception as e: pass
d.quit(); print("DONE", flush=True)
