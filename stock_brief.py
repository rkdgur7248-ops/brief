# -*- coding: utf-8 -*-
"""증시 브리프 — KRX 직접 호출 (pykrx 불필요)"""
import os, io, json, time, base64, webbrowser
from datetime import datetime, timedelta
import requests, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

_av = {f.name for f in font_manager.fontManager.ttflist}
for _f in ['Malgun Gothic','NanumGothic','NanumBarunGothic','AppleGothic','Noto Sans CJK KR']:
    if _f in _av:
        matplotlib.rcParams['font.family'] = _f; break
matplotlib.rcParams['axes.unicode_minus'] = False

HERE = os.path.dirname(os.path.abspath(__file__))
URL  = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
HDR  = {"User-Agent":"Mozilla/5.0",
        "Referer":"https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd"}
S = requests.Session(); S.headers.update(HDR)

TOP_N, DAYS = 15, 10
BG, FG, GRID = "#1a1d24", "#e6e8eb", "#272b34"
UP, DOWN = "#ff5b5b", "#4d8bff"

def post(bld, **kw):
    d = {"bld": bld, "csvxls_isNo": "false"}; d.update(kw)
    for i in range(4):
        try:
            j = S.post(URL, data=d, timeout=30).json()
            k = [x for x in j if x.startswith("Out") or x == "output"]
            if k: return j[k[0]]
        except Exception: pass
        time.sleep(1.2 * (i + 1))
    return []

def n(s):
    try: return float(str(s).replace(",", "") or 0)
    except Exception: return 0.0

def calendar(d=40):
    e = datetime.today(); s = e - timedelta(days=d * 2)
    r = post("dbms/MDC/STAT/standard/MDCSTAT01701", isuCd="KR7005930003",
             isuCd2="KR7005930003", strtDd=s.strftime("%Y%m%d"),
             endDd=e.strftime("%Y%m%d"), adjStkPrc="2", adjStkPrc_check="Y")
    return sorted(x["TRD_DD"].replace("/", "") for x in r)

def investor(day, mkt, code):
    r = post("dbms/MDC/STAT/standard/MDCSTAT02401", mktId=mkt, invstTpCd=code,
             strtDd=day, endDd=day, askBid="3", detailView="1")
    return pd.DataFrame([{"종목": x["ISU_NM"], "코드": x["ISU_SRT_CD"],
                          "순매수": n(x["NETBID_TRDVAL"])} for x in r])

def quotes(day, mkt):
    r = post("dbms/MDC/STAT/standard/MDCSTAT01501", mktId=mkt, trdDd=day, money="1")
    return pd.DataFrame([{"종목": x["ISU_ABBRV"], "코드": x["ISU_SRT_CD"],
                          "종가": n(x["TDD_CLSPRC"]), "등락률": n(x["FLUC_RT"]),
                          "거래대금": n(x["ACC_TRDVAL"])} for x in r])

def eok(v): return f"{v/1e8:,.0f}억"

def img(fig):
    b = io.BytesIO(); fig.savefig(b, format="png", dpi=110,
        bbox_inches="tight", facecolor=BG); plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()

def flow_chart(mkt, days):
    f, i = [], []
    for d in days:
        f.append(investor(d, mkt, "9000")["순매수"].sum() / 1e12)
        i.append(investor(d, mkt, "7050")["순매수"].sum() / 1e12)
    x = range(len(days)); w = 0.38
    fig, ax = plt.subplots(figsize=(9, 3.1), facecolor=BG)
    ax.set_facecolor(BG)
    ax.bar([v - w/2 for v in x], f, w, label="외국인", color="#4d8bff")
    ax.bar([v + w/2 for v in x], i, w, label="기관",   color="#ff9f43")
    ax.axhline(0, color=FG, lw=.8)
    ax.set_xticks(list(x)); ax.set_xticklabels([d[4:6]+"/"+d[6:] for d in days],
        color=FG, fontsize=8.5)
    ax.tick_params(colors=FG); ax.set_ylabel("조 원", color=FG, fontsize=9)
    ax.grid(axis="y", color=GRID, lw=.6); ax.set_axisbelow(True)
    for s in ax.spines.values(): s.set_color(GRID)
    ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=FG, fontsize=9)
    ax.set_title(f"{mkt_name(mkt)} 일별 순매수", color=FG, fontsize=11, pad=10)
    return img(fig)

def mkt_name(m): return "코스피" if m == "STK" else "코스닥"

