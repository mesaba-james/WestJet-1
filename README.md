
# Fatigue SPI Checker (Streamlit)

A no-code web app for non-programmers to upload a **Word (.docx)** pairings file and tune hyperparameters to flag legs with higher fatigue risk (WOCL overlap, early reports, deadheads).

## Try it locally

```bash
# 1) Create & activate a virtual env (optional but recommended)
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

# 2) Install deps
pip install -r requirements.txt

# 3) Run
streamlit run streamlit_app.py
```
Then open the URL that Streamlit prints (usually http://localhost:8501).

## Deploy options (no-code for your colleague)

### Option A — Streamlit Community Cloud (free)
1. Push this folder to a **public GitHub repo**.
2. Go to https://streamlit.io/cloud → **New app** → pick your repo/branch → app file: `streamlit_app.py`.
3. Click **Deploy**. Your colleague gets a public URL to upload DOCX and tune sliders.

### Option B — Hugging Face Spaces (free)
1. Create a new Space → **Streamlit** template.
2. Upload `streamlit_app.py` and `requirements.txt`.
3. The Space builds and serves a public URL.

### Option C — Google Colab (no deploy)
- Convert the core logic to a Colab notebook with an upload widget. Good for one-off runs.

### Option D — Desktop app
- Package with PyInstaller to create a clickable `.exe` for Windows users (no Python needed).

## Privacy note
These platforms host your file during processing. If the pairings contain sensitive info, prefer local use or a private Space/Streamlit app with access controls.
