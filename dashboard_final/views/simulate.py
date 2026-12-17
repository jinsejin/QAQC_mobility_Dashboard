# 2 요인 분석 · 에너지 예측 (에너지 예측 탭): 조건을 넣으면 필요 에너지·도착 SoC·갈 수 있는 거리를 계산
# 필요 에너지 = common.energy (8단계 최종 모델: 출발 5분 구간 예측 소모율 + 이후 예측 소모율, 2026-12-16 사용자 결정)
import numpy as np
import streamlit as st

from common import (
    C_HIGH, LEVELS, LEVEL_FULL, SLOPES, SPEEDS, SPEED_LABEL, SPEED_WORD, T, TEMPS, TEMP_LABEL, WH,
    box_title, cond_row, energy, kpi, layout, seg_all,
)
from views.summary import heat_fig

C_DRIVE, C_AFTER, C_FAC = "#8a8d99", "#e88b87", "#4a7fd0"
RESERVE = 20      # 도착 때 남길 잔량(%)
MARGIN = 1.2      # 여유 20%


def stack_bar(parts, h):
    return ("<div class='sb' style='height:%dpx'>" % h + "".join(
        f"<div style='width:{w:.2f}%;background:{cl};line-height:{h}px'>{t}</div>" for w, t, cl in parts if w > 0) + "</div>")


def max_dist(r, soc, reserve):
    if soc <= reserve:
        return 0.0
    grid = np.arange(0.5, 400.01, 0.5)
    use = np.array([sum(energy(r, L)[:3]) / WH for L in grid])
    ok = grid[soc - use >= reserve]
    return float(ok[-1]) if len(ok) else 0.0