def table(df, cols, heads, color_col=None):
    h = "<table><tr>" + "".join(f"<th>{x}</th>" for x in heads) + "</tr>"
    for _, r in df.iterrows():
        h += "<tr>"
        for c in cols:
            v = r[c]
            if c == "등락률":
                col = UP if v > 0 else (DOWN if v < 0 else FG)
                h += f'<td style="color:{col}">{v:+.2f}%</td>'
            elif c in ("순매수", "거래대금"):
                h += f"<td>{eok(v)}</td>"
            elif c == "종가":
                h += f"<td>{v:,.0f}</td>"
            else:
                h += f"<td class=nm>{v}</td>"
        h += "</tr>"
    return h + "</table>"

def main():
    cal = calendar()
    if len(cal) < DAYS + 1:
        print("KRX에서 데이터를 못 받았습니다. 잠시 후 다시 실행하세요."); return
    day  = cal[-1]
    span = cal[-DAYS:]
    print(f"기준일 {day}")

    parts = []
    for mkt in ("STK", "KSQ"):
        print(f"  {mkt_name(mkt)} ...")
        chart = flow_chart(mkt, span)
        F = investor(day, mkt, "9000")
        I = investor(day, mkt, "7050")
        Q = quotes(day, mkt)
        qi = Q.set_index("코드")

        both = set(F.nlargest(40, "순매수")["코드"]) & set(I.nlargest(40, "순매수")["코드"])
        B = pd.DataFrame([{"종목": qi.loc[c, "종목"] if c in qi.index else c,
            "순매수": float(F.set_index("코드").loc[c, "순매수"]) +
                      float(I.set_index("코드").loc[c, "순매수"]),
            "등락률": float(qi.loc[c, "등락률"]) if c in qi.index else 0}
            for c in both]).nlargest(10, "순매수") if both else pd.DataFrame()

        V = Q.nlargest(TOP_N, "거래대금")

        def card(t, df, cols, heads):
            return f'<div class=card><h3>{t}</h3>{table(df, cols, heads)}</div>'

        parts.append(f"""
<section><h2>{mkt_name(mkt)}</h2>
<img src="{chart}">
<div class=grid>
{card("쌍끌이 (외국인·기관 동시 매수)", B, ["종목","순매수","등락률"], ["종목","합계 순매수","등락률"]) if len(B) else ''}
{card("거래대금 상위", V, ["종목","거래대금","등락률"], ["종목","거래대금","등락률"])}
{card("외국인 순매수", F.nlargest(TOP_N,"순매수"), ["종목","순매수"], ["종목","순매수"])}
{card("기관 순매수", I.nlargest(TOP_N,"순매수"), ["종목","순매수"], ["종목","순매수"])}
</div></section>""")

    html = f"""<!DOCTYPE html><html lang=ko><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>증시 브리프 {day}</title><style>
*{{box-sizing:border-box}}
body{{background:{BG};color:{FG};font-family:-apple-system,'Malgun Gothic',sans-serif;
margin:0;padding:18px;line-height:1.5}}
h1{{font-size:20px;margin:0 0 4px}}
.sub{{color:#8b93a1;font-size:13px;margin-bottom:22px}}
h2{{font-size:17px;margin:28px 0 12px;padding-bottom:7px;border-bottom:1px solid {GRID}}}
h3{{font-size:13px;margin:0 0 9px;color:#9aa3b2;font-weight:600}}
img{{width:100%;border-radius:9px;margin-bottom:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:12px}}
.card{{background:#20242d;border-radius:11px;padding:14px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th{{text-align:right;color:#6b7280;font-weight:500;padding:3px 0;font-size:11.5px}}
th:first-child{{text-align:left}}
td{{text-align:right;padding:4px 0;border-top:1px solid #2a2f3a}}
td.nm{{text-align:left;max-width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
</style></head><body>
<h1>증시 브리프</h1><div class=sub>{day[:4]}.{day[4:6]}.{day[6:]} 기준 · 금액 단위 억 원</div>
{''.join(parts)}
<div class=sub style="margin-top:30px">자료: 한국거래소</div>
</body></html>"""

    out = os.environ.get("OUT_DIR")
    if out:
        os.makedirs(out, exist_ok=True)
        p = os.path.join(out, "index.html")
        open(p, "w", encoding="utf-8").write(html)
        print("완료 →", p); return

    p = os.path.join(HERE, "브리프.html")
    open(p, "w", encoding="utf-8").write(html)
    print("완료 →", p)
    try: webbrowser.open("file:///" + p.replace("\\", "/"))
    except Exception: pass

if __name__ == "__main__":
    main()
