#!/usr/bin/env python3
"""Chạy: python server.py  rồi mở http://localhost:8000"""
import json, os, re, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

API_KEY = os.environ.get("FOOTBALL_API_KEY") or "DAN_KEY_VAO_DAY"
BASE = "https://api.5dollarfootballapi.com/v1"
TRANG = Path(__file__).with_name("index.html")
CACHE = {}  # đường dẫn -> (hết hạn, mã HTTP, nội dung)

def goi_api(path, ttl):
    cu = CACHE.get(path)
    if cu and cu[0] > time.time():
        return cu[1], cu[2]
    req = urllib.request.Request(BASE + path, headers={
        "Authorization": f"Bearer {API_KEY}", "User-Agent": "web-keo/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            ma, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        ma, body, ttl = e.code, e.read(), 30
        if ma == 429 and cu and cu[1] == 200:  # hết lượt thì dùng dữ liệu cũ
            return cu[1], cu[2]
    except OSError:
        return 502, json.dumps({"success": 0, "error": {"message": "Không kết nối được API"}}).encode()
    CACHE[path] = (time.time() + ttl, ma, body)
    return ma, body

ODDS_KEY = os.environ.get("ODDS_API_KEY") or "DAN_KEY_THE_ODDS_API"
GIAI_1XBET = {"soccer_epl", "soccer_spain_la_liga", "soccer_italy_serie_a",
              "soccer_france_ligue_one", "soccer_germany_bundesliga", "soccer_uefa_champs_league"}

def goi_1xbet(sport, loc="bookmakers=onexbet&markets=h2h,totals", han=3600):
    khoa = (sport, han)
    cu = CACHE.get(khoa)
    if cu and cu[0] > time.time():
        return cu[1], cu[2]
    url = (f"https://api.the-odds-api.com/v4/sports/{sport}/odds/?apiKey={ODDS_KEY}"
           f"&{loc}&oddsFormat=decimal")
    ttl = han  # mỗi lần gọi tốn 2 credit, gói free có 500/tháng
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            ma, body = 200, json.dumps({"success": 1, "data": json.load(r)}).encode()
    except (OSError, ValueError) as e:
        ma, ttl = getattr(e, "code", 502), 300
        loi = "Không lấy được odds 1xBet (kiểm tra ODDS_API_KEY hoặc hết credit)"
        body = json.dumps({"success": 0, "error": {"message": loi}}).encode()
    CACHE[khoa] = (time.time() + ttl, ma, body)
    return ma, body

class Web(BaseHTTPRequestHandler):
    def gui(self, ma, body, kieu="application/json"):
        self.send_response(ma)
        self.send_header("Content-Type", kieu + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):  # Render dùng HEAD để kiểm tra web còn sống
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        p = self.path.split("?")[0]
        odds = re.fullmatch(r"/api/odds/(\d+)", p)
        doi = re.fullmatch(r"/api/phong-do/(\d+)", p)
        giai = re.fullmatch(r"/api/giai/(\d+)", p)
        xbet = re.fullmatch(r"/api/1xbet/(\w+)", p)
        if p == "/":
            self.gui(200, TRANG.read_bytes(), "text/html")
        elif p == "/api/live":
            self.gui(*goi_api("/fixtures?status=live&per_page=500", 120))
        elif p == "/api/sap-da":
            # làm tròn 30 phút để cache dùng lại được
            t = int(time.time()) // 1800 * 1800
            self.gui(*goi_api(f"/fixtures?status=scheduled&start_time={t}&end_time={t + 86400}&per_page=100", 1800))
        elif p == "/api/giai":
            self.gui(*goi_api("/leagues?popular=1&per_page=100", 86400))
        elif giai:
            self.gui(*goi_api(f"/leagues/{giai[1]}/fixtures?status=scheduled&order=asc&per_page=20", 3600))
        elif xbet and xbet[1] in GIAI_1XBET:
            self.gui(*goi_1xbet(xbet[1]))
        elif p == "/api/nba":
            self.gui(*goi_1xbet("basketball_nba", "regions=eu&markets=h2h,spreads,totals"))
        elif m := re.fullmatch(r"/api/odds-live/(\d+)", p):
            self.gui(*goi_api(f"/fixtures/{m[1]}/odds?trong-tran=1", 120))
        elif p == "/api/nba-live":
            self.gui(*goi_1xbet("basketball_nba", "regions=eu&markets=h2h,spreads,totals", 300))
        elif doi:
            self.gui(*goi_api(f"/teams/{doi[1]}/fixtures?status=finished&per_page=10", 21600))
        elif odds:
            self.gui(*goi_api(f"/fixtures/{odds[1]}/odds", 600))
        else:
            self.gui(404, b'{"success":0}')

if __name__ == "__main__":
    print("Mở http://localhost:8000  (Ctrl+C để dừng)")
    ThreadingHTTPServer(("0.0.0.0" if "PORT" in os.environ or "RENDER" in os.environ else "127.0.0.1", int(os.environ.get("PORT", 8000))), Web).serve_forever()
