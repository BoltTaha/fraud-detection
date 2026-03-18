Offline AI Fraud Detection System
=================================

Overview
--------

This project implements a fully offline, **event-driven fraud detection system**
that verifies **Faysal Bank mobile payment screenshots** at a cafeteria counter.

The goal: when a student shows a screenshot at the counter, the system uses the
camera to capture the screen, extract and validate the payment details, detect
editing/tampering, and emit a final decision:

- **Approve** – looks legitimate and fresh
- **Manual Review** – suspicious but not obviously fake
- **Reject** – high-confidence fraud (e.g. duplicate or heavily edited)

The system follows Clean Architecture with strict layering:

- **Presentation layer** – camera capture and a simple console/dashboard output
- **Application layer** – event bus, use cases, orchestration
- **Domain layer** – risk-scoring and fraud logic
- **Infrastructure layer** – OCR, SQLite persistence, image forensics, CNN hook


High-Level Data Flow
--------------------

From the moment a screenshot is shown to the camera to the final decision:

1. **Image input**
   - In the cleaned “single-version” repo, you provide an image frame (from a webcam script, a camera app, or an image file).
   - The fraud pipeline starts when the use case publishes an `ImageCapturedEvent`.

2. **ImageCapturedEvent**
   - `VerifyTransactionUseCase` publishes an `ImageCapturedEvent` to the
     in-memory `EventBus`.

3. **OCR and structured parsing**
   - `EasyOcrExtractor` (`src/infrastructure/ocr/easyocr_extractor.py`) runs
     OCR on the frame.
   - This result is wrapped in an `OCRExtractionCompletedEvent`.

4. **Freshness / time validation**
   - `TimeValidationService` compares the extracted timestamp with `now`.
   - If `now - extracted_time > freshness_minutes` (default 5 minutes),
     a `TimeSuspiciousEvent` is emitted and the risk model later includes a
     penalty (`T_decay`).

5. **Duplicate / uniqueness validation**
   - The application publishes a `DuplicateCheckEvent` with the extracted
     Transaction ID.
   - `SqliteTransactionRepository` (`src/infrastructure/persistence/...`) checks
     a local **SQLite** table of **hashed Transaction IDs**.
     - If the hash already exists → `DuplicateTransactionEvent`
     - If not → it records the new hash and emits a
       `DuplicateCheckPassedEvent`

6. **Tamper / image forensics**
   - If the duplicate check passes, the system runs multiple detectors on the
     captured frame:
     - **ELA (Error Level Analysis)** – `ElaTamperDetector`
     - **Edge analysis (Canny)** – `EdgeTamperDetector`
     - **Noise analysis** – `NoiseTamperDetector`
     - **CNN tamper model (optional)** – `CnnTamperDetector`
   - These are combined into a single `tamper_probability` (F_ELA-like factor)
     and emitted as `TamperProbabilityCalculatedEvent`.

7. **Risk scoring**
   - The `RiskScoringEngine` combines:
     - `F_ELA` – tamper probability (heuristics + optional CNN)
     - `T_decay` – time decay / freshness penalty
     - `D_flag` – duplicate flag (1 if duplicate)
     - `A_mismatch` – amount mismatch flag (future extension)
   - The formula implemented in `RiskScoringEngine`:

     \[
     \text{Risk\_Score} = w_1\cdot F\_{ELA} + w_2\cdot T\_{decay} +
     w_3\cdot D\_{flag} + w_4\cdot A\_{mismatch}
     \]

   - If `D_flag = 1`, the engine **auto-rejects** with a very high finite score
     (e.g. 999) so the result is JSON-safe and dashboard-friendly.

8. **Decision + audit**
   - Depending on the score:
     - **Approve** – `TransactionApprovedEvent`
     - **Reject** – `FraudDetectedEvent`
     - **Manual Review** – `FraudDetectedEvent` with a `manual_review` flag
   - The decision and risk breakdown are recorded in an **audit table** in
     SQLite and logged via **structured logging**.


Pipeline & Database: How It All Works
-------------------------------------

Think of the pipeline as an **assembly line with a few checkpoints**.

**Step 1: The camera & the reader (Smart Router / OCR)**

