# 3 이탈 모니터링: ③ 예측이 틀리는 곳 · 소비가 높았던 구간 (관리도 + 선택한 트립 1분 흐름)
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from common import (
    AXIS, BLUE, JUDGE_COLOR, S, SPEED_LABEL, SPEED_WORD, T, TEMP_LABEL,
    box_title, layout, md, seg_all, short,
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
    st.markdown("<div class='sec'>정상 범위를 벗어난 트립과 구간</div>"
                "<div class='step'>③ 예측이 틀리는 곳은 어디인가 · 소비가 높았던 구간은 어디인가. 고장 기록이 없어 '이상'이라 단정하지 않아요"
                + (" · 여름은 모델이 기준선보다 6%만 나아서 참고용" if season == "여름" else "") + "</div>", unsafe_allow_html=True)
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
        box_title(st, "트립별 예측 대비 실제 소모 (%)", f"<span style='color:{BLUE}'>●</span> 정상 &nbsp;<span style='color:#e0a100'>●</span> 주의(±2σ) &nbsp;"
                  f"<span style='color:#c0392b'>●</span> 이탈(±3σ) &nbsp;○ 경계 근처 &nbsp;◯ 선택한 트립")
        f = go.Figure()
        f.add_hrect(y0=z["경고상"], y1=z["UCL"], fillcolor="#c0392b", opacity=.06, line_width=0)
        f.add_hrect(y0=z["LCL"], y1=z["경고하"], fillcolor="#c0392b", opacity=.06, line_width=0)
        for y, dsh in [(z["UCL"], "dash"), (z["LCL"], "dash"), (z["경고상"], "dot"), (z["경고하"], "dot")]:
            f.add_hline(y=y, line=dict(color="#c0392b", dash=dsh, width=1))
        f.add_hline(y=z["중심선"], line=dict(color="#666", width=1))
        x = [short(t) for t in mg["트립"]]
        for j in ["정상", "주의", "이상"]:
            s_ = mg[(mg["판정"] == j) & (mg["경계 근처"] != "예")]
            lab = [f"{short(t)} {v:+.1f}%" if j != "정상" else "" for t, v in s_[["트립", "차이(%)"]].values]
            f.add_trace(go.Scatter(x=[short(t) for t in s_["트립"]], y=s_["차이(%)"], mode="markers+text", text=lab,
                                   textposition="middle right", textfont=dict(size=11, color="#555"),
                                   marker=dict(size=11, color=JUDGE_COLOR[j]), customdata=s_[["트립", "실제(Wh/km)", "예측(Wh/km)"]],
                                   hovertemplate="%{customdata[0]}<br>차이 %{y:+.1f}%<br>실제 %{customdata[1]:.0f} · 예측 %{customdata[2]:.0f} Wh/km<extra></extra>"))
        nb = mg[mg["경계 근처"] == "예"]
        if len(nb):
            f.add_trace(go.Scatter(x=[short(t) for t in nb["트립"]], y=nb["차이(%)"], mode="markers+text",
                                   marker=dict(size=11, color="white", line=dict(color=JUDGE_COLOR[nb['판정'].iloc[0]] if nb['판정'].iloc[0] != "정상" else BLUE, width=2)),
                                   text=[f"{short(t)} {v:+.1f}%" for t, v in nb[["트립", "차이(%)"]].values], textposition="middle right",
                                   textfont=dict(size=11, color="#555"), customdata=nb[["트립", "실제(Wh/km)", "예측(Wh/km)"]],
                                   hovertemplate="%{customdata[0]} (경계 근처)<br>차이 %{y:+.1f}%<extra></extra>"))
        sel = mg[mg["트립"] == trip]
        f.add_trace(go.Scatter(x=[short(trip)], y=sel["차이(%)"], mode="markers", hoverinfo="skip",
                               marker=dict(size=19, color="rgba(0,0,0,0)", line=dict(color="#222", width=2.5))))
        layout(f, 330, showlegend=False, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="예측 대비 (%)")
        f.update_yaxes(ticksuffix="%", range=[min(z["LCL"], mg["차이(%)"].min()) - 8, max(z["UCL"], mg["차이(%)"].max()) + 8])
        f.update_xaxes(showgrid=False, showticklabels=False, categoryorder="array", categoryarray=x)
        st.plotly_chart(f, width="stretch", on_select="rerun", selection_mode="points", key=f"cc_{season}", config={"displayModeBar": False})
        st.markdown("<div class='foot'>위쪽 = 예측보다 많이 씀, 아래쪽 = 적게 씀(기록 확인 대상) · 트립 이름 순 · 점을 누르면 아래 1분 흐름이 그 트립으로 바뀌어요</div>",
                    unsafe_allow_html=True)

    st.write("")
    tr = mg[mg["트립"] == trip].iloc[0]
    ts = seg[seg["트립"] == trip].sort_values("구간번호")
    n_hi, n_fast = int((ts["에너지 판정"] == "많이 씀").sum()), int((ts["SoC 판정"] == "빨리 줄어듦").sum())
    L_, R_ = st.columns([3, 2], gap="medium")
    with L_.container(border=True, key="flowbox"):
        box_title(st, f"{trip} 1분 단위 흐름 · 실제 {tr['실제(Wh/km)']:.0f} / 예측 {tr['예측(Wh/km)']:.0f} Wh/km",
                  "막대 = 실제, 선 = 예측, ▼ = SoC 빨리 줄어듦")
        if len(ts):
            fs = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_heights=[0.62, 0.38],
                               specs=[[{}], [{"secondary_y": True}]])
            colr = ts["에너지 판정"].map({"정상": "#a9bfe0", "적게 씀": "#7fae5a", "많이 씀": "#d23c3c"})
            hov = (ts["외기온 단계"].map(TEMP_LABEL) + " · " + ts["속도대"].map(SPEED_LABEL) + " · " + ts["경사 단계"] + " · 냉난방 "
                   + ts["냉난방 단계"].str.split(" ").str[0] + "<br>에너지 판정: " + ts["에너지 판정"] + " · SoC 판정: " + ts["SoC 판정"].fillna("-"))
            fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["실제 에너지(Wh)"], marker_color=colr, name="실제 에너지", customdata=hov,
                                hovertemplate="%{x}분째 실제 %{y:.0f} Wh<br>%{customdata}<extra></extra>"), row=1, col=1)
            fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["예측 에너지(Wh)"], mode="lines+markers", line=dict(color="#333", width=1.5),
                                    marker=dict(size=4), name="예측 에너지", hovertemplate="%{x}분째 예측 %{y:.0f} Wh<extra></extra>"), row=1, col=1)
            fz = ts[ts["SoC 판정"] == "빨리 줄어듦"]
            if len(fz):
                fs.add_trace(go.Scatter(x=fz["구간번호"], y=fz["실제 에너지(Wh)"] * 1.08 + 5, mode="markers", name="SoC 빨리 줄어듦",
                                        marker=dict(symbol="triangle-down", size=11, color="#9a6b00"),
                                        hovertemplate="%{x}분째 SoC가 에너지보다 빨리 줄어듦<extra></extra>"), row=1, col=1)
            fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["평균 속도(km/h)"], mode="lines", line=dict(color="#d35400", width=2.5), name="속도 (km/h)",
                                    hovertemplate="%{x}분째 %{y:.0f} km/h<extra></extra>"), row=2, col=1, secondary_y=True)   # 선이 막대 위에 보이도록 보조축
            fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["냉난방 전력(kW)"], marker_color="#e8b27a", opacity=.6, name="냉난방 (kW)",
                                hovertemplate="%{x}분째 냉난방 %{y:.2f} kW<extra></extra>"), row=2, col=1)
            layout(fs, 480, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.15))
            fs.update_xaxes(title_text="출발 후 경과 시간 (분)", row=2, col=1)
            fs.update_yaxes(title_text="에너지 (Wh)", row=1, col=1)
            # 아래 칸: 냉난방 막대 = 오른쪽 축(y2), 속도 선 = 왼쪽 축(y3, 막대 위에 그려짐)
            fs.update_layout(yaxis2=dict(title_text="냉난방 kW", side="right", showgrid=False),
                             yaxis3=dict(title_text="속도 (km/h)", side="left", overlaying="y2", anchor="x2", tickmode="auto", nticks=5,
                                         showgrid=True))
            fs.update_yaxes(color=AXIS, tickfont=dict(color=AXIS), title_font=dict(color=AXIS))   # 위에서 새로 정한 축도 같은 색
            st.plotly_chart(fs, width="stretch", key=f"seg_{trip}", config={"displayModeBar": False})
        else:
            st.caption("이 트립은 1분 구간 자료가 없어요.")

    with R_.container(border=True, key="tripbox"):
        jd = tr["판정"].replace("이상", "이탈")
        jc = {"정상": ("#e8eef8", BLUE), "주의": ("#fdf1d3", "#9a6b00"), "이탈": ("#fbe3e1", "#b03a2e")}[jd]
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
