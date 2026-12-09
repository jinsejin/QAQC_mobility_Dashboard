# # BMW i3 데이터 전처리 (전처리 설정표 기준)
# 
# 노션 **전처리 설정표**의 "전처리 가능" 항목만 처리합니다.
# 
# - 원본(`data/Measurement Data/`)은 읽기만 하고 바꾸지 않습니다.
# - 결과는 `preprocessed/` 폴더에 저장합니다.
#   - `trips/TripA01_clean.csv` ~ `TripB38_clean.csv` : 트립별 파일 68개 (원본 70개 중 A30·A31 을 TripA30_31 하나로 합치고, B34 는 트립 전체 제외)
#   - `overview_clean.csv` : 정리된 Overview (트립 1개 = 1행)
#   - `removed_rows.csv` : 지운 행 기록
# - 난방 전력을 바꾼 구간 기록은 `outputs/quality/heater_spike_rule_log.csv` 에 저장합니다.
# - 위에서부터 차례대로 실행하면 됩니다. (전체 약 1분)


# ## 0. 준비
# 라이브러리를 불러오고 폴더 위치를 정합니다. 이 노트북은 `EDA` 폴더 안에 있다고 가정합니다.


from pathlib import Path
import numpy as np
import pandas as pd

PROJECT = Path.cwd().parent if Path.cwd().name == "EDA" else Path.cwd()
RAW = PROJECT / "data" / "Measurement Data"      # 원본 폴더 (읽기만 함)
OUT = PROJECT / "preprocessed"                    # 결과 폴더
TRIP_OUT = OUT / "trips"
TRIP_OUT.mkdir(parents=True, exist_ok=True)

print("원본 폴더:", RAW)
print("결과 폴더:", OUT)


# ## 1. 설정값
# 설정표의 내용을 한곳에 모았습니다. **기준을 바꾸고 싶으면 이 셀만 고치면 됩니다.**


# [트립 A] 일부 트립에만 있는 칼럼 6개 제거 → 공통 22개만 사용
A_DROP = [
    "Requested Coolant Temperature [°C]",
    "Heater Current [A]",
    "Heater Voltage [V]",
    "Heating Power LIN [W]",
    "Coolant Temperature Heatercore [°C]",
    "Coolant Temperature Inlet [°C]",
]

# [트립 B] LIN, 냉각수 유량 제거
B_DROP = [
    "Heating Power LIN [W]",
    "Coolant Volume Flow +500 [l/h]",
]

# [A, B 공통] displayed / min / max SoC 제거
SOC_DROP = ["displayed SoC [%]", "min. SoC [%]", "max. SoC [%)"]

# [EDA 반영] 분석에 쓸 정보가 없는 칼럼 제거
#   Heater Signal: 트립 내내 한 값만 기록됨
#   Requested Heating Power: 85 고정·38,528 W 같은 믿기 어려운 값이 있음
EDA_DROP = ["Heater Signal", "Requested Heating Power [W]"]

# [EDA 반영] B02 0~199.2초: 속도·전류·고도 등이 직선으로 채워진(보간된) 구간 → 삭제 (시작 이상, 끝 미만). 앞부분을 지운 경우 남은 시간을 0초부터 다시 맞춤
BAD_SEGMENT = {"TripB02": (0.0, 199.2)}

# [EDA 반영] B34: 293.1~733.7초 모든 신호가 멈춤(속도 57.9 km/h 고정) → 사용자 결정으로 트립 전체 제외
EXCLUDE_TRIPS = ["TripB34"]

# [EDA 반영] A10 첫 행(0.0초)의 max. Battery Temperature 60.9 °C 는 튄 값 → 이어지는 값 23.0 °C 로 수정
#   (트립, 칼럼, 시각 [s], 바꿀 값)
FIX_VALUE = [("TripA10", "max. Battery Temperature [°C]", 0.0, 23.0)]