A student shows their phone to the camera. The system takes a picture and hands it to the **Smart Router** (the multi-app OCR in `easyocr_extractor.py`). The router:

- Reads the text from the image
- Figures out which app it is (EasyPaisa, SadaPay, Meezan, JazzCash, NayaPay, or generic)
- Extracts three things: **Transaction ID**, **Amount**, and **Date & Time**

**Step 2: The fork in the road**

At this point the pipeline makes a critical choice based on what OCR found.

- **Path A — The “happy path” (ID is found)**  
  If the screenshot is a full receipt (e.g. jazzcash.jpeg, easypaisa.jpeg):

  1. **Time check** – The pipeline looks at the extracted Date & Time. If it’s older than the configured window (default 5 minutes), it adds a **time decay** penalty to the risk score.
  2. **Database duplicate check** – The Transaction ID is turned into a **SHA-256 hash** (for privacy). The pipeline asks SQLite: *“Have we seen this ID before?”*
     - **Yes** → The database flags it as a duplicate → **Instant Reject**.
     - **No** → The database saves this new hash in `seen_transactions` so the same receipt cannot be used again.
  3. **Forensics** – The system runs image forensics (ELA, edge detection, noise analysis, optional CNN) to detect if the image was edited.
  4. **Final decision** – The Risk Scoring Engine computes the final score and outputs **Approve**, **Reject**, or **Manual Review**.
  5. **Audit log** – The decision and breakdown are saved in the SQLite `audit_log` table.

- **Path B — The “incomplete screen” path (ID is missing)**  
  If the student shows an “All Done!” or summary screen without a visible Transaction ID (e.g. nayapay2.jpeg, easypaisa2.jpeg):

  - The Smart Router has **no Transaction ID** to extract.
  - The pipeline **stops here**. It does **not** call the database (you cannot check for duplicates without an ID).
  - The system treats it as **Manual Review / Incomplete Screenshot**. The cashier is expected to ask the student to open the **full receipt** with the Transaction ID visible.

**Why this keeps the database safe**

- Only **real, extracted Transaction IDs** are ever hashed and stored. The database is never filled with `None` or garbage from bad or cropped screenshots.
- Once a real ID is stored, it is “locked in.” If the same receipt is shown again later (even with the date edited in Photoshop), the duplicate check will recognize the same hash and **reject it as a duplicate**.


Key Capabilities
----------------

- **Offline-first**: no internet, no external bank APIs, everything runs
  locally on Ubuntu.
- **Event-driven pipeline**: loosely-coupled handlers communicate via the
  in-memory `EventBus`.
- **Multi-app OCR + parsing (Faysal Bank and local wallets)**:
  - Uses EasyOCR + app-specific rules to extract:
    - Transaction ID
    - Amount
    - Date & Time
  - Automatically detects and parses common Pakistani payment apps:
    - **Easypaisa**
    - **JazzCash**
    - **NayaPay**
    - **SadaPay**
    - **Meezan Bank** receipts
    - plus a generic fallback for unknown layouts
  - Parsing patterns are tuned for Faysal Bank–style receipts and local wallet UIs.
- **Incomplete screenshot protection**:
  - If OCR cannot see any Transaction ID (e.g. half screenshot, cropped at the top),
    the pipeline stops early:
    - no SQLite write,
    - no fraud checks,
    - handler logs an `incomplete_screenshot_missing_transaction_id` warning.
- **Local state engine (SQLite)**:
  - Stores **SHA-256 hashes** of Transaction IDs.
  - Enforces uniqueness and prevents:
    - reusing old screenshots
    - duplicate transaction IDs
- **Image forensics**:
  - Error Level Analysis (ELA) for recompression artefacts.
  - Edge density heuristics for suspicious boundaries.
  - Noise pattern analysis for over-smoothed / patched regions.
  - Optional CNN classifier for **real vs edited** screenshots.
- **Risk scoring engine**:
  - Implements the weighted model
    (`w₁ × F_ELA + w₂ × T_decay + w₃ × D_flag + w₄ × A_mismatch`).
  - Uses a very high finite score (e.g. 999) instead of Infinity for hard auto-rejects.
  - Configurable weights via environment variables.
