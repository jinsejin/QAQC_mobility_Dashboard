# 안전 방식("안전빵 모델") 대시보드 시안 — Streamlit
# 데이터: 안전빵 모델/outputs/ 의 CSV만 읽음 (모델 재학습 없음, 원본 파일 수정 없음)
# 실행: .venv\Scripts\streamlit.exe run dashboard_safe\app.py --server.port 8612
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------- 설정 ----------------
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "안전빵 모델" / "outputs"
WH_PER_PCT = 228          # 배터리 22.8 kWh → SoC 1%p = 228 Wh (2026-12-10 확정)
MARGIN = 1.2              # 판정 여유: 예측 × 1.2 (팀 제안)
MARGIN_SUMMER_LOW = 1.25  # 여름 냉난방 '낮음'은 여유 25% (과거 트립 시뮬레이션에서 20%로 부족한 트립이 있었음)
WARM_MIN = 5              # 출발 후 고정값을 쓰는 시간(분)
GRADE_HIGH, GRADE_MID = (30, 5), (10, 3)   # 근거 등급: 구간 수·트립 수

ORDER = {
    "겨울": {"외기온 단계": ["3 이하", "3 초과~5 이하", "5 초과"], "냉난방": ["낮음 (1.0 이하)", "보통 (1.0~1.7)", "높음 (1.7 초과)"]},
    "여름": {"외기온 단계": ["20 이하", "20 초과~25 이하", "25 초과"], "냉난방": ["낮음 (0.2 이하)", "보통 (0.2~0.6)", "높음 (0.6 초과)"]},
}
SPEEDS = ["30 미만", "30~60", "60 이상"]
SLOPES = ["내리막", "평지", "오르막"]


@st.cache_data
def load():
    rd = lambda f: pd.read_csv(OUT / f, encoding="utf-8-sig")
    return (rd("dashboard_안전방식_주행소모율표.csv"), rd("dashboard_안전방식_난방전력표.csv"),
            rd("model1_안전방식_성능.csv"), rd("model1_안전방식_멈출위험.csv"))


drive, hvac, perf, risk = load()

# 대시보드에 쓴 CSV 설명 (Tableau에 그대로 불러올 수 있는 파일)
CSV_INFO = {
    "dashboard_안전방식_주행소모율표.csv": ("계절 × 외기온 단계 × 속도대 × 경사 단계 조합 1개 (냉난방 제외 주행 소모율)", {
        "계절": "겨울 / 여름", "외기온 단계": "°C 칸 (이하/초과)", "속도대": "km/h 칸 (30 미만 / 30~60 / 60 이상)", "경사 단계": "내리막 / 평지 / 오르막",
        "주행 소모율(일반)": "Wh/km, 출발 5분 이후", "주행 소모율(출발 직후 5분)": "Wh/km, 출발 후 5분 이내",
        "속도대 평균 속도(km/h)": "남은 운전 시간 계산용", "출발 5분 이동 거리(km)": "처음 5분 동안 가는 거리",
        "학습 구간수": "이 조합의 1분 구간 수 (n)", "학습 트립수": "이 조합이 나온 트립 수 (n)"}),
    "dashboard_안전방식_난방전력표.csv": ("계절 × 구분(출발 5분 고정값 또는 5분 이후 냉난방 단계) 1개", {
        "계절": "겨울 / 여름", "구분": "출발 후 5분 (고정, 평균 / 상위 90%) 또는 5분 이후 낮음·보통·높음", "난방 전력(kW)": "kW, 냉난방(히터+에어컨) 전력"}),
    "model1_안전방식_성능.csv": ("방법 × 계절 1개 (트립 단위 5겹 교차검증 오차)", {
        "방법": "기준선 / 이전 최종 / 안전 방식(평균·상위 90%)", "계절": "겨울 / 여름", "MAE": "1분 구간 오차, Wh/km", "트립 MAE": "트립 평균 소모율 오차, Wh/km",
        "트립 MAPE": "%", "MAPE 95%": "%", "MAPE 최대": "%", "덜 예측한 트립%": "%"}),
    "model1_안전방식_멈출위험.csv": ("계절 × 5분 이후 냉난방 선택 × 방법 1개 (과거 트립에 대시보드 계산 적용)", {
        "계절": "겨울 / 여름", "5분 이후 난방": "낮음 / 보통 / 높음 / 자동", "방법": "이전 최종 / 안전 방식(평균·상위 90%)",
        "평균 오차 크기%": "%", "덜 예측한 트립%": "%", "최악 덜 예측%": "%", "최대 부족(%p)": "SoC %p",
        "20% 여유로도 부족(트립)": "트립 수", "25% 여유로도 부족(트립)": "트립 수"}),
}
DATA = {"dashboard_안전방식_주행소모율표.csv": drive, "dashboard_안전방식_난방전력표.csv": hvac,
        "model1_안전방식_성능.csv": perf, "model1_안전방식_멈출위험.csv": risk}