# [EDA 반영] A08·A18·A19: 난방 전력(Heating Power CAN)이 믿기 어려움 → 트립 전체 0으로 (사용자 결정)
HEATER_ZERO_TRIPS = ["TripA08", "TripA18", "TripA19"]

# [EDA 반영] 난방 전력 튀는 값 규칙 (가 → 나 순서, 0.1초 간격이라 10초 = 100행)
#   가. 꺼져 있다가 잠깐 켜짐: 앞뒤가 0인 켜짐 구간(>0)이 10초 미만이고 최댓값 4.9 kW 초과 → 그 구간을 0으로
#   나. 약하게 틀던 중 갑자기 튐: 4.9 kW 초과 구간이 10초 미만이고 직전·직후 값이 모두 2.5 kW 미만 → 튀기 직전 값으로
#   트립 처음·끝에 걸친 구간은 앞이나 뒤 값이 없어서 바꾸지 않음
HEATER_SPIKE = {"max_sec": 10, "high_kw": 4.9, "low_kw": 2.5}

# [B38] 속도 칼럼명 오타 수정
RENAME = {"Velocity [km/h]]]": "Velocity [km/h]"}

# [트립 B] Temperature Vent right 가 두 번 나옴 → 하나를 left 로
#   중복되지 않은 칼럼의 순서를 기준으로 맞춤:
#   원본 순서 = Vent right(첫째) → Vent central right → Vent central left → Vent right(마지막)
#   오른쪽 → 가운데 오른쪽 → 가운데 왼쪽 → (왼쪽) 순서이므로 마지막 칼럼을 left 로 바꿈
#   (두 칼럼은 이름 끝 공백 유무로 구분됨: 첫째 = 공백 있음, 마지막 = 공백 없음)
VENT_RENAME = {
    "Temperature Vent right [°C] ": "Temperature Vent right [°C]",
    "Temperature Vent right [°C]":  "Temperature Vent left [°C]",
}

# [B04, B09] 1차 처리: 충전 시작 시각(초)부터 끝까지 제거 → 충전 전 데이터만 사용
#   (노션 확정값: B04 1,050초, B09 3,075초)
CHARGE_CUT = {"TripB04": 1050.0, "TripB09": 3075.0}

# 2차 처리: 마지막 정차가 30초(300행) 이상이면 처음 30초는 남기고, 30초가 넘는 부분부터 정차 끝까지 제거
FINAL_STOP_SEC = 30

# [A30, A31] 이어서 기록된 한 번의 주행 → 하나로 합침
#   (A30 끝과 A31 시작의 SoC·전압·온도가 같음. A31 시간은 A30 끝에 이어 붙임)
MERGE = {"TripA30_31": ["TripA30", "TripA31"]}

# [요약 테이블] 날씨 → 맑음 / 구름 / 비
SKY_MAP = {
    "sunny": "맑음", "dark": "맑음", "sunrise": "맑음", "sunset": "맑음",
    "cloudy": "구름", "slightly cloudy": "구름",
    "rainy": "비", "little rainy": "비", "dark, little rainy": "비",
}

# [요약 테이블] 밝기: 여름 = 낮 / 겨울 = 07:30 ~ 17:30 기준 낮·밤·낮+밤
SUNRISE = "07:30"
SUNSET = "17:30"


# ## 2. 트립 파일 하나 정리하는 함수
# 순서: 읽기 → 칼럼 이름 정리 → 칼럼 제거 → (B04·B09) 충전 구간 제거 → (B02) 직선 보간 구간 제거 후 시간을 0초부터 다시 맞춤 → 마지막 정차 30초 초과분 제거 → SoC=0 행 제거 → (A10) 튄 값 수정 → Trip · HVAC Power 칼럼 추가
# 
# 히터 0 처리(A08·A18·A19)와 난방 전력 가·나 규칙은 A30·A31을 합친 뒤에 적용해야 하므로 3번 저장 단계에서 처리합니다. 그 뒤 HVAC Power를 다시 계산합니다.


