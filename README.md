# PrintTwin

PrintTwin is an interactive 3D printing simulator. It streams four sensor channels, scores five defect types and pauses a virtual job when an individual defect crosses its configured threshold. The monitor and sensor lab share one simulation across all connected browsers.

**Try it** — Start a job, select Warping and watch the bed temperature and risk score. Open Camera for the chamber view. When the simulation pauses, review the explanation and select Clear fault & resume. The current layer is preserved. Restart creates a new job.

## Deployment

The React client and Flask API share one origin. A server with Python and long-lived HTTP connections is required. GitHub Pages alone cannot run the backend.

### Docker

Run from the repository root.

```sh
docker build -t printtwin .
docker run --rm -p 127.0.0.1:8000:8000 -v printtwin-data:/data printtwin
```

Open http://localhost:8000. For a container host, set the Dockerfile at the repository root, expose the assigned PORT (default 8000), and configure the health path as /api/health. Mount writable storage at /data for SQLite persistence. A restart starts a new simulation even when the database persists.

Use **one replica and one Gunicorn worker**. State lives in one process. Each open telemetry stream and each active camera view uses a thread. The default 16 threads suit a small demonstration. Disable proxy buffering on /api/stream and /api/video. There is no account system. Anyone with access can operate the shared simulator. Keep the demo private or place it behind access control. Leave camera input disabled on a shared host.

### Local installation on Windows

Use Python 3.13 and Node 24. From PowerShell in the project root run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe backend/app.py
```

Open http://127.0.0.1:5000. For frontend development, run `npm.cmd --prefix frontend run dev` in a second terminal and open http://localhost:3000. The Vite proxy targets port 5000. The simulation starts with the server and finishes in roughly three minutes at default settings. Select Restart if you arrive after completion.

## Project report

### Purpose and interface

The dashboard helps a visitor follow a simulated print from a healthy baseline through a fault, an alert and recovery. The job header groups the layer count, progress, current status and controls. The monitor places the printer and risk assessment side by side on wide screens and stacks them on narrow screens. The most urgent recommendation appears inside the risk panel. Additional recommendations expand on demand.

The interface uses a dark navy header and 3D viewport, light work surfaces, cobalt controls and named status levels. The four trend panels display current readings, reference lines and up to 60 recent samples. The sensor status represents associated defect risk. The charts display raw readings. A sensor can therefore show a warning even when its own reading is near baseline.

The 3D view includes a moving carriage, layer-dependent gantry height, build grid, rails, spool flanges, vents, four sensor markers, rotation and camera presets. The layer shift effect illustrates the current fault. It is a simplified visualization, without G-code or measured machine coordinates. The Camera tab opens an MJPEG feed, which is synthetic by default.

### Data path

1. A single Python background loop advances the virtual printer about twice per second. State requests and server-sent event subscribers read a shared snapshot.
2. The simulator generates nozzle temperature, bed temperature, filament flow and vibration. Default reference values are 210 °C, 60 °C, 100% and 0.24 g.
3. For each channel, the risk engine computes mean, standard deviation, minimum, maximum and slope over 10 and 30 samples plus the short-window deviation from baseline. Together these form 44 features.
4. Five Random Forest classifiers estimate defect scores. The engine takes the higher of each model score and its corresponding rule score. Some lab scenarios use explicit fault mappings. If the model cannot load, the UI reports rules-only operation.
5. The engine smooths each score with 60% previous value and 40% new value. The overall index is one minus the product of the five complementary scores. It is a combined indicator, not a calibrated probability of physical failure.
6. Recommendations begin at 35%. An individual score at 50% triggers an alert. At 65% the default configuration pauses the job, including when an earlier warning has already fired. A score below 25% rearms the alert. Multiple modest scores can raise the overall index without causing a pause.
7. SQLite stores job records, telemetry, predictions, alerts and detections in batches. The on-screen history shows up to 30 alerts for the current job. Manual pause holds the current sample. Automatic recovery clears the simulated fault and rebuilds the baseline window.

### Camera and YOLO

**YOLO is optional and inactive in this release.** The original project supplied inference code without trained detector weights. The deployment uses an OpenCV illustration and simulated annotations. Demo boxes cannot confirm a real defect. An empty YOLO result stays empty. Image uploads to /api/detect return HTTP 503 when weights are absent.

For a controlled local experiment, install a compatible Ultralytics environment, set PRINTTWIN_YOLO_WEIGHTS to a trusted trained detector file and set PRINTTWIN_VIDEO_SOURCE to a camera index or video file on the server. Restart and inspect yolo_weights_loaded, camera_active and demo_detections_active at /api/health. Expected labels are under_extrusion, warping, layer_shift, stringing and spaghetti. Loading weights alone does not connect a physical camera. Telemetry still comes from the simulator. There is no printer actuation or validated hardware interlock.

### Evaluation

The supplied synthetic dataset contained 60 sessions. Retraining used 45 training sessions and 15 held-out sessions. Each forest used 30 trees with maximum depth 6. These figures describe the individual classifiers before the dashboard's rule combination and smoothing.

| Defect | Precision | Recall | F1 |
|---|---:|---:|---:|
| Under-extrusion | 1.000 | 0.700 | 0.824 |
| Warping | 0.996 | 0.724 | 0.839 |
| Layer shift | 0.938 | 0.640 | 0.761 |
| Stringing | 0.990 | 0.736 | 0.844 |
| Spaghetti failure | 0.951 | 0.675 | 0.790 |

Mean F1 was **0.811**. Layer shift had the lowest recall, 0.640. The training script recorded a mean lead of 3.0 seconds across nine positive-lead cases. That calculation excludes late and missed warnings. No physical printer or YOLO accuracy was measured. The runtime model and metrics are included. Training scripts and source data remain in the original archive.

### Verification record

| Check | Result |
|---|---|
| Vite production build | Passed. Main JS about 162 kB gzipped and separate 3D module about 231 kB gzipped. Both exceeded the Vite 500 kB uncompressed warning threshold. |
| Flask test client | Passed dashboard HTML, health, state, telemetry, alerts, sessions, metrics, catalog, first SSE event and first MJPEG frame. |
| Fault simulations | Five print fault types and 14 sensor scenarios reached automatic pause. The lens occlusion scenario continued printing as expected. These were scripted simulations, not independent ML validation. |
| Recovery | Verified manual pause and resume, warping warning escalation, clearing an automatic pause, new session on reset and 100% completion. |
| Input handling | Checked unknown fault and sensor IDs, empty and invalid uploads, and the missing-detector response for a valid image. |
| React server rendering | Dashboard labels and recovery markup passed with recorded state and a stubbed 3D component. |
| Pending verification | Browser connection timed out and local file preview was blocked. Desktop appearance, mobile layout, WebGL interaction, live reconnection and browser controls require a browser pass. Docker, fresh dependency installation, hosted deployment and physical camera inference were not exercised. |

The local build used the supplied frontend dependencies and installed Python packages. The Docker image uses headless OpenCV and Gunicorn. No dependency directories, local databases, cached builds, raw datasets or credentials are required in version control.

