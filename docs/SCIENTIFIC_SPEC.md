> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

You are working on my existing app Ferovia:
- Backend: Django + Django REST Framework + SimpleJWT, deployed on Render (https://ferovia-backend-knl6.onrender.com/) with Render PostgreSQL (DATABASE_URL); SQLite stays the default for local runs and CI.
- Android app: Kotlin + Jetpack Compose (Material 3, MVVM, Hilt, Retrofit, Room, Vico charts), APK distributed through GitHub Release v1.0.0 (QR code in the README).
- Web app: the single-page app in web/, deployed to GitHub Pages (https://priyadarshini0908.github.io/Ferovia/) by the web-pages workflow; test reports are published under /reports/.
- It already has JWT login, Admin/Operator/Viewer roles, rate limiting, Batches CRUD, a Dashboard, a Monod "Digital Twin" (RK4), AFIE rule-based alerts, an Alerts page, AI recommendations through the Claude API (fallback mode), Profile, offline mode, CSV import, photo upload, phone/web live sync (/api/sync/), 407 Appium tests (Python + pytest), the backend pytest suite, a Selenium WebDriver suite for the web app in selenium-tests/ (Mocha), and GitHub Actions CI (android-e2e, security-review, load-test, web-pages).

CURRENT STATE (reconcile with it, do not duplicate):
- PostgreSQL is already connected on Render. Part 1 step 1 means: verify it, add the data migration script, and keep SQLite for local/CI.
- Earlier work may already have added a BatchReading time-series model, yield KPIs, golden batches, docs/SCIENCE.md and extra kinetic terms. Reuse what exists and migrate it into the models below (online values -> Reading, offline OD600/biomass/glucose/product -> Sample) with a Django data migration; do not keep two parallel models.
- Where existing code goes beyond this spec, keep it only if it is tested, and make the README limitations and docs/SCIENCE.md match exactly what the code does.
- Keep every existing testTag (Compose Modifier.testTag) and data-testid unchanged; add new ones with the same <screen>_<element>_<type> naming and update docs/TEST_IDS.md.

GOAL: make the app scientifically correct and complete, matching this 8-step flow:
Login → Batch create → Data monitoring → Digital twin → AFIE → AI recommendation → Batch complete → Report.

RULES
- Read the existing code first. Change it step by step and do not break working features or tests.
- Every stored or displayed number has a unit (g/L, g/g, 1/h, °C, % air saturation, g/L·h).
- Name features honestly: the page is called "Kinetic Simulator" until parameter fitting works, and only then "Digital Twin".
- AI and AFIE are advisory only; nothing changes a batch automatically.
- After each part, run all tests (backend pytest, Android gradlew testDebugUnitTest assembleDebug, web build/tests), add new tests, and give me a short summary of what changed.
- Ask me before every git push. After a push that changes the Android app, rebuild dist/ferovia.apk with API_BASE_URL=https://ferovia-backend-knl6.onrender.com/ and upload it with gh release upload v1.0.0 dist/ferovia.apk --clobber.

PART 1: INFRASTRUCTURE
1. Migrate SQLite → PostgreSQL (DATABASE_URL + dj-database-url) with a data migration script.
2. Store batch photos in Cloudinary (free plan, django-cloudinary-storage, credentials only from the CLOUDINARY_URL env var on Render and in GitHub Secrets) because Render's free disk is wiped on redeploy. Tell me the exact steps to create the Cloudinary account and set the variable.
3. Add an AuditLog model (user, action, model, object_id, field, old_value, new_value, timestamp) and log every create/update/delete of Batch, Reading, Sample and KineticFit.
4. New registrations become inactive Viewers until an Admin approves them (approve/reject screen for Admins in both the Android and web apps).

PART 2: DATA MODEL
- Organism (Admin-editable presets): name, type, oxygen_requirement (aerobic/anaerobic/facultative/microaerophilic), T_min/T_opt/T_max (°C), pH_min/pH_opt/pH_max, DO_min (%), default mu_max, Ks, Yxs, Ypx, kd, m, a, b, lambda, product_name, theoretical_Yps (g/g), gDCW_per_OD.
  Seed these (label them "typical defaults, edit for your strain"):
  S. cerevisiae (ethanol, 30 °C, pH 4.5–5.5, facultative, ethanol phase anaerobic → DO alerts off, theoretical Yps 0.511),
  E. coli (protein, 37 °C, pH 6.8–7.2, aerobic, DO<30%),
  Bacillus subtilis (enzymes, 37 °C, pH 6.8–7.2, aerobic, DO<30%),
  Penicillium chrysogenum (penicillin, secondary metabolite, 25 °C, pH 6.4–6.8, aerobic, DO<30%),
  Aspergillus niger (citric acid, 30 °C, pH <3 in production, aerobic),
  Lactobacillus (lactic acid, 37–42 °C, pH 5.5–6.5, microaerophilic → DO alerts off).
- Batch: add organism FK, substrate_name, S0_g_L, X0_g_L, volume_L, mode (batch / fed-batch; only batch is modelled), setpoint_T/pH/DO, start_time, end_time and phase (computed). Default setpoints and alert ranges come from the organism. Make the old yield_value read-only.
- Reading (online time series): batch, time_h, temperature_C, pH, DO_pct, agitation_rpm (optional), source (manual/csv/sensor). Extend CSV import to this model.
- Sample (offline analysis): batch, time_h, biomass_g_L, biomass_method (OD600/DCW), od600, substrate_g_L, product_g_L, method_note. If only OD600 is given, convert with gDCW_per_OD and label the value "estimated".
- KineticFit: batch, model (base/extended), parameters + standard errors, R2_X/R2_S/R2_P, RMSE, AIC, n_samples, fitted_at, status (ok / insufficient data / poor fit).
- Expose all of these through DRF serializers/viewsets with the existing role permissions, and include them in /api/sync/ so the phone and web stay in sync.

PART 3: MONITORING (step 3)
- Per-batch charts (Vico on Android, the web app's chart library on web): T, pH and DO vs time, with the setpoint line and the alert band shaded; X, S and P samples as points vs time; the growth-phase band on the X chart.
- Call the data "recorded", not "live", unless a sensor stream is connected.

PART 4: KPIs (steps 7 and dashboard); compute from samples, freeze on Completed
Final titre (g/L); Yp/s = (P_end−P0)/(S0−S_end) (g/g); % of theoretical = Yp/s ÷ theoretical_Yps × 100; Yx/s = (X_end−X0)/(S0−S_end); volumetric productivity = (P_end−P0)/batch time (g/L·h); substrate conversion %; max observed mu (1/h); doubling time = ln2/mu_max (h).
Flag "check data" if Yp/s is above the theoretical yield.
Dashboard: group KPIs by organism and product, and never average T, pH or yield across different organisms. Add a golden-batch chart: the current X curve over the best past batch of the same organism.

PART 5: KINETIC MODEL (step 4)
Base (keep): mu = mu_max·S/(Ks+S); dX/dt = mu·X; dS/dt = −mu·X/Yxs; dP/dt = Ypx·mu·X.
Extended (add; user can switch):
  alpha(t) = 1 − exp(−t/lambda)
  mu = mu_max(T)·S/(Ks+S)·alpha(t)
  dX/dt = (mu − kd)·X
  dS/dt = −mu·X/Yxs − m·X
  dP/dt = a·mu·X + b·X   (Luedeking–Piret: growth-associated products have large a; antibiotics/secondary metabolites have large b)
  mu_max(T) is the Cardinal Temperature Model with Inflection (Rosso 1993):
  mu_opt·(T−T_max)(T−T_min)² / ((T_opt−T_min)·((T_opt−T_min)(T−T_opt) − (T_opt−T_max)(T_opt+T_min−2T))), and 0 outside (T_min, T_max).
  T is interpolated from the batch's Readings. Clamp S ≥ 0; when S = 0, growth stops but death and maintenance continue.
- The model runs in the Django backend (numpy + scipy added to backend/requirements.txt); both apps only call the API.
- The model takes S0, X0 and T from the selected batch and overlays the measured samples on the predicted curves.
- Verify RK4 against scipy solve_ivp (LSODA), with dt ≤ 0.05 h.
- What-if simulator: sliders for S0, X0, T (extended model only), mu_max, Ks and Yxs. Show the baseline and what-if curves together, plus the change in final titre, time to 95% substrate use, and productivity.
- State in the UI that pH and DO are not part of the model.

PART 6: PARAMETER ESTIMATION (turns the simulator into a digital twin)
- scipy.optimize.least_squares on the X, S and P samples, each series scaled by its own range.
- Bounds: mu_max 0.01–2, Ks 0.001–20, Yxs 0.05–1, Ypx 0–5, lambda 0–24, kd 0–0.2, m 0–0.5, a 0–5, b 0–1. Initial guess from the organism preset.
- Require at least 5 samples, at least 3 of them in the exponential phase; otherwise status = "insufficient data", with the reason shown in the UI.
- Standard errors from the Jacobian (cov = inv(JᵀJ)·s²). Warn when a relative error is above 50% (mu_max and Ks are correlated).
- Report R² per variable, RMSE and AIC; use AIC to say whether the extended model is justified over the base model.
- Forecast the predicted end time and final titre, with a ±1 SE band.
- Refit automatically on each new Sample. Rename the page to "Digital Twin" once this works.

PART 7: AFIE (step 5)
Layer 1, organism- and phase-aware rules:
- Ranges come from the organism and the current phase.
- Skip DO rules for anaerobic and microaerophilic organisms and for the yeast ethanol phase.
- Hysteresis: an alert closes only when the value is back inside the range by a margin (0.1 pH, 0.5 °C).
- One open alert per variable per batch; repeats update its count and last-seen time.
- Severity Low → Critical by distance outside the range and by duration; T above T_max is Critical.
Layer 2, model-based anomaly:
- Reference parameters are the mean fit of past Completed batches of the same organism and substrate (golden batches), falling back to the organism defaults.
- Flag an anomaly when |measured − predicted| > 3σ of the golden-batch residuals, or > 20% of the predicted value when fewer than 3 golden batches exist.
- The batch's own refit uses only non-anomalous samples, so the fit does not absorb the anomaly.
Layer 3, prediction:
- Linear trend on the last 6 readings (or the last 1 h). If the trend crosses a limit within 60 min, raise a "predicted" alert, e.g. "pH will reach 4.5 in about 40 min".
- CUSUM on pH and T (k = 0.5σ, h = 5σ).
Phase detection:
- mu_obs = ln(X2/X1)/(t2−t1) between consecutive samples.
- Lag: mu_obs < 0.1·mu_max early in the batch. Exponential: ≥ 0.5·mu_max. Deceleration: between 0.1·mu_max and 0.5·mu_max. Stationary: |mu_obs| < 0.1·mu_max after the exponential phase. Death: mu_obs < 0 for 2 intervals.

PART 8: AI RECOMMENDATIONS (step 6)
- The backend calls the Claude API with the anthropic Python SDK (key only from ANTHROPIC_API_KEY, model from ANTHROPIC_MODEL; never in the apps).
- Send structured JSON: organism, phase, setpoints, recent readings, alerts, KPIs, fitted parameters with R², and anomalies.
- Require this JSON back: {"current_batch_actions":[{action, variable, target, reason, confidence}], "next_batch_recommendations":[{action, parameter, value, reason}], "data_quality_notes":[...]}.
- Substrate amount changes go only in next_batch_recommendations, since substrate cannot be reduced mid-run in batch mode.
- Twin verification: for every recommendation that changes S0, X0 or T, run the model with and without the change and show "model-predicted change in titre: ±x%", or "not verifiable" if the fit status is not ok.
- Fallback: rule-based suggestions in the same JSON shape with "source": "fallback", and never invent percentages. If the JSON is invalid, use the fallback.

PART 9: PDF REPORT (step 8), using ReportLab (pure Python, runs on Render's free instance; WeasyPrint needs system libraries Render's Python runtime may not have)
Contents: batch metadata (organism, substrate, S0, X0, volume, mode, operator, times); T/pH/DO charts with setpoints and alert bands; X/S/P samples with fitted curves and phase bands; fitted parameters with SE, R², RMSE, model and AIC; KPI table with % of theoretical yield; alerts raised (time, variable, severity, duration, resolution); AI recommendations with source and model-predicted effect; audit summary; generated-by and generated-at.
Operator and Admin can generate a report; Viewer can download. Android downloads it with DownloadManager (or opens it with a share/view intent); the web app downloads it as a file.

PART 10: IMAGES (the SVGs are in assets/images/ at the repo root; copy them into the web app's static assets and, for Android, convert them to VectorDrawables in app/src/main/res/drawable, or load them with Coil's SVG decoder if a conversion loses detail)
Use one image per page:
- login_hero.svg (800×900): Login/Register. Left half on wide screens; on phones at the top, max 40% of the screen height.
- dashboard_banner.svg (1200×420): above the KPI cards.
- batches_header.svg (1200×420): Batches page header.
- batches_empty.svg (600×460): when the batch list is empty.
- digital_twin_header.svg (1200×520): Digital Twin / Simulator header.
- afie_header.svg (1200×460): AFIE & AI header.
- alerts_empty.svg (600×460): when there are no unread alerts.
- profile_lab_header.svg (1200×360): Profile header.
- report_header.svg (1200×420): Report page header.
- yeast_micrograph.svg (1:1): round badge on About / Splash / organism info.
If a file is missing from assets/images/, stop and tell me which one; do not invent a replacement silently.
FIX THE HALF-CUT IMAGES:
- Never combine a fixed height with object-fit: cover (web) or ContentScale.Crop (Compose). Remove fixed-height parents that clip their content (overflow: hidden on web, Modifier.height(...) + clip on Compose).
- Web: width: 100%; height: auto; aspect-ratio set to the image's ratio; object-fit: contain.
- Android (Jetpack Compose): Image(painter = painterResource(...) or rememberAsyncImagePainter(...), contentScale = ContentScale.Fit, modifier = Modifier.fillMaxWidth().aspectRatio(width / height)).
- Check at 360, 768 and 1440 px widths (web) and on a phone-size and tablet-size Compose preview that every image is fully visible.

PART 11: TESTS
- RK4 vs solve_ivp within 1%.
- Mass balance with m = kd = 0: X − X0 = Yxs·(S0 − S).
- When S ≫ Ks, X ≈ X0·e^(mu_max·t).
- Fitting on synthetic data with 5% noise recovers the parameters within 15%.
- Phase detection on synthetic curves.
- AFIE: hysteresis, de-duplication, anaerobic DO skip, trend forecast.
- KPI formulas, including the above-theoretical flag.
- Report generation.
- Selenium E2E for the web app (extend the existing selenium-tests/ Mocha suite): login per role, batch CRUD, Viewer cannot edit, report download.
- Map every Semgrep/Bandit/Trivy finding to an OWASP Top 10 category and a CWE ID in the security report (the security-review workflow output in "Vulnerability Test Results/").
- Keep the existing Appium (Python + pytest) and backend pytest suites green.

ORDER: Part 1 → 2 → 3 → 4 → 10 → 5 → 6 → 7 → 8 → 9 → 11. Stop after each part and show me the result.

LIMITATIONS TO WRITE IN THE README
Batch mode only (fed-batch needs a feed term and a volume balance); one limiting substrate; no Haldane inhibition or kLa oxygen transfer; pH and DO are not in the kinetic model; samples are entered by hand (ESP32 + MQTT live sensors are future work); AI suggestions are advisory and not validated by plant trials.