- **Audit and observability**:
  - All decisions are stored in `audit_log` with:
    - timestamp
    - hashed Transaction ID
    - decision
    - risk score
    - JSON breakdown (for analytics / dashboards)


Project Layout (Clean Architecture)
-----------------------------------

Main directories:

- `src/config` – configuration and logging
  - `settings.py` – Pydantic-based `Settings` object for env-config.
  - `logging_config.py` – sets up **structlog** for JSON logs.
- `src/application`
  - `events/` – `EventBus`, all core domain events, and event handlers wiring.
  - `use_cases/` – `VerifyTransactionUseCase` tying everything together.
  - `services/` – cross-cutting application services (e.g. time validation).
- `src/domain`
  - `entities/` – `Transaction`, `RiskAssessment`, `Decision`.
  - `value_objects/` – `TransactionId` with SHA-256 hashing logic.
  - `services` – `RiskScoringEngine`.
- `src/infrastructure`
  - `ocr/` – `EasyOcrExtractor` and `MockOcrExtractor`.
  - `persistence/` – `SqliteTransactionRepository`, models.
  - `forensics/` – ELA, edge, noise, and optional CNN detectors.
- `data/` – local SQLite database file lives here (default: `data/fraud_state.db`).
- `payment-screenshort/` – put screenshots/images here for manual testing.
- `tests/`
  - `unit/` – unit tests.
  - `integration/` – SQLite integration tests.


Getting Started
---------------

1. **Create and activate a virtual environment**:

   ```bash
   cd /home/muhammad-taha/Desktop/fraud-detection
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies** (inside `.venv`):

   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Run unit and integration tests**:

   ```bash
   pytest
   ```

4. **Run the verification pipeline (mock OCR, no camera needed)**:

   ```bash
   python
   ```

   Then run:

   ```python
   from src.bootstrap import build_container

   use_case, handlers = build_container(use_mock_ocr=True)
   use_case.execute(image=None)
   print(handlers.last_result)
   ```

5. **Run the verification pipeline on a real image file** (EasyOCR):

   ```bash
   python
   ```

   ```python
   from pathlib import Path
   import cv2
   from src.bootstrap import build_container

   use_case, handlers = build_container(use_mock_ocr=False)
   frame = cv2.imread(str(Path("payment-screenshort") / "your_image.png"))
   use_case.execute(frame)
   print(handlers.last_result)
   ```

   The pipeline will:

   - Run OCR + structured parsing.
   - Validate timestamp freshness.
   - Check for duplicate Transaction IDs in SQLite.
   - Run ELA + edge + noise + (optional) CNN tamper detection.
   - Compute a risk score and write an **audit record**.
   - Log structured JSON with the final decision.


Configuration (Environment Variables)
-------------------------------------

Configuration is managed via `config/settings.py` using Pydantic. The main
settings and their defaults:

- **Environment / paths**
  - `FRAUD_ENV` – `"dev" | "test" | "prod"` (default: `dev`)
  - `FRAUD_SQLITE_PATH` – path to SQLite DB file (default: `data/fraud_state.db`)
  - `FRAUD_CAMERA_SOURCE` – camera for the scanner: device index (e.g. `0` or `2` for DroidCam USB) or URL (e.g. `http://192.168.1.29:8080/video`). Default: `0`.
  - `FRAUD_TAMPER_MODEL_PATH` – path to CNN model file
    (default: `tamper_cnn.pt`)

- **Risk-scoring weights** (all floats):
  - `FRAUD_W_ELA` – weight for tamper probability (`F_ELA`)
  - `FRAUD_W_TIME_DECAY` – weight for time decay (`T_decay`)
  - `FRAUD_W_DUPLICATE_FLAG` – weight for `D_flag`
  - `FRAUD_W_AMOUNT_MISMATCH` – weight for `A_mismatch`

- **Freshness window**
  - `FRAUD_FRESHNESS_MINUTES` – minutes within which a transaction is
    considered *fresh* (default: 5).

- **V1 vs V2 forensics**
  - `FRAUD_ENABLE_FORENSICS` – if `true`, runs image forensics (ELA, edge, noise, optional CNN). If `false` (default), forensics are skipped for maximum speed; only DB + time checks run. Set to `true` for V2 when tackling fake receipt generators.