def runs(mask):
    """True 가 이어진 구간의 (시작, 끝+1) 위치 목록"""
    m = np.r_[False, mask, False].astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def heater_spike_rule(v):
    """난방 전력 배열 v 에 가·나 규칙 적용 → (바꾼 배열, 바꾼 구간 목록)"""
    v = v.copy()
    n = len(v)
    max_rows = int(HEATER_SPIKE["max_sec"] / 0.1)      # 10초 = 100행
    high, low = HEATER_SPIKE["high_kw"], HEATER_SPIKE["low_kw"]
    log = []
    for s, e in runs(v > 0):                           # 가. 잠깐 켜짐 → 0
        if s == 0 or e == n:                           # 트립 처음·끝에 걸치면 건너뜀
            continue
        if e - s < max_rows and v[s:e].max() > high:
            log.append(("가", s, e, v[s:e].max(), 0.0))
            v[s:e] = 0.0
    for s, e in runs(v > high):                        # 나. 약하게 틀다 튐 → 직전 값
        if s == 0 or e == n:
            continue
        if e - s < max_rows and v[s - 1] < low and v[e] < low:
            log.append(("나", s, e, v[s:e].max(), v[s - 1]))
            v[s:e] = v[s - 1]
    return v, log


def clean_trip(path):
    trip = path.stem                       # 예: "TripA01"
    df = pd.read_csv(path, sep=";", encoding="latin1")
    n_raw = len(df)
    removed = []                           # 지운 행 기록

    # (1) 이름 없는 빈 열 제거 (A11: 줄 끝에 ; 가 하나 더 있어서 생긴 열)
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]

    # (2) 칼럼 이름 정리: Vent 이름 변경 → 앞뒤 공백 제거 → 오타 수정
    df = df.rename(columns=VENT_RENAME)
    df.columns = df.columns.str.strip()
    df = df.rename(columns=RENAME)

    # (3) 칼럼 제거
    drop_cols = (A_DROP if trip.startswith("TripA") else B_DROP) + SOC_DROP + EDA_DROP
    df = df.drop(columns=drop_cols, errors="ignore")   # 없는 칼럼은 그냥 넘어감

    # (4) B04, B09 1차 처리: 충전 시작 시각부터 끝까지 제거
    if trip in CHARGE_CUT:
        cut = CHARGE_CUT[trip]
        after = df["Time [s]"] >= cut
        removed.append([trip, "충전 구간", cut, df["Time [s]"].max(), int(after.sum())])
        df = df[~after]

    # (4-2) 직선 보간·멈춤 구간 제거 (B02 0~199.2초)
    if trip in BAD_SEGMENT:
        start, end = BAD_SEGMENT[trip]
        bad = (df["Time [s]"] >= start) & (df["Time [s]"] < end)
        removed.append([trip, "직선 보간·멈춤 구간", start, end, int(bad.sum())])
        df = df[~bad]
        # 앞부분을 지웠으면 시간이 0초부터 시작하도록 다시 맞춤 (B02: 199.2초 → 0.0초)
        if start == 0:
            shift = df["Time [s]"].iloc[0]
            df = df.assign(**{"Time [s]": (df["Time [s]"] - shift).round(1)})
            removed.append([trip, f"시간 다시 맞춤: 남은 첫 행 {shift}초 → 0.0초", shift, shift, 0])

    # (5) 2차 처리: 마지막 정차가 30초 이상이면 30초 이후 부분 제거
    moving = df.index[df["Velocity [km/h]"] > 0]       # 차가 움직인 행
    if len(moving) > 0:
        last_move = moving[-1]
        stop = df.loc[last_move:].iloc[1:]             # 마지막으로 움직인 뒤의 행들
        keep = int(FINAL_STOP_SEC / 0.1)               # 30초 = 300행 (0.1초 간격)
        if len(stop) > keep:
            extra = stop.iloc[keep:]                   # 정차 30초가 넘는 부분
            removed.append([trip, "마지막 정차 30초 초과분", extra["Time [s]"].min(), extra["Time [s]"].max(), len(extra)])
            df = df.drop(extra.index)

    # (6) SoC = 0 인 쓰레기값 행 제거 (B14 마지막 1행, 노션 '해결됨' 3-3)
    zero = df["SoC [%]"] == 0
    if zero.any():
        removed.append([trip, "SoC = 0 쓰레기값", df.loc[zero, "Time [s]"].min(), df.loc[zero, "Time [s]"].max(), int(zero.sum())])
        df = df[~zero]

    # (6-2) 튄 값 수정 (A10 첫 행 max. Battery Temperature)
    for fix_trip, col, sec, new in FIX_VALUE:
        if trip == fix_trip:
            hit = df["Time [s]"].round(1) == sec
            old = df.loc[hit, col].iloc[0]
            df.loc[hit, col] = new
            removed.append([trip, f"값 수정: {col} {old} → {new}", sec, sec, 0])

    # (7) 칼럼 추가: 트립 이름, HVAC 전력(= 난방 CAN + 에어컨)
    #     여름에도 히터, 겨울에도 에어컨 기록이 있을 수 있어서 계절과 상관없이 항상 합침
    #     (원래 두 칼럼도 그대로 남겨서 따로 비교할 수 있음)
    df.insert(0, "Trip", trip)
    df["HVAC Power [kW]"] = df["Heating Power CAN [kW]"] + df["AirCon Power [kW]"]

    return df, n_raw, removed


