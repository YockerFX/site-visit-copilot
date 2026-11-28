# 03 – Gradium Realtime Voice API

## Kernaussagen

- **Hackathon-Startlink (`https://gradium.link/big-berlin-hack`)**: Konkreter Seiteninhalt hinter dem Shortlink im Web nicht indexiert (nicht gefunden); laut Big-Berlin-Hack-Eventseite erhalten Teilnehmer kostenlose Credits von Gradium.
- **Produkte & Endpunkte (EU-Residency möglich)**:
  - **STT (Streaming)**: `wss://api.gradium.ai/api/speech/asr` (oder `POST /api/post/speech/asr`).
  - **TTS (Streaming)**: `wss://api.gradium.ai/api/speech/tts` (oder `POST /api/post/speech/tts`).
  - **Speech-to-Speech (Live-Übersetzung)**: `wss://api.gradium.ai/api/speech/s2s`.
  - **EU-Datenresidenz**: `eu.api.gradium.ai` statt `api.gradium.ai` nutzbar (gleicher Key, gleiche API).
- **Latenz & Qualität**:
  - TTS Time-to-First-Audio (TTFA): laut Produktseite ab ~50 ms, im unabhängigen Coval-Produktionsbenchmark 155 ms P50; Streaming-TTFT unter 300 ms erwartet.
  - STT-Genauigkeit: 2,4 % WER im Coval-STT-Benchmark (Nov 2026).
- **Deutsch-Support (`language: "de"`)**:
  - Offiziell unterstützt (EN, FR, DE, ES, PT) für STT (`"de"` oder `"any"`), TTS und Voice Design.
  - **13 deutsche Flagship-Stimmen** im Katalog, u. a. `Ronja` (`6XwZeudK_gn719g5`, Walk-through-Assistentin), `Mila` (`nMNZ0sOWZVbKyjaI`), `Leon` (`20zdyYrQPzKlCwkk`), `Mats` (`Kf5m22mROozoMWj3`), `Henrik` (`yyS1KYWs6mXoEw7D`).
  - **Text Rewriting Rules (`rewrite_rules: "de"`)**: normalisiert deutsche Zahlen, Währungen, E-Mails, Codes automatisch vor der TTS-Synthese.
  - **Keyword Boosting (STT)**: bis zu 500 Einzel-Tokens per `json_config.keywords` (`boost` -6 bis 6, Standard `3`) für Fachbegriffe wie `Hausanschlusskasten`, `Zählerschrank`, `Wärmepumpe`, `Faserzement`, `Reonic`.
- **Turn-Taking & Semantic VAD**:
  - STT liefert alle 80 ms eine `step`-Nachricht mit `vad[-1]["inactivity_prob"]` (Zukunftshorizonte).
  - `delay_in_frames` (Standard 10, Werte z. B. 7–48 à 80 ms) steuert Latenz vs. Genauigkeit; `send_flush()` verarbeitet gepuffertes Audio am Zugende sofort.
- **WebSocket-Protokoll (JSON + Base64)**:
  - Ablauf: Verbinden (Server: Header `x-api-key: ...`; Browser/Mobile: kurzlebiges Token via `GET /api/api-keys/token` als `?token=...`) → `setup` senden → auf `ready` warten → `text` / Base64-`audio` streamen (optional `flush`) → `end_of_stream` → Server schließt mit `end_of_stream` (oder `close_ws_on_eos: false` für Multiplexing über `client_req_id`).
  - Audio-Standard: STT erwartet 24 kHz 16-bit Signed Mono PCM in 80-ms-Chunks (1920 Samples) – alternativ `wav`, `opus`, `ulaw_8000`, `alaw_8000`; TTS liefert standardmäßig 48 kHz PCM (oder `wav`/`opus`).
