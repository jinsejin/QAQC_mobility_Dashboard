# 4 추가 시험 제안 (2026-12-21 아티팩트 디자인): 탭 3개(기존 요인 세분화 · 새로운 요인 추가 · 추가 고려 사항) × 시험 카드
# 카드 = 이름 · 상태(기존 시험/새 주제/가설) · 종류 · 목적 · 시험 조건 · 근거 출처(누르면 해당 페이지) · 근거 보기(접기)
# 숫자 중 데이터에서 바로 나오는 값(출발 5분 소모율, 정차 중 전력)은 계산하고, 나머지는 1~3번 결과를 정리한 문장 그대로 씀
import pandas as pd
import streamlit as st

import analysis as A
from common import NAV, S, T

GROUPS = [("기존 요인 세분화", "이미 있는 요인의 단계를 더 잘게 나누거나 빈 범위를 채움", "#7fa8dc"),
          ("새로운 요인 추가", "지금 기록에 없는 항목을 새로 재서 요인으로 추가", "#a994dc"),
          ("추가 고려 사항", "모든 시험에 공통으로 적용할 반복 횟수와 표본 기준", "#7fbea4")]
TABS = [f"{i + 1}. {g[0]}" for i, g in enumerate(GROUPS)]
ST = {"기존 시험": ("#eef3fb", "#1f4e8a", ""), "새 주제": ("#fff3d6", "#7a5000", ""), "가설": ("#f6f7f9", "#5f6170", "")}

# 근거 출처: (이름, 이동할 곳) · 이동할 곳 = (페이지 번호, 설정값) 또는 None(앱 밖 자료)
C1 = ("1번 출발 5분", (0, {}))
C2h = ("2번 냉난방", (1, {"factor": "냉난방", "p2mode": "요인별 영향 비교"}))
C2s = ("2번 경사", (1, {"factor": "경사", "p2mode": "요인별 영향 비교"}))
C3g = ("3번 표본 부족", (2, {"gtab": "표본 부족 조합"}))
C3o = ("3번 예측 이탈", (2, {"gtab": "예측 이탈 트립", "season": "겨울"}))
NOTE, RAW, NONE = ("요약표 Note", None), ("원본 기록 별도 계산", None), ("기존 데이터에 없음", None)


def tr(season, trip):
    return (f"3번 {trip}", (2, {"gtab": "예측 이탈 트립", "season": season, f"trip_{season}": trip}))


def go(target):
    p, kv = target
    for k, v in kv.items():
        if k == "season":
            S["season"] = v
        else:
            S[k] = v
    S["pg"] = NAV[p]


@st.cache_data
def facts(_v=1):
    """카드 문장에 넣는 계산값: 따뜻하게 출발한 겨울 트립의 출발 5분 소모율 vs 나머지, 정차 중 평균 전력"""
    d = A.seg()
    w = d[d["계절"] == "겨울"]
    mg = T["관리도"]
    warm = set(mg[(mg["계절"] == "겨울") & (mg["출발 배터리(°C)"] >= 15)]["트립"])
    s5 = w[w["구간번호"] <= 5]
    r5 = lambda x: x["실제 에너지(Wh)"].sum() / x["이동 거리(km)"].sum()
    out = {"f5w": round(r5(s5[s5["트립"].isin(warm)])), "f5c": round(r5(s5[~s5["트립"].isin(warm)])), "stop": {}}
    if A.EXTRA.exists():
        e = pd.read_csv(A.EXTRA, encoding="utf-8-sig")
        for s in ("겨울", "여름"):
            x = e[e["계절"] == s]
            out["stop"][s] = x["정차 에너지(Wh)"].sum() / (x["정차 시간(초)"].sum() / 3600) / 1000
    return out


