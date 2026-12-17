# 3 이탈 모니터링: ③ 예측이 틀리는 곳 · 소비가 높았던 구간 (관리도 + 선택한 트립 1분 흐름)
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from common import (
    C_BASE, C_BG, C_GREY, C_HIGH, C_LINE, C_LOW, C_HVAC, C_WARN,
    AXIS, S, SPEED_LABEL, SPEED_WORD, T, TEMP_LABEL,
    box_title, layout, md, seg_all, short, flow_header, handoff,
)


def handle_click():
    """관리도에서 새 점을 누르면 그 트립을 1분 흐름에 보여 줌 (위젯을 그리기 전에 호출)"""
    _ev = S.get(f"cc_{S['season']}")
    _pts = _ev.selection.points if _ev and getattr(_ev, "selection", None) else []
    if _pts and _pts[0].get("customdata") is not None:
        _c = _pts[0]["customdata"][0] if isinstance(_pts[0]["customdata"], list) else _pts[0]["customdata"]
        if S.get(f"lastclick_{S['season']}") != _c:
            S[f"lastclick_{S['season']}"] = _c
            S[f"trip_{S['season']}"] = _c


def render(season, tag):
    """season = "겨울"/"여름", tag = 여름이면 " (참고)"."""
    flow_header(2, "트립마다 기온·속도·경사가 달라서, 소모율이 높아도 환경 때문인지 다른 요인(차량 상태·시험 설정·기록 오류) 때문인지 바로 알 수 없어요. 환경을 반영한 예측과 실제를 비교해, 예측 범위를 벗어난 시험만 먼저 골라요. 원인은 단정하지 않고 기록 대조·재시험으로 확인할 대상으로 봐요"
                + (" · 여름은 모델이 기준선보다 6%만 나아서 참고용" if season == "여름" else ""))
    mg = T["관리도"][T["관리도"]["계절"] == season].reset_index(drop=True)
    seg = seg_all[seg_all["계절"] == season]
    hi_e = seg[seg["에너지 판정"] == "많이 씀"]
    fast = seg[seg["SoC 판정"] == "빨리 줄어듦"]
    z = mg.iloc[0]
    out = mg[mg["판정"] != "정상"]
    o_txt = ", ".join(f"{short(t)} {'이탈' if j == '이상' else j}" for t, j in out[["트립", "판정"]].values) or "없음"
    sp_top = fast["속도대"].value_counts()
    f_txt = f" (대부분 {SPEED_WORD[sp_top.index[0]]})" if len(fast) and sp_top.iloc[0] / len(fast) >= .6 else ""
    st.markdown(f"<span class='chip' style='background:#fbe3e1;color:#b03a2e'>벗어난 트립 {len(out)} / {len(mg)} ({o_txt})</span>"
                f"<span class='chip' style='background:#fbe3e1;color:#b03a2e'>에너지를 많이 쓴 1분 구간 {len(hi_e)} / {len(seg)}</span>"
                f"<span class='chip' style='background:#fdf1d3;color:#9a6b00'>SoC가 빨리 줄어든 1분 구간 {len(fast)}{f_txt}</span>",
                unsafe_allow_html=True)

    trips = mg["트립"].tolist()
    tkey = f"trip_{season}"
    if tkey not in S:   # 처음엔 이탈 → 주의 → 차이가 가장 큰 트립
        S[tkey] = (out.assign(_o=out["판정"].map({"이상": 0, "주의": 1})).sort_values("_o")["트립"].iloc[0] if len(out)
                   else mg.loc[mg["차이(%)"].abs().idxmax(), "트립"])
    if S[tkey] not in trips:
        S[tkey] = trips[0]
    trip = S[tkey]

    with st.container(border=True):
        box_title(st, "트립별 예측 대비 실제 소모 (%)", f"<span style='color:{C_BASE}'>●</span> 정상 &nbsp;<span style='color:{C_HIGH}'>●</span> 예측보다 많이 씀 &nbsp;"
                  f"<span style='color:{C_LOW}'>●</span> 예측보다 적게 씀 &nbsp;┆ 주의 ±2σ &nbsp;╎ 이탈 ±3σ(큰 점) &nbsp;○ 경계 근처 &nbsp;"
                  f"<span style='color:{C_LINE}'>╌</span> 추세")
        f = go.Figure()
        f.add_hrect(y0=z["경고상"], y1=z["UCL"], fillcolor=C_GREY, opacity=.25, line_width=0)
        f.add_hrect(y0=z["LCL"], y1=z["경고하"], fillcolor=C_GREY, opacity=.25, line_width=0)
        for y, dsh in [(z["UCL"], "dash"), (z["LCL"], "dash"), (z["경고상"], "dot"), (z["경고하"], "dot")]:
            f.add_hline(y=y, line=dict(color="#8a8d99", dash=dsh, width=1))
        f.add_hline(y=z["중심선"], line=dict(color="#8a8d99", width=1))
        x = [short(t) for t in mg["트립"]]
        # 점 색 = 방향(많이 씀 빨강 / 적게 씀 남색 / 정상 연파랑), 크기 = 정도(이탈은 큰 점), 경계 근처는 속 빈 점
        near = (mg["경계 근처"] == "예").values
        out_ = (mg["판정"] != "정상").values | near
        col = np.where(~out_, C_BASE, np.where(mg["차이(%)"] > z["중심선"], C_HIGH, C_LOW)).tolist()
        size = np.where(mg["판정"] == "이상", 16, 11).tolist()
        lab = [f"{short(t)} {v:+.1f}%" if o else "" for t, v, o in zip(mg["트립"], mg["차이(%)"], out_)]
        f.add_trace(go.Scatter(x=x, y=mg["차이(%)"], mode="markers+text", text=lab, textposition="middle right",
                               textfont=dict(size=11, color="#555"),
                               marker=dict(size=size, opacity=1, color=["white" if n_ else c_ for n_, c_ in zip(near, col)], line=dict(color=col, width=[2 if n_ else 0 for n_ in near])),
                               customdata=mg[["트립", "실제(Wh/km)", "예측(Wh/km)"]],
                               hovertemplate="%{customdata[0]}<br>차이 %{y:+.1f}%<br>실제 %{customdata[1]:.0f} · 예측 %{customdata[2]:.0f} Wh/km<extra></extra>"))
        # 추세선: 트립 이름 순(= 날짜 순) 위치에 대한 직선 회귀. 기울기 = 트립 10개 지날 때 바뀌는 %p
        xi = np.arange(len(mg))
        b1, b0 = np.polyfit(xi, mg["차이(%)"], 1)
        f.add_trace(go.Scatter(x=x, y=b0 + b1 * xi, mode="lines", hoverinfo="skip",
                               line=dict(color=C_LINE, width=1.5, dash="dash")))
        sel = mg[mg["트립"] == trip]
        f.add_trace(go.Scatter(x=[short(trip)], y=sel["차이(%)"], mode="markers", hoverinfo="skip",
                               marker=dict(size=19, color="rgba(0,0,0,0)", line=dict(color=C_LINE, width=2.5))))
        layout(f, 330, showlegend=False, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="예측 대비 (%)", plot_bgcolor=C_BG)
        f.update_yaxes(ticksuffix="%", range=[min(z["LCL"], mg["차이(%)"].min()) - 8, max(z["UCL"], mg["차이(%)"].max()) + 8])
        f.update_xaxes(showgrid=False, showticklabels=False, categoryorder="array", categoryarray=x)
        st.plotly_chart(f, width="stretch", on_select="rerun", selection_mode="points", key=f"cc_{season}", config={"displayModeBar": False})
        st.markdown(f"<div class='foot'>위쪽 = 예측보다 많이 씀, 아래쪽 = 적게 씀(기록 확인 대상) · 트립 이름 순(날짜 순) · "
                    f"추세 = 트립 10개마다 {b1 * 10:+.1f}%p · 점을 누르면 아래 1분 흐름이 그 트립으로 바뀌어요</div>",
                    unsafe_allow_html=True)

    st.write("")
    tr = mg[mg["트립"] == trip].iloc[0]
    ts = seg[seg["트립"] == trip].sort_values("구간번호")
    n_hi, n_fast = int((ts["에너지 판정"] == "많이 씀").sum()), int((ts["SoC 판정"] == "빨리 줄어듦").sum())
    L_, R_ = st.columns([3, 2], gap="medium")
    with L_.container(border=True, key="flowbox"):
        box_title(st, f"{trip} 1분 단위 흐름 · 실제 {tr['실제(Wh/km)']:.0f} / 예측 {tr['예측(Wh/km)']:.0f} Wh/km")
        if len(ts):
            CAP, FLOOR = 500, -250   # 위 그래프 상한 (넘는 값은 잘라 표시, 마우스를 올리면 실제 값)
            x = ts["구간번호"]
            real, pred = ts["실제 소모율"], ts["교차검증 예측 소모율"]
            hov = (ts["외기온 단계"].map(TEMP_LABEL) + " · " + ts["속도대"].map(SPEED_LABEL) + " · " + ts["경사 단계"] + " · 냉난방 "
                   + ts["냉난방 단계"].str.split(" ").str[0] + "<br>에너지 판정: " + ts["에너지 판정"] + " · SoC 판정: " + ts["SoC 판정"].fillna("-"))
            fs = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12, row_heights=[0.6, 0.4],
                               specs=[[{}], [{"secondary_y": True}]])
            # 위: 1분 구간 소모율 막대(실제) + 예측 선. 많이 쓴 구간은 빨강
            hi = ts["에너지 판정"] == "많이 씀"
            neg = (real < 0) & ~hi
            for m_, nm, cl in [(~hi & ~neg, "실제 소모율", C_BASE), (neg, "회생 우세(음수)", C_LOW), (hi, "에너지 많이 씀", C_HIGH)]:
                if m_.any():
                    fs.add_trace(go.Bar(x=x[m_], y=real[m_].clip(lower=FLOOR, upper=CAP), marker_color=cl, name=nm,
                                        customdata=np.stack([real[m_], hov[m_]], axis=-1),
                                        hovertemplate="%{x}분째 실제 %{customdata[0]:.0f} Wh/km<br>%{customdata[1]}<extra></extra>"), row=1, col=1)
            fs.add_trace(go.Scatter(x=x, y=pred.clip(upper=CAP), mode="lines", line=dict(color=C_LINE, width=2), name="예측",
                                    customdata=pred, hovertemplate="%{x}분째 예측 %{customdata:.0f} Wh/km<extra></extra>"), row=1, col=1)
            fz = ts["SoC 판정"] == "빨리 줄어듦"
            fs.add_trace(go.Scatter(x=x[fz], y=(real[fz].clip(lower=0, upper=CAP) + CAP * 0.05), mode="markers", name="SoC 빨리 줄어듦",
                                    marker=dict(symbol="square", size=9, color=C_WARN), showlegend=True,
                                    hovertemplate="%{x}분째 SoC가 에너지보다 빨리 줄어듦<extra></extra>"), row=1, col=1)
            # 아래: 속도 막대(왼쪽 축) + 냉난방 선(오른쪽 축)
            fs.add_trace(go.Bar(x=x, y=ts["평균 속도(km/h)"], marker_color=C_GREY, name="속도",
                                hovertemplate="%{x}분째 %{y:.0f} km/h<extra></extra>"), row=2, col=1)
            fs.add_trace(go.Scatter(x=x, y=ts["냉난방 전력(kW)"], mode="lines", line=dict(color=C_HVAC, width=2.5), name="냉난방",
                                    hovertemplate="%{x}분째 냉난방 %{y:.2f} kW<extra></extra>"), row=2, col=1, secondary_y=True)
            ymin = max(FLOOR * 1.05, min(0, float(real.min()) * 1.1))
            kw_max = max(6, float(np.ceil(ts["냉난방 전력(kW)"].max())))
            tv = list(range(int(x.min()), int(x.max()) + 1, 3))
            tv = tv + [int(x.max())] if tv[-1] != int(x.max()) else tv
            layout(fs, 480, margin=dict(l=10, r=10, t=16, b=10), plot_bgcolor=C_BG, bargap=0.25,
                   legend=dict(orientation="h", y=-0.1, x=0.5, xanchor="center", font=dict(size=11), itemwidth=30))
            fs.update_xaxes(tickvals=tv, ticktext=[f"{v}분" for v in tv], showgrid=False)
            fs.update_yaxes(range=[ymin, CAP], tickvals=[0, CAP / 2, CAP], row=1, col=1)
            fs.update_yaxes(range=[0, 140], tickvals=[0, 70, 140], row=2, col=1, secondary_y=False)
            fs.update_yaxes(range=[0, kw_max], tickvals=[0, kw_max / 2, kw_max], row=2, col=1, secondary_y=True, showgrid=False)
            fs.update_yaxes(color=AXIS, tickfont=dict(color=AXIS), title_font=dict(color=AXIS, size=12))
            # 축 제목: 각 세로축 옆에 지표 이름과 단위 (냉난방은 선과 같은 색)
            fs.update_yaxes(title_text="소모율 (Wh/km)", row=1, col=1)
            fs.update_yaxes(title_text="속도 (km/h)", row=2, col=1, secondary_y=False)
            fs.update_yaxes(title_text="냉난방 (kW)", title_font=dict(color=C_HVAC, size=12), row=2, col=1, secondary_y=True)
            st.plotly_chart(fs, width="stretch", key=f"seg_{trip}", config={"displayModeBar": False})
            st.markdown(f"<div class='foot'>{len(ts)}구간 · 두 그래프의 가로축(분)은 같음 · 음수 = 회생제동 충전이 더 많았던 1분 · {FLOOR} 아래·{CAP} 위는 잘라 표시"
                        "(마우스를 올리면 실제 값)</div>", unsafe_allow_html=True)
        else:
            st.caption("이 트립은 1분 구간 자료가 없어요.")

    with R_.container(border=True, key="tripbox"):
        jd = tr["판정"].replace("이상", "이탈")
        jc = {"정상": ("#e8eef8", C_LOW), "주의": ("#fdf1d3", "#9a6b00"), "이탈": ("#fbe3e1", "#b03a2e")}[jd]
        st.markdown(f"<div class='bt'><span>이 트립 요약<span class='badge' style='background:{jc[0]};color:{jc[1]}'>{jd} · 예측보다 "
                    f"{abs(tr['차이(%)']):.0f}% {'많이' if tr['차이(%)'] > 0 else '적게'} 씀</span></span></div>", unsafe_allow_html=True)
        rows = [("거리", "거리(km)", "{:.1f} km"), ("시간", "시간(분)", "{:.0f}분"), ("평균 속도", "평균 속도(km/h)", "{:.0f} km/h"),
                ("냉난방 전력", "냉난방(kW)", "{:.2f} kW"), ("외기온", "외기온(°C)", "{:.1f}°C"),
                ("출발 배터리 온도", "출발 배터리(°C)", "{:.0f}°C"), ("경사 평균", "경사 평균(%)", "{:+.2f}%")]
        mean_ = mg.mean(numeric_only=True)
        diff = []
        html = "<table class='cmp'><tr><th>조건</th><th>이 트립</th><th>계절 평균</th></tr>"
        for nm, col, fmt in rows:
            v, m = tr[col], mean_[col]
            big_ = col not in ("경사 평균(%)", "외기온(°C)") and m and abs(v / m - 1) >= 0.4
            if col == "외기온(°C)":
                big_ = abs(v - m) >= 3
            if big_:
                diff.append(f"{nm} {fmt.format(v)} (평균 {fmt.format(m)})")
            style = " style='color:#c0392b;font-weight:700'" if big_ else ""
            html += f"<tr><td>{nm}</td><td{style}>{fmt.format(v)}</td><td>{fmt.format(m)}</td></tr>"
        html += (f"<tr><td>많이 쓴 1분 구간</td><td>{n_hi}개</td><td>-</td></tr>"
                 f"<tr><td>SoC 빨리 줄어든 1분 구간</td><td>{n_fast}개</td><td>-</td></tr></table>")
        st.markdown(f"<div class='sub' style='margin-bottom:8px'>계절 평균과 크게 다른 조건: {md(', '.join(diff)) if diff else '없음'}</div>"
                    + html, unsafe_allow_html=True)
        st.markdown("<div class='foot'>빨강 = 계절 평균과 40% 넘게(외기온은 3°C 넘게) 다름.<br>원인이라고 단정하지 않고 함께 볼 조건이에요.</div>",
                    unsafe_allow_html=True)
    handoff(2, [f"예측 범위를 벗어난 시험 {len(out)}개 ({o_txt}) → 기록(설정·차량 상태·센서)을 먼저 대조하고, 같은 조건으로 **재시험**. 기록 오류로 확인되면 다음 시험 계획의 근거에서 **제외** (4페이지 '환경 외 요인 확인')",
                "예측보다 많이 쓴 1분 구간이 몰린 조건 → 예측이 잘 안 맞는 조건과 함께 다시 확인 (4페이지 '예측 다시 확인')"])