- **SDKs & Voice-Agent-Frameworks**:
  - **Python-SDK (offiziell)**: `pip install gradium` (Python 3.10+) mit `tts_realtime`, `tts_stream`, `tts`, `stt_realtime`, `stt_stream`.
  - **Rust-SDK & CLI**: offiziell vorhanden.
  - **JS/TS-SDK**: kein offizielles First-Party-npm-SDK von Gradium gefunden (nur inoffizielles `@confiture-ai/gradium-sdk-js` v0.1.1 von Dez 2025). Laut Gradium-Doku nutzen Browser/Mobile-Clients direkt natives WebSocket mit `?token=...`.
  - **Voice-Agent-Orchestrierung**:
    - **`gradbot`** (`pip install gradbot`, Open-Source-Framework von Gradium, Rust-Multiplexer + Python-Bindings): baut Voice-Agent mit VAD, Barge-In/Interruptions, Tool-Calling und Vision-LLM-Support in ~50 Zeilen Code; explizit für Hackathons/MVPs empfohlen.
    - Alternativen für Produktion: `livekit-agents[gradium]~=1.3` oder `pipecat-ai[gradium]`.
- **Credits & Limits**:
  - Free Tier ohne Kreditkarte: je nach Doku-Stand 20.000 Credits/Monat (0,4 Std., 2 Concurrency, TTS max. 1.500 Zeichen/Session) bzw. 45.000 Credits/Monat in neueren Blogposts angegeben.
  - Verbrauch: TTS = **1 Credit/Zeichen** (~750 Credits/Min.); STT = **2–3 Credits/Sekunde** (FAQ nennt 2 Credits/s, Credits-/Pricing-Seite nennt 3 Credits/s). Hackathon-Credits vor Ort abholen.

## Empfehlung für UNS (24 h Restzeit)

- **Architektur für den Live-Copilot (Mobile → FastAPI → Gradium + Gemini)**:
  - **Kein separates JS-SDK nötig**: Mobile/PWA streamt Mikrofon-Audio per WebSocket (oder Web Audio API PCM16) an unser **FastAPI-Backend** (oder direkt via `GET /api/api-keys/token` an Gradium STT). Backend-Proxy über FastAPI ist in 24 h sauberer, weil derselbe Stream gleichzeitig das **Transkript mit Zeitstempel** für unsere Reonic-Pipeline speichert und bei Turn-Ende sofort die **Checklisten-Lücken** aus dem Session-State abgleicht.
  - **Schnellster Pfad für die Voice-Challenge**:
    1. **Option A (Empfohlen, volle Kontrolle)**: `gradium` Python-SDK (`stt_realtime` + `tts_realtime`) direkt im FastAPI-WebSocket-Endpoint. Trigger für Sprachantwort entsteht entweder durch **Berater-Frage/Pause** (Semantic VAD `inactivity_prob > 0.5` + `send_flush()`) **oder** nach Foto-Upload („Foto vom Zählerschrank gespeichert – Hausanschlusskasten fehlt noch.“).
    2. **Option B (Wenn echter Free-Flow-Dialog ohne eigene State-Logik gewünscht)**: `gradbot` (`pip install gradbot`) mit `Lang.De` + OpenAI-kompatiblem LLM-Tool `get_missing_checklist_items()`. Risiko: Zusätzlicher Rust/Build-Step (`maturin`) kann bei 24 h Restzeit im Docker/Dev-Setup Zeit kosten.
- **Praxis-Tipps für "Uwe" & Jury-Demo**:
  - **Deutsche Stimme**: `Ronja` (`6XwZeudK_gn719g5`, ruhig & erklärend) oder `Leon` (`20zdyYrQPzKlCwkk`) nutzen + `rewrite_rules: "de"`.
  - **Keyword Boosting aktivieren**: `["Hausanschlusskasten", "Zählerschrank", "Wärmepumpe", "Durchlauferhitzer", "Faserzement", "Asbest", "Reonic"]` mit `boost: 3` übergeben – verhindert Verhörer bei Fachbegriffen enorm.
  - **Audio-Puffer-Fallback**: In lauten Kellern/Hallen oder auf wackligem Messe-WLAN `delay_in_frames: 12` (960 ms) wählen und Push-to-Talk oder klares Wake-Signal im UI neben Semantic VAD anbieten.
  - **Demo-Trennung einhalten**: Im 2-Min-Reonic-Hauptdemo läuft Voice nicht im kritischen Pfad (`DEMO.md`); für die **Gradium Side Challenge** (separate Jury/Tisch + zweites Submit-Video) einen dedizierten "Live vor Ort sprechen"-Button in der Mobile-App zeigen, der in < 500 ms mit `Ronja` antwortet.

