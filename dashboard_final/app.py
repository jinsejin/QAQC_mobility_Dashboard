# BMW i3 에너지 소비 대시보드 (최종) — Streamlit
# 페이지: 1 에너지 소비 예측(+예측 근거)  2 정상 범위 이탈 모니터링  3 전체 분석(실제 데이터)
# 데이터: data/대시보드용/ CSV 10개만 읽음 (재학습·수정 없음). 모델 = 안전 방식("안전빵 모델"), SoC 1%p = 228 Wh
# 실행: .venv\Scripts\streamlit.exe run dashboard_final\app.py --server.port 8614 --theme.base light
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

# ---------------- 설정 ----------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "대시보드용"
FILES = {
    "조건": "1_조건표.csv", "거리": "2_거리별_예측표.csv", "설정": "3_설정값.csv", "성능": "4_모델성능_비교.csv",
    "위험": "5_멈출위험_시뮬레이션.csv", "조건평균": "6_실제평균_조건별.csv", "조합평균": "7_실제평균_전체조합.csv",
    "출발평균": "8_실제평균_냉난방x출발.csv", "관리도": "9_관리도_트립별.csv", "구간": "10_구간_예측이탈_SoC.csv",
}
TEMPS = {"겨울": ["3 이하", "3 초과~5 이하", "5 초과"], "여름": ["20 이하", "20 초과~25 이하", "25 초과"]}
TEMP_LABEL = {"3 이하": "3°C 이하", "3 초과~5 이하": "3~5°C", "5 초과": "5°C 초과",
              "20 이하": "20°C 이하", "20 초과~25 이하": "20~25°C", "25 초과": "25°C 초과"}
SPEEDS = ["30 미만", "30~60", "60 이상"]
SPEED_LABEL = {"30 미만": "30 km/h 미만", "30~60": "30~60 km/h", "60 이상": "60 km/h 이상"}
SLOPES = ["내리막", "평지", "오르막"]
LEVELS = ["낮음", "보통", "높음"]
LEVEL_FULL = {"겨울": {"낮음": "낮음 (1.0 이하)", "보통": "보통 (1.0~1.7)", "높음": "높음 (1.7 초과)"},
              "여름": {"낮음": "낮음 (0.2 이하)", "보통": "보통 (0.2~0.6)", "높음": "높음 (0.6 초과)"}}
PERF_MODEL = "안전 방식 (초반 5분 상위 90%)"   # 대시보드 계산 방식 (출발 5분 난방 = 상위 90% 값)
PERF_BASE = "계절 평균 (기준선)"
RISK_MODEL = "안전 방식 (상위 90%)"
N_TRIPS = {"겨울": 36, "여름": 27}           # 학습·검증 트립 수
UP, DOWN, BLUE, GREY = "#b5651d", "#4f8a2a", "#4a6fa5", "#9aa3ad"
JUDGE_COLOR = {"정상": BLUE, "주의": "#e0a100", "이상": "#c0392b"}


@st.cache_data
def load():
    return {k: pd.read_csv(DATA / f, encoding="utf-8-sig") for k, f in FILES.items()}


T = load()
CFG = dict(zip(T["설정"]["항목"], T["설정"]["값"]))
WH = float(CFG["배터리 1%p당 에너지(Wh)"])           # 228
MARGIN = float(CFG["안전 여유 배수"])                  # 1.2
GREEN = float(CFG["신호등 초록 기준: 안전 도착 잔량(%) 이상"])   # 20
RED = float(CFG["신호등 빨강 기준: 안전 도착 잔량(%) 미만"])     # 10


def md(text):
    return text.replace("~", "&#126;")   # 마크다운 취소선 방지


def cond_row(season, temp, speed, slope, level):
    c = T["조건"]
    return c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["속도대"] == speed) &
             (c["경사 단계"] == slope) & (c["5분 이후 난방"] == level)].iloc[0]


def energy(r, L):
    """1_조건표 계산식 (0_읽어주세요.md). L km를 갈 때 주행·출발5분 난방·이후 난방 에너지(Wh)와 운전 시간(분)"""
    d = r["출발 5분 이동 거리(km)"]
    ds = min(L, d)
    drive = ds * r["주행 소모율 출발 5분(Wh/km)"] + (L - ds) * r["주행 소모율 일반(Wh/km)"]
    h5 = r["출발 5분 난방 전력 상위90%(kW)"] * 1000 * (5 / 60) * (ds / d)
    hl = r["5분 이후 난방 전력(kW)"] * 1000 * (L - ds) / r["속도대 평균 속도(km/h)"]
    minutes = 5 * ds / d + (L - ds) / r["속도대 평균 속도(km/h)"] * 60
    return drive, h5, hl, minutes


def used_pct(r, L, safe=True):
    tot = sum(energy(r, L)[:3]) / WH
    return tot * MARGIN if safe else tot


def max_distance(r, soc, reserve):
    """안전 판단 사용 배터리로 도착 SoC가 reserve 이상 남는 최대 거리 (0.1 km 단위, 최대 400 km)"""
    if soc <= reserve:
        return 0.0
    grid = np.arange(0.1, 400.01, 0.1)
    ok = [L for L in grid if soc - used_pct(r, L) >= reserve]
    return float(ok[-1]) if ok else 0.0


def signal(v):
    if v >= GREEN:
        return "여유 있음", "#2e7d32"
    if v >= RED:
        return "주의", "#e0a100"
    return "충전 먼저", "#c0392b"


def card(col, lab, big, sub="", color="#222"):
    col.markdown(f"<div class='card'><div class='lab'>{lab}</div><div class='big' style='color:{color}'>{big}</div>"
                 f"<div class='lab'>{md(sub)}</div></div>", unsafe_allow_html=True)


def headline(box, text):
    """탭 맨 위 한 줄 결론 (먼저 결론 → 주 그래프 → 세부는 펼치기)"""
    box.markdown(f"<div class='hl'>💡 {md(text)}</div>", unsafe_allow_html=True)


def note(text):
    """긴 기준·설명은 접어 둠"""
    with st.expander("ℹ️ 기준·설명"):
        st.caption(text)


def show_csv(keys, note="", tag=""):
    """탭마다 '이 페이지에 쓴 CSV' 보기"""
    with st.expander("📄 이 탭에 쓴 CSV 보기"):
        if note:
            st.caption(note)
        for k in keys:
            df = T[k]
            st.markdown(f"**{FILES[k]}** · {len(df):,}행 × {df.shape[1]}열")
            st.dataframe(df, width="stretch", height=220, hide_index=True)
            st.download_button(f"{FILES[k]} 내려받기", df.to_csv(index=False).encode("utf-8-sig"),
                               file_name=FILES[k], mime="text/csv", key=f"dl_{k}_{tag}")


