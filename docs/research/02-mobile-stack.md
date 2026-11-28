# 02 – Mobile Stack (PWA vs. Expo/React Native vs. Flutter)

## Kernaussagen als Stichpunkte

### Vergleichsmatrix für unseren 24h-Hackathon

| Kriterium | PWA (React / Vite / Next.js) | Expo / React Native (SDK 58) | Flutter |
|---|---|---|---|
| **Kamera + Overlay** ("jetzt den Zählerschrank") | `<input capture="environment">` nutzt native Kamera **ohne** eigenes Overlay; `getUserMedia` erlaubt Overlay, hat auf iOS im PWA-Modus aber teils Hänger/schwarzes Bild | `expo-camera` (`CameraView`) unterstützt echtes Live-Overlay, Blitz/Taschenlampe und `takePictureAsync`; **in Expo Go enthalten** | `camera`-Plugin mit Overlay möglich; `image_picker` nutzt Systemkamera ohne Overlay |
| **Mikrofon / Streaming-Audio** (Gradium Realtime) | `getUserMedia({ audio: true })` + `AudioWorklet` (ab iOS Safari 14.5+); iOS-Tücken: Audio-Routing springt teils von Bluetooth auf Lautsprecher, `AudioWorkletGlobalScope.port` fehlt auf iOS, HTTPS zwingend | `expo-audio` (~58.0.12) bietet `useAudioStream()` für Echtzeit-PCM (`int16`/`float32`, z. B. 16 kHz Mono) auf iOS/Android; **in Expo Go enthalten** (Web nicht unterstützt) | `record` (ab v7.x) oder `mic_recorder` streamen 16-bit PCM direkt in Dart |
| **Offline-Upload-Queue** | IndexedDB lokal nutzbar; **Background Sync API auf Safari / iOS nicht unterstützt** (Stand Nov 2026). Sync läuft auf iPhone nur bei geöffneter App | `expo-file-system` + `expo-sqlite` + `@react-native-community/netinfo` alle **in Expo Go enthalten**. Foreground-Queue mit Auto-Retry bei Reconnect schnell baubar | `sqflite`/Hive + Connectivity-Listener; echtes Background-Sync erfordert plattformspezifische Native-Setup-Arbeit |
| **Demo auf echtem Handy ohne App-Store** | Sofort per HTTPS-URL / QR-Code auf iOS & Android (kein Install, aber zwingend HTTPS) | **Expo Go** App auf Test-iPhone/Android + `npx expo start --tunnel` → QR-Code scannen, kein Xcode/Store-Build nötig | Android: APK-Sideload einfach. **iOS: braucht macOS + Xcode** (Free Provisioning über Apple-ID nur lokal per Kabel/Trust, läuft nach 7 Tagen ab) |
| **Agent-/Team-Speed (24 h)** | Hoch (reines Web/TS) | Sehr hoch: **ein TypeScript-Stack** mit Web-Backoffice, geteilte Schemas/Typen | Niedriger: Dart-Kontextwechsel neben Python-Backend & Web-Backoffice |

### Wichtige Stolperfallen je Option
- **Expo Go vs. Development Build:** Solange wir bei `expo-camera`, `expo-audio` (`useAudioStream`), `expo-sqlite`, `expo-file-system` und `netinfo` bleiben, reicht **Expo Go** ohne nativen Build. Pakete wie `react-native-audio-api` oder `expo-stream-audio` erfordern dagegen Custom Native Code und damit einen Development Build (`expo run:ios` / EAS Build) – im 24h-Sprint vermeiden.
- **Expo Go auf iOS & Hackathon-WLAN:** Auf physischem iPhone müssen `npx expo login` (CLI) und die Expo Go App mit **demselben Expo-Account** angemeldet sein. Blockiert das Event-WLAN lokale Verbindungen, `npx expo start --tunnel` nutzen.
- **PWA-Risiko bei "Uwe"-Kamera + Offline:** Ohne nativen Kamera-Viewfinder lassen sich geführte Overlays auf iOS nicht zuverlässig bauen (WebKit-Stream-Bugs im Standalone-Modus vs. natives `<input capture>` ohne Overlay), und Background Sync fehlt auf iOS komplett.

---

## Konkrete Empfehlung für UNS (24 h, 1–2 Entwickler + KI-Agents)