## Minimal-Codebeispiel (Python / FastAPI + `gradium` SDK)

Ablauf: *Berater Uwe spricht ins Handy („So, Heizungskeller ist soweit durch…“)* → Gradium STT + Semantic VAD erkennt Sprechende → Python prüft fehlende Checklisten-Slots → Gradium TTS streamt Antwort zurück: *„Alles klar. Foto vom Hausanschlusskasten fehlt noch.“*

```python
# pip install gradium fastapi websockets
import asyncio
import os
import gradium

VOICE_ID_DE = "6XwZeudK_gn719g5"  # Ronja (DE)
CHECKLIST_STATE = {"dach": True, "zaehlerschrank": True, "hausanschlusskasten": False}

KEYWORDS_DE = [
    "Hausanschlusskasten", "Zählerschrank", "Wärmepumpe",
    "Durchlauferhitzer", "Gaskessel", "Faserzement", "Asbest",
]


def build_copilot_reply(user_text: str) -> str | None:
    """In Echt: Gemini-Call oder schneller State-Check auf fehlende Pflicht-Slots."""
    missing = [k for k, ok in CHECKLIST_STATE.items() if not ok]
    if "hausanschlusskasten" in missing:
        return "Verstanden. Foto vom Hausanschlusskasten fehlt noch."
    return None


async def speak_reply(client: gradium.client.GradiumClient, text: str, send_audio_to_app):
    """Streamt deutsche TTS-Antwort (PCM 48kHz) direkt an Mobile/Browser."""
    async with client.tts_realtime(
        voice_id=VOICE_ID_DE,
        output_format="pcm",
        json_config={"rewrite_rules": "de"},
    ) as tts:
        async def sender():
            await tts.send_text(text)
            await tts.send_eos()

        async def receiver():
            async for msg in tts:
                if msg["type"] == "audio":
                    await send_audio_to_app(msg["audio"])  # Bytes an Client-WS
                elif msg["type"] == "end_of_stream":
                    return

        await asyncio.gather(sender(), receiver())


async def voice_copilot_loop(mic_pcm_24khz_stream, send_audio_to_app):
    client = gradium.client.GradiumClient(api_key=os.environ["GRADIUM_API_KEY"])

    async with client.stt_realtime(
        model_name="default",
        input_format="pcm",  # 24 kHz, 16-bit signed mono, 80ms-Chunks (1920 Samples)
        json_config={
            "language": "de",
            "delay_in_frames": 12,
            "keywords": {"words": KEYWORDS_DE, "boost": 3},
        },
    ) as stt:
        transcript_buf: list[str] = []
        high_vad_steps = 0

        async def producer():
            async for chunk in mic_pcm_24khz_stream:
                await stt.send_audio(chunk)
            await stt.send_eos()

        async def consumer():
            nonlocal high_vad_steps, transcript_buf
            async for msg in stt:
                if msg["type"] == "text":
                    transcript_buf.append(msg["text"])
                elif msg["type"] == "step" and msg.get("vad"):
                    # Semantic VAD: längster Horizon > 0.5 über 3 Schritte (~240 ms)
                    inactivity = msg["vad"][-1]["inactivity_prob"]
                    high_vad_steps = high_vad_steps + 1 if inactivity > 0.5 else 0
                    if high_vad_steps >= 3 and transcript_buf:
                        await stt.send_flush(flush_id=1)
                elif msg["type"] == "flushed":
                    utterance = " ".join(transcript_buf).strip()
                    transcript_buf.clear()
                    high_vad_steps = 0
                    reply = build_copilot_reply(utterance)
                    if reply:
                        await speak_reply(client, reply, send_audio_to_app)
                elif msg["type"] == "end_of_stream":
                    return

        await asyncio.gather(producer(), consumer())
```