def tests():
    f = facts()
    sw, ss = f["stop"].get("겨울", float("nan")), f["stop"].get("여름", float("nan"))
    # (그룹, 이름, 상태, 종류, 목적, 시험 조건, 근거 목록, 근거 출처)
    return [
        (0, "경사 구간 보강 · 세분", "기존 시험", "보강",
         "오르막·내리막이 소모율에 주는 효과를 확인하기 위해 경사 단계를 세분화 및 표본 확보",
         "±0.7% 넘는 경사가 긴 경로에서 반복 주행 · 경사를 완만 / 급경사로 나눠 3단계 → 5단계",
         ["경사 효과 큼: 내리막↔오르막 차이 여름 105, 겨울 31 Wh/km", "경사 조합은 두 계절 모두 표본 부족 (18/18)"], [C2s, C3g]),
        (0, "속도 세분화", "기존 시험", "보강",
         "속도가 소모율에 주는 효과를 더 정확히 확인하기 위해 속도 단계를 세분화",
         "같은 경로 · 정속 주행 속도를 저속부터 고속까지 여러 단계로 나눠 주행 · 다른 요인 고정",
         ["지금 속도 단계는 30 미만 / 30~60 / 60 이상 3개뿐 · 60 이상 한 단계에 약 60~140 km/h가 섞여 있음",
          "단계가 넓어 같은 단계 안에서도 소모율 차이가 큼 · 고속 비중이 큰 B10은 예측보다 17% 더 씀"], [C3g, tr("겨울", "TripB10")]),
        (0, "중간 계절 기온", "가설", "신규 측정",
         "냉난방이 가장 적게 드는 기온대의 기준 소모율을 확인하기 위해 비어 있는 중간 기온대 자료 확보",
         "외기 10~15°C 전후 · 냉난방 최소 · 같은 경로 반복",
         ["출발 외기: 겨울 최고 9°C, 여름 최저 14°C로 그 사이 기온대 자료 없음", "냉난방 영향이 가장 작은 기준점이 비어 있음"], [NONE]),
        (1, "사전 예열 · 배터리 온도", "기존 시험", "신규 측정",
         "출발 전 예열이 소모를 얼마나 줄이는지 확인하기 위해 실내 난방 몫과 배터리 온도 몫을 나눠 측정",
         "같은 경로 · 3°C 이하 · 예열 있음/없음 × 배터리 실외/실내 보관 2 × 2 · 조건별 5회 이상 · 출발 배터리·실내 온도 기록",
         ["겨울 출발 5분이 1 km당 +103 Wh 더 씀 · 냉난방 전력 3.2 → 1.3 kW",
          f"따뜻하게 출발한 B12·B13만 출발 5분 {f['f5w']} vs 나머지 {f['f5c']} Wh/km · 2트립뿐이라 가설 단계"],
         [C1, tr("겨울", "TripB13"), tr("겨울", "TripB10")]),
        (1, "냉난방 설정 온도", "새 주제", "신규 측정",
         "설정 온도가 냉난방 전력에 주는 효과를 확인하기 위해 설정 온도를 단계별로 고정해 측정",
         "같은 경로 · 설정 온도를 낮음 / 기본 / 높음 3단계로 바꿔 주행 · 풍량 고정 · 주행 중 변경 금지",
         ["냉난방은 겨울 가장 큰 요인이지만 전력 단계로만 나눠 봄", "겨울은 모두 22°C 고정 · 여름은 21~33°C로 제각각이고 5트립은 주행 중 변경"], [C2h, NOTE]),
        (1, "정차 · 감속 구간 에너지 측정", "기존 시험", "신규 측정",
         "정차 중 냉난방·보조 전력 소비와 감속 때 회생으로 되찾는 에너지가 소모율에 주는 효과를 확인하기 위해 주행을 가속 · 정속 · 감속 · 정차 구간으로 나눠 측정",
         "신호가 많은 도심 경로와 적은 경로 비교 · 정차 중 냉난방 켬/끔 · 초 단위 속도·전력·회생 전력 기록",
         [f"정차 중 평균 전력 겨울 {sw:.1f} / 여름 {ss:.1f} kW · 1분 평균 분석에서는 저속 구간에 섞여 따로 보이지 않음",
          "트립 마지막 5분은 회생제동으로 주행 소모율이 가장 낮음 (겨울 117 vs 중간 151 Wh/km)"], [RAW]),
        (1, "적재 무게", "새 주제", "신규 측정",
         "적재 무게가 소모율에 주는 효과를 확인하기 위해 무게를 단계별로 바꿔 측정",
         "같은 경로 · 적재 무게를 무적재 / 중간 / 최대 3단계로 바꿔 주행 · 다른 요인 고정",
         ["적재 8트립(Note) 예측 대비 평균 +3.5% · 나머지 −2.0%", "고속·짧은 트립 등 다른 조건이 섞여 무게 효과만 볼 수 없음"], [NOTE, C3o]),
        (1, "트립 길이", "가설", "신규 측정",
         "트립 길이가 평균 소모율에 주는 효과를 확인하기 위해 같은 경로를 길이별로 나눠 측정",
         "같은 경로를 5 / 10 / 20 / 40 km로 나눠 주행",
         ["출발 5분이 1 km당 +103 Wh 더 씀 · 짧은 트립일수록 이 비중이 큼", "B13(2.8 km)은 출발 직후 비중 70% · 길이별로 나눈 분석은 없음"], [C1, NONE]),
        (2, "반복성 (같은 조건 반복)", "새 주제", "검증",
         "시험에서 나온 차이가 우연에 의한 결과인지 판단하기 위해 같은 조건을 반복할 때의 측정 편차를 확인",
         "같은 경로 · 시간대 · 운전자 5~10회 반복",
         ["같은 경로 7트립의 소모율 164~210 Wh/km, 변동 9.3%", "이보다 작은 차이는 우연인지 실제 효과인지 구분하기 어려움"], [NOTE, C3o]),
        (2, "특정 요인 조합 표본 일정량 확보", "기존 시험", "보강",
         "요인 조합에 따른 소모 차이를 확인하기 위해 설정해둔 요인 조합별 표본 확보",
         "설정한 요인 조합마다 30구간 · 5트립 이상 확보 (예: 기온 단계별 저속 × 히터 높음)",
         ["30 km/h 미만 × 히터 높음 410 Wh/km (겨울 평균의 2.3배)", "기온별로 나누면 평지 24 / 14 / 6구간으로 모두 30구간 미만"], [C2h, C3g]),
    ]


