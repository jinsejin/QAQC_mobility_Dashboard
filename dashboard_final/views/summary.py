# 1 기존 시험 결과 요약 (2026-12-21 아티팩트 디자인): 확인 필요 띠 · 핵심 숫자 4개 · 소모 에너지 구성비 · 냉난방 전력 변화 · 요인별 소모율 영향 크기
import plotly.graph_objects as go
import streamlit as st

import analysis as A
import ui
from common import NAV, S, layout

MODES = ["요인별 영향 비교", "조합 예측 · 민감도 분석"]   # 2번 페이지 보기 (factors.py와 같음)
GTABS = ["표본 부족 조합", "예측 이탈 트립"]              # 3번 페이지 보기 (gaps.py와 같음)
BATT = 22800   # 배터리 22.8 kWh (Wh)


def heat_fig(season, h):
    """출발 후 경과 분별 평균 냉난방 전력 (고른 계절 = 빨간 굵은 선, 다른 계절 = 회색 가는 선). 5트립 이상인 분만"""
    other = "여름" if season == "겨울" else "겨울"
    hm = A.heat_by_minute()
    fig = go.Figure()
    fig.add_vrect(x0=0.5, x1=5.5, fillcolor=ui.RED, opacity=0.08, line_width=0,
                  annotation_text="출발 5분", annotation_position="top right", annotation_font=dict(color="#9b2222", size=11))
    ymax = 0
    for se in [other, season]:
        m, n, _ = hm[se]
        me = se == season
        m = m[m.index <= 20]
        ymax = max(ymax, m["kw"].max())
        fig.add_scatter(x=m.index, y=m["kw"], mode="lines", name=f"{se} {n}트립",
                        line=dict(color=ui.RED if me else "#b8bcc8", width=3 if me else 1.6),
                        hovertemplate=f"{se} %{{x}}분: %{{y:.2f}} kW<extra></extra>")
    layout(fig, h, margin=dict(l=10, r=10, t=30, b=10),
           legend=dict(orientation="h", y=1.04, yanchor="bottom", x=1, xanchor="right", traceorder="reversed"))
    fig.update_xaxes(range=[0.5, 20.5], tickvals=[1, 5, 10, 15, 20], ticktext=["1", "5", "10", "15", "20분"], showgrid=False)
    fig.update_yaxes(range=[0, max(4.6, ymax * 1.1)], dtick=1, griddash="dot")
    d = A.seg()
    g = d[d["계절"] == season]
    return fig, g.loc[g["구간번호"] <= 5, "냉난방 전력(kW)"].mean(), g.loc[g["구간번호"] > 5, "냉난방 전력(kW)"].mean()


def go_factor(f):
    S["factor"], S["p2mode"], S["pg"] = f, MODES[0], NAV[1]


def go_gap(t):
    S["gtab"], S["pg"] = t, NAV[2]
    if t == GTABS[1]:
        S.pop(f"trip_{S['season']}", None)   # 첫 이탈 트립부터 보이게


def kpi_html(label, big, unit, sub):
    return (f"<div class='ax-kpi'><span class='l'>{label}</span>"
            f"<span class='b'>{big}<span class='u'>{unit}</span></span>"
            + (f"<span class='s'>{sub}</span>" if sub else "") + "</div>")