def show_csv(fname, key):
    """이 화면에 쓴 CSV를 펼쳐서 보여 주고 내려받게 함"""
    meaning, cols = CSV_INFO[fname]; t = DATA[fname]
    with st.expander(f"📄 이 화면에 쓴 CSV 보기: {fname}"):
        st.markdown(f"- 경로: `안전빵 모델/outputs/{fname}`  \n- 한 행: {meaning}  \n- {len(t)}행 × {t.shape[1]}열")
        st.dataframe(t, use_container_width=True, hide_index=True, height=min(35 * (len(t) + 1) + 3, 400))
        st.download_button("CSV 내려받기", t.to_csv(index=False).encode("utf-8-sig"), file_name=fname, mime="text/csv", key=f"dl_{key}")


def hv_kw(season, key):
    return float(hvac[(hvac["계절"] == season) & (hvac["구분"] == key)]["난방 전력(kW)"].iloc[0])


def grade(n_seg, n_trip):
    if n_seg >= GRADE_HIGH[0] and n_trip >= GRADE_HIGH[1]:
        return "높음"
    if n_seg >= GRADE_MID[0] and n_trip >= GRADE_MID[1]:
        return "보통"
    return "근거 적음"


def energy(row, season, level, L, T_min, use_p90):
    """노트북 10-2와 같은 계산. L = 거리(km), T_min = 총 운전 시간(분)"""
    d5 = row["출발 5분 이동 거리(km)"]
    ds = min(L, d5); frac = ds / d5                       # 5분이 안 되는 짧은 운행이면 그 비율만큼
    drive_wh = ds * row["주행 소모율(출발 직후 5분)"] + (L - ds) * row["주행 소모율(일반)"]
    fixed = hv_kw(season, "출발 후 5분 (고정, 상위 90%)" if use_p90 else "출발 후 5분 (고정, 평균)")
    first_wh = fixed * 1000 * (WARM_MIN / 60) * frac
    rest_min = max(T_min - WARM_MIN * frac, 0)
    rest_wh = hv_kw(season, f"5분 이후 {level}") * 1000 * rest_min / 60
    return drive_wh, first_wh, rest_wh, fixed, rest_min


st.set_page_config(page_title="EV 출발 전 배터리 판단 (안전 방식)", layout="wide")
st.title("BMW i3 출발 전 배터리 판단 — 안전 방식 모델")
st.caption(f"모델: 안전빵 모델(2026-12-14 최종). 배터리 22.8 kWh 기준 SoC 1%p = {WH_PER_PCT} Wh. "
           "숫자는 모두 `안전빵 모델/outputs/` CSV에서 읽습니다.")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["① 출발 전 판단", "② 조건별 소모율 표", "③ 냉난방 전력", "④ 모델 성능·한계", "⑤ 사용한 CSV 전체"])

