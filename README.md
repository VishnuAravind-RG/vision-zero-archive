# VISION-ZERO
### Real-Time Traffic-Sign ADAS with Tamper-Evident Alerting

[![CI](https://github.com/VishnuAravind-RG/vision-zero/actions/workflows/ci.yml/badge.svg)](https://github.com/VishnuAravind-RG/vision-zero/actions/workflows/ci.yml)

A distributed computer-vision driver-assistance pipeline: it detects traffic signs from a live camera feed, tracks each one across frames, estimates distance and time-to-collision, and streams cryptographically tamper-evident alerts to a live dashboard over Kafka.

![VISION-ZERO tracking a lead vehicle on real dashcam footage, showing the ego-path corridor, live distance, closing speed, and severity-colored bounding boxes](docs/demo.gif)

*Running on real public-domain dashcam footage — not simulated. Full write-up in [Demo](#demo) below.*

---

## Review an archived dashboard session

Use Python 3.10+ from the repository root. This path needs only the standard library.
The badge above links to the active project. These commands use this snapshot.

```sh
python tools/session_report.py tools/cards.json report.html
python -m unittest discover -s tools -p test_session_report.py
```

Expect `Saved 2 groups to report.html`. Open the file locally. Track 0 has two
cards, one breach and a minimum time to collision of 1.2 seconds. Yield has
no estimate. Replace the fixture with JSON from **Export audit** in the
[dashboard](src/dashboard_server.py). Choose a fresh output name on each run.
A malformed card stops conversion with its position.

Groups use both track ID and label within one export. Untracked cards stay
separate. Counts reflect displayed cards, including simulated and rejected
events. The report omits proof fields and makes no safety or verification
decision. Keep exports and reports local.

## What It Does

```
camera ──► YOLOv8 detect ──► SORT track ──► Kalman distance/TTC ──► HMAC sign ──► Kafka ──► dashboard verify
```

1. **Detect** — YOLOv8 finds driver-relevant objects in each frame.
2. **Track** — a SORT tracker (Kalman filter + Hungarian matching on IoU) gives each object a stable ID, so the system reasons about *one sign getting closer* rather than a stream of unrelated boxes.
3. **Estimate** — per-track Kalman filters smooth the monocular distance estimate; the filter's velocity state yields closing speed and **time-to-collision**.
4. **Alert** — when a sign crosses a distance or TTC threshold, an alert is signed with HMAC-SHA256 and published to Kafka.
5. **Verify** — the dashboard recomputes the HMAC in constant time and visibly rejects anything that doesn't match.

A separate optical-flow check flags dominant oncoming motion (wrong-way driving).

---

## Demo

Run the pipeline over real dashcam footage and get an annotated video plus a JSON alert report:

```bash
python scripts/fetch_demo_assets.py --only dashcam
python scripts/run_video.py assets/dashcam.ogv --start 2650 --max-frames 500
```

Measured result on that clip (CPU, Python 3.11, YOLOv8n @ 320px):

```
Processed 500 frames in 18.8s (26.5 FPS)
Tracked detections by class: {'CAR': 758, 'PEDESTRIAN': 94, 'TRAFFIC LIGHT': 81}
Alerts raised: 28   (WARNING 22, CRITICAL 6)
```

A single lead vehicle tracked continuously as it is approached — one stable ID, monotonically closing distance, coherent TTC:

```
t=101.2s  CAR #72  30.0m  TTC 8.1s  WARNING
t=102.3s  CAR #72  27.1m  TTC 12.1s WARNING
t=103.3s  CAR #72  23.7m  TTC 7.7s  WARNING
t=104.3s  CAR #72  21.0m  TTC 7.8s  WARNING
```

Or watch it live in the dashboard, with the real feed replacing the built-in simulator:

```bash
python src/dashboard_server.py --video assets/dashcam.ogv --no-kafka
```

The overlay draws the **ego corridor** (the trapezoid ahead of the vehicle), boxes every tracked
object with its ID, class, range and closing speed, and colours by severity. Objects outside the
corridor are tracked and drawn muted but never raise an alert.

> **On the numbers.** Distance is a monocular estimate from bounding-box width and assumes a
> calibrated focal length and canonical object sizes. The demo clip is public CC0 dashcam footage
> with an unknown camera, so absolute ranges are indicative rather than survey-grade — calibrate
> with `scripts/benchmark.py --calibrate` for real use. The tracking, filtering, in-path selection
> and alerting logic are exactly what runs on a live camera.

---

## Quick Start

You do **not** need a camera or a GPU to see this work.

```bash
git clone https://github.com/VishnuAravind-RG/vision-zero.git
cd vision-zero
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Core logic only -- no torch, no OpenCV. Installs in seconds.
pip install -r requirements-dev.txt
pytest                                              # 105 tests

# Watch the full alerting pipeline run on simulated approaches
python scripts/road_simulator.py --scenarios 3 --no-kafka --fast
```

Expected output:

```
Approaching STOP SIGN from 73m at 60 km/h (track #1000)
ALERT STOP SIGN id=1000 dist=3338cm ttc=1.95s conf=86.0% severity=CRITICAL
ALERT STOP SIGN id=1000 dist=1607cm ttc=0.91s conf=91.1% severity=CRITICAL
```

### Full pipeline

```bash
pip install -r requirements.txt          # adds ultralytics, OpenCV, Kafka client
cp .env.example .env                     # then set ZK_SECRET_KEY
make kafka                               # Kafka + Zookeeper via Docker
make dashboard                           # http://localhost:5000
make run                                 # edge pipeline (needs a camera)
```

> **Windows note.** `pip install -r requirements.txt` pulls in `torch` (via `ultralytics`), which ships with
> deeply nested asset paths. If your clone sits far down a long path — commonly inside a synced OneDrive
> folder — the install can fail with `WinError 206: The filename or extension is too long`, even though
> `requirements-dev.txt` installs fine. If you hit this, create the virtual environment somewhere short
> instead (e.g. `C:\venvs\vision-zero`) and point your editor/terminal at that interpreter; the project
> itself doesn't need to live there, only the `.venv`. `make` also isn't available in a stock PowerShell —
> either run the command each target expands to directly (see `Makefile`), or use it from Git Bash/WSL.

Demo the integrity check without a camera:

```bash
python scripts/demo_fire.py              # dashboard shows PROOF VALID
python scripts/demo_fire.py --tamper     # dashboard shows TAMPERED - REJECTED
```

---

## Architecture

| Stage | Module | Responsibility |
|---|---|---|
| Ingest & detect | `src/extractor.py` | Camera I/O, YOLO inference, frame wiping, optical-flow wrong-way check |
| Class mapping | `src/geometry.py` | Model class → canonical event, monocular distance estimation |
| Tracking | `src/sort_tracker.py` | SORT: per-object Kalman filter + IoU association |
| Filtering | `src/kalman.py` | Dependency-free linear Kalman filter (Joseph-form update) |
| Decision | `src/intent_engine.py` | Distance smoothing, TTC, severity, per-track cooldown |
| Egress | `src/kafka_egress.py` | HMAC signing, topic routing, offline degradation |
| Dashboard | `src/dashboard_server.py` | Kafka consumer, proof verification, live UI |

**Topic routing:** breaching alerts go to `fleet_hr_topic`, advisory alerts to `maps_api_topic`; the dashboard subscribes to both plus the primary `vision_zero_alerts` topic used by the demo scripts.

---

## What the Stock Model Can Actually Detect

`yolov8n.pt` ships with **COCO** weights, which contain exactly three driver-relevant classes:

| COCO class | Reported as |
|---|---|
| `stop sign` | STOP SIGN |
| `traffic light` | TRAFFIC LIGHT |
| `person` | PEDESTRIAN |

COCO has **no** "speed limit", "no entry", "yield" or "school zone" class. To detect real regulatory signs, train or download a traffic-sign model (GTSRB, Mapillary Traffic Sign) and set `MODEL_PATH` — any class it reports is accepted automatically.

> An earlier version of this project filtered detections against a list of eight sign names. Because the model could never emit six of them, those entries silently matched nothing while the README advertised full support. See [Project History](#project-history).

---

## How Detection Works

Distance comes from the pinhole relation:

```
distance_cm = (real_world_width_cm × focal_length_px) / bbox_width_px
```

Real-world width is per class (a traffic light is narrower than a stop sign, so the same pixel width means it is closer). Calibrate focal length for your camera:

```bash
python scripts/benchmark.py --calibrate <known_distance_cm> <measured_px_width> <real_width_cm>
```

That raw estimate is far too noisy to differentiate directly — a few pixels of box jitter swings it by tens of centimetres. Each track therefore gets a constant-velocity Kalman filter over distance, and TTC comes from the filter's velocity state:

```
TTC_seconds = smoothed_distance_cm / (closing_speed_cm_per_frame × fps)
```

TTC is withheld until the filter has ≥5 measurements, since an unconverged velocity estimate otherwise produces a wild TTC and a spurious CRITICAL alert while the sign is still far away.

**Thresholds** (all configurable, in centimetres):

| Condition | Default | Result |
|---|---|---|
| distance < 3000cm (30m) | advisory | `WARNING` |
| distance < 1500cm (15m) | escalated | `CRITICAL` |
| TTC < 2.0s | escalated | `CRITICAL` + `breached` |

A per-track cooldown prevents one approach from firing an alert every frame.

---

## The Integrity Model

Every alert carries an HMAC-SHA256 over `SIGN_{camera_id}_{timestamp}`, keyed by a shared secret. The dashboard recomputes it and compares with `hmac.compare_digest` (constant-time), rejecting anything that fails.

This detects corruption and forgery in transit. It is **a message authentication code, not a zero-knowledge proof** — the `zk_proof` field name is historical, kept for wire compatibility. It does not provide privacy, and because both ends share one secret it authenticates the *channel*, not a specific producer. Per-node keypairs and signed timestamps to prevent replay would be the next step.

---

## Testing

```bash
make test          # 105 tests
make cov           # with coverage report
make lint          # ruff
```

Core-logic coverage: `geometry` 100%, `intent_engine` 98%, `kalman` 97%, `sort_tracker` 96%.

The suite needs only numpy + python-dotenv, so it runs in CI in seconds without downloading torch. CI additionally runs the whole suite **without scipy** installed, to prove the tracker's greedy-matching fallback works.

Notable regression tests:

- `test_integrity.py` — producer/verifier round-trip, single-bit tamper detection, replayed timestamps
- `test_sort_tracker.py::test_detections_are_not_applied_to_the_wrong_track` — track index misalignment
- `test_intent_engine.py::test_separate_tracks_do_not_share_cooldown` — per-track state isolation
- `test_kalman.py::test_covariance_stays_positive_semidefinite` — 500-step numerical stability

---

## Benchmarks

```bash
python scripts/benchmark.py --tracker-only    # no model download needed
python scripts/benchmark.py                   # includes YOLO inference
```

Tracking overhead is negligible next to inference — SORT updates 4 objects in **~0.34 ms mean / 0.43 ms p95** (Python 3.14, CPU), leaving effectively the whole frame budget to the detector. Re-run on your own hardware rather than trusting these numbers.

---

## Scalability

Edge nodes do the heavy compute. The broker only receives a small JSON payload when a sign crosses a threshold, so load scales with the number of *alerts*, not the volume of raw video. Adding cameras adds edge nodes, not central bottleneck.

---

## Configuration

All configuration is environment-driven and resolved in `config/settings.py`; no module reads `os.environ` directly. See [`.env.example`](.env.example) for every option with defaults.

---

## Project History

This began at a hackathon as a **pose-based physical-assault detector**, then pivoted mid-event into the traffic-sign ADAS described above. The README was never updated to match, which left the repository documenting a system the code no longer implemented.

It has since been repaired. Bugs found and fixed during that pass:

| Bug | Effect |
|---|---|
| Producer signed a randomised commitment; verifier checked a plain HMAC | The two could never match — **every genuine live alert was reported as tampered** |
| Dashboard subscribed only to `vision_zero_alerts` while the pipeline published to routing topics | Live alerts never reached the UI; only the demo script appeared to work |
| Dashboard fabricated a random hex string as the displayed "proof" and counted every alert as verified | The verification UI was theatre |
| Sign list contained six classes COCO cannot emit | Silently matched nothing |
| Tracker compressed its prediction array after building it, shifting indices | Detections could be applied to the wrong track |
| Cooldown and distance filters keyed by class label | A second sign of the same type was suppressed by the first's cooldown |
| `severity` was read but never set | Every alert defaulted to `WARNING` |
| Detector confidence overwritten with a hardcoded `80.0` | Real scores discarded |
| Wrong-way check had no cooldown | Flooded the topic while motion persisted |
| Alert thresholds of 300cm/150cm | Physically meaningless for a vehicle |
| Every visible vehicle raised an alert, with no lane/path awareness | 154 tracked cars on one clip, all "collision warnings" |
| Closing speed differenced raw monocular distance; noise scales with range² | 250+ km/h reported for parked traffic |
| No sanity check on detection box size | A full-frame glare artifact read as "car, 2m away" — 9 false `CRITICAL` alerts on the demo clip |
| `filterpy` (unmaintained since 2018) and unused `ecdsa` | Frequent install failures |

Dead modules from the abandoned assault-detection version were removed, and the "zero-knowledge" claim was corrected to an honest description of the HMAC scheme.

---

## Built At

**Prayacthon 2026** — MIT Chromepet · Theme: Computer Vision
Stack: Python · YOLOv8 · Kafka · Flask · Docker

## License

MIT