# ## 3. 트립 정리하고 저장 (A30 + A31 합치고 B34 제외해서 68개)
# 각 트립을 정리하고, A30·A31은 하나로 합친 뒤 `preprocessed/trips/` 에 저장하고, 요약표에 쓸 값(시간·거리·SoC·배터리 온도)도 같이 계산합니다.
# 
# - 거리 = 모든 행의 (속도 ÷ 3.6 × 0.1초) 합 ÷ 1000 → km
# - SoC 차이 = 시작 SoC − 끝 SoC (예: 80% → 75% 이면 5%p)
# - SoC 가 비어 있는 행은 그대로 두고, 값이 있는 첫 행·마지막 행을 씁니다.
# - A08·A18·A19는 난방 전력을 트립 전체 0으로 바꾸고, 모든 트립에 난방 전력 가·나 규칙을 적용한 뒤 HVAC Power를 다시 계산합니다.


summary_rows = []
removed_all = []

cleaned = {}                               # 트립 이름 → 정리된 표

for path in sorted(RAW.glob("Trip*.csv")):
    # B34 처럼 트립 전체를 쓰지 않기로 한 파일은 건너뜀 (기록만 남김)
    if path.stem in EXCLUDE_TRIPS:
        n_raw = len(pd.read_csv(path, sep=";", encoding="latin1"))
        removed_all.append([path.stem, "트립 전체 제외", None, None, n_raw])
        print(f"{path.stem}: 트립 전체 제외 ({n_raw:,}행)")
        continue
    df, n_raw, removed = clean_trip(path)
    cleaned[path.stem] = df
    removed_all += removed
    print(f"{path.stem}: {n_raw:,}행 → {len(df):,}행, {df.shape[1]}열")

# A30 + A31 합치기: A31 의 시간에 (A30 마지막 시각 + 0.1초)를 더해서 이어 붙임
for new_name, (first, second) in MERGE.items():
    a = cleaned.pop(first)
    b = cleaned.pop(second).copy()
    b["Time [s]"] = (b["Time [s]"] + a["Time [s]"].iloc[-1] + 0.1).round(1)
    merged = pd.concat([a, b], ignore_index=True)
    merged["Trip"] = new_name
    cleaned[new_name] = merged
    print(f"{first} + {second} → {new_name}: {len(merged):,}행 (A31 은 {b['Time [s]'].iloc[0]}초부터)")

