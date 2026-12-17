# 4 다음 시험 계획: 1~3페이지 결과를 근거로 "다음에 어떤 조건을 시험할지" 정하는 페이지
# 새 모델 없음. 3페이지와 같은 파일을 씀
#   10_구간_예측이탈_SoC.csv: 1분 구간마다 실제 에너지, 8단계 모델 예측 에너지(그 트립을 빼고 학습한 교차검증 값), 냉난방 전력
#   9_관리도_트립별.csv: 3페이지 관리도의 트립별 판정(정상/주의/이상)
# 네 가지 추천
#   ① 자료가 부족한 조건: 두 조건을 겹친 칸이 30구간·5트립(높은 신뢰 기준) 미만
#   ② 예측이 잘 안 맞는 조건: 자료는 10구간·3트립 이상인데, 같은 조건 구간을 모아 보니 예측과 실제가 20% 넘게 다름
#      (20% = 모델 성공 기준 3 "칸별 예측과 실제 평균의 차이 20% 이내"와 같은 값)
#   ③ 냉난방 설정을 나눠 볼 조건: 냉난방 에너지 ÷ 전체 에너지 ≥ 20%
#   ④ 3페이지에서 벗어난 트립: 관리도 판정이 주의(±2σ)·이상(±3σ)인 트립의 조건으로 다시 시험
import itertools

import pandas as pd
import streamlit as st

from common import HEAT, S, SPEED_LABEL, SPEED_WORD, T, TEMP_LABEL, flow_header, md, pick, seg_all, short