- **Logging**
  - `FRAUD_LOG_LEVEL` – e.g. `INFO`, `DEBUG`, `WARNING`.

You can create a `.env` file at the project root:

```env
FRAUD_ENV=prod
FRAUD_FRESHNESS_MINUTES=5
FRAUD_W_ELA=0.4
FRAUD_W_TIME_DECAY=0.2
FRAUD_W_DUPLICATE_FLAG=0.3
FRAUD_W_AMOUNT_MISMATCH=0.1
FRAUD_LOG_LEVEL=INFO
```


How to Use It in a Cafeteria Flow
---------------------------------

**Typical deployment pattern**:

1. A small Ubuntu machine (e.g. NUC) with a webcam points at the counter.
2. Cashier presses a key/button in your runner script to call the use case (see examples above).
3. The system:
   - Captures the smartphone screen when the student shows their payment.
   - Computes the risk and prints/logs the decision.
   - Cashier sees **Approve / Manual Review / Reject** and acts accordingly.

**Run the built-in cafeteria scanner** (camera + Spacebar to scan, Q to quit):

```bash
python run_camera.py
```

The script opens the webcam, shows a live view, and on **Spacebar** runs the full pipeline on the current frame (mirror fix; resize/grayscale for OCR happens inside the pipeline). Decisions are shown as large on-screen banners (APPROVED / REJECTED / MANUAL REVIEW) and printed in the terminal.

**Two-window setup (recommended)** – scanner and dashboard share the same SQLite database:

- **Window 1 – Scanner:** OpenCV camera window (fast, no UI blocking). Writes each decision to `data/fraud_state.db`.
- **Window 2 – Dashboard:** Streamlit web UI that reads from the same DB and shows recent transactions.

Run from the project root in two terminals:

```bash
# Terminal 1: camera (Spacebar = scan, Q = quit)
python run_camera.py

# Terminal 2: dashboard (opens in browser; auto-refresh when you rerun or use Streamlit’s refresh)
streamlit run run_dashboard.py
```

Keep the camera window on one side of the screen and the dashboard (e.g. Chrome) on the other. Every scan updates the database; refresh the dashboard to see new rows.

**Use phone camera over USB (no WiFi, less lag)**

1. **On the phone:** Enable **Developer options** (tap Build number 7 times in Settings), turn on **USB debugging**. Install **DroidCam** from the Play Store.
2. **On Ubuntu:** Install ADB and the DroidCam client + v4l2loopback so the phone appears as a webcam:
   ```bash
   sudo apt install adb linux-headers-$(uname -r) v4l2loopback-dkms
   # Then install DroidCam Linux client from https://droidcam.app/linux/
   ```
3. Connect the phone with a **USB cable**. Open DroidCam on the phone, start the DroidCam client on the laptop, and choose **USB** (not Wi-Fi).
4. The phone camera will show up as an extra video device (e.g. `/dev/video2`). Find the index (e.g. run `v4l2-ctl --list-devices` or try 0, 1, 2).
5. Run the scanner using that device index (no WiFi):
   ```bash
   FRAUD_CAMERA_SOURCE=2 python run_camera.py
   ```
   Replace `2` with the correct index. You can also set `FRAUD_CAMERA_SOURCE=http://IP:8080/video` for IP Webcam over WiFi.


Speed and camera tips for student rush
--------------------------------------

At a cafeteria counter, a 5-second delay per student creates a long line. Two things keep the system **fast** and **readable**:

1. **Preprocess before OCR (smaller = faster)**  
   Before calling `use_case.execute(frame)`:
   - Convert to **grayscale** – less data, faster OCR.
   - **Resize by 50%** – phone cameras are 1080p/4K; OCR does not need that much detail.

2. **Fix mirrored / inverted camera text**  
   Most laptop and front-facing webcams act as a “digital mirror.” Text held up to the camera appears backwards, and OCR cannot read it. **Flip the frame horizontally** right after capture, before OCR or display:

   - Use **`cv2.flip(frame, 1)`** (the `1` means horizontal flip).
   - Pass this flipped frame into your preprocessing and then `use_case.execute(...)`.

