# 06 – Aikido Security ("Most Secure Build")

## 1. Was Aikido scannt (Stand Nov 2026)

* **6 Standard-Repo-Scans beim Verbinden von GitHub:**
  * **SAST (Static Application Security Testing):** Statische Code-Analyse auf gefährliche Muster (Injections, unsichere Deserialisierung etc.) über eine Hybrid-Engine aus deterministischem **Opengrep** (inkl. dateiübergreifender Taint-Analyse für u. a. Python und JavaScript/TypeScript) und AI-Triage.
  * **SCA (Dependencies):** Bekannte CVEs in Open-Source-Abhängigkeiten über Lockfiles (u. a. `uv.lock`, `poetry.lock`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`). Dev-Dependencies werden standardmäßig **nicht** als CVE-Findings gemeldet (nur auf Malware geprüft).
  * **Secrets:** Hardcoded API-Keys, Passwörter, Tokens in Code, Configs, Logs und optional der gesamten Git-History (nutzt intern eine angepasste Gitleaks-Engine).
  * **IaC (Infrastructure as Code):** Fehlkonfigurationen in `Dockerfile`, Terraform, Kubernetes, CloudFormation.
  * **Licenses:** Riskante Open-Source-Lizenzen in Dependencies.
  * **Malware Detection:** Bösartige Pakete (Obfuskation, Exfiltration, Install-Skripte, Miner) in Repos/Containern (automatisch ab Pro-Plan; lokal für alle kostenlos über **Safe Chain** beim `npm`/`pip`/`uv`-Install).
* **Weitere Module (optional für uns):**
  * **Container Image Scanning:** Scannt OS- und Sprachpakete sowie Base-Images in Registries oder lokal via `aikido-local-scanner`.
  * **DAST / Quick Scan:** Nicht-destruktiver Live-Check öffentlicher Domains auf Security-Header (CSP, HSTS, X-Frame-Options etc.), Cookies (`Secure`/`HttpOnly`/`SameSite`), TLS und CORS.
  * **AI Code Scans / Pentests / Zen Firewall (RASP):** Agentische Tiefenscans bzw. Laufzeit-Middleware (u. a. `AikidoFastAPIMiddleware` über `aikido_zen`), für unseren Hackathon i. d. R. nicht nötig bzw. creditpflichtig.
* **Kostenloser "Developer"-Plan ($0):**
  * Enthält **2 User**, **10 Repos**, **2 Container-Images**, **1 Domain**, **1 Cloud-Account**, **10 AI AutoFixes/Monat**; geplanter Re-Scan alle 3 Tage (Push/PR-Scans laufen direkt).
  * Kostenlose Entwickler-Tools ohne Paid-Plan: IDE-Plugin, Secrets Pre-Commit-Hook, Safe Chain CLI, Aikido MCP (`@aikidosec/mcp@latest`).

---

## 2. Typische Findings in FastAPI- und JS/Expo-Projekten

* **Python / FastAPI:**
  * **Hardcoded Secrets:** Gemini-, Gradium- oder ClickHouse-Keys/Passwörter in `.py`, `.json`, `.yaml` oder vergessenen `.env`-Dateien im Repo.
  * **Dangerous Patterns (SAST):** `eval()` / `exec()`, OS-Command-Injection (`subprocess(..., shell=True)`, `os.system`), unsichere Deserialisierung (`pickle.loads`), unsicheres `yaml.load()` statt `yaml.safe_load()`, `DEBUG = True` in Settings.
  * **Cross-File Taint / Injection:** Ungeprüfter FastAPI-Input (Query/Body/Path-Parameter), der in SQL-Queries (z. B. String-Formatierung für ClickHouse-Queries!), Dateipfade (Path Traversal bei Foto-Upload) oder HTTP-Requests (SSRF) fließt.
  * **Unvollständiges Dependency-Tracking (SCA):** Nur `requirements.txt` statt Lockfile → Aikido warnt bzw. erkennt transitive Subdependencies ungenau.
* **JS / TypeScript / React / Expo (Mobile & Backoffice):**
  * **Secrets im Frontend-Bundle:** API-Keys in Client-Code oder `EXPO_PUBLIC_*`-Variablen, die echte Secret-Keys statt Public-Keys enthalten.
  * **CORS & Auth/CSRF:** Wildcard-CORS (`Access-Control-Allow-Origin: *`) kombiniert mit Credentials/Cookies; fehlende `SameSite`/`HttpOnly`/`Secure`-Flags.
  * **XSS / Client-Risiken:** Unsanitized HTML-Rendering (`dangerouslySetInnerHTML`, `innerHTML`), `eval()`.
  * **Supply-Chain / npm-CVEs:** Verwundbare transitive npm-Pakete oder korrupte/fehlende Lockfiles; im React-Native-Umfeld zuletzt vermehrt bösartige Pakete (z. B. `react-native-aria`/GlueStack).
  * **Mobile-spezifische SAST-Regeln für Expo:** Exakte Liste statischer Expo-Regeln in Aikido nicht gefunden (Mobile-App-Checks laufen primär im Mobile-Pentest über APK/IPA-Upload auf WebView, URL-Schemes, Crypto, Storage).
* **Docker / IaC & Web-Domain (falls genutzt):**
  * **Dockerfile / IaC:** Veraltete Base-Images mit OS-CVEs, unsichere Defaults. Exakte einzelne Dockerfile-Rule-IDs: nicht gefunden.
  * **Domain Quick Scan:** Fehlende HTTP-Security-Header (`CSP`, `HSTS`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`).

