# 화면 공통 도우미 (2026-12-21 아티팩트 "BMW i3 에너지 소모 대시보드" 디자인 기준)
# 요인 순서·단계 이름·색 계산·HTML 카드 조각을 모아 둠. 계산은 analysis.py, 데이터 읽기는 common.py
import analysis as A
from common import SPEED_LABEL, TEMP_LABEL

RED, BLUE, NAVY = "#d33a3a", "#2f74c8", "#4a6890"
PC = ["#8a8d99", "#d33a3a", "#e8898a"]          # 주행 · 출발 5분 냉난방 · 5분 이후 냉난방
FACS = ["냉난방", "속도", "경사", "출발 기온", "출발 후 시간"]   # 화면 순서 (2번 요인 탭, 조합표 열 순서)
CARD = "background:#fff;border:1px solid #e6e8ee;border-radius:12px;padding:16px 18px;box-sizing:border-box"


def hv_full(v):
    """'보통 (1.0~1.7)' → '보통 (1.0~1.7 kW)', '낮음 (1.0 이하)' → '낮음 (1.0 kW 이하)'"""
    name, rng = v.split(" (")
    rng = rng.rstrip(")")
    for w in (" 이하", " 초과"):
        if rng.endswith(w):
            return f"{name} ({rng[:-len(w)]} kW{w})"
    return f"{name} ({rng} kW)"


def name_of(f, v):
    """단계 전체 이름 (카드 제목, 표 행 이름)"""
    if f == "속도":
        return "속도 " + SPEED_LABEL[v]
    if f == "출발 기온":
        return "출발 기온 " + TEMP_LABEL[v]
    if f == "냉난방":
        return "냉난방 " + hv_full(v)
    if f == "출발 후 시간":
        return "출발 후 5분 이내" if v == "5분 이내" else "5분 이후"
    return v


def short_of(f, v):
    """짧은 이름 (1번 영향 크기 표의 최저 → 최고)"""
    if f == "냉난방":
        return "냉난방 " + v.split(" ")[0]
    if f == "속도":
        return SPEED_LABEL[v]
    if f == "출발 기온":
        return TEMP_LABEL[v]
    return name_of(f, v)


def col_of(f, v):
    """조합표 열 머리 이름"""
    if f == "냉난방":
        return v.split(" ")[0]
    if f == "속도":
        return SPEED_LABEL[v]
    if f == "출발 후 시간":
        return "5분 이내" if v == "5분 이내" else "이후"
    if f == "출발 기온":
        return TEMP_LABEL[v]
    return v


def levels_of(season, f):
    return A.order(season, f)


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * (1 - t) + y * t):02x}" for x, y in zip(a, b))


def heat_color(v, mean, thin=False):
    """계절 평균 대비 −80% 파랑 ~ +80% 빨강 연속 색 → (배경, 글자색)"""
    p = v / mean - 1
    t = min(abs(p) / 0.8, 1)
    bg = mix("#f1f2f5", "#d64541" if p >= 0 else "#3d72b8", t)
    if thin:
        bg = mix(bg, "#ffffff", 0.6)
    if not thin and t > 0.55:
        fg = "#ffffff"
    elif p >= 0:
        fg = "#7a1f1f" if t > 0.15 else "#262730"
    else:
        fg = "#1f3f6b" if t > 0.15 else "#262730"
    return bg, fg


def lvl_color(v, mean):
    """단계 카드 윗줄·막대 색: 평균보다 5% 넘게 많으면 빨강, 5% 넘게 적으면 연파랑"""
    return RED if v > mean * 1.05 else ("#8fb3df" if v < mean * 0.95 else "#c9ccd6")


def sgn(v):
    r = round(v)
    return ("+" if r > 0 else "−" if r < 0 else "") + str(abs(r))


def chip(t, bg, fg, extra=""):
    return f"<span style='font-size:12px;padding:3px 8px;border-radius:4px;white-space:nowrap;background:{bg};color:{fg};{extra}'>{t}</span>"


JT = {"이상": ("#fdecec", "#9b2222"), "주의": ("#fff3d6", "#7a5000"), "정상": ("#eef0f4", "#4a4c58")}


def h3(t, size=16):
    return f"<h3 style='margin:0;font-size:{size}px;font-weight:500;color:#262730'>{t}</h3>"


def legend_sq(col, t, round_=False):
    return (f"<span style='display:inline-flex;align-items:center;gap:5px;margin-right:12px'>"
            f"<span style='width:10px;height:10px;border-radius:{'50%' if round_ else '2px'};background:{col}'></span>{t}</span>")
