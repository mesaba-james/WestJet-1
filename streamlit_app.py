
import io
import re
import json
import math
from datetime import datetime, time, timedelta
from typing import List, Dict, Optional

import pandas as pd
import streamlit as st
from docx import Document

st.set_page_config(page_title="Fatigue SPI Checker", layout="wide")

st.title("✈️ Fatigue SPI Checker (DOCX Pairings)")
st.caption("Upload a Word (.docx) file containing flight pairings. Tune thresholds to flag fatigue risks.")

# -----------------------------
# Parsing
# -----------------------------

LEG_RE = re.compile(
    r'(?P<flt>(?:DH_)?\\d{3,6})\\s+'
    r'(?P<dep>[A-Z]{3})\\s+'
    r'(?P<arr>[A-Z]{3})\\s+'
    r'(?P<dep_time>\\d{1,2}:\\d{2})\\s+'
    r'(?P<arr_time>\\d{1,2}:\\d{2})\\s+'
    r'(?P<blk>\\d+h\\d{2})?'
    r'(?:\\s+(?P<tog>\\d+h\\d{2}|\\*))?'
    r'(?:\\s+(?P<duty>\\d+h\\d{2}))?'
)

HEADER_TRIGGERS = ("FLT#", "DEP", "ARR", "BLK")  # scan starts after we see a header line with these tokens

def parse_docx(file_bytes: bytes) -> List[Dict]:
    doc = Document(io.BytesIO(file_bytes))
    lines = []
    for p in doc.paragraphs:
        t = p.text
        if t:
            for ln in t.splitlines():
                ln = ln.strip()
                if ln:
                    lines.append(ln)

    in_block = False
    rows = []
    for line in lines:
        if all(tok in line for tok in HEADER_TRIGGERS):
            in_block = True
            continue
        if in_block:
            if set(line.strip()) <= set("_-"):
                in_block = False
                continue
            if "RPT" in line or "RLS" in line:
                continue
            m = LEG_RE.search(line)
            if m:
                d = m.groupdict()
                rows.append({
                    "FLT#": (d.get("flt") or "").strip() or None,
                    "DEP": (d.get("dep") or "").strip() or None,
                    "ARR": (d.get("arr") or "").strip() or None,
                    "DEP_TIME": (d.get("dep_time") or "").strip() or None,
                    "ARR_TIME": (d.get("arr_time") or "").strip() or None,
                    "BLK": (d.get("blk") or "").strip() or None,
                    "TOG": None if ((d.get("tog") or "").strip() in ("", "*")) else (d.get("tog") or "").strip(),
                    "DUTY": (d.get("duty") or "").strip() or None,
                    # More fields can be added here (pairing ID, duty #) if present in source
                })
    return rows

# -----------------------------
# Time helpers
# -----------------------------

def hhmm_to_minutes(hhmm: str) -> Optional[int]:
    try:
        parts = hhmm.split(":")
        h = int(parts[0]); m = int(parts[1])
        return h*60 + m
    except Exception:
        return None

def hHxx_to_minutes(hHxx: Optional[str]) -> Optional[int]:
    if not hHxx:
        return None
    m = re.match(r"(?P<h>\\d+)h(?P<m>\\d{2})", hHxx)
    if not m:
        return None
    return int(m.group("h"))*60 + int(m.group("m"))

def minutes_to_hhmm(mm: int) -> str:
    h = mm // 60; m = mm % 60
    return f"{h:02d}:{m:02d}"

def wrap_interval(start_min: int, end_min: int) -> List[range]:
    # Return ranges covering start..end possibly crossing midnight
    if start_min <= end_min:
        return [range(start_min, end_min+1)]
    else:
        return [range(start_min, 1440), range(0, end_min+1)]

