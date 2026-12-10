"""모나용평 슬로프 운영현황을 읽어 status.json에 이번 주 기록을 쌓는다."""
import json, re, urllib.request, datetime, os

URL = "https://www.yongpyong.co.kr/kor/skiNboard/slope/openStatusBoard.do"
OUT = "status.json"
KST = datetime.timezone(datetime.timedelta(hours=9))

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

def alpensia():
    """알펜시아 슬로프 운영현황 페이지에 들어있는 운영 기간(오픈일~종료일)을 읽는다."""
    try:
        r = urllib.request.Request("https://www.alpensia.com/ski/slope-now.do", headers=req.headers)
        h = urllib.request.urlopen(r, timeout=30).read().decode("utf-8", "ignore")
        e = h.index("]');", h.index("ski700ConditionStatusSeq"))
        s = h.rindex("'[", 0, e)
        rows = json.loads(h[s + 1:e + 1])
        out = {}
        for x in rows:
            parts = [t.strip() for t in x["ski700ConditionStatusTitle"].split("-")]
            v = (x.get("ski700ConditionStatusData") or "").strip()
            if len(parts) == 3 and parts[2] in ("오픈일", "종료일"):
                k = ("d" if parts[1] == "주간" else "n") + ("s" if parts[2] == "오픈일" else "e")
                out.setdefault(parts[0], {})[k] = v
            elif len(parts) == 2 and parts[1] == "난이도" and parts[0] != "구분":
                out.setdefault(parts[0], {})["lv"] = v
        return out or None
    except Exception as e:
        print("alpensia fail", e)
        return None

def road():
    """ITS 국가교통정보센터 CCTV 중 [영동선] 대관령 카메라의 영상 주소를 받는다."""
    key = os.environ.get("ITS_KEY")
    if not key:
        print("road: ITS_KEY 없음")
        return None
    found = []
    for ctype in ("4", "1"):  # 4: HTTPS 스트리밍, 1: HLS 스트리밍 (둘 다 시도)
        try:
            q = ("https://openapi.its.go.kr:9443/cctvInfo?apiKey=" + key + "&type=ex&cctvType=" + ctype +
                 "&minX=128.55&maxX=128.95&minY=37.55&maxY=37.80&getType=json")
            d = json.loads(urllib.request.urlopen(urllib.request.Request(q, headers=req.headers), timeout=30).read().decode("utf-8", "ignore"))
            rows = d.get("response", {}).get("data") or []
            if isinstance(rows, dict):
                rows = [rows]
            print("road type", ctype, "->", [r.get("cctvname") for r in rows])
            for r in rows:
                if "대관령" in (r.get("cctvname") or "") and (r.get("cctvurl") or "").startswith("https"):
                    found.append({"name": r["cctvname"], "url": r["cctvurl"], "type": ctype})
        except Exception as e:
            print("road fail", ctype, type(e).__name__)
        if found:
            break
    if not found:
        return None
    best = next((f for f in found if "영동" in f["name"]), found[0])
    return best

def road_events():
    """대관령 일대(영동선 강릉~진부 구간)의 사고·공사·통제 등 돌발상황을 받는다."""
    key = os.environ.get("ITS_KEY")
    if not key:
        return None
    try:
        q = ("https://openapi.its.go.kr:9443/eventInfo?apiKey=" + key + "&type=all&eventType=all"
             "&minX=128.45&maxX=128.95&minY=37.55&maxY=37.80&getType=json")
        d = json.loads(urllib.request.urlopen(urllib.request.Request(q, headers=req.headers), timeout=30).read().decode("utf-8", "ignore"))
        rows = d.get("body", {}).get("items") or d.get("response", {}).get("data") or []
        if isinstance(rows, dict):
            rows = [rows]
        out = []
        for r in rows:
            out.append({k: (r.get(k) or "") for k in ("roadName", "eventType", "eventDetailType", "message", "startDate", "endDate", "lanesBlocked")})
        print("events", len(out), [o["roadName"] + "/" + o["eventType"] for o in out][:10])
        return out
    except Exception as e:
        print("events fail", type(e).__name__, e.__class__)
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
alp = alpensia() or data.get("alpensia")
rd = road() or data.get("road")
ev = road_events()
if ev is None:
    ev = data.get("events")
json.dump({"updated": now.strftime("%Y-%m-%d %H:%M"), "weather": w, "alpensia": alp, "road": rd, "events": ev, "events_at": now.strftime("%H:%M") if ev is not None else data.get("events_at"), "now": slopes, "days": days},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(slopes), "slopes")
