# -*- coding: utf-8 -*-
"""
한국 증시 브리프 → HTML 한 파일로 출력 (그래프 포함)
"""
import sys, io, os, base64, webbrowser
from datetime import datetime, timedelta

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

try:
    from pykrx import stock
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    _avail = {f.name for f in font_manager.fontManager.ttflist}
    for _f in ['Malgun Gothic', 'NanumGothic', 'NanumBarunGothic',
               'AppleGothic', 'Noto Sans CJK KR']:
        if _f in _avail:
            matplotlib.rcParams['font.family'] = _f
            break
    matplotlib.rcParams['axes.unicode_minus'] = False
except ImportError as e:
    print("[오류] 패키지 없음:", e)
    input("\n엔터...")
    sys.exit(1)

TOP_N = 15
DAYS = 10          # 추이 그래프 기간(영업일 기준 대략)
HERE = os.path.dirname(os.path.abspath(__file__))

BG = "#1a1d24"
FG = "#e6e8eb"
GRID = "#272b34"


def find_gdrive():
    """구글 드라이브 동기화 폴더 찾기"""
    import string
    names = ["내 드라이브", "My Drive"]
    # 가상 드라이브 (G:, H: ...)
    for L in string.ascii_uppercase[3:]:
        for n in names:
            p = f"{L}:\\{n}"
            if os.path.isdir(p):
                return p
    # 예전 방식 (홈 폴더 안)
    for n in ["Google Drive", "GoogleDrive"]:
        p = os.path.expanduser(f"~\\{n}")
        if os.path.isdir(p):
            return p
    return None


def table(df, cols, headers, color_col=None):
    h = "<table><thead><tr><th class='rank'>#</th>"
    for c in headers:
        h += f"<th>{c}</th>"
    h += "</tr></thead><tbody>"
    for i, (_, row) in enumerate(df.iterrows(), 1):
        h += f"<tr><td class='rank'>{i}</td>"
        for c in cols:
            v = row[c]
            cls = ""
            if c == color_col:
                cls = "up" if v > 0 else ("down" if v < 0 else "")
                v = f"{v:+.2f}%"
            elif isinstance(v, (int, float)):
                v = f"{v:,.0f}"
            h += f"<td class='{cls}'>{v}</td>"
        h += "</tr>"
    return h + "</tbody></table>"


def fig_to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight",
                facecolor=BG)
    plt.close(fig)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"<img src='data:image/png;base64,{b64}'>"


def style_ax(ax, title):
    ax.set_facecolor(BG)
    ax.set_title(title, color=FG, fontsize=11, pad=10)
    ax.tick_params(colors="#8b92a0", labelsize=9)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.7)
    ax.axhline(0, color="#4a5160", linewidth=1)


def flow_chart(market, start, end):
    """일자별 외국인·기관 순매수 추이 (막대)"""
    df = stock.get_market_trading_value_by_date(start, end, market)
    cols = {c: c for c in df.columns}
    fore = next((c for c in df.columns if "외국인" in c), None)
    inst = next((c for c in df.columns if "기관" in c), None)
    if fore is None or inst is None:
        raise ValueError(f"컬럼 못 찾음: {list(df.columns)}")

    d = df[[fore, inst]] / 1e8
    x = [i.strftime("%m/%d") for i in d.index]
    fig, ax = plt.subplots(figsize=(7.5, 3.0), facecolor=BG)
    w = 0.38
    pos = range(len(x))
    ax.bar([p - w/2 for p in pos], d[fore], w, label="외국인", color="#ff5b5b")
    ax.bar([p + w/2 for p in pos], d[inst], w, label="기관", color="#4d8bff")
    ax.set_xticks(list(pos))
    ax.set_xticklabels(x, rotation=0)
    ax.set_ylabel("억원", color="#8b92a0", fontsize=9)
    style_ax(ax, f"{market} 일별 순매수")
    lg = ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=FG, fontsize=9)
    return fig_to_img(fig)