def overlap_minutes(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    total = 0
    for ar in wrap_interval(a_start, a_end):
        for br in wrap_interval(b_start, b_end):
            start = max(ar.start, br.start)
            end = min(ar.stop-1, br.stop-1)
            if end >= start:
                total += (end - start + 1)
    return total

# -----------------------------
# Sidebar controls (hyperparameters)
# -----------------------------

st.sidebar.header("Hyperparameters")
wocl_start = st.sidebar.time_input("WOCL start (local)", time(2,0))
wocl_end = st.sidebar.time_input("WOCL end (local)", time(5,59))
early_threshold = st.sidebar.time_input("Early report before (local)", time(6,0))

wocl_weight = st.sidebar.slider("Weight: per hour in WOCL", 0.0, 3.0, 1.0, 0.25)
early_weight = st.sidebar.slider("Weight: early report", 0.0, 3.0, 1.0, 0.25)
dh_penalty = st.sidebar.slider("Penalty: deadhead leg", 0.0, 2.0, 0.0, 0.25)

risk_cut_yellow = st.sidebar.slider("Risk threshold: YELLOW (≥)", 0.0, 10.0, 2.0, 0.5)
risk_cut_red = st.sidebar.slider("Risk threshold: RED (≥)", 0.0, 10.0, 4.0, 0.5)

st.sidebar.caption("Tip: These are illustrative weights/cuts. Tune for your operation or align to Part 117/FRMS logic.")

# -----------------------------
# File upload
# -----------------------------

uploaded = st.file_uploader("Upload a DOCX pairings file", type=["docx"])

sample_hint = st.expander("Need a sample DOCX?")
with sample_hint:
    st.write("Use the example document you already generated. If you need another one, ask and I'll share code to create it.")

if uploaded:
    rows = parse_docx(uploaded.read())
    if not rows:
        st.error("No legs parsed. Ensure your DOCX has a header row with 'FLT# DEP ARR ... BLK TOG DUTY' and leg lines below.")
        st.stop()

    df = pd.DataFrame(rows)

    # Compute features
    ws = wocl_start.hour*60 + wocl_start.minute
    we = wocl_end.hour*60 + wocl_end.minute
    df["dep_min"] = df["DEP_TIME"].apply(hhmm_to_minutes)
    df["arr_min"] = df["ARR_TIME"].apply(hhmm_to_minutes)
    # If arrival time < dep time, assume arrival next day
    df["arr_min_adj"] = df.apply(lambda r: r["arr_min"] + (1440 if (r["arr_min"] is not None and r["dep_min"] is not None and r["arr_min"] < r["dep_min"]) else 0), axis=1)
    df["duty_min"] = df["DUTY"].apply(hHxx_to_minutes)
    df["blk_min"] = df["BLK"].apply(hHxx_to_minutes)
    df["tog_min"] = df["TOG"].apply(hHxx_to_minutes)

    # WOCL overlap per leg using scheduled times
    def calc_wocl_overlap(row):
        if row["dep_min"] is None or row["arr_min_adj"] is None:
            return None
        return overlap_minutes(row["dep_min"], row["arr_min_adj"], ws, we)
    df["wocl_min"] = df.apply(calc_wocl_overlap, axis=1)
    df["wocl_hr"] = df["wocl_min"].apply(lambda m: (m/60.0) if m is not None else 0.0)

    # Early report (we don't have per-duty report times; approximate with first leg dep)
    et = early_threshold.hour*60 + early_threshold.minute
    df["early_report"] = df["dep_min"].apply(lambda m: (m is not None and m < et))

    # Deadhead flag
    df["deadhead"] = df["FLT#"].astype(str).str.startswith("DH_")

    # Simple fatigue score (illustrative)
    df["fatigue_score"] = (
        df["wocl_hr"] * wocl_weight +
        df["early_report"].astype(int) * early_weight +
        df["deadhead"].astype(int) * dh_penalty
    )

    # Risk banding
    def band(x):
        if x >= risk_cut_red: return "RED"
        if x >= risk_cut_yellow: return "YELLOW"
        return "GREEN"
    df["risk"] = df["fatigue_score"].apply(band)

    # Show results
    st.subheader("Parsed Legs")
    st.dataframe(df[["FLT#", "DEP", "ARR", "DEP_TIME", "ARR_TIME", "BLK", "TOG", "DUTY"]])

    st.subheader("Fatigue Features & Score")
    st.dataframe(df[[
        "FLT#", "DEP", "ARR",
        "wocl_hr", "early_report", "deadhead",
        "fatigue_score", "risk"
    ]])

    # Downloads
    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button("Download full results (CSV)", csv, file_name="fatigue_results.csv", mime="text/csv")

    json_bytes = json.dumps(df.to_dict(orient="records"), indent=2).encode("utf-8")
    st.download_button("Download full results (JSON)", json_bytes, file_name="fatigue_results.json", mime="application/json")

    # Summary
    st.subheader("Summary")
    counts = df["risk"].value_counts().reindex(["RED","YELLOW","GREEN"], fill_value=0)
    st.write(dict(counts))
else:
    st.info("Upload a .docx to begin.")
