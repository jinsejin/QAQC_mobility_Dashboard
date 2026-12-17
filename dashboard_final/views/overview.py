# 1 소비 큰 조건·냉난방 몫: 결론 상자 · 핵심 숫자 4개 · 주행 vs 냉난방 · 냉난방 전력 선 · 조건별 실제 소모율 · 정의
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import (
    C_GREY, C_HIGH, C_LOW,
    HEAT, LEVELS, N_TRIPS, PERF_BASE, PERF_MODEL, SPEEDS,
    SPEED_WORD, T, TEMPS, TEMP_LABEL, WH, bar_rows,
    box_title, go_trip, kpi, layout, md, pick, seg_all,
    short, flow_header, handoff,
)


def render(season, tag):
    """season = "겨울"/"여름", tag = 여름이면 " (참고)"."""
    flow_header(0, "지난 시험 기록으로 소비가 컸던 조건과 그중 냉난방이 차지한 비율을 정리한다. 이 결과로 다음 시험에서 냉난방 설정을 세분화할지, 속도·경사 조건을 다양화할지 정한다")
    seg = seg_all.copy()
    seg["시간h"] = np.where(seg["평균 속도(km/h)"] > 0.5, seg["이동 거리(km)"] / seg["평균 속도(km/h)"], 1 / 60)
    seg["냉난방Wh"] = seg["냉난방 전력(kW)"] * 1000 * seg["시간h"]
    tp = seg.groupby("트립").agg(계절=("계절", "first"), E=("실제 에너지(Wh)", "sum"), H=("냉난방Wh", "sum")).reset_index()
    tp["비중"] = tp["H"] / tp["E"] * 100
    other = "여름" if season == "겨울" else "겨울"
    CA = T["조건평균"]
    avg = {s_: CA[(CA["계절"] == s_) & (CA["조건 종류"] == "전체")].iloc[0] for s_ in ["겨울", "여름"]}
    a_s, a_o = avg[season]["실제 평균 소모율(Wh/km)"], avg[other]["실제 평균 소모율(Wh/km)"]
    sh = {s_: tp[tp["계절"] == s_]["비중"].median() for s_ in ["겨울", "여름"]}
    pf = T["성능"]
    m_ = pf[(pf["방법"] == PERF_MODEL) & (pf["계절"] == season)].iloc[0]
    b_ = pf[(pf["방법"] == PERF_BASE) & (pf["계절"] == season)].iloc[0]
    mg = T["관리도"][T["관리도"]["계절"] == season]
    out = mg[mg["판정"] != "정상"]

    # ---- 소비 큰 조건과 그 안의 냉난방 몫 (냉난방 값이 있는 1분 구간만, 에너지 합 기준) ----
    hs = seg[(seg["계절"] == season) & seg["냉난방 전력(kW)"].notna()]
    st5 = hs["출발 후 5분 이내"].astype(str).str.lower().eq("true")
    def share(q):
        d = hs[q]
        return d["실제 에너지(Wh)"].sum() / d["이동 거리(km)"].sum(), d["냉난방Wh"].sum() / d["실제 에너지(Wh)"].sum() * 100, d["트립"].nunique(), len(d), d["이동 거리(km)"].sum()
    # 조건 = 주행 환경(속도·경사·기온). 출발 직후 5분은 조건이 아니라 트립 안의 '구간'이라 따로 봄
    cold = TEMPS[season][0]
    COND = [("정체 (30 km/h 미만)", hs["속도대"] == "30 미만"), ("오르막", hs["경사 단계"] == "오르막"),
            ("고속 (60 km/h 이상)", hs["속도대"] == "60 이상"), (f"추운 날 ({TEMP_LABEL.get(cold, cold)})", hs["외기온 단계"] == cold)]
    rows_ = [(n_, *share(q)) for n_, q in COND]
    s5, s_after = share(st5), share(~st5)
    tot_r, tot_sh, n_trip, _, tot_km = share(hs["계절"] == season)
    big3 = [x for x in sorted(rows_, key=lambda x: -x[1]) if x[1] > tot_r * 1.05][:3] or sorted(rows_, key=lambda x: -x[1])[:1]
    fc0 = CA[(CA["계절"] == season) & ~CA["조건 종류"].isin(["전체", "출발 구분"])]
    rng = fc0.groupby("조건 종류")["실제 평균 소모율(Wh/km)"].agg(lambda v: v.max() - v.min()).sort_values(ascending=False)
    RN = {"냉난방": "냉난방", "속도대": "속도", "경사": "경사", "외기온": "출발 기온", "출발 구분": "출발 후 시간"}
    heat_rank = list(rng.index).index("냉난방") + 1

    # ---- 한 줄 결론 ----
    short_n = lambda n_: n_.split(" (")[0]
    top_txt = " · ".join(f"<b>{short_n(n_)}</b> {r_:.0f} Wh/km" for n_, r_, *_ in big3)
    sh_txt = " · ".join(f"{short_n(n_)} <b>{h_:.0f}%</b>" for n_, _, h_, *_ in big3)
    hot0 = [short_n(n_) for n_, _, h_, *_ in rows_ if h_ >= 20] + (["출발 직후 5분"] if s5[1] >= 20 else [])
    if tot_sh >= 20:
        nxt = "냉난방 몫 20% 이상 → <b>냉난방 설정 세분화</b> 우선"
    elif hot0:
        nxt = f"<b>{'·'.join(hot0)}</b>: 냉난방 설정 세분화 / 나머지: <b>속도·경사 조건 다양화</b>"
    else:
        nxt = "모든 조건에서 냉난방 몫 20% 미만 → <b>속도·경사 조건 다양화</b> 우선"


    # ---- 전력·에너지 (냉난방 값이 있는 1분 구간, 시간 가중) ----
    def pw(s_):
        d = seg[(seg["계절"] == s_) & seg["냉난방 전력(kW)"].notna()]
        h_, e_ = d["냉난방Wh"].sum(), d["실제 에너지(Wh)"].sum()
        t_ = d["시간h"].sum()
        return dict(hkw=h_ / 1000 / t_, dkw=(e_ - h_) / 1000 / t_, h=h_ / 1000, d=(e_ - h_) / 1000, e=e_ / 1000,
                    km=d["이동 거리(km)"].sum(), hr=t_, n=d["트립"].nunique(), seg=len(d))
    P = {s_: pw(s_) for s_ in ["겨울", "여름"]}
    p_, q_ = P[season], P[other]

    # ---- 핵심 숫자 4개: 냉난방 평균 전력 → 주행 평균 전력 → 에너지 소모율 → 소비를 가장 크게 바꾸는 조건 ----
    k = st.columns(4)
    kpi(k[0], "냉난방에 쓴 평균 전력", f"{p_['hkw']:.2f}", "kW",
        f"총 {p_['h']:.1f} kWh · 전체 소비의 {tot_sh:.0f}% · {other} {q_['hkw']:.2f} kW")
    kpi(k[1], "주행에 쓴 평균 전력", f"{p_['dkw']:.2f}", "kW",
        f"총 {p_['d']:.1f} kWh · 전체 소비의 {100 - tot_sh:.0f}% · {other} {q_['dkw']:.2f} kW")
    kpi(k[2], "에너지 소모율", f"{a_s:.0f}", "Wh/km",
        (f"{other} {a_o:.0f}의 약 {a_s / a_o:.1f}배" if a_s > a_o else f"{other} {a_o:.0f}이 약 {a_o / a_s:.1f}배 더 씀") + " (우리 시험 데이터 기준)")
    g0 = fc0[fc0["조건 종류"] == rng.index[0]].set_index("조건 값")["실제 평균 소모율(Wh/km)"]
    CARD = {"출발 구분": "출발 직후 5분", "냉난방": "냉난방", "속도대": "주행 속도", "경사": "경사", "외기온": "출발 기온"}
    VAL = {"출발 후 5분 이내": "5분 이내", "5분 이후": "이후", "30 미만": "정체", "30~60": "중속", "60 이상": "고속"}
    hi_, lo_ = g0.idxmax(), g0.idxmin()
    b0 = sorted(rows_, key=lambda x: -x[1])[0]   # 1 km당 소모율이 가장 높은 조건 (구간 제외)
    kpi(k[3], "소모율을 가장 크게 올린 조건", short_n(b0[0]), "",
        f"{b0[1]:.0f} Wh/km · {season} 평균 {tot_r:.0f}보다 {(b0[1] / tot_r - 1) * 100:.0f}% 많이 씀", "#c0392b")

    # ---- 소비 큰 조건과 그중 냉난방 비율 (표) ----
    rows_t = [(short_n(n_), r_, h_, "조건", km_) for n_, r_, h_, _t, _n, km_ in big3] + [("출발 직후 5분", s5[0], s5[1], "구간", s5[4])]
    body = "".join(
        f"<tr><td><b>{n_}</b>{' <span class=\'tg2\'>구간</span>' if k_ == '구간' else ''}</td>"
        f"<td class='num'><b>{r_:.0f}</b></td><td class='num' style='color:{C_HIGH}'>+{r_ - tot_r:.0f}</td><td class='num'>{km_:.0f} km ({km_ / tot_km * 100:.0f}%)</td>"
        f"<td class='num'><b style='color:{C_HIGH if h_ >= 20 else '#1f2430'}'>{h_:.0f}%</b></td></tr>" for n_, r_, h_, k_, km_ in rows_t)
    st.markdown(f"<div class='concl2'><div class='ct'>지난 {season} 시험 결과: 소비가 컸던 조건과 그중 냉난방 비율</div>"
                f"<table class='ctab'><tr><th>조건</th><th>1 km당 소모율 (Wh/km)</th><th>{season} 평균({tot_r:.0f})보다</th><th>달린 거리 (비중)</th><th>그중 냉난방 비율</th></tr>"
                f"{body}<tr class='avgrow'><td>{season} 전체 평균</td><td class='num'>{tot_r:.0f}</td><td class='num'>-</td><td class='num'>{tot_km:.0f} km (100%)</td><td class='num'>{tot_sh:.0f}%</td></tr></table><div class='cs' style='margin-top:6px'>※ {season} 평균 {tot_r:.0f}은 모든 구간을 달린 거리만큼 섞은 값이다. 소비가 큰 조건은 달린 거리 비중이 작아 평균을 크게 올리지 않는다 (나머지 구간은 평균보다 낮음).</div>"
                f"<div class='cn'>다음 시험 → {nxt}</div></div>", unsafe_allow_html=True)

    # ---- 핵심: 조건별 소모율과 냉난방 몫 (막대 = 주행 회색 + 냉난방 빨강) ----
    st.write("")
    with st.container(border=True, key="condheat"):
        box_title(st, "조건별 소모율과 냉난방 몫 (Wh/km)",
                  f"<span class='sq' style='background:#8a8f99'></span>주행 &nbsp;<span class='sq' style='background:{C_HIGH}'></span>냉난방 &nbsp;│ 세로선 = {season} 평균 {a_s:.0f}")
        fc = CA[(CA["계절"] == season) & (CA["조건 종류"] != "전체")]
        vmax = fc["실제 평균 소모율(Wh/km)"].max() * 1.08
        ORDER = {"속도대": SPEEDS, "경사": ["내리막", "평지", "오르막"], "외기온": TEMPS[season],
                 "출발 구분": ["출발 후 5분 이내", "5분 이후"]}
        NAME = {"냉난방": "냉난방", "속도대": "속도", "경사": "경사", "외기온": "출발 기온", "출발 구분": "출발 직후 5분 vs 이후"}
        COL = {"외기온": "외기온 단계", "속도대": "속도대", "경사": "경사 단계", "냉난방": "냉난방 단계"}
        hs_ = hs.assign(**{"출발 구분": np.where(st5, "출발 후 5분 이내", "5분 이후")})
        COL["출발 구분"] = "출발 구분"

        def group_html(g):
            d = fc[fc["조건 종류"] == g].copy()
            if d.empty:
                return ""
            if g in ORDER:
                d["o"] = d["조건 값"].map({v: i for i, v in enumerate(ORDER[g])})
            else:
                d["o"] = d["조건 값"].map(lambda v: LEVELS.index(v.split(" ")[0]) if v.split(" ")[0] in LEVELS else 9)
            d = d.sort_values("o")
            span = d["실제 평균 소모율(Wh/km)"].max() - d["실제 평균 소모율(Wh/km)"].min()
            h = f"<div class='grp'><b>{NAME.get(g, g)}</b> · 칸 사이 차이 {span:.0f} Wh/km</div>"
            for _, r_ in d.iterrows():
                v, val = r_["실제 평균 소모율(Wh/km)"], r_["조건 값"]
                q = hs_[hs_[COL[g]] == val]
                hsh = q["냉난방Wh"].sum() / q["실제 에너지(Wh)"].sum() * 100 if len(q) else 0
                nm = TEMP_LABEL.get(val, f"{SPEED_WORD[val]} ({val})" if val in SPEED_WORD else val)
                if g == "냉난방":
                    nm = nm.replace(")", " kW)")
                if g == "출발 구분":
                    nm = "출발 후 5분 이내" if val == "출발 후 5분 이내" else "5분 이후"
                hot = v > a_s * 1.05
                hv = v * hsh / 100
                h += (f"<div class='chr'><div class='bn'{' style=\"font-weight:700\"' if hot else ''}>{md(nm)}</div>"
                      f"<div class='bv' style='color:{C_HIGH if hot else '#1f2430'}'>{v:.0f}{' ▲' if hot else ''}</div>"
                      f"<div class='bk'><div style='display:flex;height:100%'>"
                      f"<div style='width:{(v - hv) / vmax * 100:.1f}%;background:#8a8f99'></div>"
                      f"<div style='width:{hv / vmax * 100:.1f}%;background:{C_HIGH}'></div></div>"
                      f"<div class='avg' style='left:{a_s / vmax * 100:.1f}%'></div></div>"
                      f"<div class='chs'>냉난방 <b style='color:{C_HIGH if hsh >= 20 else '#444'}'>{hsh:.0f}%</b></div>"
                      f"<div class='bx'>{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립</div></div>")
            return h

        TABS = [("속도", "속도대"), ("경사", "경사"), ("출발 기온", "외기온"), ("냉난방", "냉난방"), ("출발 직후 5분 (구간)", "출발 구분")]
        for tb, (_, g) in zip(st.tabs([t for t, _ in TABS]), TABS):
            with tb:
                note = ("<div class='grp' style='color:#888'>조건이 아니라 트립 안의 시간 구간 (처음 5분 vs 이후)</div>" if g == "출발 구분" else "")
                st.markdown("<div class='chw'>" + note + group_html(g) + "</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='foot' style='margin-top:8px'>▲ = {season} 평균보다 5% 넘게 많이 씀 · 냉난방 % = 그 조건 소비 에너지 중 냉난방 에너지 비율 "
                    f"(20% 이상이면 빨강) · 조건끼리 겹침(정체 구간에는 출발 직후 5분이 많이 포함됨) · 냉난방 몫은 히터 값 오류 트립 4개를 빼고 계산</div>",
                    unsafe_allow_html=True)

    # ---- 전체 소비 중 주행 vs 냉난방 (계절별 한 줄) ----
    st.write("")
    with st.container(border=True, key="heatsplit"):
        box_title(st, "계절 전체로 보면: 소비 에너지 중 주행 vs 냉난방", f"<span class='sq' style='background:#8a8f99'></span>주행 &nbsp;<span class='sq' style='background:{C_HIGH}'></span>냉난방")
        html = ""
        for s_ in [season, other]:
            v = P[s_]
            hshare = v["h"] / v["e"] * 100
            html += (f"<div class='hsr'><div class='hsn'>{s_}{' (지금 계절)' if s_ == season else ''}</div><div class='hsb' style='height:26px'>"
                     f"<div style='width:{100 - hshare:.1f}%;background:#8a8f99;color:#fff;font-size:.8rem;padding-left:8px;line-height:26px'>주행 {100 - hshare:.0f}%</div>"
                     f"<div style='width:{hshare:.1f}%;background:{C_HIGH};position:relative'><span style='position:absolute;right:6px;color:#fff;font-size:.8rem;line-height:26px;white-space:nowrap;font-weight:600'>냉난방 {hshare:.0f}%</span></div></div>"
                     f"<div class='hsv'>주행 <b>{v['d']:.1f}</b> + 냉난방 <b style='color:{C_HIGH}'>{v['h']:.1f}</b> kWh (냉난방 {hshare:.0f}%)</div>"
                     f"<div class='hsc'>{v['km']:.0f} km · {v['hr']:.1f}시간 · {v['n']}트립</div></div>")
        st.markdown(html + "<div class='foot'>냉난방 = 냉난방 전력 × 시간, 주행 = 배터리 순소비 에너지 − 냉난방 (1분 구간 합, 회생으로 되찾은 에너지는 뺀 값). "
                    "평균 전력 = 에너지 ÷ 주행 시간. 히터 값 오류 트립(A03·A05·A06·A13)은 빼고 계산.</div>", unsafe_allow_html=True)

    # ---- 냉난방 소비 전력 (출발 후 경과 분별 평균, 선) ----
    with st.container(border=True, key="heatline"):
        box_title(st, "냉난방 소비 전력 · 출발 후 경과 분별 평균 (kW)", "트립 5개 이상 남아 있는 분까지 · 점선 = 계절 평균")
        fig = go.Figure()
        fig.add_vrect(x0=0.5, x1=5.5, fillcolor=C_HIGH, opacity=0.07, line_width=0,
                      annotation_text="출발 5분", annotation_position="top left", annotation_font_color=C_HIGH)
        ymax, xmax, note = 0, 0, {}
        for se in [other, season]:   # 고른 계절을 위에
            g = seg[(seg["계절"] == se) & seg["냉난방 전력(kW)"].notna()]
            m = g.groupby("구간번호").agg(kw=("냉난방 전력(kW)", "mean"), n=("트립", "nunique"))
            m = m[m["n"] >= 5]
            me = se == season
            c_ = C_HIGH if me else "#b9bcc6"
            fig.add_scatter(x=m.index, y=m["kw"], mode="lines", name=f"{se} ({g['트립'].nunique()}트립)",
                            line=dict(color=c_, width=3 if me else 1.8), customdata=m["n"],
                            hovertemplate=f"{se} %{{x}}분: %{{y:.2f}} kW · %{{customdata}}트립<extra></extra>")
            fig.add_hline(y=P[se]["hkw"], line=dict(color=c_, width=1, dash="dot"))
            ymax, xmax = max(ymax, m["kw"].max()), max(xmax, m.index.max())
            note[se] = (m["kw"].iloc[0], m.loc[m.index > 5, "kw"].mean(), m.index.max())
        layout(fig, 300, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.2, x=0, traceorder="reversed"))
        fig.update_xaxes(title=None, range=[0.5, xmax + 0.5], ticksuffix="분", showgrid=False)
        fig.update_yaxes(range=[0, ymax * 1.2], ticksuffix=" kW", griddash="dot")
        st.plotly_chart(fig, width="stretch", key=f"heatline_{season}", config={"displayModeBar": False})
        f1, af, mx = note[season]
        st.markdown(f"<div class='foot'>{season}: 출발 1분 {f1:.1f} kW → 5분 이후 평균 {af:.1f} kW (약 {f1 / af:.1f}배), 평균 {P[season]['hkw']:.2f} kW. "
                    f"뒤로 갈수록 남은 트립이 적어(최소 5트립) 선이 흔들릴 수 있음. 마우스를 올리면 그 분의 트립 수 표시.</div>", unsafe_allow_html=True)
