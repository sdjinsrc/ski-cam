"""모나용평 슬로프 운영현황을 읽어 status.json에 이번 주 기록을 쌓는다."""
import json, re, urllib.request, datetime, os

URL = "https://www.yongpyong.co.kr/kor/skiNboard/slope/openStatusBoard.do"
OUT = "status.json"
KST = datetime.timezone(datetime.timedelta(hours=9))

_now = datetime.datetime.now(KST)
if os.path.exists(OUT) and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
    try:
        if json.load(open(OUT, encoding="utf-8")).get("updated", "")[:13] == _now.strftime("%Y-%m-%d %H"):
            print("이번 시간은 이미 업데이트됨"); raise SystemExit(0)
    except (ValueError, OSError):
        pass

req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"})
html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
table = re.search(r"<table.*?</table>", html, re.S).group(0)  # 첫 표 = 슬로프

slopes = {}
for row in re.findall(r"<tr.*?</tr>", table, re.S):
    tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
    if len(tds) < 3:
        continue
    name = re.sub(r"<[^>]+>|\s", "", tds[0])
    st = [("OPEN" in re.sub(r"<[^>]+>", "", t).upper()) for t in tds[1:3]]
    if name:
        slopes[name] = {"d": st[0], "n": st[1]}

if not slopes:
    raise SystemExit("슬로프 표를 읽지 못함")

def weather():
    """스키장현장소식 페이지의 날씨칸을 읽는다. 실패해도 슬로프 기록은 저장한다."""
    try:
        r = urllib.request.Request("https://www.yongpyong.co.kr/kor/skiNboard/live.do", headers=req.headers)
        h = urllib.request.urlopen(r, timeout=30).read().decode("utf-8", "ignore")
        a = re.search(r'class="weatherArea".*?</div>\s*</div>\s*(?:<dl>.*?</dl>\s*)+', h, re.S).group(0)
        txt = lambda x: re.sub(r"<[^>]+>|\s+", " ", x).strip()
        w = {"sky": txt(re.search(r'class="nowWt"[^>]*>(.*?)<', a, re.S).group(1))}
        for k, v in re.findall(r"<em>(.*?)</em>\s*<strong>(.*?)</strong>", a, re.S):
            w[txt(k)] = txt(v).replace(" ", "")
        for k, v in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", a, re.S):
            w[txt(k)] = txt(v).replace(" ", "")
        return w
    except Exception as e:
        print("weather fail", e)
        return None

now = datetime.datetime.now(KST)
today = now.strftime("%Y-%m-%d")
monday = (now - datetime.timedelta(days=now.weekday())).strftime("%Y-%m-%d")

data = {"days": {}}
if os.path.exists(OUT):
    try:
        data = json.load(open(OUT, encoding="utf-8"))
    except Exception:
        pass
days = {k: v for k, v in data.get("days", {}).items() if k >= monday}

# 하루 중 한 번이라도 열렸으면 그날은 OPEN으로 남긴다
prev = days.get(today, {})
for n, s in slopes.items():
    p = prev.get(n, {"d": False, "n": False})
    prev[n] = {"d": p["d"] or s["d"], "n": p["n"] or s["n"]}
days[today] = prev

w = weather() or data.get("weather")
json.dump({"updated": now.strftime("%Y-%m-%d %H:%M"), "weather": w, "now": slopes, "days": days},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(slopes), "slopes")