# ---------------- ① 출발 전 판단 ----------------
with tab1:
    left, right = st.columns([1, 2.2])
    with left:
        st.markdown("**운행 조건**")
        season = st.radio("계절", ["겨울", "여름"], horizontal=True)
        temp = st.selectbox("외기온 (°C)", ORDER[season]["외기온 단계"], index=1)
        speed = st.selectbox("속도대 (km/h)", SPEEDS, index=1, help="막히는 길·시내는 30 미만, 국도 30~60, 고속 60 이상. 운전 시간은 이 속도대의 평균 속도로 계산합니다.")
        slope = st.selectbox("경사", SLOPES, index=1)
        level = st.selectbox("출발 5분 이후 냉난방 세기 (kW)", ORDER[season]["냉난방"], index=1,
                             help="출발 직후 예열·예냉은 고정값으로 따로 더하므로, 주행 중 평균적으로 얼마나 틀지를 고르세요.")
        L = st.number_input("이동 거리 (km)", min_value=0.5, max_value=300.0, value=20.0, step=1.0)
        row = drive[(drive["계절"] == season) & (drive["외기온 단계"] == temp) & (drive["속도대"] == speed) & (drive["경사 단계"] == slope)].iloc[0]
        d5 = row["출발 5분 이동 거리(km)"]; v = row["속도대 평균 속도(km/h)"]
        frac0 = min(L, d5) / d5
        # 운전 시간은 입력받지 않고 '이동 거리 ÷ 속도대 평균 속도'로 계산 (냉난방 에너지에만 쓰임)
        T_min = WARM_MIN * frac0 + max(L - d5, 0) / v * 60
        soc = st.slider("현재 SoC (%)", 0, 100, 80)
        use_mean = st.checkbox("평균으로 보기 (덜 보수적)", value=False,
                               help="기본은 출발 5분 냉난방을 상위 90% 값으로 계산합니다. 켜면 평균값을 씁니다.")

    dw, fw, rw, fixed, rest_min = energy(row, season, level, L, T_min, not use_mean)
    total = dw + fw + rw
    need = total / WH_PER_PCT
    margin = MARGIN_SUMMER_LOW if (season == "여름" and level.startswith("낮음")) else MARGIN
    need_safe = need * margin
    arrive = soc - need
    n_seg, n_trip = int(row["학습 구간수"]), int(row["학습 트립수"])
    g = grade(n_seg, n_trip)

    with right:
        if soc >= need_safe:
            st.success(f"✅ 갈 수 있음 — 여유 {round((margin - 1) * 100)}%를 둬도 필요 SoC {need_safe:.1f}%p ≤ 현재 {soc}%")
        elif soc >= need:
            st.warning(f"⚠️ 주의 — 예측으로는 {need:.1f}%p면 되지만, 여유 {round((margin - 1) * 100)}%를 두면 {need_safe:.1f}%p가 필요합니다. 충전 후 출발 권장")
        else:
            st.error(f"❌ 부족 — 예측 필요 SoC {need:.1f}%p > 현재 {soc}%. 충전이 필요합니다")
        c = st.columns(4)
        c[0].metric("총 사용 에너지", f"{total / 1000:.2f} kWh")
        c[1].metric("쓰는 SoC", f"{need:.1f} %p", f"여유 포함 {need_safe:.1f} %p", delta_color="off", delta_arrow="off")
        c[2].metric("도착 예상 SoC", f"{arrive:.1f} %", f"여유 반영 시 {soc - need_safe:.1f} %", delta_color="off", delta_arrow="off")
        c[3].metric("학습 자료 (구간 / 트립)", f"{n_seg} / {n_trip}", f"근거 {g}", delta_color="off" if g != "근거 적음" else "inverse", delta_arrow="off")
        st.caption(f"예상 운전 시간 약 {T_min:.0f}분 = 출발 {WARM_MIN * frac0:.1f}분 ({min(L, d5):.1f} km) + 나머지 {max(L - d5, 0):.1f} km ÷ 속도대 평균 {v:.1f} km/h")
        if g == "근거 적음":
            st.info("이 조합은 학습 자료가 적어 다른 조건의 효과를 조합해 추정한 값입니다. 숫자를 참고용으로만 보세요.")
        if season == "여름" and level.startswith("낮음"):
            st.caption("여름 냉난방 '낮음'은 과거 트립 확인에서 여유 20%로도 모자란 경우가 있어 여유 25%로 판정합니다.")


        xs = np.linspace(0.5, max(L * 1.5, 30), 120)
        ys = []
        for x in xs:
            fr = min(x, d5) / d5
            t = WARM_MIN * fr + max(x - d5, 0) / v * 60
            ys.append(sum(energy(row, season, level, x, t, not use_mean)[:3]) / WH_PER_PCT)
        ys = np.array(ys)
        f2 = go.Figure()
        f2.add_trace(go.Scatter(x=xs, y=soc - ys, name="도착 SoC (예측)", line=dict(width=3)))
        f2.add_trace(go.Scatter(x=xs, y=soc - ys * margin, name=f"도착 SoC (여유 {round((margin - 1) * 100)}% 반영)", line=dict(dash="dash")))
        f2.add_hline(y=0, line_color="red", line_dash="dot")
        f2.add_vline(x=L, line_color="gray", line_dash="dot", annotation_text=f"{L:.0f} km")
        f2.update_layout(title="거리별 도착 SoC", xaxis_title="이동 거리 (km)", yaxis_title="SoC (%)", height=320, margin=dict(t=40, b=30))
        st.plotly_chart(f2, use_container_width=True)
        st.caption("판정: 현재 SoC ≥ 예측 × 1.2 → 갈 수 있음 / 예측 ≤ 현재 SoC < 예측 × 1.2 → 주의 / 현재 SoC < 예측 → 부족. "
                   "계산: 주행 = 출발 5분 거리 × 출발 직후 주행 소모율 + 나머지 거리 × 일반 주행 소모율, "
                   "냉난방 = 고정 전력 × 5분 + 선택 단계 전력 × 남은 시간.")
    show_csv("dashboard_안전방식_주행소모율표.csv", "t1a")
    show_csv("dashboard_안전방식_난방전력표.csv", "t1b")