def layout(fig, h=320, **kw):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=-0.2), font=dict(size=13), **kw)
    fig.update_xaxes(showgrid=True, gridcolor="#eee")
    fig.update_yaxes(showgrid=True, gridcolor="#eee")
    return fig


# ---------------- 화면 기본 ----------------
st.set_page_config(page_title="BMW i3 에너지 소비 대시보드", layout="wide")
st.markdown("""<style>
section[data-testid="stSidebar"]{background:#1f2430}
section[data-testid="stSidebar"] *{color:#e8eaee}
section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"],
section[data-testid="stSidebar"] input{background:#2a3140 !important;color:#fff !important;-webkit-text-fill-color:#fff !important}
section[data-testid="stSidebar"] [data-baseweb="select"] *{color:#fff !important}
/* 사이드바 메뉴: 동그라미 없이 한 줄 메뉴, 선택된 메뉴만 밝은 띠 */
section[data-testid="stSidebar"] .stButton button{width:100%;justify-content:flex-start;border:none;border-radius:6px;
  background:transparent;padding:10px 12px;font-size:1rem;box-shadow:none}
section[data-testid="stSidebar"] .stButton button p{font-size:1rem;text-align:left}
section[data-testid="stSidebar"] .stButton button{justify-content:flex-start !important}
section[data-testid="stSidebar"] .stButton button > div{width:100%;justify-content:flex-start !important}
section[data-testid="stSidebar"] .stButton button > div > span{gap:10px}
section[data-testid="stSidebar"] .stButton button[kind="secondary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]{background:transparent;border-left:4px solid transparent}
section[data-testid="stSidebar"] .stButton button:hover{background:#2a3140}
section[data-testid="stSidebar"] .stButton button[kind="primary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]{background:#343c4d;border-left:4px solid #6fa3e0;font-weight:700}
section[data-testid="stSidebar"] .stButton{margin-bottom:-10px}
.sb-title{font-size:1.15rem;font-weight:700;margin:0 0 14px}
.sb-sec{font-size:.8rem;color:#9aa3ad !important;margin:18px 0 4px;letter-spacing:.05em}
.block-container{padding-top:3rem}
.card{border:1px solid #e3e3e3;border-radius:12px;padding:10px 14px;background:#fff;height:100%}
button[data-baseweb="tab"] p{font-size:1.05rem;font-weight:600}
.hl{background:#f3f6fb;border-left:5px solid #4a6fa5;border-radius:6px;padding:10px 14px;margin:4px 0 10px;font-size:1.05rem}
.lab{font-size:.8rem;color:#888}.big{font-size:1.7rem;font-weight:700;line-height:1.25}
</style>""", unsafe_allow_html=True)

S = st.session_state
S.setdefault("page", 1)
sb = st.sidebar
sb.markdown("<div class='sb-title'>BMW i3 에너지 소비</div>", unsafe_allow_html=True)
PAGES = {1: ("에너지 소비 예측", ":material/bolt:"), 2: ("정상 범위 이탈 모니터링", ":material/monitor_heart:"),
         3: ("전체 분석 (실제 데이터)", ":material/analytics:")}


def go_page(p):
    S["page"] = p


for p_, (name_, icon_) in PAGES.items():
    sb.button(name_, icon=icon_, key=f"nav_{p_}", type="primary" if S["page"] == p_ else "secondary",
              on_click=go_page, args=(p_,), width="stretch")