def render(season, tag):
    S.setdefault("g4", TABS[0])
    with st.container(key="p4top", horizontal=True, vertical_alignment="bottom"):
        with st.container(key="g4tabs"):
            gi_t = st.segmented_control("시험 묶음", TABS, key="g4", required=True, label_visibility="collapsed")
        st.markdown("<div class='ax-p4r'>겨울·여름 전체 · 1~3번 결과 기반 "
                    + "".join(f"<span style='font-size:11px;padding:2px 6px;border-radius:4px;background:{b};color:{c};margin-left:6px'>{k}</span>"
                              for k, (b, c, _) in ST.items()) + "</div>", unsafe_allow_html=True, width="content")
    gi = TABS.index(gi_t)
    name, sub, col = GROUPS[gi]
    st.markdown(f"<div class='ax-g4h'><b>{gi + 1}. {name}</b><span>{sub}</span></div>", unsafe_allow_html=True)

    items = [t for t in tests() if t[0] == gi]
    for row in range(0, len(items), 3):
        cols = st.columns(3, gap="small")
        for k, (c, t) in enumerate(zip(cols, items[row:row + 3])):
            _, nm, stt, kind, goal, cond, why, src = t
            n = row + k + 1
            b, fc, _ = ST[stt]
            with c.container(border=True, key=f"tc_{gi}_{n}"):
                st.markdown(
                    f"<div class='ax-tc' style='--tc:{col}'><div class='hd'><b>{n}. {nm}</b>"
                    f"<span style='font-size:11px;padding:2px 6px;border-radius:4px;background:{b};color:{fc}'>{stt}</span></div>"
                    f"<div class='ty'>{kind}</div><div class='lb'>목적</div><div class='tx'>{goal}</div>"
                    f"<div class='lb'>시험 조건</div><ul>" + "".join(f"<li>{x}</li>" for x in cond.split(" · ")) + "</ul>"
                    "<div class='lb'>근거 출처</div></div>", unsafe_allow_html=True)
                with st.container(horizontal=True, gap="small", key=f"src_{gi}_{n}"):
                    for j, (lab, tgt) in enumerate(src):
                        if tgt:
                            st.button(lab, key=f"s_{gi}_{n}_{j}", on_click=go, args=(tgt,), type="secondary")
                        else:
                            st.markdown(f"<span class='ax-src0'>{lab}</span>", unsafe_allow_html=True, width="content")
                st.markdown("<details class='ax-why'><summary>근거 보기 ▾</summary><ul>" + "".join(f"<li>{x}</li>" for x in why) + "</ul></details>",
                            unsafe_allow_html=True)