# 난방 전력 정리 → HVAC Power 다시 계산 → 저장하고 요약값 계산
CAN = "Heating Power CAN [kW]"
spike_rows = []                            # 바꾼 구간 기록 (한 행 = 구간 하나)
for trip in sorted(cleaned):
    df = cleaned[trip]

    # (a) 히터 0 처리 (A08·A18·A19, 사용자 결정)
    if trip in HEATER_ZERO_TRIPS:
        n_on = int((df[CAN] > 0).sum())
        df[CAN] = 0.0
        removed_all.append([trip, f"값 수정: {CAN} 트립 전체 0 ({n_on}행이 0보다 컸음)", df["Time [s]"].iloc[0], df["Time [s]"].iloc[-1], 0])

    # (b) 난방 전력 튀는 값 규칙 가·나
    new_can, log = heater_spike_rule(df[CAN].to_numpy(dtype=float))
    if log:
        t = df["Time [s]"].to_numpy()
        for rule, s, e, peak, fill in log:
            spike_rows.append([trip, rule, t[s], t[e - 1], e - s, round(peak, 3), round(fill, 3)])
        df[CAN] = new_can
        for rule in ["가", "나"]:
            hit = [x for x in log if x[0] == rule]
            if hit:
                removed_all.append([trip, f"값 수정: 난방 전력 규칙 {rule} {len(hit)}구간", t[hit[0][1]], t[hit[-1][2] - 1], 0])

    # (c) HVAC 전력 다시 계산 (= 난방 CAN + 에어컨)
    df["HVAC Power [kW]"] = df[CAN] + df["AirCon Power [kW]"]
    cleaned[trip] = df
    df.to_csv(TRIP_OUT / f"{trip}_clean.csv", index=False, encoding="utf-8-sig")

    soc = df["SoC [%]"].dropna()
    temp = df["Battery Temperature [°C]"]
    summary_rows.append({
        "Trip": trip,
        "Duration [min]": (df["Time [s]"].iloc[-1] - df["Time [s]"].iloc[0] + 0.1) / 60,
        "Distance [km]": (df["Velocity [km/h]"] / 3.6 * 0.1).sum() / 1000,
        "SoC Start [%]": soc.iloc[0],
        "SoC End [%]": soc.iloc[-1],
        "SoC Diff [%p]": soc.iloc[0] - soc.iloc[-1],
        "Battery Temp Start [°C]": temp.iloc[0],
        "Battery Temp End [°C]": temp.iloc[-1],
        "Battery Temp Diff [°C]": temp.iloc[-1] - temp.iloc[0],
    })

print("저장한 트립 파일:", len(cleaned), "개")

QUALITY = PROJECT / "outputs" / "quality"
QUALITY.mkdir(parents=True, exist_ok=True)
spike_df = pd.DataFrame(spike_rows, columns=["Trip", "규칙", "시작 [s]", "끝 [s]", "바꾼 행 수", "원래 최댓값 [kW]", "바꾼 값 [kW]"])
spike_df.to_csv(QUALITY / "heater_spike_rule_log.csv", index=False, encoding="utf-8-sig")
print(spike_df.groupby("규칙").agg(구간=("Trip", "size"), 행=("바꾼 행 수", "sum"), 트립=("Trip", "nunique")))
trip_summary = pd.DataFrame(summary_rows)
removed_df = pd.DataFrame(removed_all, columns=["Trip", "이유", "시작 [s]", "끝 [s]", "지운 행 수"])
removed_df.to_csv(OUT / "removed_rows.csv", index=False, encoding="utf-8-sig")
removed_df


