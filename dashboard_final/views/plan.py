# 2페이지 맨 앞: 다음 시험 추천 (시험 담당자가 "다음에 무엇을 시험할지" 정하는 장치)
# 새 모델 없음. 10_구간 파일(8단계 모델의 트립 단위 교차검증 예측)과 11_8단계 예측표만으로 계산함
#   ① 채울 조건: 두 조건을 겹친 칸의 자료가 30구간·5트립(높은 신뢰 기준) 미만
#   ② 다시 확인할 조건: 자료는 10구간·3트립(보통 신뢰 기준) 이상인데, 과거 구간에서 예측이 실제와 20% 넘게 어긋남
#      (20% = 모델 성공 기준 3 "칸별 예측과 실제 평균의 차이 20% 이내"와 같은 값)
#   ③ 더 잘게 나눌 조건: 냉난방이 소비의 20% 이상을 차지하는 칸 (냉난방 설정을 나눠 시험할 가치가 큰 곳)
import itertools

import pandas as pd
import streamlit as st

from common import HEAT, LEVEL_FULL, S, SPEED_LABEL, SPEED_WORD, T, TEMP_LABEL, md, seg_all

N_HI, T_HI = 30, 5        # 높은 신뢰: 30구간·5트립
N_MID, T_MID = 10, 3      # 보통 신뢰: 10구간·3트립
BIAS_LIM = 20.0           # 예측과 실제 차이 20% 초과 → 다시 확인
SHARE_LIM = 20.0          # 냉난방 몫 20% 이상 → 잘게 나눠 시험
TOP = 4                   # 칸마다 보여 줄 개수
FAC = ["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]


def _name(season, col, v):
    if col == "외기온 단계":
        return f"기온 {TEMP_LABEL[v]}"
    if col == "속도대":
        return f"{SPEED_WORD[v]}({SPEED_LABEL[v]})"
    if col == "경사 단계":
        return v
    return f"{HEAT[season]} {v.split(' ')[0]}"


def _bias(g):   # (예측 − 실제) ÷ 실제, 에너지 합 기준 (%)
    return (g["예측 에너지(Wh)"].sum() - g["실제 에너지(Wh)"].sum()) / g["실제 에너지(Wh)"].sum() * 100


@st.cache_data
def plan(season):
    g = seg_all[seg_all["계절"] == season].copy()
    g["출발"] = g["출발 후 5분 이내"].astype(str).str.lower().eq("true")
    # ① 채울 조건: 두 조건 겹친 칸
    fill = []
    for a, b in itertools.combinations(FAC, 2):
        for (x, y), h in g.groupby([a, b]):
            n, t = len(h), h["트립"].nunique()
            if n < N_HI or t < T_HI:
                fill.append(dict(조건=f"{_name(season, a, x)} + {_name(season, b, y)}", n=n, t=t,
                                 부족=max(N_HI - n, 0) / N_HI + max(T_HI - t, 0) / T_HI))
    fill = pd.DataFrame(fill).sort_values(["부족", "t", "n"], ascending=[False, True, True])
    full = T["8단계"][T["8단계"]["계절"] == season]
    n0 = int((full["학습 구간수"] == 0).sum())
    nlow = int(((full["학습 구간수"] < N_HI) | (full["학습 트립수"] < T_HI)).sum())
    # ② 다시 확인할 조건: 네 조건이 모두 같은 칸 (대시보드 필터 한 조합)
    chk = []
    for key, h in g.groupby(FAC):
        n, t = len(h), h["트립"].nunique()
        if n >= N_MID and t >= T_MID:
            bi = _bias(h)
            if abs(bi) > BIAS_LIM:
                chk.append(dict(key=key, 조건=" + ".join(_name(season, c_, v_) for c_, v_ in zip(FAC, key)),
                                n=n, t=t, bias=bi, real=h["실제 에너지(Wh)"].sum() / h["이동 거리(km)"].sum()))
    chk = pd.DataFrame(chk, columns=["key", "조건", "n", "t", "bias", "real"])
    chk = chk.reindex(chk["bias"].abs().sort_values(ascending=False).index)
    # ③ 더 잘게 나눌 조건: 출발 구분 × 속도대별 냉난방 몫 (1분 구간이라 냉난방 Wh = kW × 1000 ÷ 60)
    g["냉난방Wh"] = g["냉난방 전력(kW)"] * 1000 / 60
    sp = []
    for (st_, v), h in g.groupby(["출발", "속도대"]):
        n, t = len(h), h["트립"].nunique()
        share = round(h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, 1)   # 화면 표시(소수 1자리)와 같은 값으로 비교
        if n >= N_MID and t >= T_MID:
            sp.append(dict(조건=("출발 후 5분" if st_ else "출발 5분 이후") + f" · {_name(season, '속도대', v)}",
                           n=n, t=t, share=share, kw=h["냉난방 전력(kW)"].mean(), start=st_))
    sp = pd.DataFrame(sp, columns=["조건", "n", "t", "share", "kw", "start"]).sort_values("share", ascending=False)
    best = sp.iloc[0] if len(sp) else None          # 기준을 못 넘어도 가장 큰 칸은 알려 줌
    sp = sp[sp["share"] >= SHARE_LIM]
    # 출발 후 1~5분 분별 냉난방 몫 (출발 직후를 1분 단위로 나눌 근거)
    mins = g[g["구간번호"] <= 6].groupby("구간번호").apply(
        lambda h: h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, include_groups=False)
    return fill, n0, nlow, len(full), chk, sp, mins, best


def _pick(season, key):   # ②의 조합을 아래 예측 조건에 넣음
    t_, sp_, sl_, lv_ = key
    lv = lv_.split(" ")[0]
    S[f"temp_{season}"], S["speed"], S["slope"], S[f"lv_{season}_{t_}"] = t_, sp_, sl_, lv


def _item(title, why, n, t):
    return (f"<div class='tp'><div class='tpt'>{md(title)}</div><div class='tpw'>{md(why)}</div>"
            f"<div class='tpn'>현재 {n}구간 · {t}트립</div></div>")


def render(season):
    fill, n0, nlow, nall, chk, sp, mins, best = plan(season)
    with st.container(border=True, key="planbox"):
        st.markdown("<div class='bt'><span>다음 시험 추천</span>"
                    f"<span class='btr'>{season} 기록 기준 · 1분 구간 · 예측은 트립 단위 교차검증 값</span></div>",
                    unsafe_allow_html=True)
        A, B, C = st.columns(3, gap="medium")
        with A:
            st.markdown("<div class='tph' style='border-color:#4a6896'>① 채울 조건 <small>자료 부족</small></div>"
                        f"<div class='tpe'>목표: 칸마다 {N_HI}구간·{T_HI}트립 이상 모은 뒤 예측 오차를 다시 평가</div>"
                        + "".join(_item(r.조건, "자료가 적어 예측을 믿기 어려움 → 이 조합이 나오는 경로로 시험",
                                        r.n, r.t) for r in fill.head(TOP).itertuples())
                        + f"<div class='foot'>필터 한 조합(기온·속도·경사·냉난방) 기준으로는 {nall}개 중 {nlow}개가 "
                          f"{N_HI}구간·{T_HI}트립 미만, {n0}개는 자료 없음</div>", unsafe_allow_html=True)
        with B:
            st.markdown("<div class='tph' style='border-color:#d23c3c'>② 다시 확인할 조건 <small>예측 어긋남</small></div>"
                        f"<div class='tpe'>목표: 같은 조건으로 다시 달려 예측과 실제 차이가 {BIAS_LIM:.0f}% 이내인지 평가</div>",
                        unsafe_allow_html=True)
            if chk.empty:
                st.markdown(f"<div class='tpw'>자료가 {N_MID}구간·{T_MID}트립 이상인 칸 중 {BIAS_LIM:.0f}% 넘게 어긋난 칸이 없어요.</div>",
                            unsafe_allow_html=True)
            for i, r in enumerate(chk.head(TOP).itertuples()):
                word = "적게" if r.bias < 0 else "많게"
                x, y = st.columns([5, 1.3], vertical_alignment="center")
                x.markdown(_item(r.조건, f"실제 {r.real:.0f} Wh/km인데 예측이 {abs(r.bias):.0f}% {word} 나옴",
                                 r.n, r.t), unsafe_allow_html=True)
                y.button("보기", key=f"tpk_{season}_{i}", on_click=_pick, args=(season, r.key),
                         help="이 조건을 아래 예측 칸에 넣어요")
        with C:
            first = "".join(f"{int(k)}분 {v:.0f}% · " for k, v in mins.loc[1:5].items())[:-3]
            st.markdown("<div class='tph' style='border-color:#e0a100'>③ 더 잘게 나눌 조건 <small>냉난방 몫 큼</small></div>"
                        f"<div class='tpe'>목표: 냉난방 설정(단계·목표 온도)을 나눠 같은 조건으로 시험해 냉난방 몫 비교</div>"
                        + "".join(_item(r.조건, f"냉난방이 소비의 {r.share:.0f}% (평균 {r.kw:.1f} kW)"
                                        + (" → 출발 직후를 1분 단위로 나눠 시험" if r.start else " → 냉난방 단계별로 나눠 시험"),
                                        r.n, r.t) for r in sp.head(TOP).itertuples())
                        + ("" if len(sp) or best is None else
                           f"<div class='tpw' style='margin-top:6px'>냉난방이 소비의 {SHARE_LIM:.0f}% 이상인 칸이 없어 우선순위가 낮아요. "
                           f"가장 큰 칸은 {best['조건']}({best['share']:.1f}%, {best['n']}구간·{best['t']}트립)이에요.</div>")
                        + f"<div class='foot'>출발 후 분별 냉난방 몫: {first}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='foot'>기준: 자료 충분 = {N_HI}구간·{T_HI}트립 이상(문서 3의 높은 신뢰 기준) · "
                    f"다시 확인 = 자료 {N_MID}구간·{T_MID}트립 이상인데 |예측 − 실제| ÷ 실제 > {BIAS_LIM:.0f}% (모델 성공 기준 3과 같은 값) · "
                    f"잘게 나눌 조건 = 냉난방 에너지 ÷ 전체 에너지 ≥ {SHARE_LIM:.0f}%. ②의 '보기'를 누르면 아래 예측 칸에 그 조건이 들어가요.</div>",
                    unsafe_allow_html=True)