# ---------------- ② 조건별 소모율 표 ----------------
with tab2:
    s2 = st.radio("계절 ", ["겨울", "여름"], horizontal=True, key="s2")
    kind = st.radio("소모율 종류", ["주행 소모율(일반)", "주행 소모율(출발 직후 5분)"], horizontal=True)
    sl2 = st.selectbox("경사", SLOPES, index=1, key="sl2")
    t2 = drive[(drive["계절"] == s2) & (drive["경사 단계"] == sl2)]
    piv = t2.pivot(index="외기온 단계", columns="속도대", values=kind).reindex(index=ORDER[s2]["외기온 단계"], columns=SPEEDS)
    nseg = t2.pivot(index="외기온 단계", columns="속도대", values="학습 구간수").reindex(index=ORDER[s2]["외기온 단계"], columns=SPEEDS)
    ntrip = t2.pivot(index="외기온 단계", columns="속도대", values="학습 트립수").reindex(index=ORDER[s2]["외기온 단계"], columns=SPEEDS)
    txt = [[f"{piv.iloc[i, j]:.0f} Wh/km<br>n={int(nseg.iloc[i, j])}구간·{int(ntrip.iloc[i, j])}트립"
            + ("<br>(근거 적음)" if grade(nseg.iloc[i, j], ntrip.iloc[i, j]) == "근거 적음" else "")
            for j in range(3)] for i in range(3)]
    hm = go.Figure(go.Heatmap(z=piv.values, x=[f"{c} km/h" for c in SPEEDS], y=[f"{r} °C" for r in piv.index], text=txt,
                              texttemplate="%{text}", colorscale="Blues", colorbar=dict(title="Wh/km")))
    hm.update_layout(title=f"{s2} · {sl2} · {kind} (냉난방 제외)", height=420, xaxis_title="속도대", yaxis_title="외기온")
    st.plotly_chart(hm, use_container_width=True)
    st.caption("이 표는 냉난방을 뺀 '주행'만의 소모율입니다. 냉난방은 ③ 탭의 전력(kW) × 시간으로 더합니다. "
               "n은 그 칸의 학습 구간 수·트립 수 (30구간·5트립 이상 = 근거 높음, 10구간·3트립 미만 = 근거 적음).")
    show_csv("dashboard_안전방식_주행소모율표.csv", "t2")

# ---------------- ③ 냉난방 전력 ----------------
with tab3:
    st.markdown("**출발 후 5분 고정 전력**과 **5분 이후 단계별 평균 전력** (kW)")
    h = hvac.copy()
    h["5분 동안 에너지 (Wh)"] = np.where(h["구분"].str.startswith("출발"), (h["난방 전력(kW)"] * 1000 * WARM_MIN / 60).round(0), np.nan)
    h["1시간 에너지 (Wh)"] = (h["난방 전력(kW)"] * 1000).round(0)
    c1, c2 = st.columns([1.2, 1])
    c1.dataframe(h, use_container_width=True, hide_index=True)
    fb = px.bar(hvac, x="구분", y="난방 전력(kW)", color="계절", barmode="group", text="난방 전력(kW)",
                color_discrete_map={"겨울": "#4C78A8", "여름": "#F58518"})
    fb.update_layout(height=380, xaxis_title="", yaxis_title="kW", margin=dict(t=20))
    c2.plotly_chart(fb, use_container_width=True)
    st.caption("출발 직후에는 실내를 데우거나 식히느라 냉난방을 세게 틀어서, 5분 이후 단계 전력보다 훨씬 큽니다. "
               "운영자가 고르는 것은 '5분 이후' 단계뿐이고, 출발 5분은 고정값이 자동으로 들어갑니다.")
    show_csv("dashboard_안전방식_난방전력표.csv", "t3")