N_HI, T_HI = 30, 5        # 높은 신뢰: 30구간·5트립
N_MID, T_MID = 10, 3      # 보통 신뢰: 10구간·3트립
BIAS_LIM = 20.0           # 예측과 실제 차이 20% 초과 → 다시 시험
SHARE_LIM = 20.0          # 냉난방 몫 20% 이상 → 냉난방 설정을 나눠 시험
TOP = 4
FAC = ["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]


def _name(season, col, v):
    if col == "외기온 단계":
        return f"기온 {TEMP_LABEL[v]}"
    if col == "속도대":
        return f"{SPEED_WORD[v]}({SPEED_LABEL[v]})"
    if col == "경사 단계":
        return v
    return f"{HEAT[season]} {v.split(' ')[0]}"


@st.cache_data
def plan(season):
    g = seg_all[seg_all["계절"] == season].copy()
    g["출발"] = g["출발 후 5분 이내"].astype(str).str.lower().eq("true")
    # ① 두 조건 겹친 칸의 자료 수
    fill = []
    for a, b in itertools.combinations(FAC, 2):
        for (x, y), h in g.groupby([a, b]):
            n, t = len(h), h["트립"].nunique()
            if n < N_HI or t < T_HI:
                fill.append(dict(조건=f"{_name(season, a, x)} + {_name(season, b, y)}", parts=[_name(season, a, x), _name(season, b, y)], n=n, t=t,
                                 부족=max(N_HI - n, 0) / N_HI + max(T_HI - t, 0) / T_HI))
    fill = pd.DataFrame(fill, columns=["조건", "parts", "n", "t", "부족"]).sort_values(["부족", "t", "n"], ascending=[False, True, True])
    full = T["8단계"][T["8단계"]["계절"] == season]
    n0 = int((full["학습 구간수"] == 0).sum())
    nlow = int(((full["학습 구간수"] < N_HI) | (full["학습 트립수"] < T_HI)).sum())
    # ② 필터 한 조합(네 조건이 모두 같은 1분 구간)을 모아 실제 vs 예측 비교
    chk = []
    for key, h in g.groupby(FAC):
        n, t = len(h), h["트립"].nunique()
        if n >= N_MID and t >= T_MID:
            km = h["이동 거리(km)"].sum()
            real, pred = h["실제 에너지(Wh)"].sum() / km, h["예측 에너지(Wh)"].sum() / km
            bi = (pred - real) / real * 100
            if abs(bi) > BIAS_LIM:
                chk.append(dict(key=key, 조건=" + ".join(_name(season, c_, v_) for c_, v_ in zip(FAC, key)), parts=[_name(season, c_, v_) for c_, v_ in zip(FAC, key)],
                                n=n, t=t, bias=bi, real=real, pred=pred))
    chk = pd.DataFrame(chk, columns=["key", "조건", "parts", "n", "t", "bias", "real", "pred"])
    chk = chk.reindex(chk["bias"].abs().sort_values(ascending=False).index)
    # ③ 냉난방 몫 (1분 구간이라 냉난방 Wh = kW × 1000 ÷ 60)
    g["냉난방Wh"] = g["냉난방 전력(kW)"] * 1000 / 60
    sp = []
    for (st_, v), h in g.groupby(["출발", "속도대"]):
        n, t = len(h), h["트립"].nunique()
        if n >= N_MID and t >= T_MID:
            sp.append(dict(조건=("출발 후 5분" if st_ else "출발 5분 이후") + f" · {_name(season, '속도대', v)}",
                           parts=["출발 후 0~5분" if st_ else "출발 5분 이후", _name(season, "속도대", v)], n=n, t=t,
                           share=round(h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, 1),
                           hv=h["냉난방Wh"].sum() / h["이동 거리(km)"].sum(),
                           tot=h["실제 에너지(Wh)"].sum() / h["이동 거리(km)"].sum(), kw=h["냉난방 전력(kW)"].mean(), start=st_))
    sp = pd.DataFrame(sp, columns=["조건", "parts", "n", "t", "share", "hv", "tot", "kw", "start"]).sort_values("share", ascending=False)
    best = sp.iloc[0] if len(sp) else None
    sp = sp[sp["share"] >= SHARE_LIM]
    mins = g[g["구간번호"] <= 6].groupby("구간번호").apply(
        lambda h: h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, include_groups=False)
    return fill, n0, nlow, len(full), chk, sp, mins, best


def _pick(season, key):   # ②의 조합을 2페이지 조건에 넣고 이동
    t_, sp_, sl_, lv_ = key
    pick(season, t_, sp_, sl_, lv_.split(" ")[0])


TYPES = {   # 유형: (짧은 이름, 색, 바탕색)
    "확인": ("예측 다시 확인", "#c0392b", "#fbe9e7"),
    "채움": ("자료 채우기", "#34568b", "#e6ecf5"),
    "냉난방": ("냉난방 설정 나누기", "#9a6b00", "#fdf1d3"),
    "재현": ("환경 외 요인 확인", "#6a3d91", "#efe6f6"),
}


def _chips(parts):
    return "".join(f"<span class='cc'>{md(p)}</span>" for p in parts)


def _rows(season, fill, chk, sp, out):
    """추천 목록: 유형 순서 = 예측 다시 확인 → 자료 채우기 → 냉난방 설정 나누기 → 환경 외 요인 확인"""
    rows = []
    for r in chk.head(3).itertuples():
        word = "적게" if r.bias < 0 else "많게"
        rows.append(dict(type="확인", parts=r.parts, key=r.key,
                         how="같은 조건으로 다시 달리기",
                         check=f"예측이 실제({r.real:.0f})보다 {abs(r.bias):.0f}% {word} 나옴({r.pred:.0f} Wh/km) → 다시 달려 20% 이내로 맞는지",
                         now=f"{r.n}구간 · {r.t}트립"))
    for r in fill.head(3).itertuples():
        rows.append(dict(type="채움", parts=r.parts, key=None,
                         how="이 조합이 나오는 경로로 달리기",
                         check=f"{max(N_HI - r.n, 0)}구간 · {max(T_HI - r.t, 0)}트립 더 모아 예측 오차 다시 평가",
                         now=f"{r.n}구간 · {r.t}트립"))
    for r in sp.head(2).itertuples():
        rows.append(dict(type="냉난방", parts=r.parts, key=None,
                         how=("출발 직후를 1분 단위로 나눠, 냉난방 단계·목표 온도를 바꿔 달리기" if r.start
                              else "같은 경로를 냉난방 단계만 바꿔(낮음/보통/높음) 달리기"),
                         check=f"냉난방 몫 {r.share:.0f}%({r.hv:.0f} / {r.tot:.0f} Wh/km)가 설정에 따라 얼마나 바뀌는지",
                         now=f"{r.n}구간 · {r.t}트립"))
    for r in out.to_dict("records"):
        _, act = _trip_action(r)
        parts = [f"{short(r['트립'])} 경로", f"기온 {r['외기온(°C)']:.0f}°C", f"평균 {r['평균 속도(km/h)']:.0f} km/h"]
        word = "많이" if r["차이(%)"] > 0 else "적게"
        rows.append(dict(type="재현", parts=parts, key=None, how=act,
                         check=f"예측보다 {abs(r['차이(%)']):.0f}% {word} 씀 → 먼저 기록(설정·차량 상태·센서) 대조, 재시험에서도 나오는지 확인. 기록 오류면 계획 근거에서 제외",
                         now=f"{r['거리(km)']:.1f} km · {r['시간(분)']:.0f}분 1회"))
    return rows


def _trip_action(r):
    """3페이지 판정 트립 → 다음 시험 방법"""
    if r["거리(km)"] < 5:
        return "짧은 트립", "같은 조건으로 10 km 이상 다시 달리기"
    if r["평균 속도(km/h)"] >= 90:
        return "고속", "90 km/h 이상 고속 구간을 따로 달리기"
    return "", "같은 경로·조건으로 다시 달리기"


def render(season, tag):
    fill, n0, nlow, nall, chk, sp, mins, best = plan(season)
    mg = T["관리도"][T["관리도"]["계절"] == season]
    out = mg[mg["판정"] != "정상"].assign(_o=lambda d: d["판정"].map({"이상": 0, "주의": 1})).sort_values("_o")
    flow_header(3, "① 소비 큰 조건·난방 몫 ② 시험 전 예측과 신뢰도 ③ 걸러낸 시험을 모아, 다음 시험에서 달릴 조건과 확인할 것을 정해요"
                + (" · 여름은 모델이 기준선보다 6%만 나아서 참고용" if season == "여름" else ""))
    rows = _rows(season, fill, chk, sp, out)

    # ---- 유형별 개수 ----
    cnt = {"확인": len(chk), "채움": len(fill), "냉난방": len(sp), "재현": len(out)}
    src = {"확인": "2페이지 예측 근거", "채움": "1·2페이지 구간 수", "냉난방": "2페이지 소모 에너지 구성비", "재현": "3페이지 걸러낸 시험"}
    k = st.columns(4)
    for col, t_ in zip(k, TYPES):
        nm, c_, bg = TYPES[t_]
        col.markdown(f"<div class='kpi' style='height:118px;border-top:4px solid {c_}'><div class='lab'>{nm}</div>"
                     f"<div class='big' style='color:{c_}'>{cnt[t_]}<span class='unit'>개 후보</span></div>"
                     f"<div class='sub'>근거: {src[t_]}</div></div>", unsafe_allow_html=True)
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    # ---- 추천 목록 (한 표) ----
    with st.container(border=True, key="planlist"):
        st.markdown(f"<div class='bt'><span>다음 시험 추천 목록 ({len(rows)}개)</span>"
                    f"<span class='btr'>위에서부터 우선 · {season} 기준</span></div>", unsafe_allow_html=True)
        W = [0.35, 1.25, 2.6, 2.2, 3.1, 1.15]
        h = st.columns(W, vertical_alignment="center")
        for col, t_ in zip(h, ["", "유형", "시험할 조건", "이렇게 시험", "확인할 것", "지금 자료"]):
            col.markdown(f"<div class='th'>{t_}</div>", unsafe_allow_html=True)
        for i, r in enumerate(rows):
            nm, c_, bg = TYPES[r["type"]]
            with st.container(key=f"prow_{i}"):
                c = st.columns(W, vertical_alignment="center")
                c[0].markdown(f"<div class='rn'>{i + 1}</div>", unsafe_allow_html=True)
                c[1].markdown(f"<span class='tg' style='color:{c_};background:{bg}'>{nm}</span>", unsafe_allow_html=True)
                c[2].markdown(f"<div>{_chips(r['parts'])}</div>", unsafe_allow_html=True)
                c[3].markdown(f"<div class='td b'>{md(r['how'])}</div>", unsafe_allow_html=True)
                c[4].markdown(f"<div class='td'>{md(r['check'])}</div>", unsafe_allow_html=True)
                if r["key"] is not None:
                    c[5].markdown(f"<div class='td s'>{r['now']}</div>", unsafe_allow_html=True)
                    c[5].button("예측 보기", key=f"tpk_{season}_{i}", on_click=_pick, args=(season, r["key"]),
                                help="이 조건을 2페이지 예측 칸에 넣고 이동해요")
                else:
                    c[5].markdown(f"<div class='td s'>{r['now']}</div>", unsafe_allow_html=True)

    # ---- 고른 기준 (짧게) ----
    first = " · ".join(f"{int(k_)}분 {v:.0f}%" for k_, v in mins.loc[1:5].items())
    crit = [("예측 다시 확인", "1분 구간마다 실제 에너지와 모델 예측(그 트립을 빼고 학습한 값)을 비교. 기온·속도·경사·냉난방이 모두 같은 구간이 "
             f"{N_MID}구간·{T_MID}트립 이상인데 예측과 실제 차이가 {BIAS_LIM:.0f}% 초과 (모델 합격 기준과 같은 값)"),
            ("자료 채우기", f"두 조건을 겹친 칸의 지난 시험 자료가 {N_HI}구간·{T_HI}트립(믿을 수 있는 기준) 미만. "
             f"네 조건 조합 기준으로는 {nall}개 중 {nlow}개가 미만, {n0}개는 자료 없음"),
            ("냉난방 설정 나누기", f"냉난방 에너지(kW × 1분) ÷ 전체 에너지 ≥ {SHARE_LIM:.0f}%. 출발 후 분별 냉난방 몫: {first}"),
            ("환경 외 요인 확인", "3페이지에서 기온·속도·경사를 반영한 예측과 실제 차이가 평소의 ±2σ(주의)·±3σ(이탈) 밖인 시험. 원인을 단정하지 않고 기록 대조·재시험으로 확인할 대상")]
    st.markdown("<div class='crit'><b>추천 기준</b>" + "".join(
        f"<div><span class='tg' style='color:{TYPES[t_][1]};background:{TYPES[t_][2]}'>{n_}</span> {md(d_)}</div>"
        for t_, (n_, d_) in zip(TYPES, crit)) + f"<div class='foot'>고장 기록이 없어 '이상'이라 단정하지 않고 '다시 확인할 대상'으로 봐요.{tag}</div></div>",
                unsafe_allow_html=True)
