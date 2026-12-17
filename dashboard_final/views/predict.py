# 2 에너지 소비 예측: ① 이 조건으로 시험하면 얼마나 쓰나 → ② 그 숫자를 믿어도 되나
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from common import (
    C_BASE, C_HIGH, C_LINE, C_LOW,
    LEVELS, LEVEL_FULL, SLOPES, SPEEDS,
    SPEED_LABEL, SPEED_WORD, T, TEMPS, TEMP_LABEL, WH,
    box_title, cond_row, energy, kpi, layout,
    seg_all, flow_header, handoff,
)

C_DRIVE, C_AFTER, C_FAC = "#8a8d99", "#e88b87", "#4a7fd0"   # 주행 회색 · 5분 이후 연빨강 · 요인 막대 파랑
MAX_MIN = 21   # 경과 분별 그래프는 21분까지 (그 뒤는 달린 트립이 적음)


def stack_bar(parts, h):
    """가로 누적 막대: parts = [(폭%, 글자, 색)]"""
    return ("<div class='sb' style='height:%dpx'>" % h + "".join(
        f"<div style='width:{w:.2f}%;background:{cl};line-height:{h}px'>{t}</div>" for w, t, cl in parts if w > 0) + "</div>")


def render(season, tag):
    """season = "겨울"/"여름", tag = 여름이면 " (참고)"."""
    flow_header(1, "소비는 기온·속도·경사에 따라 크게 달라서 한 조건의 결과를 다른 조건에 그대로 쓸 수 없어요. 모든 조건을 직접 달릴 수는 없으니, 시험 전에 소비를 미리 가늠하고 믿을 만한 예측인지 봐서 직접 시험할 조건을 골라요. 4페이지 '예측 보기'를 누르면 그 조건이 여기 들어가요")
    c = T["조건"]
    F_, M_ = st.columns([1, 3], gap="medium")
    with F_.container(border=True, key="filterbox"):
        temp = st.selectbox("시험 출발 기온", TEMPS[season], index=1, format_func=TEMP_LABEL.get, key=f"temp_{season}")
        speed = st.selectbox("주행 속도", SPEEDS, index=1, key="speed",
                             format_func=lambda x: f"{SPEED_WORD[x]} ({SPEED_LABEL[x]})")
        slope = st.selectbox("경사", SLOPES, index=1, key="slope", format_func=lambda x: "평지 (±0.7%)" if x == "평지" else x)
        auto_lv = c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["자동 기본값"] == "예")]["5분 이후 난방"].iloc[0]
        lv_kw = {lv: c[(c["계절"] == season) & (c["5분 이후 난방"] == lv)]["5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
        level = st.selectbox("5분 이후 냉난방", LEVELS, index=LEVELS.index(auto_lv), key=f"lv_{season}_{temp}",
                             format_func=lambda x: f"{x} ({lv_kw[x]:.2f} kW)" + (" · 기본값" if x == auto_lv else ""))
        dist = st.number_input("시험 거리 (km)", 1, 100, 30, 1, key="dist")
        st.markdown("<div class='foot'>예측은 8단계 최종 모델(계절별 Ridge + 속도대×냉난방 + 출발 5분). 출발 후 5분은 모델이 따로 반영. 냉난방 기본값 = 이 기온에서 가장 흔했던 단계.</div>",
                    unsafe_allow_html=True)
    r = cond_row(season, temp, speed, slope, level)
    n_seg, n_trip = int(r["조합 구간수"]), int(r["조합 트립수"])   # 네 조건이 모두 같은 지난 시험 1분 구간 (4페이지와 같은 기준)
    drive_wh, h5, hl, minutes = energy(r, dist)
    tot = drive_wh + h5 + hl
    use_p = tot / WH
    rate = tot / dist
    cs = c[c["계절"] == season]
    s_avg = cs["예측 소모율(일반)"].mean()                     # 같은 계절 모든 조건의 평균 예측 소모율
    hv_share = (h5 + hl) / tot * 100
    # 예측 신뢰도 = 이 조건의 학습 자료 수 (문서 3 기준: 높음 30구간·5트립, 보통 10구간·3트립)
    if n_seg >= 30 and n_trip >= 5:
        rel, rel_c, rel_bg, rel_msg = "신뢰 높음", "#2e7d32", "#e8f4ea", "자료가 충분해 이 예측을 시험 계획의 기준으로 써도 돼요"
    elif n_seg >= 10 and n_trip >= 3:
        rel, rel_c, rel_bg, rel_msg = "신뢰 보통", "#b07d00", "#fdf4dc", "예측은 참고로 쓰고, 4페이지에서 이 조건이 '다시 시험할 조건'인지 확인하세요"
    else:
        rel, rel_c, rel_bg, rel_msg = "신뢰 낮음", "#c0392b", "#fbe9e7", "지난 시험 자료가 적어요 → 다음 시험에서 직접 확인할 조건 후보 (4페이지 ①)"
    with M_:
        st.markdown(f"<div class='banner' style='background:{rel_bg};color:{rel_c}'><b>{rel}</b>"
                    f"이 조건의 지난 시험 자료 {n_seg}구간·{n_trip}트립 · {rel_msg}{tag}</div>", unsafe_allow_html=True)
        k = st.columns(4)
        kpi(k[0], "예상 소모율", f"{rate:.0f}", "Wh/km", f"{season} 평균 {s_avg:.0f}보다 {abs(rate / s_avg - 1) * 100:.0f}% {'많이' if rate > s_avg else '적게'} 씀")
        kpi(k[1], "시험에 쓸 에너지", f"{tot / 1000:.2f}", "kWh", f"{dist} km · 약 {minutes:.0f}분 · 배터리 {use_p:.1f}%p")
        kpi(k[2], "냉난방 몫", f"{hv_share:.0f}", "%", "냉난방 설정을 나눠 시험할 가치" + (" 큼 (20% 이상)" if hv_share >= 20 else " 작음"))
        kpi(k[3], "예측 신뢰도", rel.replace("신뢰 ", ""), "", f"{n_seg}구간 · {n_trip}트립 (높음 = 30구간·5트립 이상)", rel_c)
        # ---- 아래 세 카드 (팀원 화면 기준): 소모 에너지 구성비 · 출발 후 경과 분별 냉난방 전력 · 예측 근거 ----
        hv = "난방" if season == "겨울" else "냉방"
        d5 = r["출발 5분 이동 거리(km)"]
        m5 = 5 * min(dist, d5) / d5                  # 출발 5분 구간에서 실제로 달린 시간(분)
        m_after = max(minutes - m5, 0)
        hv_tot = h5 + hl
        U, R_ = st.columns([1, 1], gap="medium")
        with U.container(border=True, key="usebox"):
            box_title(st, "소모 에너지 구성비")
            parts = [("주행", drive_wh, C_DRIVE, ""),
                     (f"출발 5분 {hv}", h5, C_HIGH, f"{m5:.0f}분 · {r['출발 5분 난방 전력 평균(kW)']:.1f} kW"),
                     ("5분 이후 냉난방", hl, C_AFTER, f"{m_after:.0f}분 · {r['5분 이후 난방 전력(kW)']:.1f} kW")]
            st.markdown(stack_bar([(w / tot * 100, f"{w / tot * 100:.0f}%", cl) for _, w, cl, _ in parts if w > 0], 30)
                        + "".join(f"<div class='lg'><span class='sq' style='background:{cl}'></span>{n_} <b>{w / tot * 100:.0f}%</b>"
                                  + (f"<span class='lgs'> · {x}</span>" if x else "") + "</div>" for n_, w, cl, x in parts)
                        + "<hr class='thin'>"
                        + f"<div class='lab2'>시험 시간 ({minutes:.0f}분)</div>"
                        + stack_bar([(m5 / minutes * 100, f"{m5:.0f}분", C_HIGH), (m_after / minutes * 100, f"{m_after:.0f}분", C_AFTER)], 22)
                        + f"<div class='lab2'>냉난방 에너지 ({hv_tot / 1000:.2f} kWh)</div>"
                        + stack_bar([(h5 / hv_tot * 100, f"{h5 / hv_tot * 100:.0f}%", C_HIGH), (hl / hv_tot * 100, f"{hl / hv_tot * 100:.0f}%", C_AFTER)], 22)
                        + f"<div class='lgt'>시험 시간의 <b>{m5 / minutes * 100:.0f}%</b>에 냉난방 에너지의 <b>{h5 / hv_tot * 100:.0f}%</b> 사용</div>",
                        unsafe_allow_html=True)
        with R_.container(border=True, key="minbox"):
            box_title(st, "출발 후 경과 분별 냉난방 전력 (실측, kW)")
            fig = go.Figure()
            fig.add_vrect(x0=0.5, x1=5.5, fillcolor=C_HIGH, opacity=0.08, line_width=0,
                          annotation_text="출발 5분", annotation_position="top left", annotation_font_color=C_HIGH)
            stat, ymax = {}, 0
            for se in [s_ for s_ in ["여름", "겨울"] if s_ != season] + [season]:   # 고른 계절을 맨 위에
                g = seg_all[seg_all["계절"] == se]
                m = g.groupby("구간번호")["냉난방 전력(kW)"].mean().loc[1:MAX_MIN]
                stat[se] = (g[g["구간번호"] <= 5]["냉난방 전력(kW)"].mean(), g[g["구간번호"] > 5]["냉난방 전력(kW)"].mean())
                me = se == season
                ymax = max(ymax, m.max())
                fig.add_scatter(x=m.index, y=m.values, mode="lines", name=f"{se} {g['트립'].nunique()}트립",
                                line=dict(color=C_HIGH if me else "#b9bcc6", width=3 if me else 1.5),
                                hovertemplate=f"{se} %{{x}}분: %{{y:.2f}} kW<extra></extra>")
            layout(fig, 270, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.28, x=0, traceorder="reversed"))
            fig.update_xaxes(tickvals=[1, 5, 10, 15, 20], ticktext=["1", "5", "10", "15", "20분"], range=[0.5, MAX_MIN + 0.5], showgrid=False)
            fig.update_yaxes(range=[0, ymax * 1.25], griddash="dot")
            st.plotly_chart(fig, width="stretch", key=f"minfig_{season}", config={"displayModeBar": False})
            a_, b_ = stat[season]
            st.markdown(f"<hr class='thin'><div class='lgt'><b>출발 5분 평균 {a_:.1f} kW → 이후 {b_:.1f} kW (약 {a_ / b_:.1f}배)</b>"
                        f"<span class='lgs'> · 1분 구간 평균</span></div>", unsafe_allow_html=True)
    # 예측 근거: 필터와 구성비 박스 아래에 가로로 길게 (전체 폭)
    with st.container(border=True, key="basisbox"):
        # 영향 요인: 같은 계절 평균(base)에서 고른 조건이 소모율을 얼마나 바꾸나 (합 = 예측 소모율 - base)
        # 8단계 예측 소모율(일반, 냉난방 포함)을 단계적으로 나눔: 계절 평균 → 기온 → 속도 → 냉난방 → 경사 (합 = 예측 − 평균)
        R = c[(c["계절"] == season) & (c["경사 단계"] == "평지")].set_index(["외기온 단계", "속도대", "5분 이후 난방"])["예측 소모율(일반)"]
        base = R.mean()
        m_t = R.xs(temp, level=0).mean()
        m_ts = R.xs((temp, speed), level=(0, 1)).mean()
        flat = R.loc[(temp, speed, level)]
        FAC = [("출발 기온", m_t - base), ("속도", m_ts - m_t),
               ("경사", r["예측 소모율(일반)"] - flat), ("냉난방", flat - m_ts)]
        pred_rate = base + sum(v for _, v in FAC)
        # 비슷한 과거 구간 (출발 5분 이후 1분 구간, 30구간·5트립이 안 되면 조건을 넓힘)
        sg = seg_all
        base_q = (sg["계절"] == season) & (~sg["출발 후 5분 이내"].astype(str).str.lower().eq("true"))
        lvf = LEVEL_FULL[season][level]
        steps = [("기온·속도·경사·냉난방이 모두 같은", (sg["외기온 단계"] == temp) & (sg["속도대"] == speed) &
                  (sg["경사 단계"] == slope) & (sg["냉난방 단계"] == lvf)),
                 ("경사만 빼고 같은", (sg["외기온 단계"] == temp) & (sg["속도대"] == speed) & (sg["냉난방 단계"] == lvf)),
                 ("속도·냉난방만 같은", (sg["속도대"] == speed) & (sg["냉난방 단계"] == lvf))]
        for how, q in steps:
            sim = sg[base_q & q]
            if len(sim) >= 30 and sim["트립"].nunique() >= 5:
                break
        n_s, n_t = len(sim), sim["트립"].nunique()
        ok = n_s >= 30 and n_t >= 5
        badge = ("<span class='badge' style='background:#e8f4ea;color:#2e7d32'>표본 충분</span>" if ok else
                 "<span class='badge' style='background:#fbe9e7;color:#c0392b'>표본 적음 · 참고용</span>")
        st.markdown(f"<div class='bt'><span>예측 근거{badge}</span><span class='btr'>출발 5분 제외 · 같은 계절 기준</span></div>",
                    unsafe_allow_html=True)
        if n_s:
            real = sim["실제 에너지(Wh)"].sum() / sim["이동 거리(km)"].sum()
            err = abs(pred_rate - real) / pred_rate * 100
            word = "낮음" if real < pred_rate else "높음"
            st.markdown(
                "<div class='ev'>"
                f"<div class='evn'>{real:.0f}<small> / {pred_rate:.0f}</small></div>"
                f"<div class='evt'>• 유사구간 실제 소모율 vs 예측 소모율 (Wh/km)<br>• {how} {n_s}구간 · {n_t}트립</div>"
                f"<div class='evn'>오차 {err:.0f}%</div>"
                f"<div class='evt'>• 예측 신뢰도 (입력 조건 기준)<br>• 과거 구간 실제가 예측보다 {word}</div></div>",
                unsafe_allow_html=True)
        else:
            st.markdown("<div class='sub'>비슷한 과거 구간이 없어 실측과 비교할 수 없어요.</div>", unsafe_allow_html=True)
        lim = max(abs(v) for _, v in FAC) * 1.1 + 1
        cells = ""
        for n_, v in FAC:
            w = min(abs(v) / lim * 50, 50)
            w = max(w, 1.2) if abs(v) >= 0.5 else 0      # 아주 작은 값도 보이게 최소 폭
            cl = C_HIGH if v > 0 else C_FAC
            pos = f"left:50%;width:{w:.1f}%" if v >= 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%"
            cells += (f"<div class='fc'><div class='fch'><span>{n_}</span>"
                      f"<b style='color:{cl if abs(v) >= 0.5 else '#888'}'>{v:+.0f}<small> ({v / base * 100:+.0f}%)</small></b></div>"
                      f"<div class='fk'><div class='ff' style='{pos};background:{cl}'></div><div class='fz'></div></div>"
                      f"<div class='fax'><span>← 덜 씀</span><span>0</span><span>더 씀 →</span></div></div>")
        st.markdown("<hr class='thin'>"
                    f"<div class='bt' style='margin-bottom:4px'><span style='font-size:.92rem !important'>평균 대비 소모율 증감 요인 (Wh/km)</span>"
                    f"<span class='btr'><span class='sq' style='background:{C_FAC}'></span>평균보다 덜 씀 &nbsp; "
                    f"<span class='sq' style='background:{C_HIGH}'></span>평균보다 더 씀 &nbsp;·&nbsp; {season} 평균 {base:.0f} → 예측 {pred_rate:.0f}</span></div>"
                    f"<div class='fg'>{cells}</div>", unsafe_allow_html=True)
        st.markdown("<div class='foot'>실측·예측은 출발 5분 이후 1분 구간 기준(에너지 합 ÷ 거리 합). 오차 = |예측 − 실측| ÷ 예측. "
                    "예측은 8단계 최종 모델(냉난방 포함 소모율). 요인 막대의 합이 계절 평균(평지 조건 평균)과 예측 소모율의 차이예요 (요인끼리 겹치므로 '원인'이 아니라 '기여한 요인').</div>",
                    unsafe_allow_html=True)
    handoff(1, ["예측 신뢰도가 낮은 조건 → 예측만 믿지 말고 **직접 달려서 자료 채우기** (4페이지 '자료 채우기')",
                "비슷한 과거 구간의 실제와 예측이 20% 넘게 다른 조건 → **같은 조건으로 다시 달려 예측 확인** (4페이지 '예측 다시 확인')",
                "신뢰도가 높은 조건 → 직접 시험하지 않고 예측값으로 대신해 시험 횟수를 줄임",
                "출발 5분 냉난방 몫이 큰 조건 → 출발 직후를 1분 단위로 나눠 냉난방 설정 시험 (4페이지 '냉난방 설정 나누기')"])