# ## 4. Overview(요약 테이블) 정리
# - A30 · A31 은 한 행(TripA30_31)으로 합침
# - 빈 행 · 빈 칼럼 · 이름 없는 SoC 차이 칼럼 · Fan 제거
# - 날짜: B03~B06 의 `2019_12_08_...` 형식을 통일한 뒤 날짜형으로 변환
# - 날씨 → 날씨(맑음/구름/비) + 밝기(낮/밤/낮+밤)
# - 시간 · 거리 · SoC(시작·끝·차이) · 배터리 온도(시작·끝·차이)는 3번에서 CSV 로 다시 계산한 값으로 교체
#   (B04·B09 충전 구간, B28 마지막 정차를 뺀 값이 반영됨)


ov = pd.read_excel(RAW / "Overview.xlsx")

# (1) 빈 행 제거: Trip 칸이 비어 있는 행
ov = ov[ov["Trip"].notna()]

# (1-1) 트립 전체 제외한 트립(B34)의 행도 뺌
ov = ov[~ov["Trip"].isin(EXCLUDE_TRIPS)]

# (1-2) 합친 트립: 첫 트립(A30) 행만 남기고 이름을 바꿈 (출발 시각·날씨 등은 A30 값)
for new_name, (first, second) in MERGE.items():
    ov = ov[ov["Trip"] != second]
    ov.loc[ov["Trip"] == first, "Trip"] = new_name

# (2) 칼럼 제거: 이름 없는 칼럼(빈 칼럼, SoC 차이), Fan, 그리고 CSV 값으로 바꿀 칼럼
ov = ov.drop(columns=[
    "Unnamed: 8", "Unnamed: 13", "Fan",
    "Battery State of Charge (Start)", "Battery State of Charge (End)",
    "Battery Temperature (Start) [°C]", "Battery Temperature (End)",
    "Distance [km]", "Duration [min]",
])

# (3) 날짜: '2019_12_08_09-38-26' → '2019-12-08_09-38-26' 로 맞춘 뒤 날짜형으로
ov["Date"] = ov["Date"].astype(str).str.replace(r"^(\d{4})_(\d{2})_(\d{2})_", r"\1-\2-\3_", regex=True)
ov["Date"] = pd.to_datetime(ov["Date"], format="%Y-%m-%d_%H-%M-%S")

# (4) CSV 로 다시 계산한 값 붙이기
ov = ov.merge(trip_summary, on="Trip", how="left")

# (5) 날씨: 원래 값은 Weather (raw) 로 남기고 맑음/구름/비 로 바꿈
ov = ov.rename(columns={"Weather": "Weather (raw)"})
ov["Weather"] = ov["Weather (raw)"].str.strip().map(SKY_MAP)

# (6) 밝기: 출발~도착 시각으로 판단 (도착 = 출발 + 주행 시간)
def brightness(row):
    if row["Trip"].startswith("TripA"):        # 여름은 모두 낮
        return "낮"
    start = row["Date"].strftime("%H:%M")
    end = (row["Date"] + pd.Timedelta(minutes=row["Duration [min]"])).strftime("%H:%M")
    if SUNRISE <= start and end <= SUNSET:
        return "낮"
    if end <= SUNRISE or start >= SUNSET:
        return "밤"
    return "낮+밤"

ov["Brightness"] = ov.apply(brightness, axis=1)

ov.to_csv(OUT / "overview_clean.csv", index=False, encoding="utf-8-sig")
ov.head()


# ## 5. 결과 확인


print("트립 파일 수:", len(list(TRIP_OUT.glob("*_clean.csv"))))
print("Overview 행 수:", len(ov))
print()
print(ov["Weather"].value_counts(dropna=False))
print()
print(pd.crosstab(ov["Trip"].str[4], ov["Brightness"]))   # A = 여름, B = 겨울
print()
print(ov.loc[ov["Trip"].isin(["TripA30_31", "TripB04", "TripB09", "TripB28"]),
             ["Trip", "Duration [min]", "Distance [km]", "SoC Start [%]", "SoC End [%]", "SoC Diff [%p]"]])