---

## 3. Report sauber halten (0-Findings-Strategie)

* **Lockfiles von Anfang an erzwingen:**
  * Backend (Python): **`uv` nutzen** (`pyproject.toml` + `uv.lock` committen) statt losem `requirements.txt`.
  * Frontend/Mobile (JS/TS): **`package-lock.json`**, **`pnpm-lock.yaml`**, **`yarn.lock`** oder **`bun.lock`** committen + `engines` (`node`, `npm`/`pnpm`) in `package.json` pinnen, damit Aikido AutoFix PRs sauber bauen kann.
* **Keine Secrets in Code oder Git-History:**
  * `.env` sofort in `.gitignore` aufnehmen; `.env.example` nur mit Platzhaltern wie `GEMINI_API_KEY=your_key_here` (keine realistisch aussehenden Fake-Keys, sonst schlägt Gitleaks-Entropy an!).
  * **Aikido Secrets Pre-Commit Hook** bei allen Devs/Agents installieren.
* **SAST-Sauberkeit in FastAPI & ClickHouse:**
  * Niemals f-Strings für ClickHouse/SQL-Queries mit User-Input verwenden → parametrisierte Queries von `clickhouse-connect` nutzen.
  * Datei-Uploads (Fotos): Dateinamen nicht aus Request-Pfaden übernehmen (UUID vergeben, `Path(...).name`), um Path-Traversal-SAST-Findings zu vermeiden.
  * CORS explizit auf die echte Backoffice-/Mobile-Origin einschränken (kein `*` mit `allow_credentials=True`).
  * Falls eine Live-Domain gescannt wird: Security-Header-Middleware in FastAPI/Reverse-Proxy einbauen.
* **KI-Agents direkt mit Aikido MCP absichern:**
  * `@aikidosec/mcp@latest` in Cursor / Claude Code / Codex / Gemini CLI einhängen, sodass generierter Code vor dem Commit automatisch durch `aikido_scan_paths` läuft und sofort gefixt wird.
* **Legitime Ausnahmen sauber konfigurieren (nur für echte False Positives):**
  * `.aikido`-YAML im Repo-Root für Test-Fixtures/generierte Files (Achtung: nur Substring-Matching auf Pfaden, **keine Wildcards/Regex!**).
  * Inline-Kommentare nur im Ausnahmefall: `# gitleaks:allow` / `// gitleaks:allow` für Test-Strings; `# nosec` / `// nosec` auf der Zeile vor dem Match für SAST-False-Positives.
* **Severity & Priorisierung verstehen:**
  * Aikido bewertet 0–100 (Critical 90–100, High 70–89, Medium 40–69, Low 1–39) und filtert über Reachability/EPSS/KEV. Im Zweifel AutoFix-PRs direkt in Aikido generieren lassen (Patch/Minor-Updates mit minimalen Breaking Changes).

### Code- & Konfigurationsbeispiele

**1. `uv` Lockfile für Python/FastAPI erzeugen (Aikido-Empfehlung):**
```bash
# Bestehende requirements.txt in pyproject.toml + uv.lock überführen
uv init --no-workspace
uv add -r requirements.txt
# pyproject.toml und uv.lock ins Git committen!
```


**2. FastAPI: Saubere CORS- & Security-Header-Middleware (verhindert DAST- & SAST-Findings):**
```python
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import os

app = FastAPI()

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response
```


**3. `.aikido` (YAML im Repo-Root) – nur falls Test-Fixtures/generierte Dateien Rauschen erzeugen:**
```yaml
exclude:
  paths:
    - eval/visits/
    - .gen.ts
```
*(Hinweis: Pfade werden per Substring gematcht; keine Wildcards `*` verwenden.)*

**4. Globaler Secrets Pre-Commit Hook (schützt alle Devs & KI-Agents vor Secret-Commits):**
```bash
curl -fsSL https://raw.githubusercontent.com/AikidoSec/pre-commit/6cc79e039ee78b206520f143d618a44665c904b3/installation-samples/install-global/install-aikido-hook.sh | bash
```


**5. Aikido MCP Server für KI-Coding-Agents (`.mcp.json` / Cursor / Claude / Gemini CLI):**
```json
{
  "mcpServers": {
    "aikido": {
      "command": "npx",
      "args": ["-y", "@aikidosec/mcp@latest"],
      "env": {
        "AIKIDO_API_KEY": "your-token-here"
      }
    }
  }
}
```
Alternativ per CLI (`gemini mcp add` / `codex mcp add`):
```bash
gemini mcp add aikido --env AIKIDO_API_KEY=your-token-here npx -y @aikidosec/mcp@latest
```


---

## 4. Onboarding-Schritte (Dauer: ~5–10 Min.)