def main():
    day = stock.get_nearest_business_day_in_a_week()
    d = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    start = (datetime.strptime(day, "%Y%m%d") - timedelta(days=DAYS*2)).strftime("%Y%m%d")
    print(f"기준일 {d} · 데이터 받는 중...")

    # 1. 추이 그래프
    charts = ""
    for market in ["KOSPI", "KOSDAQ"]:
        try:
            charts += flow_chart(market, start, day)
        except Exception as e:
            charts += f"<p class='err'>{market} 추이 실패: {e}</p>"

    # 2. 투자자별 순매수
    blocks, nets = [], {}
    for market in ["KOSPI", "KOSDAQ"]:
        for inv in ["외국인", "기관합계"]:
            try:
                df = stock.get_market_net_purchases_of_equities(day, day, market, inv)
                df = df.sort_values("순매수거래대금", ascending=False)
                nets[(market, inv)] = df
                t = df.head(TOP_N).copy()
                t["억"] = (t["순매수거래대금"] / 1e8).round(0)
                blocks.append((f"{market} · {inv} 순매수 상위",
                               table(t, ["종목명", "억"], ["종목명", "순매수(억)"])))
            except Exception as e:
                blocks.append((f"{market} · {inv}", f"<p class='err'>{e}</p>"))

    # 3. 쌍끌이
    both = ""
    for market in ["KOSPI", "KOSDAQ"]:
        try:
            f = nets[(market, "외국인")].head(40)
            g = nets[(market, "기관합계")].head(40)
            m = f[["종목명", "순매수거래대금"]].merge(
                g[["종목명", "순매수거래대금"]], on="종목명", suffixes=("_외", "_기"))
            m["합"] = m["순매수거래대금_외"] + m["순매수거래대금_기"]
            m = m.sort_values("합", ascending=False).head(10)
            m["외국인"] = (m["순매수거래대금_외"] / 1e8).round(0)
            m["기관"] = (m["순매수거래대금_기"] / 1e8).round(0)
            m["총합"] = (m["합"] / 1e8).round(0)
            both += f"<h3>{market}</h3>" + (
                table(m, ["종목명", "외국인", "기관", "총합"],
                      ["종목명", "외국인(억)", "기관(억)", "합계(억)"])
                if len(m) else "<p class='err'>겹치는 종목 없음</p>")
        except Exception as e:
            both += f"<p class='err'>{market}: {e}</p>"

    # 4. 거래대금 상위
    try:
        o = stock.get_market_ohlcv_by_ticker(day, market="ALL")
        o = o[o["거래대금"] > 0].copy()
        o["종목명"] = [stock.get_market_ticker_name(t) for t in o.index]
        o = o.sort_values("거래대금", ascending=False).head(TOP_N)
        o["억"] = (o["거래대금"] / 1e8).round(0)
        money = table(o, ["종목명", "종가", "등락률", "억"],
                      ["종목명", "종가", "등락률", "거래대금(억)"], color_col="등락률")
    except Exception as e:
        money = f"<p class='err'>{e}</p>"

    cards = "".join(f"<div class='card'><h2>{t}</h2>{b}</div>" for t, b in blocks)

    html = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>증시 브리프 {d}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Malgun Gothic','맑은 고딕',-apple-system,sans-serif;
background:#0f1115;color:#e6e8eb;padding:16px;line-height:1.5}}
header{{max-width:1400px;margin:0 auto 18px}}
h1{{font-size:20px}} .sub{{color:#8b92a0;font-size:13px;margin-top:4px}}
.wrap{{max-width:1400px;margin:0 auto;display:grid;
grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}}
.card{{background:#1a1d24;border:1px solid #272b34;border-radius:10px;padding:16px}}
.full{{grid-column:1/-1}}
h2{{font-size:15px;margin-bottom:12px;color:#fff}}
h3{{font-size:13px;color:#8b92a0;margin:14px 0 6px}}
img{{width:100%;height:auto;border-radius:6px;margin-bottom:10px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{text-align:right;padding:7px 6px;color:#8b92a0;font-weight:500;
border-bottom:1px solid #272b34;font-size:12px}}
th:nth-child(2){{text-align:left}}
td{{text-align:right;padding:7px 6px;border-bottom:1px solid #1f232b}}
td:nth-child(2){{text-align:left;color:#fff}}
.rank{{color:#4a5160;width:26px;text-align:center !important;font-size:11px}}
.up{{color:#ff5b5b}} .down{{color:#4d8bff}} .err{{color:#ff8a65;font-size:13px}}
.note{{max-width:1400px;margin:18px auto 0;color:#6b7280;font-size:12px;line-height:1.7}}
@media(max-width:600px){{body{{padding:10px}} .card{{padding:12px}} table{{font-size:12px}}}}
</style></head><body>
<header><h1>증시 브리프</h1>
<div class="sub">기준일 {d} · 전일 종료 기준 · 예측 아님</div></header>
<div class="wrap">
<div class="card full"><h2>최근 순매수 추이</h2>{charts}</div>
<div class="card full"><h2>외국인 · 기관 동시 순매수 (쌍끌이)</h2>{both}</div>
<div class="card full"><h2>거래대금 상위</h2>{money}</div>
{cards}
</div>
<div class="note">
순매수 = 산 금액 − 판 금액 · 단위 억원<br>
막대가 위로 = 그날 순매수, 아래로 = 순매도<br>
쌍끌이는 외국인·기관 상위 40위 안에 함께 든 종목
</div></body></html>"""

    # 깃허브 액션에서 돌 때: docs/index.html 로 저장하고 끝
    out_dir = os.environ.get("OUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        p = os.path.join(out_dir, "index.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"완료 → {p}")
        return

    # 로컬 저장
    path = os.path.join(HERE, "브리프.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"완료 → {path}")

    # 구글 드라이브 자동 탐색 후 저장 (폰에서 보기용)
    drive = find_gdrive()
    if drive:
        try:
            folder = os.path.join(drive, "증시브리프")
            os.makedirs(folder, exist_ok=True)
            gpath = os.path.join(folder, "브리프.html")
            with open(gpath, "w", encoding="utf-8") as f:
                f.write(html)
            # 날짜별 보관본도 하나
            with open(os.path.join(folder, f"브리프_{day}.html"), "w",
                      encoding="utf-8") as f:
                f.write(html)
            print(f"드라이브 → {gpath}")
        except Exception as e:
            print(f"드라이브 저장 실패: {e}")
    else:
        print("구글 드라이브 폴더를 못 찾았습니다. (로컬만 저장)")

    try:
        webbrowser.open("file:///" + path.replace("\\", "/"))
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("[오류]", e)
        input("\n엔터...")