## Quellen

- Hackathon-Link (Startpunkt aus Briefing): `https://gradium.link/big-berlin-hack` (über X-Post `@GradiumAI`)
- Gradium API-Dokumentation (Start, TTS, STT, VAD, Keyword Boosting, Browser WebSockets): `https://docs.gradium.ai`
- Gradium TTS WebSocket Setup-Referenz: `https://docs.gradium.ai/api-reference/endpoint/tts-websocket#setup`
- Gradium Browser-Rezepte (Doku-Index-Links): `https://docs.gradium.ai/guides/browser-websockets.md` und `https://docs.gradium.ai/guides/recipes/browser-microphone-stt.md`
- Gradium Pricing & Credits: `https://gradium.ai/pricing` / `docs.gradium.ai` (Credits/FAQ)
- Gradbot Voice-Agent-Framework: `https://github.com/gradium-ai/gradbot` (`https://gradium.ai/gradbot`)

## Quellen (Grounding)
- jaydenha.uk: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF2pVd-DHnM7_YcEUv2KmIFvK5rwPULKPvv7-MKdv9GABBqgHPsWNYq30Em18pEu082EXMZb3gsfQEsSl6iqtS2S1ViL8pF7Yj3rBuL4BfR9WG6VSQ1mZsgHjHESA==
- thedelta.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFYU51D5KBcW6hHQMtn2EGanZrADB1ddN8k2hCo3w28cK2HUBg9eN3Lx_mNEzyQm-YwrEbWXc7sWlcNtkmNuotMkphHKReLQE8M3Up-7b9PXjhp5moz73Bt75t0WDOmef-ntMHf9fq0xu_rbIJXJjvn4MHIu1RIJ87b3aPBUVUVaC8=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG6SnJoSJR_jAyf8XVXlQ3IhDwZhA7JYRTkzci-9qFTPF9UdaDhCzsfwaLiayFCt6xbjmELml9Bu8JU3S7h2toTmDnsFoS_SHV-VtFTz90wm-ByQDVXMmBwV5WVrcDzxIEwp-Ku6W0Xyw==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGUuvKq5Xj9WM-8izvvhQB2xTEN52IZxiMyWa7awoz4bkSxh8bfs5yeXOa3ABkgHDDNA-zJe10073gezfIYcI1rqxHGRO9F8oYNTefhSKnxL0Ly2IXtonz27yXbjWQs
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFk09v0TMbjHPB6h60nZBbnxCp640QkALbY9rO6cy4kJ-lDm1xeFbilLweivVOMpqClwIgAGfXVngF9XmxlNTS6rc9Kkih5lki7BcecS5kEpPIN8HgIGOKq2Um3gs9jmY-tac_-TvH5tYw=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEkp4GH8oBLx8HBzgLOwIO92NaZEvRG6yGPEG00EvRi1PYvR0gOwiYE9YjQ0sMV5ts6nlV1I84GtbozQq5hsqVYCjixdTr-wQ9wltMFzqK1BgqPkmwKxU-tB0uFFpv3wjhSKVmun6YO4q2cg4QO
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF-OWsWG6zmjGhy12cQqtGdXw2VnSglMT0jqfh8arb_1s_fb5XICLRH_mrsedUGT3cK1HfEhQ5XJCvNNxg2ieAJhL3NeItliB1PuyO_kQRXFghGYJqn4HjiiEtzB9J58zQSC24U
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG3LPe_9YWJAROokci76SVr-Iy7QJfSlotPrzBPbkoy0fSYNfWmUuvfwqPnSLf1aFzcG9rp1roHG64ejd4c-RxUSUMbUHutp2p30kJUUBir4O_YX0QGx9xtHOACTOpIZrhCFONtkMIj
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH44K7bC855zqyusI-WdWv_pgMeDhgM0XPiAwoeyJVkiQH4FWqrvWApd8QDuozpNnIU_YGD7R7GZHAgjjaYO9GlxcaVnU2l_bVcuUM=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGwbvtF4BxMhmdyZZOZ_1NPziiZvJCrjOXmLwcGBTtjoEjy9hi0e710qlTokaRc7QR2XcfjzQ4wJEMs-nJmDJC7QX43sURzUN5EZKV-ciFtH0g647zUllM=
- youtube.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFKW5VkmHPtT3LyQTZvkxsjc8un_TZOupKSkZg3vTiFKez0g4uTzmljlWeGxr_GhCKKm7S09XYDUk0erHUoeCpboQVYii8X5HNeJn__baD_JLKHvGAzvmgJP1aFWKr3Zj0=
- youtube.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFw9k5WU9lCDGY9DfyqTtUIejFDV-wlWjWm-TgdU2DemtEu1tH7g-nqhtUPWFSWNk6f2hOeY5HaXm_szclTrF87CjJf_WCos1O75y7KBa1_uxSsUrjyu1gERP7nCXPD3Yn9
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHiP6KFR2yboDxnPHcKEXQR678olz3XzOCMgImKaKSqVAwQSEKNe8PZJhqDHOloGgAD-Hhrnjm1PIAlDIhVvnoiD5JsBjcp5keotCKgVHfBaxYsODmM02v5NY8CUIpe3XP4bCbOUIKYzjFemiyMqbe0Qw==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGMWMxHC8uGJwJxSZeD1dCDV26SAKP27Cehf7fq9UWLPsc0q_JAynneQLtlO_-86BjWUqTOY7ARw2VQcxAPYlvBm__1NF20hlb5c4B1XCfOdI2F_OAjllIUa23AxSsLn0Vw
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFxHG4Dkhn_OWuf2PKxbzbekCgxte1Pz-AXz6Gu7K8Z_w_-m9N3K_VW0BGsMy04b98PRtU5ds8NHmPoVyXuP19u8n4eTxt_mseFMhryLWxnz9CVYmAGojuObWfmBbUZsc4Kn0Lm4gRive2k_53TDio1jB8B4O3shjY=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHKfhWuILK49essMsiSdXCNynvxdiYpW2Vhk6X5pZx4C55SQdF25T04xB-XHaHgHT5Bl8kJIBK43201pEvGMtcgfs4rpm8ALzX9INk30qzZkQHh3LbSclhADAynh9Ki886kgvoCc2CcmA==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHW9SKlnCx5Lfm9YGvrSLnAgAuswZFFRHnozZoZvKzpJClk8KVGegTr3KhIi4mOJ9Tu5B4f8-urDyiYOSoC51OUfWBsTz3ix9In8U_1r3folhzC8B5JOivBoDNu7vG18jcWZriCa8lxbl5yftQ=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHKEvFXkrIPFWtwcdFXg-rLeYdvYkywZ8DPbkmBX4o91bXyJHXIZo2iTftvavh87k4z7wUxq5_gAVbIZbnqPowGMJfKs_mXPTxr5lmhwCPjhcLhO2_n1iBBO9d6rrce9b5MExmgYAiApu0hdA==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFx6OwN9d_O6c_sKXAuWtzrZDhrIU0mIPVkZOOfLosO_h6Nl68XXFWZvHBOoOn1ak9dv2cLJRbeUcd2ofw2UrFXR1Vq8uEIPRJJm2tqd0cBWVHnRgiuPTy_L5ZbqMu8G7W0lYE=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEEXEXs7sjC-1C24mrAlYsihyaqbgWDK6kFh2knaUDIQGKMRoQ8C3U6rT2qtgx8NTnPpULjojXRMD0rVPKGazrWitaCPGvWG7fwBKNmwZ1YoLMPy5bsRfsz1_oY6Uf9JxRdNA==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEpR1iXRhp7LHOVF0DmKabEE9KqFQtJb5Fhs1O32nHfB1kFNhM7i3T-6zsugCZqpar-YqeJrsWX7r7SWoDADHwjU53jzkhS1OsODJzU6eQmaVzzgahke0SOICyi6cdbCxygwQM90rAlJ1O92_E=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFXtpeDHB-PxLiWuXc58PwzIOtqnlTXi4JFEUemFtMSx1G3e7NJC9p4wDqH9irSPfLHdOz49tr_UDYbPwSR49wq08AUsarWiMe1SpB_2cvnLecKa8gOqXHl29d5ALw9sLxJ6KQ1JIBoAbBw
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHEQFeVJ5drUFdlMp2FQMqZJjcS9NZHnLRS8Ub0nC28_DhirC_R3bQE7xPW9WAQ1L2aZqPTsZd1yMIUKyv1F3UXF6p1wkz0sCGFLy2pm-s1Nk2ViKKSElWowhDfjRXP6FKGlolX8wNH1A==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGgkAno7VryO-vok-IcTZry-0VHnOXiX7t6umUADmKldEoV4oAXXajn2gKWV1W8n0_INVlk1xnHQU4fo7mwtdiZIYgJ0YVRGDSjcnF0Grvbb5B5AIrr4pNG8c73lJLqhu0DhyTnDrUSQhRemQ==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGxbQwsLwzqp1lc_nIL1fO9xdxaykHNbT7x0t6YVmLOHzWq2AfJVPgZfCFhBAU5VisXyleKrnL-bVsFKHoCKKIAWKXrF_-djvOJcIRPHE30kQidx6JH5sO2pbCcokTcO8IfZ6AGOk6w
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEZZGDN7z2u84geYSm4V567b3cPJoo22fiaYF33c-VE3W-bGocOny0U8VdSlwQLSkSJVwnxXkZJltl9cRt0G7jUVxsOS6AK53B8DkMmBCr9YI3nsiRpBHaO_a2TmcYgLQVVwypKv_Wf
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFEfQ1O9iiSPgup7k6XOVTinxLfl0Hs6M9Nz4q1z8y87cM0VJC8IbU5-dRCFN66C5zdy43D34avNIUj5uQxw05K-S1KlKvYcRveQL9QEZoUkdXYwZvn1FnHDBdFPQYQWESdeQ==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMmqZ5k29Z5Tit4SDKk14aC0jn6cMh0SV_xErVP80MwHt-tP7nwf_Od18yXkGN9bqi5dM2y8WgaGuGgxBrG67gfuSy1WTOhKHce6IYnKiNsEsEj4CpcNtQpoXmYOVgZDryOA==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG-b2K9goNty1rm5GTiSBzAg6VP7GgBllrxtVje47DFnWjR420zjlObiyuyJWr1eSp5Q3xwCDEhBW9IyN0Broxbey2zis6sfNN6rTnFDjGr7QVf6eeqyQ0jzHvm_Xqv7Rw=
- npmjs.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHxBRM3BIMG9BOVuTkbYWLL13NQsISM87Ud-YIAFoNXq7i4xKz0KpsS31dwyclpggG9fCFxHKr4DtmNYi3SJSlO0yGl4CN2onCPmADBuZDbUW3m-WU8Keo7B_2lB3U04XD_n9gsG_NL9BUBMrthrj85
- npmjs.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEyJGrDqbzJshFoTUNYxme45XHAVRPjUHlXtA6QlNBuAhl1FPiTyCnCZGseoHSyZ3Aanxb8cpZCahfhCvlpvTKSX_eoV53ux15MwfwCm2s4EzvOT_LaSQ==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGoq5EHFE5qaBElE4WkNTkFjbG5eI1y0SaOldHQghdGPhRbWj2ekjElYqqzOZBJva6nvFfV_q1l-ortUZpkr-yz4v3swAhXOZzuD_QWxwr2QEkVK4ysrYqcqHrsjS-gnSP1Zo0fLDnNs2ZXtf_3Q19tH4x9
- context7.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGmx48zeOHHTwZvHrfBSExsFu1WQNvBNMbE_XvLCHFgk9BP5JT4JccFuBngPFYnkgDQj2EplX5y8x45JYsRg8WhbnlSMoDgunoNF2iM49CXspfmAsoGZYorEarVWBY=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHJ2-khH-ozWWHTmN3j3q1BxAlAWE2l0ekD2BqZpZC4LexsUF5CgXAJLzCN8IWdiCfVi89z7RfcXFahfbbF7G7aE11c16EF6EX8tO6gq9acBR-VroKW
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEwLzLK0t9J8WOHn3ypHeELM_VclSNSk4FoCSfuBYWKa5gLG9SAuboMqqS0l_Rp0hmVjqdwiA4lRzjZxcox3vrBxGSX50Y7id0vLgE9WivBiSdh9Gp-sXG5Y5dTz23JqXDhVCQ6y1HwOJd4lTZ1I6Vm146eNSjOtE0uZReI_5AoGKbrqW9F
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGPd5kbpXKAop094Qw_juhKvBSsDdTvW3OSYJZpwAv78L672KJmljdIdi_TWlvyPanLC01zO3NbLEo1wl3eei609ob7HO4h36i41sPDdkTgtRUtnVNuIQo1
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGXTLlHB9OTGFQXQ3WuMrN_F8tUJjZk4_A9JV3VhV1_8P7w2OgRvrPaoApMFpgVfgaRcfrTjXjIyJRDh8QD1wZ2NIbiAvTX4IrPftQSn7MJg4B3igpz0hb3JTLBL9ayR11xlTflo5xO7fEOVA==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGICYT59320iOsBql-ep_4iE2Q8hpMkIGYHibxnZ-t39KE0FkBdXv1nXqN2xJOTJ4_o2-7wodbz-UY8MOzU5sMM1XDj4sIMCMWgqe8xzdlYSkCB8aud6nHCAenSfStoEt2PY0EbY9gUNJFES7TBocKBAzTK
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFShBNhtCI32reBAChyfS09elDdwsFgwN2s_NU1IdTNuqMLjEnU_CGBi5p5vWNcNgRlHmOg7zBPaF1lyUBf1O9d6y61fqmq3KMiNw1LEm0Dk-OmJ6H8uLNzY4y_Bg==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFNZ6RHg0aMtw5vmrIgEqkF29clcGcPJGkmuO2zRIPHYgO7JRaFz0PE4i82xAReX39Y4VtZw4jjXvIoIVBHMPZRNPxxoiyEN5u6o3XZlsSi8eAIaRW43yh9PKu3zKnShgUxOVrH_P8Pa9F7Kj2xFGHLXVtnU3wu6YIRoFG5d3n2McA=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHjejtmBEskX-xMeJMm0VnIx5s9bNbA7u1QWhicQbFi0XZpDF6scnwiVCSXSyJDwh-WzpAmhBQeDdvRxXrYyc6gLtBvPx02mXnOaRVsR3pXIkU151icJtnadwcG2Nyz
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQERbYA8ZF2SChsdGCtbiYqYawKmnBMjjpFBZaeBrdEdwe0hT9LPxZNbsIiQsKMJ4bTgxIUVfK2KUQX14NTsNsT97s0QUxHg1BYA0hIuT9YjBIkyiRzm6NMYoi4=
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGYS7CDDaEEIRswzkqxnS2Z7JXjqbjcEJJOpr6VGqy3SsW1gTJll3gbAK4n3mHTYc_0y8Y02WVYrpONWU2xVExaIm_ZP-RaZQ6nhqxx1A==
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH-befFzHzGfqwahFRec49TfpHZSSbG_NKAGBl0CdR7_0-xDIz1B7QP9miHQ_tLGbQi2EV1dY23LhIY1hDSZ_2aJ8ustwuwafMqOT_fjAPfJh2dDcPB
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH_rHCjaQhsj9JY--uGyyCcppucQFMxd5w6uEIByPafDGWyTG1sWhNaBAikg15i7-4hKi93aOZGDEdKVvuxUOkwNzJs2NThnWdXqiPOLN_Dw5vkunBtP86DPzNqonXda4WSmgRn
- gradium.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHguD_lpWlsK8pH5dTnNTcp0vWok_7khaM59vHoaaLfeTaVEYDs6lZDfSqqRjebHw52JMf7o1XVRtCc1cvC9qscRa7Mps0yqnFXtjmR4jqI-Q==