1. **Repo vorbereiten:** `.gitignore` prüfen, `uv.lock` + JS-Lockfile (`package-lock.json` / `pnpm-lock.yaml`) committen, keine Keys in der Git-History.
2. **Account & GitHub verbinden:** Auf `https://app.aikido.dev/` mit GitHub einloggen, Aikido GitHub App (read-only) für unser Hackathon-Repo autorisieren.
3. **Initial-Scan:** Startet automatisch nach dem Verbinden; erste Ergebnisse erscheinen nach ca. **1 Minute** im Main Feed.
4. **Shift-Left für die nächsten 24 h aktivieren:**
   * In Aikido unter *Settings → Integrations → IDE → MCP* einen Personal Access Token (PAT) erstellen und Aikido MCP in Cursor/Claude Code/Gemini CLI einbinden.
   * Optional: GitHub PR Gating (*Integrations → CI gating → GitHub*) aktivieren + Secrets Pre-Commit-Hook lokal installieren.
5. **Vor Abgabe (So 29.11., ca. 13:00 Uhr):**
   * Alle offenen Findings im Main Feed beheben (oder über Aikido AutoFix PRs patchen lassen).
   * Falls eine öffentliche Demo-URL existiert: Domain unter *Domains → Add Domain → Quick Scan* hinzufügen.
   * Manuellen Re-Scan anstoßen (Free-Plan scannt geplant nur alle 3 Tage, daher nach dem letzten Fix manuell in der UI triggern).
   * **Report & Screenshot sichern:** Im Main Feed oben rechts über *Actions* einen PDF-/CSV-Export erstellen und einen **Screenshot des sauberen Main Feeds (0 Findings)** für die Slide & Devpost/Submit-Abgabe machen.

---

## 5. Konkrete Empfehlung für UNS (24 h, 1–2 Devs + KI-Agents)

* **Sofort verbinden, nicht bis Sonntag warten:** Ein einziger versehentlich committeter API-Key bleibt in der Git-History und produziert einen Secret-Treffer im Report. Repo **jetzt** mit Aikido verbinden + Secrets Pre-Commit Hook installieren.
* **Aikido MCP als Pflicht-Regel für KI-Agents:** Da wir viel Code mit KI-Agents generieren, `@aikidosec/mcp@latest` direkt aktivieren (`aikido_scan_paths` nach jeder Code-Änderung), damit am Sonntagmorgen keine 15 SAST-Findings aufpoppen.
* **Lockfiles konsequent nutzen:** Python-Backend mit `uv` (`uv.lock`), Frontend/Mobile mit `package-lock.json` oder `pnpm-lock.yaml`. Keine experimentellen/neuen Pakete ohne Check installieren (optional `npx @aikidosec/safe-chain` nutzen).
* **Minimal-Oberfläche für maximal sauberen Report:**
  * Kein `Dockerfile` committen, wenn wir keinen Container bauen (spart Container-/Base-Image-CVEs); falls Docker nötig, schlankes/aktuelles Image oder `images.aikido.dev` nutzen.
  * Kein `Aikido Zen` Runtime-Token nötig für die Challenge – "Most Secure Build" bewertet den finalen Scan-Report (wenigste Findings). Fokus liegt auf **0 Code/Secret/Dependency/Header-Findings**.
* **Rechtzeitiger Freeze:** Sonntag 12:30 Uhr Code-Freeze für Security-Check → letzter Aikido Re-Scan → Screenshot des 0-Findings-Dashboards in die Abschluss-Folie & den Submit packen.

---

## 6. Quellen

* Aikido App & Onboarding: https://app.aikido.dev/
* Aikido Dokumentation (Übersicht): https://help.aikido.dev
* Aikido Pricing & Free Developer Plan: https://www.aikido.dev/pricing
* Aikido MCP (AI Coding Assistants): https://help.aikido.dev/ide-plugins/aikido-mcp
* Securing AI-Generated Code: https://help.aikido.dev/ai-and-dev-tools/securing-ai-generated-code
* Secrets Pre-Commit Hook: https://help.aikido.dev/code-scanning/local-code-scanning/aikido-secrets-pre-commit-hook
* Aikido Malware Scanning & Safe Chain: https://help.aikido.dev/code-scanning/aikido-malware-scanning & https://github.com/AikidoSec/safe-chain
* Multi-File Vulnerability Tracing & SAST AutoTriage: https://help.aikido.dev/code-scanning/scanning-practices/multifile-vulnerability-tracing & https://help.aikido.dev/code-scanning/scanning-practices/sast-autotriage
* Reachability Analysis: https://help.aikido.dev/getting-started/reachability
* Aikido Images (gepatchte Base-Images): https://images.aikido.dev/
* CLI Options for Local Scanner & Release Gating: https://help.aikido.dev/code-scanning/local-code-scanning/cli-options-for-local-scanner & https://help.aikido.dev/pr-and-release-gating/cli-for-pr-and-release-gating/aikido-cli-release-and-pr-gating
* Zen Firewall Python (FastAPI): https://github.com/AikidoSec/firewall-python