1. **Wahl: Expo (SDK 58) mit Expo Go (TypeScript).**
   - **Warum:** Deckt **alle** Anforderungen (Live-Kamera-Overlay mit Taschenlampe für Keller/Zählerschrank, echtes 16-kHz-PCM-Streaming für Gradium Voice via `useAudioStream`, lokale Foto-/Upload-Queue via `expo-sqlite` + `expo-file-system` + `netinfo`) **ohne nativen Build** und **ohne App-Store** ab.
   - **Synergie:** Gleiche Sprache (TypeScript/React) wie das Web-Backoffice; Checklisten-Typen (`schema.json`) lassen sich direkt teilen.
2. **Sofort-Setup in Stunde 1 testen:**
   - Ein echtes Android- oder iOS-Testgerät mit **Expo Go** einrichten, auf iOS vorab gleichen Expo-Account einloggen, `npx expo start --tunnel` gegen das Hackathon-WLAN verifizieren.
   - Direkt einen 20-Zeilen-Smoke-Test für `CameraView` + `useAudioStream` auf dem echten Gerät laufen lassen (Hardware-Test nicht auf Sonntag schieben).
3. **Offline-Queue pragmatisch bauen (Foreground-Queue statt Background-Worker):**
   - Fotos lokal mit `expo-file-system` speichern, Job-Status (`pending` / `uploading` / `done`) in `expo-sqlite` ablegen und bei App-Start sowie `NetInfo`-Reconnect automatisch hochladen. Hintergrund-Sync im geschlossenen Zustand (`expo-background-task`) ist in 24 h und in Expo Go nicht nötig/zu riskant.
4. **Plan B (nur falls Expo Go auf dem Demo-Handy scheitert):**
   - **PWA (Vite + React)** hinter HTTPS-Tunnel (z. B. ngrok/Cloudflare) auf einem **Android-Testgerät** (Chrome unterstützt `AudioWorklet` und `Background Sync` stabiler als iOS Safari).
   - **Flutter nicht wählen:** iOS-Deploy ohne App-Store bindet an Xcode/Mac und kostet durch Dart einen zweiten Tech-Stack.

---

## Code-/API-Beispiele

### 1. Expo: Geführte Kamera mit Overlay (`expo-camera`)
```tsx
import { useRef, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';

export function GuidedCamera({ slotLabel, onCaptured }: { slotLabel: string; onCaptured: (uri: string) => void }) {
  const cameraRef = useRef<CameraView>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);

  if (!permission?.granted) {
    return (
      <TouchableOpacity onPress={requestPermission}>
        <Text>Kamera freigeben</Text>
      </TouchableOpacity>
    );
  }

  const takePhoto = async () => {
    const photo = await cameraRef.current?.takePictureAsync({ quality: 0.8 });
    if (photo?.uri) onCaptured(photo.uri);
  };

  return (
    <View style={{ flex: 1 }}>
      <CameraView ref={cameraRef} style={{ flex: 1 }} facing="back" enableTorch={torch} />
      <View style={styles.overlay} pointerEvents="box-none">
        <Text style={styles.prompt}>Jetzt fotografieren: {slotLabel}</Text>
        <TouchableOpacity onPress={() => setTorch((t) => !t)}>
          <Text style={styles.btn}>{torch ? 'Licht AUS' : 'Licht AN'}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={takePhoto}>
          <Text style={styles.shutter}>Foto aufnehmen</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  overlay: { ...StyleSheet.absoluteFillObject, justifyContent: 'space-between', padding: 24 },
  prompt: { backgroundColor: 'rgba(0,0,0,0.7)', color: '#fff', fontSize: 22, padding: 12 },
  btn: { backgroundColor: '#222', color: '#fff', fontSize: 18, padding: 14, alignSelf: 'flex-start' },
  shutter: { backgroundColor: '#16a34a', color: '#fff', fontSize: 22, padding: 20, textAlign: 'center' },
});
```
*(API-Grundlage: `CameraView`, `useCameraPermissions`, `takePictureAsync` aus `expo-camera`.)*

### 2. Expo: Echtzeit-PCM-Audiostream an Backend/Gradium (`expo-audio` in SDK 58)
```tsx
import { useEffect, useRef } from 'react';
import { requestRecordingPermissionsAsync, useAudioStream } from 'expo-audio';

export function useVoiceStream(wsUrl: string) {
  const wsRef = useRef<WebSocket | null>(null);

  const { stream, isStreaming } = useAudioStream({
    sampleRate: 16000,
    channels: 1,
    encoding: 'int16',
    onBuffer: (buffer) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(buffer.data);
      }
    },
  });

  const startVoice = async () => {
    const { granted } = await requestRecordingPermissionsAsync();
    if (!granted) return;
    wsRef.current = new WebSocket(wsUrl);
    wsRef.current.onopen = async () => {
      await stream.start();
    };
  };

  const stopVoice = async () => {
    await stream.stop();
    wsRef.current?.close();
  };

  useEffect(() => () => { stream.stop(); wsRef.current?.close(); }, [stream]);

  return { startVoice, stopVoice, isStreaming };
}
```
*(API-Grundlage: `useAudioStream`, `requestRecordingPermissionsAsync`, `stream.start()`, `stream.stop()` aus `expo-audio`. Hinweis: Eigene WebSocket-Transportlogik erforderlich; `useAudioStream` läuft in Expo Go auf iOS/Android, nicht auf Web.)*