# ======================================================================
# 1페이지: 에너지 소비 예측 + 예측 근거 (조건 필터는 이 페이지에만)
# ======================================================================
if S["page"] == 1:
    sb.markdown("<div class='sb-sec'>운행 조건</div>", unsafe_allow_html=True)
    season = sb.selectbox("계절", ["겨울", "여름"], key="season")
    temp = sb.selectbox("외기온", TEMPS[season], index=1, format_func=TEMP_LABEL.get, key=f"temp_{season}")
    speed = sb.selectbox("속도대", SPEEDS, index=1, format_func=SPEED_LABEL.get, key="speed")
    slope = sb.selectbox("경사", SLOPES, index=1, key="slope",
                         help="1분 구간 평균 경사 기준: 내리막 −0.7% 이하, 평지 −0.7~0.7%, 오르막 0.7% 초과")
    c = T["조건"]
    auto_lv = c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["자동 기본값"] == "예")]["5분 이후 난방"].iloc[0]
    lv_pick = sb.selectbox("출발 5분 이후 냉난방", ["자동"] + LEVELS, key=f"lv_{season}_{temp}",
                           format_func=lambda x: f"자동 ({auto_lv}: 이 외기온에서 가장 흔한 단계)" if x == "자동"
                           else f"{x} · {LEVEL_FULL[season][x].split('(')[1][:-1]} kW")
    level = auto_lv if lv_pick == "자동" else lv_pick
    dist = sb.number_input("이동 거리 (km)", 1, 100, 30, 1, key="dist")
    soc = sb.slider("현재 SoC (%)", 0, 100, 80, key="soc")
    reserve = int(GREEN)   # 도착 때 남길 최소 SoC: 3_설정값의 "여유 있음" 기준 20%로 고정
    sb.caption("출발 후 5분 냉난방은 고르지 않음: 과거 상위 90% 값이 자동으로 들어감")

    r = cond_row(season, temp, speed, slope, level)
    n_seg, n_trip, few = int(r["학습 구간수"]), int(r["학습 트립수"]), r["자료 부족"] == "예"
    cond_txt = f"{season} · {TEMP_LABEL[temp]} · {SPEED_LABEL[speed]} · {slope} · 냉난방 {level}"

    st.markdown("## 에너지 소비 예측")
    st.markdown(md(f"<span class='lab'>{cond_txt} · {dist} km · 현재 SoC {soc}%</span>"), unsafe_allow_html=True)
    drive_wh, h5, hl, minutes = energy(r, dist)
    tot = drive_wh + h5 + hl
    use_p, use_s = tot / WH, tot / WH * MARGIN
    arr_p, arr_s = soc - use_p, soc - use_s
    need = use_s + reserve
    mx = max_distance(r, soc, reserve)
    sig, sig_c = signal(arr_s)
    pred_rate = r["주행 소모율 일반(Wh/km)"] + r["5분 이후 난방 전력(kW)"] * 1000 / r["속도대 평균 속도(km/h)"]

    k = st.columns(5)
    card(k[0], "필요 에너지", f"{tot / 1000:.2f} kWh", f"예측 {use_p:.1f}%p · 여유 포함 {use_s:.1f}%p")
    card(k[1], "예상 도착 SoC", f"{arr_p:.1f}%", f"예측 그대로 썼을 때 · 운전 약 {minutes:.0f}분")
    card(k[2], f"안전 도착 SoC (예측 × {MARGIN})", f"{arr_s:.1f}%", f"{sig} (초록 {GREEN:.0f}% 이상 · 빨강 {RED:.0f}% 미만)", sig_c)
    card(k[3], "갈 수 있는 최대 거리", f"{mx:.0f} km", f"이 조건 유지, 여유 포함, 도착 SoC {reserve}% 남김")
    if arr_s < reserve:
        card(k[4], "필요한 최소 출발 SoC", f"{need:.0f}%", f"지금보다 {need - soc:.0f}%p 더 충전" if need <= 100
             else "100% 충전으로도 모자람 → 중간 충전 필요", "#c0392b")
    else:
        card(k[4], "필요한 최소 출발 SoC", f"{need:.0f}%", "현재 SoC로 충분")
    if few:
        st.warning(f"학습 자료가 적은 조건이에요 ({n_seg}구간 · {n_trip}트립, 기준: 30구간·5트립 미만). 값은 각 조건 효과를 더해 추정한 참고값입니다.")
    if season == "여름" and level == "낮음":
        st.warning("여름 냉난방 '낮음'은 과거 트립 중 3개가 여유 20%로도 조금 모자랐어요 (5_멈출위험_시뮬레이션). 여유를 더 두세요.")

    TABS = st.tabs(["거리별 도착 SoC", "비슷한 과거 구간", "영향 요인", "예측 신뢰도"])

    # ---- 거리별 도착 SoC ----
    with TABS[0]:
        headline(st, f"{dist} km를 가면 SoC를 <b>{use_p:.1f}%p</b> 써요(여유 포함 {use_s:.1f}%p). 안전 도착 SoC는 <b>{arr_s:.0f}%</b>로 <b>{sig}</b>, "
                     f"이 조건이면 최대 <b>{mx:.0f} km</b>까지 갈 수 있어요. 필요 에너지 중 냉난방이 <b>{(h5 + hl) / tot * 100:.0f}%</b>예요.")
        Ls = np.arange(0, 101, 1.0)
        sp = [soc - used_pct(r, L, False) for L in Ls]
        ss = [soc - used_pct(r, L, True) for L in Ls]
        f = go.Figure()
        f.add_hrect(y0=0, y1=RED, fillcolor="#c0392b", opacity=.07, line_width=0)
        f.add_hrect(y0=RED, y1=GREEN, fillcolor="#e0a100", opacity=.07, line_width=0)
        f.add_trace(go.Scatter(x=Ls, y=sp, name="예상 도착 SoC", line=dict(color=BLUE, width=3)))
        f.add_trace(go.Scatter(x=Ls, y=ss, name=f"안전 도착 SoC (×{MARGIN})", line=dict(color=UP, width=3, dash="dash")))
        f.add_hline(y=reserve, line=dict(color="#555", dash="dot"), annotation_text=f"남길 최소 SoC {reserve}%")
        f.add_vline(x=dist, line=dict(color="#222"), annotation_text=f"입력 거리 {dist} km")
        if 0 < mx <= 100:
            f.add_vline(x=mx, line=dict(color=UP, dash="dot"), annotation_text=f"최대 {mx:.0f} km", annotation_position="bottom right")
        layout(f, 360, title="이동 거리별 도착 SoC", xaxis_title="이동 거리 (km)", yaxis_title="도착 SoC (%)")
        f.update_yaxes(range=[min(-5, min(ss) - 2), 100])
        st.plotly_chart(f, width="stretch")

    # ---- 비슷한 과거 구간 ----
    with TABS[1]:
        seg = T["구간"]
        base_q = (seg["계절"] == season) & (~seg["출발 후 5분 이내"].astype(str).str.lower().eq("true"))
        steps = [("외기온·속도대·경사·냉난방 모두 같음", (seg["외기온 단계"] == temp) & (seg["속도대"] == speed) &
                  (seg["경사 단계"] == slope) & (seg["냉난방 단계"] == LEVEL_FULL[season][level])),
                 ("경사만 빼고 같음", (seg["외기온 단계"] == temp) & (seg["속도대"] == speed) & (seg["냉난방 단계"] == LEVEL_FULL[season][level])),
                 ("속도대·냉난방만 같음", (seg["속도대"] == speed) & (seg["냉난방 단계"] == LEVEL_FULL[season][level]))]
        for how, q in steps:
            sim = seg[base_q & q]
            if len(sim) >= 30 and sim["트립"].nunique() >= 5:
                break
        real = sim["실제 에너지(Wh)"].sum() / sim["이동 거리(km)"].sum() if len(sim) else np.nan
        if len(sim):
            headline(st, f"예측 <b>{pred_rate:.0f} Wh/km</b> vs 비슷한 과거 구간 실제 <b>{real:.0f} Wh/km</b> "
                         f"({len(sim)}구간 · {sim['트립'].nunique()}트립). 예측이 실제보다 {abs(pred_rate / real - 1) * 100:.0f}% {'높아요' if pred_rate > real else '낮아요'}.")
            f = go.Figure(go.Histogram(x=sim["실제 소모율"], nbinsx=25, marker_color="#9fbbe0", name="과거 1분 구간"))
            f.add_vline(x=pred_rate, line=dict(color=UP, width=3), annotation_text=f"예측 {pred_rate:.0f}")
            f.add_vline(x=real, line=dict(color=BLUE, width=3, dash="dash"), annotation_text=f"실제 평균 {real:.0f}",
                        annotation_position="bottom right")
            layout(f, 320, title=f"비슷한 과거 1분 구간의 실제 소모율 분포 (n = {len(sim)}구간 · {sim['트립'].nunique()}트립)",
                   xaxis_title="소모율 (Wh/km)", yaxis_title="구간 수", showlegend=False)
            st.plotly_chart(f, width="stretch")
            tr = (sim.groupby("트립").agg(구간수=("구간번호", "size"), 거리=("이동 거리(km)", "sum"), 에너지=("실제 에너지(Wh)", "sum"))
                  .assign(**{"실제 소모율(Wh/km)": lambda d: (d["에너지"] / d["거리"]).round(0)})
                  .sort_values("구간수", ascending=False).head(6).reset_index())
            tr["거리"] = tr["거리"].round(1)
        else:
            headline(st, "이 조건과 비슷한 과거 구간이 없어요. 예측값만 참고하세요.")

    # ---- 영향 요인 (수치만) ----
    with TABS[2]:
        cs = c[(c["계절"] == season) & (c["경사 단계"] == "평지") & (c["5분 이후 난방"] == "보통")]
        D = cs.pivot(index="외기온 단계", columns="속도대", values="주행 소모율 일반(Wh/km)")
        V = cs.groupby("속도대")["속도대 평균 속도(km/h)"].first()
        P = {lv: c[(c["계절"] == season) & (c["5분 이후 난방"] == lv)]["5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
        Pbar, inv_bar = np.mean(list(P.values())), np.mean([1 / V[s] for s in SPEEDS])
        base = D.values.mean() + Pbar * 1000 * inv_bar
        FAC = [(f"외기온 {TEMP_LABEL[temp]}", D.loc[temp].mean() - D.values.mean()),
               (f"속도대 {SPEED_LABEL[speed]}", (D.loc[temp, speed] - D.loc[temp].mean()) + Pbar * 1000 * (1 / V[speed] - inv_bar)),
               (f"냉난방 {level}", (P[level] - Pbar) * 1000 / V[speed]),
               (f"경사 {slope}", r["주행 소모율 일반(Wh/km)"] - D.loc[temp, speed])]
        top_ = max(FAC, key=lambda x: abs(x[1]))
        tot_ = sum(v for _, v in FAC)
        headline(st, f"{season} 기준 평균 {base:.0f} Wh/km 대비 예측은 <b>{tot_ / base * 100:+.0f}%</b>. "
                     f"가장 크게 기여한 요인은 <b>{top_[0]} ({top_[1] / base * 100:+.0f}%)</b>예요.")
        k = st.columns(6)
        card(k[0], f"{season} 기준 평균", f"{base:.0f}", "Wh/km")
        for col_, (nm, v) in zip(k[1:5], FAC):
            card(col_, nm, f"{v / base * 100:+.1f}%", f"{v:+.1f} Wh/km", UP if v > 0.05 else (DOWN if v < -0.05 else "#222"))
        card(k[5], "예측 소모율", f"{base + tot_:.0f}", f"Wh/km · 기준 대비 {tot_ / base * 100:+.1f}%", BLUE)
        # 요인별 기여 그래프: 기준 평균에서 출발해 요인마다 얼마나 올리고(주황) 내렸는지(초록)
        fac_s = sorted(FAC, key=lambda x: abs(x[1]), reverse=True) + [("합계 → 예측", tot_)]
        labs = [n for n, _ in fac_s]
        vals = [v / base * 100 for _, v in fac_s]
        cols_ = [UP if v > 0 else DOWN for v in vals[:-1]] + [BLUE]
        txt = [f"{v:+.1f}% ({w:+.0f} Wh/km)" for v, (_, w) in zip(vals, fac_s)]
        txt[-1] = f"{vals[-1]:+.1f}% → 예측 {base + tot_:.0f} Wh/km"
        f = go.Figure(go.Bar(y=labs, x=vals, orientation="h", marker_color=cols_, text=txt,
                             textposition="outside", cliponaxis=False,
                             hovertemplate="%{y}: 기준 대비 %{x:+.1f}%<extra></extra>"))
        f.add_vline(x=0, line=dict(color="#555", width=1))
        f.add_hline(y=len(labs) - 1.5, line=dict(color="#bbb", dash="dot"))
        lim = max(abs(v) for v in vals) * 1.8 + 3
        layout(f, 340, title=f"{season} 기준 평균 {base:.0f} Wh/km에서 각 요인이 소모율을 얼마나 바꾸나 (영향 큰 순)",
               xaxis_title="기준 평균 대비 (%)  ← 줄임 · 늘림 →", showlegend=False)
        f.update_xaxes(range=[-lim, lim])
        f.update_yaxes(autorange="reversed")
        st.plotly_chart(f, width="stretch")
        st.caption("기준 평균 = 같은 계절 평지의 외기온·속도대 평균 + 냉난방 세 단계 평균. 요인끼리 겹치므로 '원인'이 아니라 '기여한 요인'으로 읽어 주세요. 출발 5분은 제외.")

    # ---- 예측 신뢰도 (수치만) ----
    with TABS[3]:
        pf = T["성능"]
        m_ = pf[(pf["방법"] == PERF_MODEL) & (pf["계절"] == season)].iloc[0]
        b_ = pf[(pf["방법"] == PERF_BASE) & (pf["계절"] == season)].iloc[0]
        rk = T["위험"]
        rk_ = rk[(rk["계절"] == season) & (rk["방법"] == RISK_MODEL) & (rk["5분 이후 난방"] == level)].iloc[0]
        headline(st, f"처음 보는 트립에서 평균 <b>{m_['트립 MAPE']:.1f}%</b> 틀렸어요(계절 평균만 쓰면 {b_['트립 MAPE']:.1f}%). "
                     f"대신 실제보다 적게 예측한 트립이 <b>{b_['덜 예측한 트립%']:.0f}% → {m_['덜 예측한 트립%']:.0f}%</b>로 줄었어요.")
        k = st.columns(4)
        card(k[0], "트립 평균 오차율 (MAPE)", f"{m_['트립 MAPE']:.1f}%", f"계절 평균만 쓸 때 {b_['트립 MAPE']:.1f}%")
        card(k[1], "1분 구간 평균 오차 (MAE)", f"{m_['MAE']:.1f} Wh/km", f"계절 평균만 쓸 때 {b_['MAE']:.1f} ({(m_['MAE'] / b_['MAE'] - 1) * 100:+.0f}%)")
        card(k[2], "실제보다 적게 예측한 트립", f"{m_['덜 예측한 트립%']:.0f}%", f"계절 평균만 쓸 때 {b_['덜 예측한 트립%']:.0f}% · {season} {N_TRIPS[season]}트립 중")
        card(k[3], f"여유 {MARGIN}배로도 모자란 트립 (냉난방 {level})", f"{rk_['20% 여유로도 부족(트립)']:.0f}개",
             f"최대 부족 {rk_['최대 부족(%p)']:.1f}%p · {season} {N_TRIPS[season]}트립 중")

# ======================================================================
# 2페이지: 정상 범위 이탈 모니터링
# ======================================================================
elif S["page"] == 2:
    st.markdown("## 정상 범위 이탈 모니터링")
    st.info("고장 기록이 없는 데이터라 '이상'이라고 단정하지 않고 **정상 범위 이탈**로 표시해요. "
            "여름은 모델이 기준선보다 6%만 나아서 여름 이탈 표시는 **참고**용입니다.")
    mseason = st.radio("계절", ["겨울", "여름"], horizontal=True, key="m_season")
    tag = " (참고)" if mseason == "여름" else ""
    mg = T["관리도"][T["관리도"]["계절"] == mseason].reset_index(drop=True)
    seg = T["구간"][T["구간"]["계절"] == mseason]
    hi_e = seg[seg["에너지 판정"] == "많이 씀"]
    fast = seg[seg["SoC 판정"] == "빨리 줄어듦"]
    z = mg.iloc[0]
    out = mg[mg["판정"] != "정상"]

    _al = ", ".join(mg[mg["판정"] == "이상"]["트립"]) or "없음"
    _wa = ", ".join(mg[(mg["판정"] == "주의") & (mg["경계 근처"] != "예")]["트립"]) or "없음"
    _nb = ", ".join(mg[mg["경계 근처"] == "예"]["트립"]) or "없음"
    headline(st, f"{mseason} {len(mg)}트립 중 정상 범위 이탈 <b>{_al}</b>, 주의 <b>{_wa}</b>(경계 근처: {_nb}). "
                 f"1분 구간으로는 예측보다 많이 쓴 구간 <b>{len(hi_e)}개</b>, SoC가 빨리 줄어든 구간 <b>{len(fast)}개</b>예요{tag}.")
    k = st.columns(4)
    card(k[0], "트립 수", f"{len(mg)}개", f"1분 구간 {len(seg):,}개")
    card(k[1], "주의 (±2σ 밖)", f"{(mg['판정'] == '주의').sum()}개", ", ".join(mg[mg['판정'] == '주의']['트립']) or "-", JUDGE_COLOR["주의"])
    card(k[2], "이탈 (±3σ 밖)", f"{(mg['판정'] == '이상').sum()}개", ", ".join(mg[mg['판정'] == '이상']['트립']) or "-", JUDGE_COLOR["이상"])
    card(k[3], "판단 기준", f"σ = {z['시그마']:.1f}%", f"중심선 {z['중심선']:+.1f}% · 2σ {z['경고하']:.1f}~{z['경고상']:.1f}% · 3σ {z['LCL']:.1f}~{z['UCL']:.1f}%")

    # ---- 트립 관리도 (점을 누르면 아래에 1분 구간 설명) ----
    f = go.Figure()
    for y, nm, dsh in [(z["중심선"], "중심선", "solid"), (z["UCL"], "+3σ", "dash"), (z["LCL"], "−3σ", "dash"),
                       (z["경고상"], "+2σ", "dot"), (z["경고하"], "−2σ", "dot")]:
        f.add_hline(y=y, line=dict(color="#c0392b" if "3" in nm else ("#e0a100" if "2" in nm else "#888"), dash=dsh),
                    annotation_text=nm, annotation_position="right")
    f.add_trace(go.Scatter(x=mg["트립"], y=mg["차이(%)"], mode="lines", line=dict(color="#ccc"), hoverinfo="skip", showlegend=False))
    for j in ["정상", "주의", "이상"]:
        s_ = mg[(mg["판정"] == j) & (mg["경계 근처"] != "예")]
        f.add_trace(go.Scatter(x=s_["트립"], y=s_["차이(%)"], mode="markers", name="이탈" if j == "이상" else j,
                               marker=dict(size=11, color=JUDGE_COLOR[j]), customdata=s_[["실제(Wh/km)", "예측(Wh/km)"]],
                               hovertemplate="%{x}<br>차이 %{y:+.1f}%<br>실제 %{customdata[0]:.0f} · 예측 %{customdata[1]:.0f} Wh/km<br>(눌러서 1분 구간 보기)<extra></extra>"))
    nb = mg[mg["경계 근처"] == "예"]
    if len(nb):
        f.add_trace(go.Scatter(x=nb["트립"], y=nb["차이(%)"], mode="markers+text", name="경계 근처 (±0.5%p)",
                               marker=dict(size=12, color="white", line=dict(color=GREY, width=2)),
                               text=[f"{t} 경계 근처" for t in nb["트립"]], textposition="top center", textfont=dict(size=10, color=GREY)))
    layout(f, 380, title=f"{mseason} 트립별 (실제 − 예측) ÷ 예측 관리도 (n = {len(mg)}트립) · 점을 누르면 아래에 1분 구간 설명",
           yaxis_title="예측 대비 차이 (%)")
    f.update_xaxes(tickangle=-60, tickfont=dict(size=9))
    ev = st.plotly_chart(f, width="stretch", on_select="rerun", selection_mode="points", key=f"cc_{mseason}")
    pts = ev.selection.points if ev and ev.selection else []
    trips = mg["트립"].tolist()
    tkey = f"trip_{mseason}"
    if pts and pts[0].get("x") in trips and S.get(f"last_{tkey}") != pts[0]["x"]:
        S[tkey] = S[f"last_{tkey}"] = pts[0]["x"]          # 새로 누른 점 → 아래 트립 선택을 바꿈
    if tkey not in S:   # 처음엔 이탈 → 주의 → 차이가 가장 큰 트립
        S[tkey] = (out.assign(_o=out["판정"].map({"이상": 0, "주의": 1})).sort_values("_o")["트립"].iloc[0] if len(out)
                   else mg.loc[mg["차이(%)"].abs().idxmax(), "트립"])
    trip = st.selectbox("1분 구간을 볼 트립 (그래프 점을 눌러도 바뀜)", trips, key=tkey)

    # ---- 선택한 트립의 1분 구간 설명 ----
    tr = mg[mg["트립"] == trip].iloc[0]
    ts = seg[seg["트립"] == trip].sort_values("구간번호")
    n_hi, n_fast = (ts["에너지 판정"] == "많이 씀").sum(), (ts["SoC 판정"] == "빨리 줄어듦").sum()
    worst = ts.loc[ts["에너지 오차(Wh)"].idxmax()] if len(ts) else None
    headline(st, f"<b>{trip}</b> ({tr['판정'].replace('이상', '이탈')}) · {tr['거리(km)']:.1f} km · {tr['시간(분)']:.0f}분 · 외기온 {tr['외기온(°C)']:.1f}°C · "
                 f"실제 <b>{tr['실제(Wh/km)']:.0f}</b> vs 예측 {tr['예측(Wh/km)']:.0f} Wh/km (<b>{tr['차이(%)']:+.0f}%</b>). "
                 f"1분 구간 {len(ts)}개 중 많이 쓴 구간 <b>{n_hi}개</b>, SoC 빨리 줄어든 구간 <b>{n_fast}개</b>"
                 + (f". 예측보다 가장 많이 쓴 구간은 {int(worst['구간번호'])}분째(+{worst['에너지 오차(Wh)']:.0f} Wh, "
                    f"{worst['평균 속도(km/h)']:.0f} km/h · 냉난방 {worst['냉난방 전력(kW)']:.1f} kW · 경사 {worst['경사 단계']})" if worst is not None else "")
                 + ".")
    if len(ts):
        fs = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.6, 0.4],
                           subplot_titles=("1분 구간 에너지: 실제(막대) vs 예측(선)", "그 구간의 속도와 냉난방 전력"),
                           specs=[[{}], [{"secondary_y": True}]])
        colr = ts["에너지 판정"].map({"정상": "#9fbbe0", "적게 씀": DOWN, "많이 씀": "#c0392b"})
        hov = (ts["외기온 단계"].map(TEMP_LABEL) + " · " + ts["속도대"].map(SPEED_LABEL) + " · " + ts["경사 단계"] + " · 냉난방 "
               + ts["냉난방 단계"].str.split(" ").str[0] + "<br>에너지 판정: " + ts["에너지 판정"] + " · SoC 판정: " + ts["SoC 판정"].fillna("-")
               + "<br>SoC 감소 " + ts["SoC 감소(%p)"].round(2).astype(str) + "%p (에너지로 본 값 " + ts["에너지 기준 SoC 감소(%p)"].round(2).astype(str) + ")")
        fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["실제 에너지(Wh)"], marker_color=colr, name="실제 에너지", customdata=hov,
                            hovertemplate="%{x}분째 실제 %{y:.0f} Wh<br>%{customdata}<extra></extra>"), row=1, col=1)
        fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["예측 에너지(Wh)"], mode="lines+markers", line=dict(color=UP, width=2),
                                marker=dict(size=5), name="예측 에너지", hovertemplate="%{x}분째 예측 %{y:.0f} Wh<extra></extra>"), row=1, col=1)
        fz = ts[ts["SoC 판정"] == "빨리 줄어듦"]
        if len(fz):
            fs.add_trace(go.Scatter(x=fz["구간번호"], y=fz["실제 에너지(Wh)"] * 1.08 + 5, mode="markers", name="SoC 빨리 줄어듦",
                                    marker=dict(symbol="triangle-down", size=12, color="#6a1b9a"),
                                    hovertemplate="%{x}분째 SoC가 에너지보다 빨리 줄어듦<extra></extra>"), row=1, col=1)
        fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["평균 속도(km/h)"], mode="lines", line=dict(color="#555", width=2), name="평균 속도 (km/h)",
                                hovertemplate="%{x}분째 %{y:.0f} km/h<extra></extra>"), row=2, col=1)
        fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["냉난방 전력(kW)"], marker_color="#e8b27a", opacity=.7, name="냉난방 전력 (kW)",
                            hovertemplate="%{x}분째 냉난방 %{y:.2f} kW<extra></extra>"), row=2, col=1, secondary_y=True)
        layout(fs, 520)
        fs.update_layout(margin=dict(t=50), legend=dict(orientation="h", y=-0.12))
        fs.update_xaxes(title_text="출발 후 경과 시간 (분, 1분 구간 번호)", row=2, col=1)
        fs.update_yaxes(title_text="에너지 (Wh)", row=1, col=1)
        fs.update_yaxes(title_text="속도 (km/h)", row=2, col=1)
        fs.update_yaxes(title_text="냉난방 (kW)", row=2, col=1, secondary_y=True, showgrid=False)
        st.plotly_chart(fs, width="stretch", key=f"seg_{trip}")
        st.caption("막대 색: 빨강 = 예측보다 많이 씀, 초록 = 적게 씀, 파랑 = 정상. ▼ = 쓴 에너지보다 SoC가 빨리 줄어든 구간. 막대에 마우스를 올리면 그 1분의 조건이 보여요.")
    else:
        st.caption("이 트립은 1분 구간 자료가 없어요.")

    # ---- 구간 목록 (그래프 없이 표) ----
    show_cols = ["트립", "구간번호", "외기온 단계", "속도대", "경사 단계", "냉난방 단계", "출발 후 5분 이내", "평균 속도(km/h)",
                 "실제 에너지(Wh)", "예측 에너지(Wh)", "에너지 오차(Wh)", "SoC 감소(%p)", "에너지 기준 SoC 감소(%p)", "SoC 초과 감소(%p)"]

    def top_share(d, col, label=None):   # 이탈 구간에서 가장 많은 조건과 비율
        v = d[col].value_counts(normalize=True)
        return f"{(label or {}).get(v.index[0], v.index[0])} {v.iloc[0] * 100:.0f}%" if len(v) else "-"

    t1, t2 = st.tabs([f"예측보다 많이 쓴 구간 ({len(hi_e)})", f"SoC 빨리 줄어든 구간 ({len(fast)})"])
    with t1:
        headline(st, f"예측보다 에너지를 많이 쓴 1분 구간 <b>{len(hi_e)}개</b>({hi_e['트립'].nunique()}트립){tag}. "
                     f"가장 많이 겹친 조건: 속도 <b>{top_share(hi_e, '속도대', SPEED_LABEL)}</b>, 냉난방 <b>{top_share(hi_e, '냉난방 단계')}</b>.")
        st.dataframe(hi_e[show_cols].sort_values("에너지 오차(Wh)", ascending=False).round(2), hide_index=True, width="stretch", height=260)
        st.caption("판단 기준: 에너지 오차(실제 − 예측)가 같은 계절×속도대 구간들의 평균 ± 2σ 밖. 예측은 트립 하나씩 빼고 학습한 최종 모델 값.")
    with t2:
        if len(fast):
            headline(st, f"쓴 에너지에 비해 SoC가 빨리 줄어든 1분 구간 <b>{len(fast)}개</b>({fast['트립'].nunique()}트립){tag}. "
                         f"평균 {fast['SoC 초과 감소(%p)'].mean():.2f}%p 더 줄었고, 속도 <b>{top_share(fast, '속도대', SPEED_LABEL)}</b>.")
            st.dataframe(fast[show_cols].sort_values("SoC 초과 감소(%p)", ascending=False).round(2), hide_index=True, width="stretch", height=260)
        else:
            headline(st, f"{mseason}에는 쓴 에너지에 비해 SoC가 빨리 줄어든 구간이 없어요{tag}.")
        st.caption(f"판단 기준: SoC 초과 감소(실제 SoC 감소 − 에너지 ÷ {WH:.0f})가 중앙값 ± 3×로버스트 σ 밖. 끝 SoC가 없는 구간은 판단 불가로 뺌.")

