# 1 전체 요약: 2019 시제품 주행 시험에서 어떤 조건이 에너지를 더 썼나 (핵심 숫자 4개 · 출발 5분 vs 이후 · 냉난방 전력 선 · 요인별 영향 크기)
import plotly.graph_objects as go
import streamlit as st

import analysis as A
from common import C_HIGH, N_TRIPS, NAV, S, box_title, layout

GREY, LIGHT = "#8a8f99", "#e88a8a"


def heat_fig(season, h):
    """출발 후 경과 분별 냉난방 전력 선 그래프 (1페이지·2페이지 에너지 예측 공통).
    선 = 경과 분별 1분 구간 평균 (5트립 이상인 분만), 아래 문구 = 출발 5분 / 이후 1분 구간 평균"""
    other = "여름" if season == "겨울" else "겨울"
    hm = A.heat_by_minute()
    fig = go.Figure()
    fig.add_vrect(x0=0.5, x1=5.5, fillcolor=C_HIGH, opacity=0.08, line_width=0,   # 1~5분 칸 전체를 덮음
                  annotation_text="출발 5분", annotation_position="top left", annotation_font_color=C_HIGH)
    ymax = 0
    for se in [other, season]:
        m, n, _ = hm[se]
        me = se == season
        m = m[m.index <= 20]
        ymax = max(ymax, m["kw"].max())
        fig.add_scatter(x=m.index, y=m["kw"], mode="lines+markers", name=f"{se} {n}트립", marker=dict(size=4 if me else 3),
                        line=dict(color=C_HIGH if me else "#b9bcc6", width=3 if me else 1.6),
                        hovertemplate=f"{se} %{{x}}분: %{{y:.2f}} kW<extra></extra>")
    layout(fig, h, margin=dict(l=10, r=10, t=28, b=10), legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right", traceorder="reversed"))
    fig.update_xaxes(range=[0.5, 20.5], tickvals=[1, 5, 10, 15, 20], ticktext=["1", "5", "10", "15", "20분"], showgrid=False,
                     title_text="출발 후 경과 시간 (분)", title_font_size=11)
    fig.update_yaxes(range=[0, ymax * 1.15], griddash="dot", title_text="냉난방 전력 (kW)", title_font_size=11)
    d = A.seg()
    g = d[d["계절"] == season]
    f5, af = g.loc[g["구간번호"] <= 5, "냉난방 전력(kW)"].mean(), g.loc[g["구간번호"] > 5, "냉난방 전력(kW)"].mean()
    return fig, f5, af


def go_factor(f):
    S["factor"] = f
    S["pg"] = NAV[1]
    S["p2mode"] = "요인 분석"


def render(season, tag):
    other = "여름" if season == "겨울" else "겨울"
    lv, avg = A.levels(season)
    _, avg_o = A.levels(other)
    rk = A.ranking(season)
    sp, share, conc = A.start_split(season)
    grid = A.sample_grid(season)
    out = A.outliers(season)
    n_seg = (A.seg()["계절"] == season).sum()

    st.markdown(f"<div class='pgh'><span class='pgt'>2019 시제품 주행 시험 요약: 어떤 조건에서 에너지를 더 썼나</span></div>", unsafe_allow_html=True)

    # ---- 핵심 숫자 4개 ----
    k = st.columns(4)
    more = (avg / avg_o - 1) * 100
    with k[0].container(key="kc0"):
        st.markdown(f"<div class='kpi2'><div class='lab'>평균 소모율 (실측)</div><div class='big'>{avg:.0f}<span class='unit'>Wh/km</span></div>"
                    f"<div class='sub'>{other}({avg_o:.0f})보다 1 km당 {abs(more):.0f}% {'더' if more > 0 else '덜'} 씀</div></div>", unsafe_allow_html=True)
    with k[1].container(key="kc1"):
        st.markdown(f"<div class='kpi2'><div class='lab'>냉난방 에너지 비중 (전체 소모 대비)</div><div class='big'>{share:.1f}<span class='unit'>%</span></div>"
                    f"<div class='sub'>냉난방 에너지의 {conc:.0f}%가 출발 5분 구간에 집중</div></div>", unsafe_allow_html=True)
    rc = rk[rk["요인"] != "출발 후 시간"].reset_index(drop=True)   # 출발 후 시간은 조건이 아니라 구간이라 카드에서는 뺌
    r0, r1 = rc.iloc[0], rc.iloc[1]
    with k[2].container(key="kc2"):
        st.markdown(f"<div class='kpi2'><div class='lab'>가장 영향이 큰 요인 (주행 조건)</div><div class='big'>{r0['요인']}<span class='unit'>+{r0['차이']:.0f} Wh/km</span></div>"
                    f"<div class='sub'>{season} 평균 대비 +{r0['비율']:.0f}% · 다음은 {r1['요인']} +{r1['차이']:.0f}</div></div>", unsafe_allow_html=True)
        st.button("2번에서 단계별로 보기 ›", key="k_go2", on_click=go_factor, args=(r0["요인"],), type="tertiary")
    lack = int((~grid["충분"]).sum())
    with k[3].container(key="kc3"):
        st.markdown(f"<div class='kpi2'><div class='lab'>확인이 더 필요한 부분</div><div class='big' style='color:#b3261e'>{lack}<span class='unit'>/ {len(grid)} 조합</span></div>"
                    f"<div class='sub'>기온·속도·경사 조합 중 표본 부족 · 예측 이탈 트립 {len(out)}건</div></div>", unsafe_allow_html=True)
        st.button("3번에서 보기 ›", key="k_go3", on_click=lambda: S.__setitem__("pg", NAV[2]), type="tertiary")

    # ---- 같은 1 km, 출발 5분 vs 이후 / 출발 후 경과 분별 냉난방 전력 ----
    L, R = st.columns(2)
    with L.container(border=True, key="s5box"):
        box_title(st, "같은 1 km, 출발 5분 vs 이후 (실측 Wh/km)")
        h = ""
        for key, nm, hc in [("5분 이내", "출발 5분", C_HIGH), ("이후", "5분 이후", LIGHT)]:
            v = sp[key]
            dw, hw = v["주행"] / v["합계"] * 100, v["냉난방"] / v["합계"] * 100   # 각 구간 합계 = 100%
            h += (f"<div class='sbr'><div class='sbn'>{nm}<small>{v['합계']:.0f} Wh/km</small></div><div class='sbk'>"
                  f"<div style='width:{dw:.1f}%;background:{GREY}'>{v['주행'] / v['합계'] * 100:.0f}%</div>"
                  f"<div style='width:{hw:.1f}%;background:{hc}'>{v['냉난방'] / v['합계'] * 100:.0f}%</div></div></div>")
        h += (f"<div class='lg'><span class='sq' style='background:{GREY}'></span>주행 (구동·보조 전력 포함) "
              f"<span class='sq' style='background:{C_HIGH}'></span>출발 5분 냉난방 <span class='sq' style='background:{LIGHT}'></span>5분 이후 냉난방"
              f" · 막대 = 각 구간 합계를 100%로 본 구성비</div>")
        a, b = sp["5분 이내"], sp["이후"]
        h += "<table class='mt'><tr><th>주행 / 냉난방</th><th>출발 5분 (Wh/km)</th><th>5분 이후 (Wh/km)</th><th>차이 (Wh/km)</th></tr>"
        for nm in ["주행", "냉난방"]:
            dlt = a[nm] - b[nm]
            h += f"<tr><td>{nm}</td><td>{a[nm]:.0f}</td><td>{b[nm]:.0f}</td><td style='{'color:#b3261e;font-weight:600' if nm == '냉난방' else ''}'>{dlt:+.0f}</td></tr>"
        h += (f"<tr class='tot'><td>합계</td><td>{a['합계']:.0f}</td><td>{b['합계']:.0f}</td>"
              f"<td>{a['합계'] - b['합계']:+.0f} (5분 이후 대비 {(a['합계'] / b['합계'] - 1) * 100:+.0f}%)</td></tr></table>")
        h += (f"<div class='foot'>1 km당 냉난방은 출발 5분이 약 {a['냉난방'] / b['냉난방']:.1f}배 · 주행 차이({a['주행'] - b['주행']:+.0f})는 "
              f"차가운 구동계와 저속 출발의 영향으로 추정, 분리 확인 필요</div>")
        st.markdown(h, unsafe_allow_html=True)

    with R.container(border=True, key="hlbox"):
        box_title(st, "출발 후 경과 분별 냉난방 전력 (실측, kW)")
        fig, f5, af = heat_fig(season, 290)
        st.plotly_chart(fig, width="stretch", key=f"hl_{season}", config={"displayModeBar": False})
        st.markdown(f"<div class='foot'><b>출발 5분 평균 {f5:.1f} kW → 이후 {af:.1f} kW (약 {f5 / af:.1f}배)</b> · 1분 구간 평균</div>", unsafe_allow_html=True)

    # ---- 요인별 영향 크기 ----
    with st.container(border=True, key="rkbox"):
        box_title(st, "요인별 영향 크기 (조건을 맞춘 실측 소모율의 최대 차이, Wh/km)", "요인을 누르면 2번에서 단계별로 분석")
        st.markdown("<div class='rkh'><span>요인</span><span></span><span>차이 (계절 평균 대비)</span><span>가장 낮은 단계 → 가장 높은 단계</span></div>",
                    unsafe_allow_html=True)
        mx = rk["차이"].max()
        for i, r in rk.iterrows():
            c = st.columns([1.1, 5, 1.6, 3], vertical_alignment="center")
            c[0].button(r["요인"], key=f"rk_{i}", on_click=go_factor, args=(r["요인"],), type="tertiary")
            col = C_HIGH if i == 0 else ("#e99a9a" if i == 1 else "#c9ccd6")
            c[1].markdown(f"<div class='rkb'><div style='width:{r['차이'] / mx * 100:.1f}%;background:{col}'></div></div>", unsafe_allow_html=True)
            c[2].markdown(f"<div class='rkv'><b>+{r['차이']:.0f}</b> <span>(+{r['비율']:.0f}%)</span><div class='rks'>단순 비교 {r['단순']:.0f}</div></div>",
                          unsafe_allow_html=True)
            c[3].markdown(f"<div class='rkt'>{r['낮은']} {r['낮은값']:.0f} → {r['높은']} {r['높은값']:.0f}</div>", unsafe_allow_html=True)
        st.markdown("<div class='foot'>조건을 맞춘 평균 = 다른 요인의 구성은 실제 그대로 두고 이 요인만 해당 단계로 바꿨을 때의 모델 예측 평균 "
                    "(계절별 Ridge, 속도대×냉난방·출발 5분 포함). 단순 비교 = 단계별 실측 평균의 차이 (요인끼리 겹친 영향이 섞임).</div>", unsafe_allow_html=True)