### 3. PWA-Fallback (nur falls Web nötig): Rückkamera + AudioWorklet
```js
// Rückkamera mit Overlay-Video (benötigt HTTPS)
const videoStream = await navigator.mediaDevices.getUserMedia({
  video: { facingMode: { exact: 'environment' } },
  audio: false,
});

// Mikrofon-Streaming per AudioWorklet
const audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
const ctx = new AudioContext();
const source = ctx.createMediaStreamSource(audioStream);
await ctx.audioWorklet.addModule('processor.js');
const worklet = new AudioWorkletNode(ctx, 'processor');
source.connect(worklet);
```
*(API-Grundlage: MDN `getUserMedia` & `web.dev` `AudioWorklet`.)*

---

## Quellen-URLs
- [Expo Docs – Audio (`expo-audio`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHLESkrsg6wRwwdxr4PvM5YlG3XG5IjUUxn8fIvbsyPZNtdg-HmC1CuUMZNSNvsJBi8IzlLNioBH8Qx8V0QmI3Zpb98WXb-WcXpNtx79Nb6nWh63RffJOmyomovUi5KnzCDtSLl2A==)
- [Expo Docs – Camera (`expo-camera`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGFuN8tzdG39kQlzdfzXbkwdrlGjtey4egFm8OAuo1br1pJG8ahWi-e8RUMVIKfmlNmTZ4GM5UndFvWndv0otkQECRMn8ahx5lwCFg032-6FzarwA3EcyPAID9bCOrgEgzaLIjFUGQ=)
- [Expo Docs – SQLite (`expo-sqlite`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFaFGJ36ocWLkxtNle4BQ373uXVb8Wp7FQzyfWbvZOKhnH8b56DI1hVbLkz0umBUXCk80N3WzWoloU-yqyr37FEQjKHNwmy88qicKp5WWrQId6oU1v3UeoV4dBL4KEjHWGOMsp9iBsO)
- [Expo Docs – `@react-native-community/netinfo`](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFU6JuQB8CBbI6XNFgrPLgfMGumbw3urXlkTB59EKfl8Tjz3zhfx9tpLLxQtgeNIrGOhos9gyM1Q0iVv-hR-2Rzk-rZwTIDnV-FNEcVMG-8AR8yXKXSpzm74nXzMFREcpGYa05FXzCRsg==)
- [Expo Docs – Start developing & Tunnel (`npx expo start --tunnel`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFJ9LiXXYakUtMTfFWhJ99s28SwYVkN_yguvACfG8RhmZganwDLHPnqifIoFA8jPV85O2Xf4Is4rtogpul0kJcalPeND_kgud1-urh8GcT2rBcztzaGszW6xHjA3Bxuyeq0zMXag8-5C-U=)
- [Expo Docs – Expo CLI (`--tunnel`, `--go`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGKd7KSeJTemFkKAtM5uVbQvKoRibUZo0fdvWxhswOmDraFSSK2PnlnfI7LYnJ8dsp4LMW4_6Zrs3DyFG6z0zgQorshdz4dBv_dIUfdhCIafZyaBjgDapXygHw=)
- [Expo Docs – BackgroundTask (`expo-background-task`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1W2rcYhKDZtBzS36ACfFGqcfDR12ysyLpRJYRwjascEQyfnEHHc8FHGBCG4-SqPsuRVmuJS7fHD882Jqbz_1j90MdDKQ19-OTP1hv_BRi2S5eRyAKLu3jRls2lpaTIWpJoTN9Z-cK6_dsz819Ksg=)
- [Software Mansion – React Native Audio API (Custom Dev Build Hinweis)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFa7yQfXKLJwhHznnxYEDM1fmmXl4DXW8tR8osLWyyXUjqFfc1PczC6_sKLsmdNto0vnbyPkjiyyFmR1v8aMUr4_8lUJnPYeC5fVDOFOK2_Sg_YJT1a3fFkIDci5ZWhwZMQZsSyWm6DFx7OVkybZo5ij7KBjUjUyvN3Z5lBDTGaQFWkjYbxvmzWHw==)
- [Outspoken – Wake Word Detection mit `expo-audio` `useAudioStream`](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGuv-SvzTawjrE8Vx326HP2xLDJAdcF-2qYDcqnZ85u9iAZCxtDiXuQQfQE7Z6WKN3wsXPPfoBObJLV97GuKk3W6Wa7d3zdvKKX-M_J4WaIcPa4iK2fGJt7nT1LUNQx7lO2hFaPAv2d6ZEF3MzIuAg7XaUw)
- [NobodyWho – Offline-Transkription mit `useAudioStream`](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHXFn7UzYz8vSINuhwUzBnXQy6CnmHARHiIZ355CeT18ScQAanG0c6DHAHejFUz-5ySePa82OzOo0AG_67mwQTqBqy3D4UwmGEIr1dhMfcWsLqZXdcMuoUwGLjXHlkQ-soeKUZMTYu1PMp8xG3aVoQ=)
- [CanIUse – Background Sync API (Safari/iOS Support)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFPkjLyAw3tvfJHexy6GBbm_6qQOhMDz4ELZNrsH3sGTAofoSKXDxCuXKVnD6ovcOWsm0XRQsEYX9NIbakLfJrRZX6X2_CLNaNge9pG1fKImL55ENEU7wDdiQ==)
- [web.dev – Audio vom Mikrofon mit AudioWorklet verarbeiten](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFeLeBIuF5akPGZnPnOd98MjdNJtd9BN4OTEV6GXJ4jDxVGC9p0z9z8QwyAxJmJUPULagttC3dIgXuLwN07rsC3jSMiGyXTn1wJ-Or2GX6hxIqaQwxktbnV2enfhfUl9DkE1dZiFSiI)
- [MDN – MediaDevices: `getUserMedia()`](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFuMru6VGO0d4RtlhocHtp2SNww2ZFQB9WihZulnwvl0OFTuZCwaFmkSe8-EAoy-CqtPMeEpYCqTv-fgNh8aFeHNBv5PKNYEQnNGojUuseODOBHPv63W3Ob6ZQENLm51mTuZW50G7Gm7SVfSu3aTEQloxhMcc_2oL35g8qDOsixAw==)
- [MDN – `AudioWorklet` (Browser-Support)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG8If7q2lGdy3Wte5YxRLhZjJdHDo3ccwiXVyP7WL4Qhto_x1WQrhS4eIhBwC2kk72pVV0hcEyuOOwJecm3CKlug46lRSSx_K_TMKYBDFZF_qY-DTwoIoIAWPsI1NB-BWxEixa4t7Gyi0HFDu5fubKm)
- [WebKit Bugzilla #252465 – `getUserMedia()` Kamera-Stream in iOS PWA](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGXBGkCgj0Jlpg5_IDnCWRK8yakwkmMz-xKrbrEUINED_a9iChCzbkmi-MhVLhho00RQ77tGB_S-wUmxMMkQU_XJqvr33hAMQ9FwI1VkGHhp4Mj8Nrc_aLOAa14ZjGUpNNf3ZSm)
- [Flutter Docs – Set up iOS development](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBn-2Nf7O_vwOnXSQlpofu3AI33VzzJ8S6vhqe8ghrO_gsv0NRv2DJ9hDk-Rjglm508owiwfNPGxBBQVljWGI6Lh2_J334GOYw4R7Sq3pYIXH9sDhEYzCi2utGVpFRklBwlMFrlgvEffcmT8LQ)
- [DEV Community – Distribute iOS apps without App Store (Free Provisioning)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1tmNaHjNclO80FWkvhBfdrNBzWMUEmpsmU-68_ymcpl6pPFF4Mmb3C2IQtelpvOtYLvH-vc1iXybhyi_efZCP9nO6CPmNkXvJAcl_bog1qc36KwcMfxHzUn7BlTheB4l91ceL3rmGpAM66JjlgODDNTksPTXLN0euq3aW1_xOwdJA6VGOPtw=)
- [RedLineSoft Blog – Flutter Web & `record` PCM-Stream](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEKBuH35YG9gtFqcUWI9ZkjEfSYkge28Uv86MTF6L0tS4pBPi6Rr4Y-gkmoQ8rD9aUVQkssNFm1CWcOfPb59R6rFXho9jgHlfomojMtPxqWZ1Rxm98zydd8AjmJkXWAme5gnH1bl5-g0iFs9SgG4O3zYYZyaZKZKg==)

## Quellen (Grounding)
- ionicframework.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG4MRaxqL1Brld4AdgYMrXVUsSOpQWdzmd6eely2vp9_1tBFUrA308gnuM0trrgXKiMDuwfJB-eYbtyKbABpHzUu380AdlchA_WyQxiJY85JZRhoIu06b_K8wWfhjshgGQ7HtjOr0z9RNl4R5mftVSuRF_EGP4bDSI7wJ0fikWtFg==
- dev.to: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEtsnpxHaBFUvZObuzU1_fGJc1FHsCZb-Xjqh84WdCoGxOvr7s3F5KA-ffvktsbvBzM_Xldk2LO7HRHgcQuq4tqwAtZ_jog6-zCorofvEUQZlPYldWkGesEZo0UDbyQXDwNl2GKxfNYY8fkQIHV4A7u4zqOyGKFK-Kidx3ImJkEXZWwPBmgfjSFTcL4B1DloiXQsiV83Mg1UCW0vdAm6noyHODy
- mozilla.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFuMru6VGO0d4RtlhocHtp2SNww2ZFQB9WihZulnwvl0OFTuZCwaFmkSe8-EAoy-CqtPMeEpYCqTv-fgNh8aFeHNBv5PKNYEQnNGojUuseODOBHPv63W3Ob6ZQENLm51mTuZW50G7Gm7SVfSu3aTEQloxhMcc_2oL35g8qDOsixAw==
- twilio.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHN92mGZAeIw6t4qL92WtSe_mhWW8IXGwFs01udPECr9xm0qVeHulgL6YagdAfFg0jcrO8ushbILYO8FUp3rC9MLFVqtuuK9FYqa36gNxTYZx8gn-B3VCI_sZ11nlSU2NPiFF8QOFQPQG_7NRkEAktwtqn4GYCBY1w9Sq5H0krOhYQgzqL_ZFTSqUwIuqiCn5ZG0uD4GVxbB3-HTNWgMSnrwxn43i9u
- webkit.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGXBGkCgj0Jlpg5_IDnCWRK8yakwkmMz-xKrbrEUINED_a9iChCzbkmi-MhVLhho00RQ77tGB_S-wUmxMMkQU_XJqvr33hAMQ9FwI1VkGHhp4Mj8Nrc_aLOAa14ZjGUpNNf3ZSm
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEo6BiX_x9YeGg9VEppncABKwln0DAMmJ6oE7mYggJwqDrvYj9Eq6fUdiNPySuNiDgsBOXWG_f_KkHYaRe8BrKEzxn0gwvhfRmpHzGTQu16GcDPMdbEYtQAdAKAoxc0pbu6qmil9Li8
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFvvn1jEzpKe8P3r_Fi7bGcNJQX7QoW1-gYcGYlA74N-ziVisWpkVgOSAnVKqMdOX64CbiEm9l05ZEuNlgt4m1oxGRzxjLNvA58Xk9ItNxgqsNDk80PdVEu3KuG
- applaunchclub.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGYqBOflbZE1Fur0cTsJbm2DohrjDNWn1vS-ZV_z4_Lkq3XkbrPmcK2onScO2x4bHtk4YCHh28s9EAEm0yWOK6gkS4xpg95-RuMHYY7vU2U_pZAJyTDZTWK9XUrt9APuEYfXSCEqj8OjIQIBocgaex13kXBPIWOKLLnUdqF
- codeatlas.com.br: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG-cxv3L7PD8_MirdUR6or7RQCUXf_Q6cSNRAYKx_vwCmWyur0n7XrKJOJgj1jJN7yL3rqfsSHoYwKGGYXQekq9Z-7iq2WR9RmMIX6ZZyZ00yoQn4Yv1us7TX3lIAvrjktP
- web.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFeLeBIuF5akPGZnPnOd98MjdNJtd9BN4OTEV6GXJ4jDxVGC9p0z9z8QwyAxJmJUPULagttC3dIgXuLwN07rsC3jSMiGyXTn1wJ-Or2GX6hxIqaQwxktbnV2enfhfUl9DkE1dZiFSiI
- mozilla.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG8If7q2lGdy3Wte5YxRLhZjJdHDo3ccwiXVyP7WL4Qhto_x1WQrhS4eIhBwC2kk72pVV0hcEyuOOwJecm3CKlug46lRSSx_K_TMKYBDFZF_qY-DTwoIoIAWPsI1NB-BWxEixa4t7Gyi0HFDu5fubKm
- reddit.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF1FxTBvSGcWZPqkzmGtJT6RR6dsnc3Fl9KyMQ1PvVKbvuGvWxeBZhujG812rtV5LRcYGOM2tT77NBH_NuO5Y0KzGYOwkKt2VEfhDQ70gBFU1NrTKBYA1n1Q-Xb5rkMJ1MM1XtFeIyhLN8t1W9x4-b1LZ2bNBkrHxdpCNL-9P1eDjUbICiMRbcNw3P8FQvOOXq5laaibDgrPog=
- mozilla.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF3TG_aaZ_wFme7jfXUx4FDKK6rJfq1COCyHmw1Yf0plY1DlJONxzsiPm3mARb4m58rpx6OGqPMKW6OPB8yzhG2vYNnVo9IjlJx0k8DhnHZeFkymUGc8DzTuhZc-mI1XejWecl-e9WdfhjVyG5oy7xSf9S47g2sm9Xe8yqiu6V_HQ==
- redlinesoft.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHnSB9mtl-q-lLGM1uFRwvfwq14JVnuSalvrnn2Gy5T9upfKSpe9fC5g87Jp1sTSGTY7FLd6CxjnxKwZJDL0VSODZFC6t2oBpGokx6KbRmLGcvRQW7tD2k5e6E21atJ1YmpYL_DV6bMgOVUmzySBWXhDUXzMDGtpw==
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH1EeTi5ehdjW37xcLgR38O3aUG2vGo61H9AZhlnGUjl_YVgRBrkYrZf7Zegho1dnUaz7qi-n2I7lm7qtSgwods8_LJLs2JpdYcyYuhnehZOGZnqxDs87uFIpmCoP3cYUlAewz6VWE=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHLESkrsg6wRwwdxr4PvM5YlG3XG5IjUUxn8fIvbsyPZNtdg-HmC1CuUMZNSNvsJBi8IzlLNioBH8Qx8V0QmI3Zpb98WXb-WcXpNtx79Nb6nWh63RffJOmyomovUi5KnzCDtSLl2A==
- micdrop.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBKFL8pePy6OhNpuX8YXV7eahk7dkwkwPcJ5sQmsEyWq_ajLlYBMrecO9841FNm9K5brdxmuhv8kQcdSRbkqSLfIPH82ohP4SU9-R6DYcggiilsX3myUKzrd4xc5Tz8I4faorf6A_C7z4=
- nobodywho.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHXFn7UzYz8vSINuhwUzBnXQy6CnmHARHiIZ355CeT18ScQAanG0c6DHAHejFUz-5ySePa82OzOo0AG_67mwQTqBqy3D4UwmGEIr1dhMfcWsLqZXdcMuoUwGLjXHlkQ-soeKUZMTYu1PMp8xG3aVoQ=
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGa0EqH8RZ1qEFY7bk4kCRYYTJB7iBKJ0gJw26pPdBJfS_eTxSJzzs5vIPAK-m7YV1d2n2NN-_907ebx7ohe_gxAwrJoBanDTy8TC6mGMbik6hmnbD197N2XHM9R3nps_yEsqJPio4LuIREwyhnrs4sGakmQkU7Lm29knWyXC0_iR_qx5NvvMkp-rcoEBOjTJsCnFdSvudrGOxCbv0=
- pub.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFwm5oQNHUd9IieiM_7iQ35Yabb5U58M6ZmtSJj_xqet8xOIq6D6-aNSAYSpXIDZdiPp4POP_eLsfufxGrhyzoIlxR9u1SX4k7zA35C4pc0-VzappkjfM6SVbxY
- redlinesoft.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEKBuH35YG9gtFqcUWI9ZkjEfSYkge28Uv86MTF6L0tS4pBPi6Rr4Y-gkmoQ8rD9aUVQkssNFm1CWcOfPb59R6rFXho9jgHlfomojMtPxqWZ1Rxm98zydd8AjmJkXWAme5gnH1bl5-g0iFs9SgG4O3zYYZyaZKZKg==
- pub.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMiOsfUwE1Yy8syILvaEgueknzOFAmpyijnsCiFlh0jWsWD2Ia4cDv2ONadPKIM9j6OZjwHDk_sc5bLVicyGA1a6YERjueb-8RKvbA4a2cNSqv2rF_lzs1rluE6aE9WZZg7FGsRw==
- caniuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFPkjLyAw3tvfJHexy6GBbm_6qQOhMDz4ELZNrsH3sGTAofoSKXDxCuXKVnD6ovcOWsm0XRQsEYX9NIbakLfJrRZX6X2_CLNaNge9pG1fKImL55ENEU7wDdiQ==
- neuraweb.fr: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFW4YvmRTgVOw2CIgz2huIpdjq6ls_Rv-JtQEC73EWx3SAVdCoLWvpbuSM5lWiXqxJr_MMl_WC3wE6ZZEROsfhQdBn1_ojES0gUlAL341MP5DkVsvFWgvxbRwbgTMpXgkgwAdk5RUj3722mTopiCpRz
- mobiloud.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFIQKQwlmkbQfWXjs-trdS_IWJ7vasEzSP8z_88ThWh0JFy5qFY-QY0nEiw6YNecm5Vjv1Xs9fKz1EJP-w6jkfjTZU1ONoqmq6c9GpyTWkKkj3UMONTWBQP6jDy4d9C-stpui_Px9H8N_qFKJij
- codercops.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFe483OEElQs4NBrJe3_zwupOHaMZ_oOqJlouZfx3llOHFilXFFVCrDWY74q6WPOc2zFhsKymaeuzfHsMohWlLXa3eG1tkMugxPS3GzX-6MNghVcNNnM5b1YTuNlfJaFRwTclH2qL8I0ceZgK0t9l0=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFaFGJ36ocWLkxtNle4BQ373uXVb8Wp7FQzyfWbvZOKhnH8b56DI1hVbLkz0umBUXCk80N3WzWoloU-yqyr37FEQjKHNwmy88qicKp5WWrQId6oU1v3UeoV4dBL4KEjHWGOMsp9iBsO
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFU6JuQB8CBbI6XNFgrPLgfMGumbw3urXlkTB59EKfl8Tjz3zhfx9tpLLxQtgeNIrGOhos9gyM1Q0iVv-hR-2Rzk-rZwTIDnV-FNEcVMG-8AR8yXKXSpzm74nXzMFREcpGYa05FXzCRsg==
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMrWUhZG0prNer1ql8EFP13vkGjtrzi-WMxvOgzZr4_Abs9oCwcK7GA7eZHcwgD4jsHtdUgKmm3P0eRhny-pflOPp_9Nvz0ubq8ly1_j9PMlhK-uSyPXt6YiwaDHkb95VjsDR9xEBOcc9F0YjsmVrw
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFJ9LiXXYakUtMTfFWhJ99s28SwYVkN_yguvACfG8RhmZganwDLHPnqifIoFA8jPV85O2Xf4Is4rtogpul0kJcalPeND_kgud1-urh8GcT2rBcztzaGszW6xHjA3Bxuyeq0zMXag8-5C-U=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQElwE7-_FPvBfq-UTOnFvbbywYR3x5uMgJbZpBkU-wwme-_a7ATpc6Ix8fIz-alIEpq9oBbnHIHKzbZ-eHuZu0myJpMtBXvbUeAthhBuOjk5Upbi2ROuyP_O4K1kvThB-B_tMlpPaHIz4YB9Oe8f12SJTs0d59UIgbW
- oodlestechnologies.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG_-geuBJzIQIe5h-AWLvhh7i6Us4BFbVSfaAYqPK1rjHojuV31EwnW5cjclNu2n_7P-JGPhQk6yNjGBzZmEVmadGLfbsp5xsHxMojUDsqW8kCSVBbfAanqFoeOtqrJYGy49y_L1pLuDcn-WPJPnkSTh8vWqZdwJ6PkhwDNJxxRlMUY3jVOFcY4HcUClybFOJntP97B5PitMg==
- dev.to: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1tmNaHjNclO80FWkvhBfdrNBzWMUEmpsmU-68_ymcpl6pPFF4Mmb3C2IQtelpvOtYLvH-vc1iXybhyi_efZCP9nO6CPmNkXvJAcl_bog1qc36KwcMfxHzUn7BlTheB4l91ceL3rmGpAM66JjlgODDNTksPTXLN0euq3aW1_xOwdJA6VGOPtw=
- flutter.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBn-2Nf7O_vwOnXSQlpofu3AI33VzzJ8S6vhqe8ghrO_gsv0NRv2DJ9hDk-Rjglm508owiwfNPGxBBQVljWGI6Lh2_J334GOYw4R7Sq3pYIXH9sDhEYzCi2utGVpFRklBwlMFrlgvEffcmT8LQ
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFNaHpPTRtgJIUEdTwYMObc1qQl9Ky_3fPn_Ra9fwMJyZDW6-OKaFKv_HCgjurxoamFYiTxpkmZWRKd6IM4bezvN9nr2luSYnv1ePbZzOt46iuldmydArFWgly8Cqq6S0lAfyWiGIFwqjVjUg==
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEW9jCMAC-rjhbhqXCAs0rZl3uqf8UxQz8VW8HdiqoazbvGl3Y8hKghWWNXJQPHnuBZQVmEZu8wPncXCOT7SzEhytoPlKS2esdiXL-DAyv-m__27VXFOUnjVw-VJj1H7ZtWlc490w==
- swmansion.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFa7yQfXKLJwhHznnxYEDM1fmmXl4DXW8tR8osLWyyXUjqFfc1PczC6_sKLsmdNto0vnbyPkjiyyFmR1v8aMUr4_8lUJnPYeC5fVDOFOK2_Sg_YJT1a3fFkIDci5ZWhwZMQZsSyWm6DFx7OVkybZo5ij7KBjUjUyvN3Z5lBDTGaQFWkjYbxvmzWHw==
- medium.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF20PrzwipoXzXoKtWZACYSmW6y7PajsgbVzshFGAEFdyoaPTcW-PDJXuMboc8LMoDAQdkaJzGYoQ6CxkKAXGrtibpdI2OeKWp_He5XIRCLIWc9pDGXGeJ2nEgy4CFOm_7F3bdWnG13lTMkyNShRntSYBpgSauyw9QjkVO0SShjMAe84zIJgEMMiyCAQkd6Od-EcyfxL5EmN363Pg==
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGKd7KSeJTemFkKAtM5uVbQvKoRibUZo0fdvWxhswOmDraFSSK2PnlnfI7LYnJ8dsp4LMW4_6Zrs3DyFG6z0zgQorshdz4dBv_dIUfdhCIafZyaBjgDapXygHw=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1W2rcYhKDZtBzS36ACfFGqcfDR12ysyLpRJYRwjascEQyfnEHHc8FHGBCG4-SqPsuRVmuJS7fHD882Jqbz_1j90MdDKQ19-OTP1hv_BRi2S5eRyAKLu3jRls2lpaTIWpJoTN9Z-cK6_dsz819Ksg=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgxP-o2kW6rAhilZZ5i4gPQhs3tSuSrCkz-0cUlqBEFTXFcg9MTaKPM9xEK_dPgOU3EYcC4uXhuH1np7jsIph4YDxd_Rs5OtidGY10jBUd1o0_gJhPksF13d8vXQKE953QcCpuLo_C62FCINc=
- applaunchclub.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFipflFCrvFOo8WQ6EkPv6lSyycw9xYv4TbBtZ30zpMG64JUagpgCvk_qYemfVYkd3ozm3yRyqR-p4aP_SMbJVoNY8MCUUu_6n-ndNfOlo_JHDrnOZB3IZmb9OgqPeuHaijymneP7vxuGsp-qf9U-SjJgGhvQfLyYTbJN4=
- medium.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHzRJfHMzxyozM2deSr3AmxVU5x2QFCfcLrnKbstu1Ooyad9gnnz9muUY5LR2TCBzPaiY1keJ6KcVyjUUxjnSYM1KrZnb9Af5ePXFSzuGM-wNAsu8MuUN9YUa2tn1xUAxuP2uC18V3O2On5gaV_gi9v6l_BJ-PKyHaR6I8fmpVgcCSbkbohtBu9LWQdcMtWlw-_WnDaKxGEWWW4piB1uzu0h5g=
- zenn.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEprnS9HGT1WDe9IW5AN6cRVf5XnkGcM7yLO7tWcGYzVN6xpjcbChIc4USSMtrVaCPbRuKdqo-sSH5Lbj1CWJ7yaQJdKWqbbmsSVdk5ss4RLvS58XLeB-iEx6FmJfT6Kbn9kG3htRwFZA==
- outspoken.cloud: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGuv-SvzTawjrE8Vx326HP2xLDJAdcF-2qYDcqnZ85u9iAZCxtDiXuQQfQE7Z6WKN3wsXPPfoBObJLV97GuKk3W6Wa7d3zdvKKX-M_J4WaIcPa4iK2fGJt7nT1LUNQx7lO2hFaPAv2d6ZEF3MzIuAg7XaUw
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGThY5np04WzmX8h7JrXWD9aOTeZZiwuQOakYo5rIKGwIsr9K2dwbYUPaLzRdQuhlAzJDH0Uc1nnRaZ2vzHAMvThbnXYap13e2rWQ1GEDqn7rAXiOzfPU4NdqOP2BjByJ5onebjYSk=
- expo.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGFuN8tzdG39kQlzdfzXbkwdrlGjtey4egFm8OAuo1br1pJG8ahWi-e8RUMVIKfmlNmTZ4GM5UndFvWndv0otkQECRMn8ahx5lwCFg032-6FzarwA3EcyPAID9bCOrgEgzaLIjFUGQ=