def render(season, tag):
    c = T["조건"]
    F_, M_ = st.columns([1, 3], gap="medium")
    with F_:
        st.markdown("<div class='h3' style='margin:14px 0 18px'>조건을 직접 설정해 계산</div>", unsafe_allow_html=True)
    with F_.container(border=True, key="filterbox"):
        temp = st.selectbox("출발 기온", TEMPS[season], index=1, format_func=TEMP_LABEL.get, key=f"sim_temp_{season}")
        speed = st.selectbox("주행 속도", SPEEDS, index=1, key="sim_speed",
                             format_func=lambda x: f"{SPEED_WORD[x]} ({SPEED_LABEL[x]})")
        slope = st.selectbox("경사", SLOPES, index=1, key="sim_slope",
                             format_func=lambda x: {"평지": "평지 (±0.7%)", "오르막": "오르막 (0.7% 초과)", "내리막": "내리막 (−0.7% 이하)"}.get(x, x))
        auto_lv = c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["자동 기본값"] == "예")]["5분 이후 난방"].iloc[0]
        lv_kw = {lv: c[(c["계절"] == season) & (c["5분 이후 난방"] == lv)]["5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
        level = st.selectbox("5분 이후 냉난방", LEVELS, index=LEVELS.index(auto_lv), key=f"sim_lv_{season}_{temp}",
                             format_func=lambda x: f"{x} ({lv_kw[x]:.2f} kW)" + (" · 기본값" if x == auto_lv else ""))
        dist = st.number_input("운행 거리 (km)", 1, 300, 20, 1, key="sim_dist")
        soc = st.slider("출발 잔량 (%)", 5, 100, 80, 1, key="sim_soc")
        st.markdown("<div class='foot'>출발 5분 구간은 모델이 자동 반영 (과거 출발 5분 구간 실측). 냉난방 기본값 = 이 기온에서 가장 흔했던 단계.</div>",
                    unsafe_allow_html=True)
    r = cond_row(season, temp, speed, slope, level)
    drive_wh, h5, hl, minutes = energy(r, dist)
    tot = drive_wh + h5 + hl
    use_p = tot / WH
    arrive = soc - use_p
    arrive_m = soc - use_p * MARGIN
    need = RESERVE + use_p * MARGIN
    mx, mx0 = max_dist(r, soc, RESERVE), max_dist(r, soc, 0)
    with M_:
        st.markdown("<div class='h3' style='margin:14px 0 18px'>예측 결과" + (f" <span class='lgs'>{tag}</span>" if tag else "") + "</div>", unsafe_allow_html=True)
        k = st.columns(4)
        kpi(k[0], "필요 에너지", f"{tot / 1000:.2f}", "kWh", f"배터리 {use_p:.1f}%p · 약 {minutes:.0f}분 운전")
        kpi(k[1], "도착 SoC", f"{arrive:.1f}", "%", f"여유 20% 반영 시 {arrive_m:.1f}%", "#c0392b" if arrive < RESERVE else "#1f2430")
        kpi(k[2], "갈 수 있는 최대 거리", f"{mx:.0f}", "km", f"잔량 {RESERVE}% 남김 · 0%까지 {mx0:.0f} km")
        kpi(k[3], "필요한 최소 출발 SoC", f"{need:.0f}", "%",
            f"현재 {soc}%로 " + ("충분" if soc >= need else "부족"), "#1f2430" if soc >= need else "#c0392b")
        # ---- 아래 세 카드 (팀원 화면 기준): 소모 에너지 구성비 · 출발 후 경과 분별 냉난방 전력 · 예측 근거 ----
        d5 = r["출발 5분 이동 거리(km)"]
        m5 = 5 * min(dist, d5) / d5                  # 출발 5분 구간에서 실제로 달린 시간(분)
        m_after = max(minutes - m5, 0)
        hv_tot = h5 + hl
        U, R_ = st.columns([1, 1], gap="medium")
        with U.container(border=True, key="usebox"):
            box_title(st, "소모 에너지 구성비 (필요 에너지 대비 %)")
            parts = [("주행 (구동·보조 전력 포함)", drive_wh, C_DRIVE, ""),
                     ("출발 5분 냉난방", h5, C_HIGH, f"{m5:.0f}분 · 평균 {r['출발 5분 난방 전력 평균(kW)']:.1f} kW"),
                     ("5분 이후 냉난방", hl, C_AFTER, f"{m_after:.0f}분 · 평균 {r['5분 이후 난방 전력(kW)']:.1f} kW")]
            st.markdown(stack_bar([(w / tot * 100, f"{w / tot * 100:.0f}%", cl) for _, w, cl, _ in parts if w > 0], 30)
                        + "".join(f"<div class='lg'><span class='sq' style='background:{cl}'></span>{n_} <b>{w / tot * 100:.0f}%</b>"
                                  + (f"<span class='lgs'> · {x}</span>" if x else "") + "</div>" for n_, w, cl, x in parts)
                        + "<hr class='thin'>"
                        + f"<div class='lab2'>운행 시간 ({minutes:.0f}분)</div>"
                        + stack_bar([(m5 / minutes * 100, f"{m5:.0f}분", C_HIGH), (m_after / minutes * 100, f"{m_after:.0f}분", C_AFTER)], 22)
                        + f"<div class='lab2'>냉난방 에너지 ({hv_tot / 1000:.2f} kWh)</div>"
                        + stack_bar([(h5 / hv_tot * 100, f"{h5 / hv_tot * 100:.0f}%", C_HIGH), (hl / hv_tot * 100, f"{hl / hv_tot * 100:.0f}%", C_AFTER)], 22)
                        + f"<div class='lgt'>운행 시간의 <b>{m5 / minutes * 100:.0f}%</b>에 냉난방 에너지의 <b>{h5 / hv_tot * 100:.0f}%</b> 사용</div>",
                        unsafe_allow_html=True)
        with R_.container(border=True, key="minbox"):
            box_title(st, "출발 후 경과 분별 냉난방 전력 (실측, kW)")
            fig, a_, b_ = heat_fig(season, 270)
            st.plotly_chart(fig, width="stretch", key=f"minfig_{season}", config={"displayModeBar": False})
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
                f"<div class='evt'>• 예측 대비 오차 = |예측 − 실제| ÷ 예측<br>• 과거 구간 실제가 예측보다 {word}</div></div>",
                unsafe_allow_html=True)
        else:
            st.markdown("<div class='sub'>비슷한 과거 구간이 없어 실측과 비교 불가.</div>", unsafe_allow_html=True)
        # 평균 → 예측 다리 표: 요인 한 줄씩, 모두 같은 눈금 (가운데 0 기준, 왼쪽 = 덜 씀, 오른쪽 = 더 씀), 영향 큰 순서
        lim = max(abs(v) for _, v in FAC) * 1.15 + 1
        rows = ""
        for n_, v in sorted(FAC, key=lambda x: -abs(x[1])):
            tiny = abs(v) < 0.5
            w = 0 if tiny else max(min(abs(v) / lim * 50, 50), 1.2)
            cl = C_HIGH if v > 0 else C_FAC
            pos = f"left:50%;width:{w:.1f}%" if v >= 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%"
            val = ("<span class='bz'>변화 거의 없음</span>" if tiny else
                   f"<b style='color:{cl}'>{v:+.0f}</b> <span class='bu'>Wh/km · 평균 대비 {v / base * 100:+.0f}%</span>")
            rows += (f"<div class='br2'><div class='bn2'>{n_}</div><div class='bk2'><div class='bf2' style='{pos};background:{cl}'></div>"
                     f"<div class='bz2'></div></div><div class='bv2'>{val}</div></div>")
        dd = pred_rate - base
        st.markdown("<hr class='thin'>"
                    "<div class='bt' style='margin-bottom:6px'><span style='font-size:.92rem !important'>평균에서 예측까지: 고른 조건이 소모율을 얼마나 바꿨나</span>"
                    f"<span class='btr'><span class='sq' style='background:{C_FAC}'></span>평균보다 덜 씀 &nbsp;<span class='sq' style='background:{C_HIGH}'></span>평균보다 더 씀</span></div>"
                    f"<div class='br2 ends'><div class='bn2'>출발점</div><div class='bt2'>{season} 평지 조건 평균</div><div class='bv2'><b>{base:.0f}</b> <span class='bu'>Wh/km</span></div></div>"
                    + rows +
                    "<div class='br2 axis'><div></div><div class='ax2'><span>← 덜 씀</span><span>0</span><span>더 씀 →</span></div><div></div></div>"
                    f"<div class='br2 ends last'><div class='bn2'>도착점</div><div class='bt2'>예측 소모율 (5분 이후)</div>"
                    f"<div class='bv2'><b>{pred_rate:.0f}</b> <span class='bu'>Wh/km · 평균 대비 {dd:+.0f} ({dd / base * 100:+.0f}%)</span></div></div>",
                    unsafe_allow_html=True)
        st.markdown("<div class='foot'>필요 에너지 = 출발 5분 구간 거리 × 예측 소모율(출발 직후 5분) + 나머지 거리 × 예측 소모율(일반), 8단계 최종 모델(냉난방 포함). 구성비의 냉난방 = 과거 평균 전력 × 운전 시간, 주행 = 나머지. 배터리 1%p = 228 Wh. 실측·예측은 출발 5분 이후 1분 구간 기준(에너지 합 ÷ 거리 합). 오차 = |예측 − 실측| ÷ 예측. "
                    "막대 = 계절 평지 조건 평균에서 이 조건을 고를 때 바뀐 소모율, 모두 더하면 예측과 평균의 차이 (요인끼리 겹치므로 '원인'이 아니라 '기여한 요인').</div>",
                    unsafe_allow_html=True)