The provided **`run_camera.py`** script flips each frame and passes full-resolution color into the pipeline; the pipeline itself creates a smaller grayscale image for OCR and keeps the full-res image for forensics. Use it as the reference for your own camera loop.


Extending and Customizing
-------------------------

- **Support more banks / templates**:
  - Update or extend `StructuredParser` to recognize more text patterns,
    alternative date formats, or different keywords for Transaction ID.

- **Stronger tamper detection**:
  - Train a dedicated tamper CNN and save it as `tamper_cnn.pt`.
  - Then set `FRAUD_TAMPER_MODEL_PATH=tamper_cnn.pt`.

- **Dashboard / analytics**:
  - **`run_dashboard.py`** is a Streamlit app that reads `audit_log` and `seen_transactions` from `data/fraud_state.db`. Run it with `streamlit run run_dashboard.py` alongside `run_camera.py` for a live transaction history. You can extend it to show fraud rate over time, common risk factors, or peak usage times.

- **Multiple counters**:
  - Sync the SQLite DB file across counters, or replace the repository with
    a lightweight local API/server that centralizes duplicate detection.


Security & Privacy
------------------

- All processing is **local and offline** (no outbound requests).
- Transaction IDs are never stored in plaintext:
  - They are normalized and hashed with **SHA-256** via the `TransactionId`
    value object.
- SQLite offers:
  - **ACID** guarantees.
  - A durable audit trail of every decision.
- You can add:
  - File system permissions hardening.
  - Encrypted file systems for `data/` if needed.


Limitations & Next Steps
------------------------

- The CNN tamper module is **optional**:
  - Without the CNN model file, the system falls back to heuristic
    tamper estimation (ELA + edges + noise).
- Camera quality and positioning matter:
  - Very low light, extreme glare, or tiny font sizes can reduce OCR quality.
  - Consider adding a small stand for phones at the counter for consistency.
- Templates:
  - The current parser is tuned generically and may need adaptation for
    specific Faysal Bank layouts or other banks.


Architecture Reference
----------------------

For full diagrams (mermaid), event names, and design rationale, see:

- `.cursor/plans/offline_ai_fraud_detection_6fdfa307.plan.md`

This README focuses on **how to run and extend** the system; the plan file
captures the deeper architectural reasoning and roadmap.

Offline AI Fraud Detection System
=================================

Overview
--------

This project implements a fully offline, event-driven fraud detection system
that verifies Faysal Bank mobile payment screenshots at a cafeteria counter.
It uses a clean, layered architecture:

- Presentation layer for camera capture and a lightweight dashboard
- Application layer with an in-memory event bus and use cases
- Domain layer with core fraud logic and a risk scoring engine
- Infrastructure layer for OCR, SQLite persistence, and image forensics

Key Capabilities
----------------

- Real-time processing of camera frames (single Ubuntu machine)
- OCR extraction of transaction ID, amount, and timestamp from screenshots
- Local state engine backed by SQLite to detect duplicate transaction IDs
- Image forensics (ELA, edges, basic tamper heuristics) and CNN hook
- Risk scoring engine that combines:
  - Tamper probability (F_ELA)
  - Time decay / freshness (T_decay)
  - Duplicate flag (D_flag)
  - Amount mismatch flag (A_mismatch)
- Structured logging and audit trail for each verification

Getting Started
---------------

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Run unit tests:

   ```bash
   pytest
   ```

4. Run the verification pipeline on a single frame (from default camera):

   ```bash
   (use the “mock OCR” or “real image file” example above)
   ```

   This will:
   - Capture one frame from the camera
   - Run OCR + freshness + duplicate + tamper checks
   - Compute a risk score and print the decision to the console

Architecture
------------

See `.cursor/plans/offline_ai_fraud_detection_6fdfa307.plan.md` for the
full architecture description, event diagrams, and roadmap used to build
this implementation.

Security & Privacy
------------------

- All processing is offline on the local Ubuntu machine.
- Transaction IDs are stored as SHA-256 hashes.
- SQLite provides an ACID-compliant local database with an audit trail table.

Limitations
-----------

- The CNN tamper detector is optional. If you don’t provide a model file, the
  system uses heuristic tamper probability.
- Camera access and real-time UI are kept minimal and may need adaptation
  for your specific hardware and environment.