# ---------------- ④ 모델 성능·한계 ----------------
with tab4:
    st.markdown("**1분 구간 오차 (트립 단위 5겹 교차검증)** — 성공 기준: 계절 평균으로 찍기보다 MAE 10% 이상 감소")
    p = perf.copy()
    base = p[p["방법"].str.startswith("계절 평균")].set_index("계절")["MAE"]
    p["계절 평균 대비 MAE 감소(%)"] = [(base[s] - m) / base[s] * 100 for s, m in zip(p["계절"], p["MAE"])]
    p.loc[p["방법"].str.startswith("계절 평균"), "계절 평균 대비 MAE 감소(%)"] = np.nan
    p["성공 기준 1"] = np.where(p["계절 평균 대비 MAE 감소(%)"].isna(), "-", np.where(p["계절 평균 대비 MAE 감소(%)"] >= 10, "통과", "미달"))
    p["계절 평균 대비 MAE 감소(%)"] = p["계절 평균 대비 MAE 감소(%)"].map(lambda x: "-" if pd.isna(x) else f"{x:.1f}")
    st.dataframe(p.round(1), use_container_width=True, hide_index=True)
    st.caption("MAE 단위는 Wh/km. 트립 MAE는 트립 전체 평균 소모율의 오차, MAPE는 실제 대비 오차 비율.")

    st.markdown("**과거 트립에 대시보드 계산을 적용했을 때 배터리가 모자랄 위험**")
    rk = risk.copy()
    meth = st.radio("방법", sorted(rk["방법"].unique()), index=list(sorted(rk["방법"].unique())).index("안전 방식 (상위 90%)"), horizontal=True)
    st.dataframe(rk[rk["방법"] == meth].drop(columns="방법"), use_container_width=True, hide_index=True)
    st.caption("트립의 외기온 단계·속도대·실제 거리, 경사는 평지로 넣고 5분 이후 냉난방을 낮음·보통·높음·자동으로 바꿔 계산. "
               "학습에 쓴 트립으로 확인한 값이라 실제보다 조금 좋게 나올 수 있음.")

    st.markdown("**팀 결정 대기 항목**")
    w90 = hv_kw("겨울", "출발 후 5분 (고정, 상위 90%)")
    st.markdown(f"""
1. 겨울 출발 5분 상위 90% 고정값 {w90:.2f} kW는 1분 구간 하나하나 기준. 트립별 처음 5분 평균 기준이면 4.85 kW (가장 높았던 트립도 5.00 kW)
2. 멈출 위험 시뮬레이션은 학습 트립 기준 → 교차검증으로 다시 확인 필요
3. '출발 후 5분 이내' 입력은 "파생변수 추가 안 함" 규칙의 예외 (팀 결정으로 보고서에 기록)
4. 겨울 출발 상태(차가운 차 / 데워진 차) 구분은 미반영 — 데워진 차로 바로 다시 출발하면 과대 예측(안전한 쪽)
""")
    st.markdown("**한계**: 1분 단위는 신호·가속을 몰라 오차가 큼(여름 1분 목표 미달) · 겨울 외기온 효과는 냉난방과 겹쳐 분리 안 됨 · "
                "학습 자료가 없는 조합은 요인 효과를 조합한 추정값")
    show_csv("model1_안전방식_성능.csv", "t4a")
    show_csv("model1_안전방식_멈출위험.csv", "t4b")

# ---------------- ⑤ 사용한 CSV 전체 ----------------
with tab5:
    st.markdown("이 대시보드가 읽는 CSV는 아래 4개뿐입니다 (모두 `안전빵 모델/outputs/`, 읽기만 함). "
                "앞의 두 개가 Tableau에서 바로 불러와 쓰는 **대시보드용 표**이고, 뒤의 두 개는 성능·위험 설명용입니다.")
    st.dataframe(pd.DataFrame([{"파일": f, "용도": "Tableau 대시보드용" if f.startswith("dashboard") else "성능·한계 설명용",
                                "한 행의 의미": CSV_INFO[f][0], "행 수": len(DATA[f]), "열 수": DATA[f].shape[1]} for f in CSV_INFO]),
                 use_container_width=True, hide_index=True)
    for i, f in enumerate(CSV_INFO):
        st.markdown(f"#### {f}")
        st.markdown("**열 설명**: " + " · ".join(f"`{c}` ({d})" for c, d in CSV_INFO[f][1].items()))
        st.dataframe(DATA[f], use_container_width=True, hide_index=True, height=min(35 * (len(DATA[f]) + 1) + 3, 420))
        st.download_button("CSV 내려받기", DATA[f].to_csv(index=False).encode("utf-8-sig"), file_name=f, mime="text/csv", key=f"dl_all_{i}")
