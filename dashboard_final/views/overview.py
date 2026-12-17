# 1 소비 큰 조건·난방 몫: 결론 상자 · 핵심 숫자 4개 · 주행 vs 난방 · 난방 전력 선 · 조건별 실제 소모율 · 정의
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
    flow_header(0, "정체·오르막·출발 직후처럼 소비가 큰 조건을 찾고, 그중 난방(냉난방)이 전체 소비의 몇 %인지 봐요. 난방과 다른 조건을 비교해야 다음 시험에서 난방 설정을 더 잘게 나눌지, 속도·경사 조건을 더 다양하게 달릴지 정할 수 있어요")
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

    # ---- 소비 큰 조건과 그 안의 난방 몫 (냉난방 값이 있는 1분 구간만, 에너지 합 기준) ----
    hs = seg[(seg["계절"] == season) & seg["냉난방 전력(kW)"].notna()]
    st5 = hs["출발 후 5분 이내"].astype(str).str.lower().eq("true")
    def share(q):
        d = hs[q]
        return d["실제 에너지(Wh)"].sum() / d["이동 거리(km)"].sum(), d["냉난방Wh"].sum() / d["실제 에너지(Wh)"].sum() * 100, d["트립"].nunique(), len(d)
    # 조건 = 주행 환경(속도·경사·기온). 출발 직후 5분은 조건이 아니라 트립 안의 '구간'이라 따로 봄
    cold = TEMPS[season][0]
    COND = [("정체 (30 km/h 미만)", hs["속도대"] == "30 미만"), ("오르막", hs["경사 단계"] == "오르막"),
            ("고속 (60 km/h 이상)", hs["속도대"] == "60 이상"), (f"추운 날 ({TEMP_LABEL.get(cold, cold)})", hs["외기온 단계"] == cold)]
    rows_ = [(n_, *share(q)) for n_, q in COND]
    s5, s_after = share(st5), share(~st5)
    tot_r, tot_sh, _, _ = share(hs["계절"] == season)
    big3 = [x for x in sorted(rows_, key=lambda x: -x[1]) if x[1] > tot_r * 1.05][:3] or sorted(rows_, key=lambda x: -x[1])[:1]
    fc0 = CA[(CA["계절"] == season) & ~CA["조건 종류"].isin(["전체", "출발 구분"])]
    rng = fc0.groupby("조건 종류")["실제 평균 소모율(Wh/km)"].agg(lambda v: v.max() - v.min()).sort_values(ascending=False)
    RN = {"냉난방": "냉난방", "속도대": "속도", "경사": "경사", "외기온": "출발 기온", "출발 구분": "출발 후 시간"}
    heat_rank = list(rng.index).index("냉난방") + 1

    # ---- 한 줄 결론 ----
    top_txt = " · ".join(f"<b>{n_}</b> {r_:.0f} Wh/km ({(r_ / tot_r - 1) * 100:+.0f}%)" for n_, r_, *_ in big3)
    sh_txt = " · ".join(f"{n_.split(' (')[0]} <b>{h_:.0f}%</b>" for n_, _, h_, *_ in big3)
    if tot_sh >= 20:
        nxt = f"난방 몫이 {tot_sh:.0f}%로 커서 → 다음 시험은 <b>냉난방 설정을 더 잘게 나눠</b> 달려 보는 것이 우선이에요"
    else:
        hot0 = [n_.split(" (")[0] for n_, _, h_, *_ in rows_ if h_ >= 20] + (["출발 직후 5분 구간"] if s5[1] >= 20 else [])
        nxt = (f"전체 난방 몫은 {tot_sh:.0f}%지만 {', '.join(hot0)}에서는 20%를 넘어요 → <b>이 조건에서만 냉난방 설정을 나누고</b>, 나머지는 속도·경사 조건을 더 다양하게" if hot0 else
               f"난방 몫이 모든 조건에서 20% 미만이에요 → 냉난방 설정보다 <b>속도·경사 조건을 더 다양하게</b> 시험하는 것이 우선이에요")
    st.markdown(f"<div class='concl'><div class='cq'>{season}에 소비가 큰 조건</div><div class='ca'>{top_txt} <span class='cs'>(평균 {tot_r:.0f} 대비)</span></div>"
                f"<div class='cq'>그중 난방(냉난방) 몫</div><div class='ca'>{sh_txt} <span class='cs'>(전체 {tot_sh:.0f}%)</span></div>"
                f"<div class='cq'>구간으로 보면</div><div class='ca'><b>출발 직후 5분</b> {s5[0]:.0f} Wh/km, 난방 <b>{s5[1]:.0f}%</b> "
                f"<span class='cs'>vs 5분 이후 {s_after[0]:.0f} Wh/km, 난방 {s_after[1]:.0f}% (어느 조건이든 트립 시작마다 생기는 구간)</span></div>"
                f"<div class='cn'>{nxt}</div></div>", unsafe_allow_html=True)

    # ---- 전력·에너지 (냉난방 값이 있는 1분 구간, 시간 가중) ----
    def pw(s_):
        d = seg[(seg["계절"] == s_) & seg["냉난방 전력(kW)"].notna()]
        h_, e_ = d["냉난방Wh"].sum(), d["실제 에너지(Wh)"].sum()
        t_ = d["시간h"].sum()
        return dict(hkw=h_ / 1000 / t_, dkw=(e_ - h_) / 1000 / t_, h=h_ / 1000, d=(e_ - h_) / 1000, e=e_ / 1000,
                    km=d["이동 거리(km)"].sum(), hr=t_, n=d["트립"].nunique(), seg=len(d))
    P = {s_: pw(s_) for s_ in ["겨울", "여름"]}
    p_, q_ = P[season], P[other]

    # ---- 핵심 숫자 4개: 난방 평균 전력 → 주행 평균 전력 → 에너지 소모율 → 소비를 가장 크게 바꾸는 조건 ----
    k = st.columns(4)
    kpi(k[0], "난방에 쓴 평균 전력", f"{p_['hkw']:.2f}", "kW",
        f"총 {p_['h']:.1f} kWh · 전체 소비의 {tot_sh:.0f}% · {other} {q_['hkw']:.2f} kW")
    kpi(k[1], "주행에 쓴 평균 전력", f"{p_['dkw']:.2f}", "kW",
        f"총 {p_['d']:.1f} kWh · 전체 소비의 {100 - tot_sh:.0f}% · {other} {q_['dkw']:.2f} kW")
    kpi(k[2], "에너지 소모율", f"{a_s:.0f}", "Wh/km",
        (f"{other} {a_o:.0f}의 약 {a_s / a_o:.1f}배" if a_s > a_o else f"{other} {a_o:.0f}이 약 {a_o / a_s:.1f}배 더 씀") + " (우리 시험 데이터 기준)")
    g0 = fc0[fc0["조건 종류"] == rng.index[0]].set_index("조건 값")["실제 평균 소모율(Wh/km)"]
    CARD = {"출발 구분": "출발 직후 5분", "냉난방": "냉난방", "속도대": "주행 속도", "경사": "경사", "외기온": "출발 기온"}
    VAL = {"출발 후 5분 이내": "5분 이내", "5분 이후": "이후", "30 미만": "정체", "30~60": "중속", "60 이상": "고속"}
    hi_, lo_ = g0.idxmax(), g0.idxmin()
    kpi(k[3], "소비를 가장 크게 바꾸는 조건", CARD[rng.index[0]], "",
        f"{VAL.get(hi_, hi_)} {g0.max():.0f} vs {VAL.get(lo_, lo_)} {g0.min():.0f} Wh/km · 2위 {CARD[rng.index[1]]} (차이 {rng.iloc[1]:.0f})")

    # ---- 핵심: 조건별 소모율과 그중 난방 몫 (막대 = 주행 회색 + 난방 빨강) ----
    st.write("")
    with st.container(border=True, key="condheat"):
        box_title(st, "조건별 소모율과 그중 난방 몫 (Wh/km)",
                  f"<span class='sq' style='background:#8a8f99'></span>주행 &nbsp;<span class='sq' style='background:{C_HIGH}'></span>난방(냉난방) &nbsp;│ 세로선 = {season} 평균 {a_s:.0f}")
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
                      f"<div class='chs'>난방 <b style='color:{C_HIGH if hsh >= 20 else '#444'}'>{hsh:.0f}%</b></div>"
                      f"<div class='bx'>{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립</div></div>")
            return h

        st.markdown("<div class='chw'>" + "".join(group_html(g) for g in ["속도대", "경사", "외기온", "냉난방"])
                    + "<hr class='thin'><div class='grp' style='color:#888'>구간 비교 (조건이 아니라 트립 안의 시간 구간)</div>"
                    + group_html("출발 구분") + "</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='foot' style='margin-top:8px'>▲ = {season} 평균보다 5% 넘게 많이 씀 · 난방 % = 그 조건 소비 에너지 중 냉난방 에너지 비율 "
                    f"(20% 이상이면 빨강) · 조건끼리 겹쳐요(정체 구간에는 출발 직후 5분이 많이 섞여 있음) · 난방 몫은 히터 값 오류 트립 4개를 빼고 계산</div>",
                    unsafe_allow_html=True)

    # ---- 전체 소비 중 주행 vs 난방 (계절별 한 줄) ----
    st.write("")
    with st.container(border=True, key="heatsplit"):
        box_title(st, "계절 전체로 보면: 소비 에너지 중 주행 vs 난방", f"<span class='sq' style='background:#8a8f99'></span>주행 &nbsp;<span class='sq' style='background:{C_HIGH}'></span>난방(냉난방)")
        html = ""
        for s_ in [season, other]:
            v = P[s_]
            hshare = v["h"] / v["e"] * 100
            html += (f"<div class='hsr'><div class='hsn'>{s_}{' (지금 계절)' if s_ == season else ''}</div><div class='hsb' style='height:26px'>"
                     f"<div style='width:{100 - hshare:.1f}%;background:#8a8f99;color:#fff;font-size:.8rem;padding-left:8px;line-height:26px'>주행 {100 - hshare:.0f}%</div>"
                     f"<div style='width:{hshare:.1f}%;background:{C_HIGH};color:#fff;font-size:.8rem;padding-left:6px;line-height:26px;white-space:nowrap'>{f'난방 {hshare:.0f}%' if hshare >= 12 else ''}</div></div>"
                     f"<div class='hsv'>주행 <b>{v['d']:.1f}</b> + 난방 <b style='color:{C_HIGH}'>{v['h']:.1f}</b> kWh (난방 {hshare:.0f}%)</div>"
                     f"<div class='hsc'>{v['km']:.0f} km · {v['hr']:.1f}시간 · {v['n']}트립</div></div>")
        st.markdown(html + "<div class='foot'>난방 = 냉난방 전력 × 시간, 주행 = 배터리 순소비 에너지 − 난방 (1분 구간 합, 회생으로 되찾은 에너지는 뺀 값). "
                    "평균 전력 = 에너지 ÷ 주행 시간. 히터 값 오류 트립(A03·A05·A06·A13)은 빼고 계산.</div>", unsafe_allow_html=True)

    # ---- 난방 소비 전력 (출발 후 경과 분별 평균, 선) ----
    with st.container(border=True, key="heatline"):
        box_title(st, "난방(냉난방) 소비 전력 · 출발 후 경과 분별 평균 (kW)", "트립 5개 이상 남아 있는 분까지 · 점선 = 계절 평균")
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
                    f"뒤로 갈수록 남은 트립이 적어(최소 5트립) 선이 흔들릴 수 있어요. 마우스를 올리면 그 분의 트립 수가 보여요.</div>", unsafe_allow_html=True)

    st.markdown(f"<div class='foot' style='margin-top:14px'>소모율(Wh/km) = 배터리 전압 × 전류로 구한 순소비 에너지 ÷ 이동 거리 (회생으로 되찾은 에너지를 뺀 순소비, 1분 구간을 합산). "
                f"SoC 1%p = {WH:.0f} Wh. 사용 데이터: {seg_all['트립'].nunique()}트립 (겨울 {N_TRIPS['겨울']} · 여름 {N_TRIPS['여름']}), "
                f"1분 구간 {len(seg_all):,}개. 예측 오차는 트립 하나씩 빼고 검증한 값이에요.</div>", unsafe_allow_html=True)
    big = tot_sh >= 20
    hot = [n_.split(" (")[0] for n_, _, h_, *_ in rows_ if h_ >= 20] + (["출발 직후 5분 구간"] if s5[1] >= 20 else [])
    handoff(0, [(f"{season} 난방(냉난방) 몫 {tot_sh:.0f}% → 20% 이상이라 **냉난방 설정을 더 잘게 나눠 시험** (4페이지 '냉난방 설정 나누기')" if big else
                 f"{season} 전체 난방 몫 {tot_sh:.0f}% → 20% 미만이라 **속도·경사 조건을 더 다양하게 시험** (4페이지 '자료 채우기')"
                 + (f". 다만 {', '.join(hot)}은 난방 몫이 20% 이상이라 이 조건에서는 냉난방 설정을 나눠 시험" if hot else "")),
                "구간·트립 수가 적은 조건 → 직접 달려서 채울 조건 (4페이지 '자료 채우기')"])