# ======================================================================
# 3페이지: 전체 분석 (실제 데이터)
# ======================================================================
else:
    SC = {"여름": "#d9822b", "겨울": "#3b6fb6"}
    seasons = ["여름", "겨울"]
    MIN_TRIPS = 5
    st.markdown("## 전체 분석 (실제 데이터)")
    seg = T["구간"].copy()
    st.caption(f"모델 예측이 아니라 실제 주행 기록이에요. 10_구간_예측이탈_SoC.csv의 1분 구간 {len(seg):,}개 · {seg['트립'].nunique()}트립 "
               "(학습에 쓴 트립과 같음. 난방 기록 오류 A03·A05·A06·A13은 빠져 있음).")
    seg["시간h"] = np.where(seg["평균 속도(km/h)"] > 0.5, seg["이동 거리(km)"] / seg["평균 속도(km/h)"], 1 / 60)
    seg["냉난방Wh"] = seg["냉난방 전력(kW)"] * 1000 * seg["시간h"]
    sv = seg.dropna(subset=["SoC 감소(%p)"])
    tp = seg.groupby("트립").agg(계절=("계절", "first"), 외기온=("외기온(°C)", "first"), E=("실제 에너지(Wh)", "sum"),
                                 D=("이동 거리(km)", "sum"), H=("냉난방Wh", "sum"), 냉난방=("냉난방 전력(kW)", "mean"),
                                 속도=("평균 속도(km/h)", "mean"), 구간=("구간번호", "size")).reset_index()
    tp["소모율"] = tp["E"] / tp["D"]
    soc_ = sv.groupby("트립").agg(S=("SoC 감소(%p)", "sum"), Ds=("이동 거리(km)", "sum"))
    tp = tp.merge((soc_["S"] / soc_["Ds"]).rename("SoC_km"), left_on="트립", right_index=True, how="left")
    TABS = st.tabs(["계절 요약", "냉난방", "소모율 높은 조건 순위", "영향 요인 (관측)"])

    with TABS[0]:
        rows = []
        for s_ in seasons:
            t = tp[tp["계절"] == s_]
            rows.append({"계절": s_, "트립 수(n)": len(t), "1분 구간 수": int(t["구간"].sum()), "총 거리(km)": round(t["D"].sum(), 0),
                         "평균 외기온(°C)": round(t["외기온"].mean(), 1),
                         "전력 소모율 중앙값(Wh/km)": round(t["소모율"].median(), 0),
                         "SoC 소모 중앙값(%p/km)": round(t["SoC_km"].median(), 2),
                         "평균 냉난방 전력(kW)": round(t["냉난방"].mean(), 2), "평균 속도(km/h)": round(t["속도"].mean(), 1)})
        tb = pd.DataFrame(rows)
        w, s = tb.set_index("계절").loc["겨울"], tb.set_index("계절").loc["여름"]
        headline(st, f"겨울은 여름보다 km당 전력을 <b>{(w['전력 소모율 중앙값(Wh/km)'] / s['전력 소모율 중앙값(Wh/km)'] - 1) * 100:+.0f}%</b>, "
                    f"km당 SoC를 <b>{(w['SoC 소모 중앙값(%p/km)'] / s['SoC 소모 중앙값(%p/km)'] - 1) * 100:+.0f}%</b> 더 썼어요. "
                    f"냉난방 전력은 평균 {s['평균 냉난방 전력(kW)']:.2f} kW → {w['평균 냉난방 전력(kW)']:.2f} kW예요.")
        b1 = st.container()
        for col, ycol, ttl, unit in [(b1, "소모율", "트립별 전력 소모율", "Wh/km")]:
            fb = go.Figure()
            for s_ in seasons:
                t = tp[(tp["계절"] == s_) & tp[ycol].notna()]
                fb.add_trace(go.Box(y=t[ycol], name=f"{s_} (n={len(t)}트립)", marker_color=SC[s_], boxpoints="all", jitter=0.4,
                                    pointpos=0, text=t["트립"], hovertemplate="%{text}: %{y:.2f} " + unit + "<extra></extra>"))
            layout(fb, 320, title=f"{ttl} ({unit})", yaxis_title=unit, showlegend=False)
            col.plotly_chart(fb, width="stretch")

    with TABS[1]:
        H, M = st.container(), st.container()
        # 냉난방이 주행거리에 주는 영향
        tp["냉난방소모율"] = tp["H"] / tp["D"]
        tp["비중"] = tp["H"] / tp["E"] * 100
        tp["거리"] = WH * 100 / tp["소모율"]
        tp["거리_끔"] = WH * 100 / (tp["소모율"] - tp["냉난방소모율"])
        tp["늘어남"] = (tp["거리_끔"] / tp["거리"] - 1) * 100
        t5 = pd.DataFrame([{"계절": s_, "트립 수(n)": int((tp["계절"] == s_).sum()),
                            "냉난방 소모(Wh/km)": round(tp[tp["계절"] == s_]["냉난방소모율"].median(), 1),
                            "전체 소모 중 냉난방 비중(%)": round(tp[tp["계절"] == s_]["비중"].median(), 1),
                            "완충 주행거리 실제(km)": round(tp[tp["계절"] == s_]["거리"].median(), 0),
                            "냉난방 0일 때(km)": round(tp[tp["계절"] == s_]["거리_끔"].median(), 0),
                            "늘어나는 비율(%)": round(tp[tp["계절"] == s_]["늘어남"].median(), 1)} for s_ in seasons])
        c1, c2 = M.columns([3, 2])
        with c1:
            fr5 = go.Figure()
            fr5.add_trace(go.Bar(x=t5["계절"], y=t5["완충 주행거리 실제(km)"], name="실제 (냉난방 포함)", marker_color=[SC[x] for x in t5["계절"]],
                                 text=[f"{v:.0f} km" for v in t5["완충 주행거리 실제(km)"]], textposition="inside"))
            fr5.add_trace(go.Bar(x=t5["계절"], y=t5["냉난방 0일 때(km)"] - t5["완충 주행거리 실제(km)"], name="냉난방이 쓴 만큼", marker_color="#cfd6e0",
                                 text=[f"+{v:.0f} km (+{p_:.0f}%)" for v, p_ in zip(t5["냉난방 0일 때(km)"] - t5["완충 주행거리 실제(km)"], t5["늘어나는 비율(%)"])],
                                 textposition="outside"))
            layout(fr5, 340, barmode="stack", title="냉난방이 완충 주행거리에 주는 영향", yaxis_title="100% 충전으로 갈 수 있는 거리 (km)")
            st.plotly_chart(fr5, width="stretch")
        with c2:
            st.dataframe(t5.set_index("계절").T, width="stretch")
            w5, s5 = t5.set_index("계절").loc["겨울"], t5.set_index("계절").loc["여름"]
            headline(H, f"냉난방은 여름에 전체 소모의 약 <b>{s5['전체 소모 중 냉난방 비중(%)']:.0f}%</b>, 겨울에 약 <b>{w5['전체 소모 중 냉난방 비중(%)']:.0f}%</b>를 차지했어요. "
                        f"냉난방 전력만큼을 빼면 완충 주행거리가 여름 <b>{s5['늘어나는 비율(%)']:.0f}%</b>, 겨울 <b>{w5['늘어나는 비율(%)']:.0f}%</b> 늘어나는 셈이에요. "
                        "겨울에는 같은 거리라도 충전 여유를 더 두는 게 좋아요.")

    # ---- 3) 소모율이 높은 조건 순위 ----
    with TABS[2]:
        mseason = st.radio("계절", ["겨울", "여름"], horizontal=True, key="a_season_rank")
        cb = T["조합평균"]
        cb = cb[(cb["계절"] == mseason) & (cb["자료 부족"] == "아니오")].sort_values("실제 평균 소모율(Wh/km)", ascending=False)
        allr = T["조건평균"]
        allr = allr[(allr["계절"] == mseason) & (allr["조건 종류"] == "전체")].iloc[0]
        H, M, X = st.container(), st.container(), None
        _t = cb.iloc[0]
        headline(H, f"소모율이 가장 높은 조합은 <b>{TEMP_LABEL[_t['외기온 단계']]} · {SPEED_LABEL[_t['속도대']]} · {_t['경사 단계']} · 냉난방 {_t['냉난방'].split(' ')[0]}</b>로 "
                    f"<b>{_t['실제 평균 소모율(Wh/km)']:.0f} Wh/km</b>({mseason} 전체 {allr['실제 평균 소모율(Wh/km)']:.0f} 대비 {(_t['실제 평균 소모율(Wh/km)'] / allr['실제 평균 소모율(Wh/km)'] - 1) * 100:+.0f}%, n={int(_t['1분 구간수'])}구간·{int(_t['트립수'])}트립).")
        with M:
            lab = [md(f"{TEMP_LABEL[t_]} · {SPEED_LABEL[s_]} · {g_} · 냉난방 {h_.split(' ')[0]}")
                   for t_, s_, g_, h_ in cb[["외기온 단계", "속도대", "경사 단계", "냉난방"]].values]
            f = go.Figure(go.Bar(y=lab, x=cb["실제 평균 소모율(Wh/km)"], orientation="h", marker_color=UP,
                                 text=[f"{v:.0f} (n={int(s)}구간·{int(t)}트립)" for v, s, t in cb[["실제 평균 소모율(Wh/km)", "1분 구간수", "트립수"]].values],
                                 textposition="outside", cliponaxis=False))
            f.add_vline(x=allr["실제 평균 소모율(Wh/km)"], line=dict(color="#555", dash="dot"), annotation_text=f"{mseason} 전체 {allr['실제 평균 소모율(Wh/km)']:.0f}", annotation_position="bottom right")
            f.update_xaxes(range=[0, cb["실제 평균 소모율(Wh/km)"].max() * 1.45])
            layout(f, 120 + 32 * len(cb), title=f"{mseason} 조건 조합별 실제 소모율 (30구간·5트립 이상 조합만, {len(cb)}개)", xaxis_title="Wh/km")
            f.update_yaxes(autorange="reversed")
            st.plotly_chart(f, width="stretch")


    # ---- 4) 요인 (관측 기준) ----
    with TABS[3]:
        mseason = st.radio("계절", ["겨울", "여름"], horizontal=True, key="a_season_fac")
        allr = T["조건평균"][(T["조건평균"]["계절"] == mseason) & (T["조건평균"]["조건 종류"] == "전체")].iloc[0]
        fc = T["조건평균"]
        fc = fc[(fc["계절"] == mseason) & (fc["조건 종류"] != "전체")].copy()
        fc["전체 대비(%)"] = (fc["실제 평균 소모율(Wh/km)"] / allr["실제 평균 소모율(Wh/km)"] - 1) * 100
        span = fc.groupby("조건 종류")["실제 평균 소모율(Wh/km)"].agg(lambda s: s.max() - s.min()).sort_values(ascending=False)
        H, M, X = st.container(), st.container(), None
        headline(H, f"{mseason}에 단계 간 소모율 차이가 가장 큰 요인은 <b>{span.index[0]} ({span.iloc[0]:.0f} Wh/km, 전체 평균의 {span.iloc[0] / allr['실제 평균 소모율(Wh/km)'] * 100:.0f}%)</b>, "
                    f"다음은 {span.index[1]} ({span.iloc[1]:.0f} Wh/km)예요.")
        with M:
            fc["표시"] = fc["조건 종류"] + " " + fc["조건 값"]
            fc["순서"] = fc["조건 종류"].map({k_: i for i, k_ in enumerate(span.index)})
            fc = fc.sort_values(["순서", "실제 평균 소모율(Wh/km)"])
            f = go.Figure(go.Bar(y=fc["표시"].map(md), x=fc["전체 대비(%)"], orientation="h",
                                 marker_color=[UP if v > 0 else DOWN for v in fc["전체 대비(%)"]],
                                 text=[f"{v:+.0f}% (n={int(s)}구간·{int(t)}트립)" for v, s, t in fc[["전체 대비(%)", "1분 구간수", "트립수"]].values],
                                 textposition="outside", cliponaxis=False))
            f.update_xaxes(range=[fc["전체 대비(%)"].min() * 2.2 - 25, fc["전체 대비(%)"].max() * 1.7 + 5])
            layout(f, 520, title=f"{mseason} 전체 평균 {allr['실제 평균 소모율(Wh/km)']:.0f} Wh/km 대비 조건별 실제 소모율 (%)", xaxis_title="전체 대비 (%)")
            f.update_yaxes(autorange="reversed")
            st.plotly_chart(f, width="stretch")