## Quellen (Grounding)
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQENG7rahU7ckwqfc0jecrCCIRNzk7VMyzk-BPf6Z8chhzFP1Tc0r-l4VJDZb0UMEG55ONJTm8Znne8TfhqF5qQPaCI3SlZT1fWr6Nm7rRtgJefLa3CfGSQwyFX8hR-XGuWT-_gExc3xUQhhFM-lrqGXup3Bk5kT3JqnJAMJhi9ivf4k-EUVO12WQPmK0uysgDj_jEQ1Lc5ximo3
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFN6zX_6eWtqAN8kSFSWfvgj9omuiLLSWab5bDKRfbRVgkY-Q8_T66824uGDhRZE1h41NRgbciC6LI7kldTvVfS_8GFD5APpSx3WXjIdk4ES1j8cvGBtiCwHHKsSZf6Xm9Er7zgEuDcRsJwmZTyBXQA430EDciJ5rlRu9qf_QY_MHLsEbhX9KCGGiIY8xH259u8ZT-kNpXUpRz9bsINKCzADuNJ
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH0Dvn0sqoe-kHpEjVx2IzlZnCBUq6c2ngw7n4pL0G-hs3MffjDic2tkZkpAE7kXs1GnXt7gd9ZHYwr8M_EgQvR-BYzyL9lJAbq74M7tRUiSTpN2vOaRid_-VtIvN1TiAxr2gyXCttvWkJOkXt9kwZUanf1JfWYaeDqDYET24reysJxT6UnFwWED2uVPQR2JVsP4zxXiCqXh-Nyi4N5KJYjCvgLXw==
- reddit.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFz-vKDoapcWVX1ByOr3j1Y9AHLwidxhJv2St9D9jVjzONvRKKGIvbWbA32MPQUhrLUZNKh8vn2McBXvkJLko9O-NG8dT-_wZZOyoU4lE5LnwQ4XcKzfxmF247sjOKQZNykHsLHpKRhVAlBjQV4IRr0d_x6K7wBhNbJsWlu6LIt4LUFQefrsnf44UQNhAc0zaWM_yCQ82HKZ_fIILHYCm3PLw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFQQSfx6CmdcVmYSkBK2Hvc-4cs5l6HjlFjyZziYHw-0IiS_H-Dfi0rA4VM8QYWAu6RNHfvxFzmKtjVdJePM9-0wVFp8sLtCgfGHnuZRgBjvSMAkNv68ggPBH3uuKXEvyWfn8LzJJadwqro4Dq1GYlTYe19p4RWzTS6UkVahAAC6Fk5si2iUfya2phZFpnS08SUqJ0D2D-XN7es2jJ-OGw=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEuWbFnNGti-a42SNmgia_4i94Pjp2i3-GX2bA2gZxpcnn_VQev_-eV-f_pe6cFYIIYkUKvCic9r6uw65ELeyvjTEGxDz4rsPdQpxPfKyVzAILpKMhuJ105ej7p1NROhu4BMFgErUloelT_ZZEDzVNoN6_lhmbZt5eRMn-l95-jcnqNvbFBuy6P3BbBqiAm1gjrE6pUgFf2TodeUYisYiEuchinMNmjCg==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGRqJd4HWUVMcXbSUfDCgi7Oy2VWHyMajlYz99KzdXPr0Jiq6yJsIz3vDcXqNCKHGgMt9o_k8qJvHTzslypjZGfvG7hNayAyVoeLHJWSx4oV--hkEia2gyHCGaXE3VM6D6V8C-wRbuGaWYoS7kEJRkExWP-PAuvlwd4avkZplQoF7BCi9uB9m_kK2eM8qWyCklL
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGBMELqo4wSX2RKI8o_Ctiw5blIxSz8deGQDeQDVOcwveliKcIQxvECc5jcf4WsjmKrnwF49zzviI83tlqBqxGKZAbC-BlQQ4gFOOzsAtd6BuNGjj8f4LHPRG9PrlT1ZgANulWbA4wddNEroxMkLa8pKYo5ZSQe5w-L5NcgPyxu_hSoSPiJdqt-7a1HKC_DlQcI3NM4hOA=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGPOGXG83_CAD5OnCXpcOZWGJvn78P1wLiWQKpZg8FJzp3-AgOgikxjm_tXXdtHb7Q3xDNMnCq1epV8kEvsHWejVMibKwl9DrPDojEPZzmvHNjOR4Ad0X6YZaloCb-6kMbOUg2Zdjt0
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEnBCB8gdVriI_g6GEzUVQQYMA2ccGRLmQbdplF8XXaigxFYkcwZUGpIeSXj3DhNzHjKRTxd0IPy7akglz6rGKQfMqbaz6Gwd4sMHZU3xXUDslv04dFxnkduwKYi1kt1ULFZiYfFUVbhvTDwwm-6TKysJ64ohnt0D-V4EbALFkoeJxGBJyPcwRyaG9awM_XTk8U
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGBNdGR08aLLkE8icxpC9c4lnOmXXcJC8S9Z0Y148o5Gxc3xKmtjRHzEFbswwtmWTQuPalPiAtuTXL5DpcZTNaCamQESGv8sl1_SRMUO6HTwVYaGzPSEugSNxIueOD-mio0L_wVAwqXB-fOUexQLS8ipsJPM5zZHGnw4sO_DLMivlaC9QkfySvd_o2Yi7ufrvuJjESuRSlkYECjlQ==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHUSL3H5neDCnNdjS9AB5xzuYjCStHwXbr8HusqWaeWaXEzOotHL3NYWpFAm-ThJTfbbYvGOfNCUH_GpEyhKECOI2UJRvn_UwEnd0DJlZyzx6OcRY5XckHjQhGwk5BVXRu8A02NW_5OC0fybx_FTEe1ZneMVbeZ9skmtOu6MA==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG7T_Rk1ym40tnxiZV1ivmkwNvBVXFbOBXfZ402ZT2jZ26l9bSydpBZ_j6JM-L90bcVPhi2neKXOijtbmJbvMUDH5NSYvEEWvPD58SuGqz5vDsueKpRsTFcz158Q_eQ2RXrhGyAW2HvbL5OP4olb-jrsYlOeYUc4ztbBi4dQ0mJ0cyqJbD0S0mtxRwaNArc4_DfY53qcJg_3Qo=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGVOgtghhy_9Z8p1inzr4z77Eae_dZhyrCuRargtyHqHgJYutnVD-QjvpY5pKeGnpN2KhOtS6kX3mVyZu6JzOyB48TcjnL_yy4IoimMFWtdLR5U2SlDHavr28ZMykFPgwVG0PugY3GKybr-Q0wZUsTH394cket1FwEa6K-7jqd3LjKWd_zfVGUCYE_n5aFn3X2oPXqqrUpIqhXIwKagL2Bpyw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGhiYJsAJIw8HcyrERugXUONTw1gWMNDedQPx_xFg7PlcPsVWjZIqqp4nv6pf6T0Q_HGMroLZ1JKnqU2gnkJ1a0FmFuyVMnWf8AM6qiEY3DIjejfq87SobVAFLWCJQ3VgAof7COG4aXS04JNAYYt4CgOvs429aBSq1j-GPDkG1HgXxNpvhSkPHFxogMxCVn
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEp7Sqr12pFjdU_ycfRqALMKQLwRAOGERYrM8o1ttXE9fLKLtIIHpCWb-AuBr3KoAYSyXgRdLshRaKKQh5W4eXpbYNRfF6GqtjU2pUrSzxtRe4JKXLWdrBPer9lw-c1CoJDgN8k4mP1n5eYJmdkbaLF5enOQZqqm-ap8rEGk2lYQgUZLjTjeUjUlvcKaBdB6M2WQKsnOoUT5sfWbFw=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGvJCMsriUbrXAqsNwnzCK7cTWlN2FQM3HiEgccnJ9scb4VU0SOHNRGpZQs_t6Eepbm1P2Ny9XS-dTyZ3rx9FHI49T76ow275nmJgZW2SWJyqcBRWWpzS7ZkUaiI9jip0jjuzAQ39FM9k9DXMr--KK-6BFha4KuTMK9qxzTN5pvUS8DEW3gu22pcV4OFR_qLP7NnLUieJZgKnf84kA=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGM-bxUoj4Ik9VpRA6k6HQUpgfDX9TQJuH_ZrtUwTtDpc5P0JMxdQWTKVEI-81rILrP_slG2vznVmUWp_ffWlGX04a8EwBqjaHPzIp2FFZZcvEo5UOXVkpqs6ctX640t8dfC0_9eYKZpILYtNM04Cf6tw2xA38Uu-JoWf_slCk-0KM6l8qa3KX5Wz-b6-Uv5bDtY-FPiipNE0V84Y1ER9ff0-AlABkaBM0=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHYHaNnAVn5KxkkioVPLeuA8jNe9wFslekDBocq-bf4rzxwhOXjiZ_yQR7mL7fnwKaE3Cv0cj-t7VK3vrKoA2DZU0ZS-6IZ_0tTu0g0gUoGxulC7d7hoWrSxrGqWpwjzv7zTufnZAopJWttiIHeXkMqKYiWdwo8Zz8TUexIqz8IeiXOMfFU-7VWSFwsnwlokYbnQW2UmA1b2txRG4RdTw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE744GkqnVwbqjeIDJvshBgpUlHAudWIBjkERkyvmKtXTvwI5TstQsT7ShsmTx_PzgbN4v1dheeCAideHXIbVX-e7Qdqw0OM60P5azsQqr5YzAmiuv0h0Pua0yPNjygNES-Fi3k0yEcKW53xQuerJIsnJFfN1LAh-bjrNtVbJP2gRfG7l_7loleaHwro6x-4TM=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHlnHt8N4A1_UeIFx-vdgj_D1FYXzpQaC3WCFCqXd7xP_fem6Pll-rRM9-97L5KDMlc6VojJRCEwk3rzW6uKcHhKE-nB6ujdlinQqfWaj-wn_8EjxmUFz_mrwj38NnyyAmTTjkNRoQXidmO8f2uvEfnF7UsGB-vp83aarxtT86t_WfTfQy9zwzhilmvyTUxZ30Hziu_RErGxADe_KsxoDU=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFI-qrWKYunk7flzDzCFs-lWjAgX9lrhJDdnhGZ-pBoQ3xJ9X0WkOlgVArlSuIcZBQBwLABhuPVh4U1BG_ZYeCedIksG4fk0buNVExWN3B4e8MQNDR1PRFM_VGvkPoVvkfXgzONLHv10vSVM1PRaQ8PM91cam0xOSaN_zwxzk8KyiwjuE2Abw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFE4MJwbK7PrqgymiWIgGIYSOir2dnFQ9geADX1_nV4mLzFsko9WSAP5tIXe8TFTz7oi5_2bBHk7oF9V-HioNWqlpxcN8aiomFZ5MaV_gpI-45l79lWiakoMExDz14YmNVyEBb5a5jr
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGhGaufyey7DCsb4VxNiK-B5b7z0WgjjUoJUDVgLGoJ-S1WRVsPnmLg1UqlZ2C7aaSDBalN2m6WmM_y7BbCPgpAcYN3sUM333A2wJt3c4P8kxwV4bU6-s7vKun8AEr61A-Cj6xdtw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFUN61myaMUknisZUBfVJN8drUUFjqyBJrO8VK1g_EyQkQZqPRmdyqnm8AjPzST4wAZof8aTuGUd8lqycjRJBeFnCgnPYXk0nfWvmFh-euns-5JDm1xSA908rb4owvltGG8tDvj2qXsZmbQL8jT5m6sfKhUUU-6-Pr18bI-7NnFfSKJbSGTnZjY3R-DAQayUJgWMBtKIVp4Qm6YfVYpae-JWTjunIg=
- toolso.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHYc0utnjPsWN-GPz9zT4w9vwlnfqUJGst0QbmrDDGsIJ-OfFs2Z-6Tg13zOCbItZ5T_1hcfMTzGPImqPl1152ZAOXVH0zQFnPvMo2uppp-qKEUwg==
- itsez.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEk0TliibvoFZSTv8v_k4wtg59I0uIYOnnGROWSglj_RWSgCY5kLfSFo7SVHcBOoc_PvvELfQUCUpwMdh4f8dFUu0O2I_1cpkGKjYFfSTuwh0qtVVElss2aad7I04Y4D7nPk7PutRGMYSz36g==
- sentrint.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFCRs7c8NWr4zogs2Xu4oWlOoZjjTz6nRyFdyZZfHq9a040pGiXO3_Cu_K9ua-vKnaaJobhPlBCg-1F9mv1jDMMIeIN0Hy9TzX1wdfgEG3gjOY_o7ezfMrxYHLocBregwNZow==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGsuo2X8ZcN0P9aDj0PbAVW-HtKtwv8ojrcTbqsTc4DRYz8-r1_OgH_986zc2aIFzG8TS0-bJwa8WGFI3LmPPLL21IZi4BGMWSy39Me86tkyyUny1AYMFuWiRBoPUFlgbNlQJDHEhZx-kG01J0I4wqfHlqwJSc35l8h_zCO
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGypw_Klb8rW4e7t21uqLR7dOoRyfToeN3NZoE0fdwR1tF1_rXYcl_jS5NJSh2tvODoXGflVjrDoZmDkk2i-Di9mVB4IiWh6QKM5R8ogvW10Xvq4eGZNGDAzGHLhxDb9EJRAZvlrZahgqNTkzz9c4V5
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEpz8xtWRraGvO_1yU7IpC6bhDGPK8EEO00M7R5_MAE7F-PbLyMzbPu63NGH9dDwUnHv-Kf2_II1Z61ib9yCQ9SHzfqE20aE9DZ6cGkTsT-6ePEakdSi5QVwXh-qTIzijldZkLuNa9Rt2leygH37kw=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEHuzc5k17EIcjPsr_1nWxndAsBn9ljWlK6C4-8fs1vtQfDDPiEcwk3tRmFyrNfPtYLPvRnsFz8OV9dzCqh8yRpRSLvsd8QwBPiEuQ2GvAFM2S6tK7IKU1zhSPE5QD0aehkwehXC4HdlJAtuESFDKt-AY_97VLrbpk-OM4cejnkZh5S1KhjHdV2gZskjXk-
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHSRDSZeZb3loDcB-tByBGaha2UVs3-9HAjPbAeI8bZ9UgbKyNCo372aomcSUb9FVUCvV9MhjX2wpTXeFx-XmfmZgVYgFR8o-CQEVdG24C0OWcCBS2ZLXvFCCOmc_Jg9XPbAkZvOCKJ1u6th7VvlciJdG1QnQ==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEUOFG1vK-ATHfA6SoLFdQF4tt60ng0hA3gQ4jws9aNySruKd8FX85CaP1Ufj4zUAiHuCJwJpVYnDt2W9PiNxefVZ9OS9Ae61-CASfXnCu6GQggloECQCe05J7_FE4SR0l53YHlJ9dpmcB0j-teF0GOTWy3-4lYYQBv
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGqDT4NlZxI-jlHC-Y90JW-7vHsE4aI53fr9Of0vekZ0fUd2eH-z8ZEjRC8C1sup8_QMlTq-MjilsNv4EtJNKCJvjqpcv48WJ0Llx7msq2anQ2wIdt7e5AmH-e236ipVezx1kqv8_qdE2cmeAzHNK3SOLCSVZWaM00pTPNTx4XlkwOVogk=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH6HM1n6LvwTzK1yFoeXoTmstnVQnjUqm5sO_knxlCn6RWQ8ZfuKe3JBcozzAQSFbtkCneT_FYTzo4dAgQA2V09_Bp3yRQX2JuRuoaMAn6fywUlGVp9ZNWFur0WwShKUWyMpPgp_816aw==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGhZUymw64h2nJzP0FeBRtN9WlKkVQ6PJ606CQHQSZcdsAXboqDgrbuHGHE6BYXlusfkcoJydhVeexoW_-Gxvi4pDF1rKqOkd4LFJMDRLfIwtgFQg8JceWgOcRhQz-QpPvNbdxmN-VZcrfmlgOrWMjl3uYPwP3q9Y2cE6dCnA==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFSKjxalUa60pAi-KBy7-MT60IYQdVI72l8Hlonj9jD7mBx9d1XO9MBQW6lau9H1JpwZXfxaZHVifmVU-ZH-ZLBb7bEdw8c7Lt2FPhN-OMzPw9k7UEhSZZct9ZgTYZOEgrufJzsgt8tkx6g2QP3Jq35EFxtZuIN_8gv2SU=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFYbKB4m4la6y6pQUNu9lxocd3sG1Tbv1IfZUS-InvgOChg9FwJ8tfaZOlcxB1T2temkjQCniu7x5jmw-dxwujktuIDIAJ3e7NFmoEQMLInnmePQ1WdXYNlscuHQAP1sc5udCdCOuusB6Vo6NgeghvCxhslXjGJWNDHYKGRlyLr3gO6k9eNSKjWOddXmgCGKl8400f7LMXyPAB-
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHlcNTgnnpnXWWuOlzZ4EBlADhxtcD_oWejZueTfw5kSaCwMs6BTRJVlOQ5Chtvm0cXy36GtxutnR7yubZ3V4U5w5yjNXt7qXvApdg_HrhmNqUKmToLPSuzi_T3zjw31n2i4L58fN6ZG1s=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHNVfXkxubLruAOIVq1Ymy2N_nXIgIVTECZhuNH3rP9pPU7u-4_LLfglJFbZAEf4UACthtLQ04h2BjKhgjmid47GWZeKcNjYw7SFzC5_EktIq3YCHRb2KtAE6-6AT9pjzZG9tBNFVQe0ShNWoo1YReLO3gUIr0J
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGKtfHkac1jgp5wU4nanl8TOxdexphP-DQ7lmN62BtbHQUGX7GLK2WFMLc2da_hdtVaOsD45o92MSE9SYZIMZEhvwd4SXPUQ3GwMV6KYVSWxSU_JsFbW-ZQ5y-qL1RD9YnpPg5FOfLQWmqfGDashgtOmpqVeuLvMCbx2uwvvpQ=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEnhMEEaorGN-BGvlX8IaTHmkjzHFTxptpo77RBk-_5bSn4BNf3CAmFF9BeKu-A4UgDyezLWdVKQJGqkFa_P8fXvcz1YH7LD1Oymb4SCPsSDBLzdkprvlw1SM0wmuHOzfONet1Q6al1-cGrqsdUo7swjM9EL84YJx4zrMSIumPvjp3FwTlzFC1sX-XGoPP2-jQ=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHXbo4OuSXAUT7G9R6Lj6ABgG7tk06DaZSv_n__0Ba3BWk75hud8NZv3caEPdDXoOwzLvqM1pJYNCrG_R5YveBjJPouKS16OMuNFqXT9ldrhQVzcheoywYVgMUKgSgIFkTRr_vNL_YC6DvtVRaudvQ8HTAzWuAwiy-QLc0Z4JO6cBkJb0_TCEZTiesKwjnW0lRjocY7rg==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHnhW8VipadFSZmj03Gz_8R8BVfFJvHmgS2FW8eK35dMKIuMrKzEwdZPwnCWU8_1xnyWXKiX5_PhR1X1WZ3S_VmsvIhsaeuxqJbd2ObXVwVcbUwKSxsdEoZ37lIY2mqKdF6z93dn3u3EAWva674ieBnMx3M4APACZB4Qpb4G4uVozAuT2MdcSOWCEeL1DmPfSgT5DI=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGIgLVQUbmKWVeXQLPcvyWa_sW65wMh5H-uUxRhh6075KNolJq4GXovnpEWjI8T4fQuTqwgoTBz7CnWX3iLysM5BdKwN6g6fuU1RAwg5JTj8c6PTJwod05XxellcXNL-i8Jit8fCAniq3hSWGzGYfydtcN4eTw51j5VY99ngRB3Gb8W-My1Biapr4dSUhNHehte
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1V9WxuaAJ8T2EM-nuooJbzoUqYQ-zPVoUwglYViPPzPt-ceAIfTj4z1Yw1c68OOfUZnaOESPHLAP-A7-Ds7slu2xxHF2UzkAxvee7rI0rj4GUk_c_oSKYTd7qVHCasDmYTBnfCQ0siMhEd8tA43oQC98K9SpMAuvGfLKsxIBmRskRva9hpbZEla2kr89Os8I=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF1NGCdEKJGCEzkzSXSnnCZ2IatawJORJZnZPmd-UtVHMxTSTAnt7Z6twU87eejNwXOPcLRjjlvUxND8N698xDXGFgnlBNfVgQWMrxGFYvoyDlUNPwnq7g0YuV9r7nUezQrPtfDFE1br-0jGKfH61P0d13BhNL-EAHeptktM0Cb6H0l1_VV6Bb48zPTh1djt2qWRKixQA==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEZP2vXJ3INtv2E9upHgcJTrmykjsmsMOP-1bFabtMqVJ--TQESb0Ph-Ht3GOv9A9AgzQbVDFXbxvVfXd84ZhjXra5hC7SSND8644jz0v720NBiZZFhk9XmauUUl9OXAKJnnIl6sva7ni7G69QrROdH4HouBtFBsP0V8wwm_RcSBhLnRBSAnY9DXHx4IrlDPzhR7y8w26d87kctZfy5DKrdig==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQERNJVT9xvYK22X3AVOknE2LNeCqZEmb7LtZ6fa6_UMM4gitVNPgkyp85CnObhT7xa2lUOhLexDES_Qv607MzqNU7IEGyP80wb_7VVWYNZp35c6EB54kjqjTKTVsC1bpZ7BrhLAq7VA3RrO2EhBeH-nPoFmTkEKBld7rMgxpQaoLHdUeEDSpakq_pf4wA==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHhd7v9SaLwZIcYnm54joI9mmClFbrV1HLTG_TcsT7XgevxKC7P5g9NOvw0GxKzlk0TlLlOmahDLWx8bwoGLK_ztcljgANFi6_nI-s8Q6toVPMXRz7WNLNPsrbjw7PjLhylLl1de7_c5OFYG4hrdKpT7ZuJi2joxpW4M9cvLg==
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFNHCOkEUO_ieokNbbkKGgzz4DTck5yjM8Kwhgh1l35JUh5iPyrzRhsHBow2rtiA2UWHLgJ3VVA5RX80dehQSYqPz_Z4qGcXrvP1nhjs5qPmJP08Hi_W1vZX1dgcNPR1pVnojv3fnr4hsdrtrHtdRrYxvHMyBFQNkyvf4mnSsInVg-Cl6M=
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE5cxLFsIzzCSFAeGgzd-OAHgCa0hQnlD43xhxoPtbo6ZVuUpU5yieL54VU-rKa6UzIDRFibnXYWfWsOwNzXE0_5Y_lZHijQ4OFR6_JYLQ-AuocZQWzqTF6NWBIhpQk3WQEy-f6Wjf4ru_FbEyIM48jZ-8Cg-hdQCohMlzt
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHwqYDrfzACLEteVdzTnokYgK_HEBFoYYU_IoCHfZjkSosJdEC1UaODlUULiXAM7Ibon2GNL1QVpaYcGKLHG8bFYxik5pHJVdQ2NZZnyZ23qr5blhHOQ3PFDV5uEX1H518tfvwcGs_jtFZ8xtreQWXHU1ns
- aikido.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGtkLqZgf8QNRNBdrDOEee9HfuP0mcmetm17ccmE-CKQ89xEO5g-M7uTrTz59FATGZHID9I0ZQFuG1WeHWzAW4iE4jzJMbJT1FeQiwkNInBsAUV0Wv-IkovS10bbtZ77bHJbjeNSHLLQAgbb44DgVbGnw==
- medium.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHPMwWOxZ30NFiKGSsHIChqJrDmrmH_sjJG3UpdTrn9-PyK1xoYSysgfpjuCjN6vGYMJXWCVkxGNaXyLUkb_EaCpn620HTSOKQSkkZ355pN1A6p4B3Vw0m2Nijn6vF1B4dH7C80lZEIhxdZvFaqSvH4VXCNJhuP1-IaWnyhzJhBrumJoRbm_voP-RW247TcoI-piw==
- reddit.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFM3o6blj6krYalAw9Q95PUZX9kIHJfkCmNte8FKiu1ERSuAjJOXtEh0aEso9UMvUUnPjdAe3Wr0Xy7m11-jQJ-vassAnfmhej3cTne4CUCeUV-3TWwuH0VCUdGyraqb_dNu_DFjEAND2gcj9LZASMaKQtVSGBIy0oBtnukpI8FDkdXqA0=
- kestra.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFTwr1atJo2ZfRBXDX618LwrbQ70iSmz04zW1GkvR_UYubh0HIuanhKkCaMWx5KDRDzmtfpVirnEbdBte4AnqFnHA2MPFeuGVVO0I1lp20jL2W1w26FTi1TnXhxr_gj2yqJApdcZqYKJc6mSRJmjDwGkuaB
- reviewpricing.fyi: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH-MFwfQBzc6mSE90qJBZFhM4xxqj77Tafm9wvE9rmBAMxvBvsZ41cH0Vxo8bg7lgWTnIQI9IS7Y8ASi7GlxXZu1KwPeWOi-lQhnPkaz517upXbej1dfN9ZoyXJj0npSw==