def render(season, tag):
    other = "여름" if season == "겨울" else "겨울"
    lv, mean = A.levels(season)
    _, mean_o = A.levels(other)
    rk = A.ranking(season)
    rk = rk[rk["요인"] != "출발 후 시간"].reset_index(drop=True)   # 출발 후 시간은 조건이 아니라 구간이라 뺌
    grid = A.sample_grid(season)
    out = A.outliers(season)
    comp = {s: A.composition(s) for s in ("겨울", "여름")}

    # ---- 확인 필요 띠 ----
    lack = int((~grid["충분"]).sum())
    slope = grid[grid["경사"] != "평지"]
    with st.container(key="alertbar", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown("<span class='ax-alt'>⚠ 확인 필요</span>", unsafe_allow_html=True, width="content")
        st.button(f"표본 부족 **{lack}/{len(grid)} 조합** ({'경사 조합'} {int((~slope['충분']).sum())}/{len(slope)} 부족) ›",
                  key="al_lack", on_click=go_gap, args=(GTABS[0],), help="3번 표본 부족 조합으로 이동")
        bad = out.assign(o=(out["판정"] != "이상").astype(int)).sort_values("o")
        trips = " · ".join(f"{t} {j}" for t, j in zip(bad["트립"], bad["판정"])) or "없음"
        st.button(f"이탈 트립 **{trips}** ›", key="al_out", on_click=go_gap, args=(GTABS[1],), help="3번 예측 이탈 트립으로 이동")

    # ---- 핵심 숫자 4개 ----
    more = (mean / mean_o - 1) * 100
    hs = comp[season]["냉난방%"]
    hs_o = comp[other]["냉난방%"]
    rng = BATT / mean
    rng_o = BATT / mean_o
    hv_km = BATT / (mean * (1 - hs / 100)) - rng
    k = st.columns(4)
    with k[0].container(key="ak0"):
        st.markdown(kpi_html("평균 소모율", f"{mean:.0f}", "Wh/km",
                             f"{other}({mean_o:.0f})보다 1 km당 {abs(more):.0f}% {'더 씀' if more > 0 else '적게 씀'}"), unsafe_allow_html=True)
    with k[1].container(key="ak1"):
        st.markdown(kpi_html("냉난방 에너지 비중", f"{hs:.1f}", "%",
                             f"{other}({hs_o:.1f}%)의 " + (f"{hs / hs_o:.0f}배" if hs > hs_o else "절반" if hs_o / hs > 1.7 else f"{hs / hs_o:.1f}배")),
                    unsafe_allow_html=True)
    with k[2].container(key="ak2"):
        d_ = round(rng - rng_o)
        st.markdown(kpi_html("완충 시 주행 가능 거리", f"{rng:.0f}", "km",
                             f"{other}보다 {abs(d_)} km {'짧음' if d_ < 0 else '김'} · 냉난방 몫 {hv_km:.0f} km"), unsafe_allow_html=True)
    with k[3].container(key="ak3"):
        st.markdown(kpi_html("영향력이 가장 큰 요인", rk.loc[0, "요인"], "", ""), unsafe_allow_html=True)
        st.button("2번에서 자세히 보기", key="k_go2", on_click=go_factor, args=(rk.loc[0, "요인"],), type="tertiary")

    # ---- 소모 에너지 구성비 / 냉난방 전력 변화 ----
    L, R = st.columns(2, gap="medium")
    sp = comp[season]["km"]
    with L.container(border=True, key="s5box"):
        h = "<div class='ax-h'>" + ui.h3("소모 에너지 구성비") + "</div>"
        for nm, key, hc in [("출발 5분", "5분 이내", ui.PC[1]), ("5분 이후", "이후", ui.PC[2])]:
            v = sp[key]
            dp = round(v["주행"] / v["합계"] * 100)
            h += (f"<div class='ax-sbr'><span>{nm}</span><div class='ax-sb'>"
                  f"<div style='flex:{max(dp, .5)} 1 0;background:{ui.PC[0]}'>{dp}%</div>"
                  f"<div style='flex:{max(100 - dp, .5)} 1 0;background:{hc}'>{100 - dp}%</div></div></div>")
        h += ("<div class='ax-lg'>" + ui.legend_sq(ui.PC[0], "주행") + ui.legend_sq(ui.PC[1], "출발 5분 냉난방")
              + ui.legend_sq(ui.PC[2], "5분 이후 냉난방") + "</div>")
        a, b = sp["5분 이내"], sp["이후"]
        h += "<div class='ax-kmt'><div class='hd'><span>Wh/km</span><span>출발 5분</span><span>5분 이후</span><span>차이</span></div>"
        for i, (nm, col) in enumerate([("주행", "#262730"), ("냉난방", "#b02a2a"), ("합계", "#262730")]):
            key = nm if nm != "합계" else "합계"
            dv = a[key] - b[key]
            extra = f" (+{(a[key] / b[key] - 1) * 100:.0f}%)" if nm == "합계" else ""
            h += (f"<div class='{'tot' if i == 2 else 'rw'}'><span>{nm}</span><span>{a[key]:.0f}</span><span>{b[key]:.0f}</span>"
                  f"<span style='color:{col};{'font-weight:700' if i else ''}'>+{dv:.0f}{extra}</span></div>")
        st.markdown(h + "</div>", unsafe_allow_html=True)

    with R.container(border=True, key="hlbox"):
        st.markdown("<div class='ax-h'>" + ui.h3("냉난방 전력 변화 (kW)") + "</div>", unsafe_allow_html=True)
        fig, f5, af = heat_fig(season, 250)
        st.plotly_chart(fig, width="stretch", key=f"hl_{season}", config={"displayModeBar": False})
        st.markdown(f"<div class='ax-note'><b>출발 5분 평균 {f5:.1f} kW → 이후 {af:.1f} kW</b> · 1분 구간 평균</div>", unsafe_allow_html=True)

    # ---- 요인별 소모율 영향 크기 ----
    with st.container(border=True, key="rkbox"):
        st.markdown("<div class='ax-h'>" + ui.h3("요인별 소모율 영향 크기 (Wh/km)") + "</div>"
                    "<div class='ax-rkh'><span>요인</span><span></span><span style='text-align:right'>차이 (계절 평균)</span><span>최저 → 최고</span></div>",
                    unsafe_allow_html=True)
        mx = rk["차이"].max()
        t = lv.set_index(["요인", "단계"])
        for i, r in rk.iterrows():
            f = r["요인"]
            g = lv[lv["요인"] == f]
            lo, hi = g.loc[g["맞춘"].idxmin()], g.loc[g["맞춘"].idxmax()]
            c = st.columns([1.1, 5, 1.9, 3.2], vertical_alignment="center", gap="small")
            c[0].button(f, key=f"rk_{i}", on_click=go_factor, args=(f,), type="tertiary", help=f"{f} 단계별 분석 보기")
            c[1].markdown(f"<div class='ax-rkb'><div style='width:{r['차이'] / mx * 100:.1f}%;background:{ui.RED if i == 0 else '#e8898a'}'></div></div>",
                          unsafe_allow_html=True)
            c[2].markdown(f"<div class='ax-rkv'><span><b>+{r['차이']:.0f}</b> <i>(+{r['차이'] / mean * 100:.0f}%)</i></span>"
                          f"<small>단순 비교 {r['단순']:.0f}</small></div>", unsafe_allow_html=True)
            c[3].markdown(f"<div class='ax-rkt'>{ui.short_of(f, lo['단계'])} <b>{lo['맞춘']:.0f}</b> → {ui.short_of(f, hi['단계'])} <b>{hi['맞춘']:.0f}</b></div>",
                          unsafe_allow_html=True)
        st.markdown("<div class='ax-note'>나머지 요인(기온·속도·경사 등)의 구성을 계절 전체와 같게 맞춘 뒤 비교해 그 요인만의 영향을 봄</div>",
                    unsafe_allow_html=True)
