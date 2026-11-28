//! Fast, zero-dependency audio DSP & framing engine for Gradium realtime STT/TTS.
//!
//! Subcommands:
//!   voice-engine prep [--rate <hz>] [--channels <1|2>] [--trim-silence]
//!       Reads WAV (8/16/24-bit PCM, mono/stereo) or raw s16le PCM from stdin,
//!       resamples to 24 kHz mono s16le, slices into 80 ms (1920-sample) frames,
//!       base64-encodes each frame, and emits NDJSON to stdout.
//!
//!   voice-engine wrap-wav [--rate <hz>]
//!       Reads raw mono s16le PCM from stdin (default 48000 Hz from Gradium TTS)
//!       and writes a standard RIFF/WAVE file to stdout.

use std::env;
use std::io::{self, BufWriter, Read, Write};
use std::process;
use std::time::Instant;

const TARGET_RATE: u32 = 24_000;
const FRAME_SAMPLES: usize = 1_920; // 80 ms at 24 kHz (Gradium ASR native frame size)
const MAX_INPUT_BYTES: usize = 16 * 1024 * 1024; // 16 MiB cap against OOM
const MAX_WRAP_BYTES: usize = 32 * 1024 * 1024;
const SILENCE_RMS_THRESHOLD: f32 = 0.004;

const B64_TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

fn b64_encode(input: &[u8]) -> String {
    let mut out = String::with_capacity(input.len().div_ceil(3) * 4);
    let mut chunks = input.chunks_exact(3);
    for c in &mut chunks {
        let n = ((c[0] as u32) << 16) | ((c[1] as u32) << 8) | (c[2] as u32);
        out.push(B64_TABLE[((n >> 18) & 63) as usize] as char);
        out.push(B64_TABLE[((n >> 12) & 63) as usize] as char);
        out.push(B64_TABLE[((n >> 6) & 63) as usize] as char);
        out.push(B64_TABLE[(n & 63) as usize] as char);
    }
    match chunks.remainder() {
        [a] => {
            let n = (*a as u32) << 16;
            out.push(B64_TABLE[((n >> 18) & 63) as usize] as char);
            out.push(B64_TABLE[((n >> 12) & 63) as usize] as char);
            out.push('=');
            out.push('=');
        }
        [a, b] => {
            let n = ((*a as u32) << 16) | ((*b as u32) << 8);
            out.push(B64_TABLE[((n >> 18) & 63) as usize] as char);
            out.push(B64_TABLE[((n >> 12) & 63) as usize] as char);
            out.push(B64_TABLE[((n >> 6) & 63) as usize] as char);
            out.push('=');
        }
        _ => {}
    }
    out
}

#[derive(Debug)]
struct PcmAudio {
    sample_rate: u32,
    channels: u16,
    mono: Vec<f32>,
}

fn read_u16_le(buf: &[u8], off: usize) -> Result<u16, String> {
    let slice: [u8; 2] = buf
        .get(off..off + 2)
        .ok_or_else(|| "truncated WAV header (u16)".to_string())?
        .try_into()
        .map_err(|_| "truncated WAV header (u16)".to_string())?;
    Ok(u16::from_le_bytes(slice))
}

fn read_u32_le(buf: &[u8], off: usize) -> Result<u32, String> {
    let slice: [u8; 4] = buf
        .get(off..off + 4)
        .ok_or_else(|| "truncated WAV header (u32)".to_string())?
        .try_into()
        .map_err(|_| "truncated WAV header (u32)".to_string())?;
    Ok(u32::from_le_bytes(slice))
}

fn decode_pcm_samples(data: &[u8], channels: u16, bits_per_sample: u16) -> Result<Vec<f32>, String> {
    if channels == 0 || channels > 2 {
        return Err(format!("unsupported channel count: {channels}"));
    }
    let bytes_per_sample = match bits_per_sample {
        8 => 1usize,
        16 => 2usize,
        24 => 3usize,
        _ => return Err(format!("unsupported PCM bit depth: {bits_per_sample}")),
    };
    let frame_stride = bytes_per_sample * channels as usize;
    let total_frames = data.len() / frame_stride;
    let mut mono = Vec::with_capacity(total_frames);
    let ch_f = channels as f32;

    for frame in data.chunks_exact(frame_stride) {
        let mut acc = 0.0f32;
        for ch in 0..channels as usize {
            let off = ch * bytes_per_sample;
            let s = match bits_per_sample {
                8 => (frame[off] as f32 - 128.0) / 128.0,
                16 => i16::from_le_bytes([frame[off], frame[off + 1]]) as f32 / 32768.0,
                24 => {
                    let raw = (frame[off] as i32)
                        | ((frame[off + 1] as i32) << 8)
                        | ((frame[off + 2] as i32) << 16);
                    // Sign-extend 24-bit signed integer to 32-bit
                    let signed = (raw << 8) >> 8;
                    signed as f32 / 8_388_608.0
                }
                _ => unreachable!(),
            };
            acc += s;
        }
        mono.push((acc / ch_f).clamp(-1.0, 1.0));
    }
    Ok(mono)
}

fn parse_wav(bytes: &[u8]) -> Result<PcmAudio, String> {
    if bytes.len() < 44 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err("invalid RIFF/WAVE header".to_string());
    }
    let mut pos = 12usize;
    let mut fmt_info: Option<(u16, u16, u32, u16)> = None;
    let mut data_slice: Option<&[u8]> = None;

    while pos + 8 <= bytes.len() {
        let chunk_id = &bytes[pos..pos + 4];
        let chunk_size = read_u32_le(bytes, pos + 4)? as usize;
        let body_start = pos + 8;
        let body_end = body_start.saturating_add(chunk_size).min(bytes.len());

        if chunk_id == b"fmt " {
            if body_end < body_start + 16 {
                return Err("truncated WAV fmt chunk".to_string());
            }
            let audio_format = read_u16_le(bytes, body_start)?;
            let channels = read_u16_le(bytes, body_start + 2)?;
            let sample_rate = read_u32_le(bytes, body_start + 4)?;
            let bits_per_sample = read_u16_le(bytes, body_start + 14)?;
            fmt_info = Some((audio_format, channels, sample_rate, bits_per_sample));
        } else if chunk_id == b"data" {
            data_slice = Some(&bytes[body_start..body_end]);
            break;
        }

        // RIFF chunks are word-aligned (padded to even byte boundary)
        let advance = chunk_size.saturating_add(chunk_size & 1);
        pos = body_start.saturating_add(advance);
    }

    let (audio_format, channels, sample_rate, bits_per_sample) =
        fmt_info.ok_or_else(|| "WAV missing fmt chunk".to_string())?;
    if audio_format != 1 {
        return Err(format!(
            "unsupported WAV format tag {audio_format} (only uncompressed PCM=1 supported)"
        ));
    }
    if !(8_000..=96_000).contains(&sample_rate) {
        return Err(format!("sample rate out of bounds: {sample_rate}"));
    }
    let data = data_slice.ok_or_else(|| "WAV missing data chunk".to_string())?;
    let mono = decode_pcm_samples(data, channels, bits_per_sample)?;
    Ok(PcmAudio {
        sample_rate,
        channels,
        mono,
    })
}

fn parse_input(bytes: &[u8], fallback_rate: u32, fallback_channels: u16) -> Result<PcmAudio, String> {
    if bytes.len() >= 12 && &bytes[0..4] == b"RIFF" && &bytes[8..12] == b"WAVE" {
        return parse_wav(bytes);
    }
    if !(8_000..=96_000).contains(&fallback_rate) {
        return Err(format!("sample rate out of bounds: {fallback_rate}"));
    }
    let mono = decode_pcm_samples(bytes, fallback_channels, 16)?;
    Ok(PcmAudio {
        sample_rate: fallback_rate,
        channels: fallback_channels,
        mono,
    })
}

/// Fast linear-interpolated resampler to TARGET_RATE (24 kHz).
/// ponytail: linear interpolation is plenty accurate for speech ASR (<12 kHz Nyquist) and avoids FFT deps.
fn resample_linear(samples: &[f32], src_rate: u32, dst_rate: u32) -> Vec<f32> {
    if samples.is_empty() || src_rate == dst_rate {
        return samples.to_vec();
    }
    let ratio = src_rate as f64 / dst_rate as f64;
    let out_len = ((samples.len() as f64) / ratio).round().max(1.0) as usize;
    let mut out = Vec::with_capacity(out_len);
    let last_idx = samples.len() - 1;

    for i in 0..out_len {
        let pos = i as f64 * ratio;
        let idx = pos as usize;
        if idx >= last_idx {
            out.push(samples[last_idx]);
        } else {
            let frac = (pos - idx as f64) as f32;
            out.push(samples[idx] + (samples[idx + 1] - samples[idx]) * frac);
        }
    }
    out
}

fn frame_rms(samples: &[f32]) -> f32 {
    if samples.is_empty() {
        return 0.0;
    }
    let sum_sq: f32 = samples.iter().map(|s| s * s).sum();
    (sum_sq / samples.len() as f32).sqrt()
}

fn f32_to_i16_bytes(samples: &[f32], buf: &mut Vec<u8>) {
    buf.clear();
    buf.reserve(FRAME_SAMPLES * 2);
    for &s in samples {
        let clamped = s.clamp(-1.0, 1.0);
        let scaled = (clamped * 32767.0).round() as i16;
        buf.extend_from_slice(&scaled.to_le_bytes());
    }
    // Zero-pad tail of the final frame to exact 80 ms boundary (1920 samples)
    while buf.len() < FRAME_SAMPLES * 2 {
        buf.extend_from_slice(&[0u8, 0u8]);
    }
}

fn build_wav(pcm_s16le: &[u8], sample_rate: u32, channels: u16) -> Vec<u8> {
    let data_len = pcm_s16le.len() as u32;
    let riff_len = 36u32.saturating_add(data_len);
    let byte_rate = sample_rate * channels as u32 * 2;
    let block_align = channels * 2;

    let mut out = Vec::with_capacity(44 + pcm_s16le.len());
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&riff_len.to_le_bytes());
    out.extend_from_slice(b"WAVE");
    out.extend_from_slice(b"fmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&channels.to_le_bytes());
    out.extend_from_slice(&sample_rate.to_le_bytes());
    out.extend_from_slice(&byte_rate.to_le_bytes());
    out.extend_from_slice(&block_align.to_le_bytes());
    out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&data_len.to_le_bytes());
    out.extend_from_slice(pcm_s16le);
    out
}

fn read_bounded_stdin(limit: usize) -> Result<Vec<u8>, String> {
    let mut buf = Vec::new();
    let stdin = io::stdin();
    let mut handle = stdin.lock().take((limit + 1) as u64);
    handle
        .read_to_end(&mut buf)
        .map_err(|e| format!("failed reading stdin: {e}"))?;
    if buf.len() > limit {
        return Err(format!("input exceeds limit of {limit} bytes"));
    }
    Ok(buf)
}

fn run_prep(args: &[String]) -> Result<(), String> {
    let mut rate = TARGET_RATE;
    let mut channels = 1u16;
    let mut trim_silence = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--rate" => {
                i += 1;
                rate = args
                    .get(i)
                    .ok_or("--rate requires a value")?
                    .parse::<u32>()
                    .map_err(|_| "invalid --rate")?;
            }
            "--channels" => {
                i += 1;
                channels = args
                    .get(i)
                    .ok_or("--channels requires a value")?
                    .parse::<u16>()
                    .map_err(|_| "invalid --channels")?;
            }
            "--trim-silence" => trim_silence = true,
            other => return Err(format!("unknown flag: {other}")),
        }
        i += 1;
    }

    let raw = read_bounded_stdin(MAX_INPUT_BYTES)?;
    let started = Instant::now();
    let audio = parse_input(&raw, rate, channels)?;
    let resampled = resample_linear(&audio.mono, audio.sample_rate, TARGET_RATE);
    let peak = resampled
        .iter()
        .fold(0.0f32, |m, &s| m.max(s.abs()));

    let frames: Vec<&[f32]> = resampled.chunks(FRAME_SAMPLES).collect();
    let total_frames = frames.len();

    let (start_idx, end_idx) = if trim_silence && !frames.is_empty() {
        let active: Vec<usize> = frames
            .iter()
            .enumerate()
            .filter_map(|(idx, f)| (frame_rms(f) >= SILENCE_RMS_THRESHOLD).then_some(idx))
            .collect();
        if let (Some(&first), Some(&last)) = (active.first(), active.last()) {
            (first.saturating_sub(1), (last + 2).min(total_frames))
        } else {
            // Keep at least one frame so downstream receives valid audio instead of empty stream
            (0, total_frames.min(1))
        }
    } else {
        (0, total_frames)
    };

    let kept = &frames[start_idx..end_idx];
    let trimmed_frames = total_frames.saturating_sub(kept.len());
    let duration_ms = ((kept.len() * FRAME_SAMPLES) as u64 * 1000) / TARGET_RATE as u64;

    let mut pcm_buf = Vec::with_capacity(FRAME_SAMPLES * 2);
    let mut encoded_frames: Vec<(f32, String)> = Vec::with_capacity(kept.len());
    for frame in kept {
        let rms = frame_rms(frame);
        f32_to_i16_bytes(frame, &mut pcm_buf);
        encoded_frames.push((rms, b64_encode(&pcm_buf)));
    }
    let process_us = started.elapsed().as_micros();

    let stdout = io::stdout();
    let mut out = BufWriter::new(stdout.lock());
    writeln!(
        out,
        "{{\"type\":\"meta\",\"input_rate\":{},\"input_channels\":{},\"output_rate\":{},\"frame_samples\":{},\"frame_count\":{},\"duration_ms\":{},\"trimmed_frames\":{},\"peak\":{:.4},\"process_us\":{}}}",
        audio.sample_rate,
        audio.channels,
        TARGET_RATE,
        FRAME_SAMPLES,
        encoded_frames.len(),
        duration_ms,
        trimmed_frames,
        peak,
        process_us
    )
    .map_err(|e| format!("write error: {e}"))?;

    for (idx, (rms, b64)) in encoded_frames.into_iter().enumerate() {
        writeln!(
            out,
            "{{\"type\":\"frame\",\"idx\":{},\"rms\":{:.4},\"audio\":\"{}\"}}",
            idx, rms, b64
        )
        .map_err(|e| format!("write error: {e}"))?;
    }
    out.flush().map_err(|e| format!("flush error: {e}"))
}

fn run_wrap_wav(args: &[String]) -> Result<(), String> {
    let mut rate = 48_000u32;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--rate" => {
                i += 1;
                rate = args
                    .get(i)
                    .ok_or("--rate requires a value")?
                    .parse::<u32>()
                    .map_err(|_| "invalid --rate")?;
            }
            other => return Err(format!("unknown flag: {other}")),
        }
        i += 1;
    }
    if !(8_000..=96_000).contains(&rate) {
        return Err(format!("sample rate out of bounds: {rate}"));
    }
    let pcm = read_bounded_stdin(MAX_WRAP_BYTES)?;
    let wav = build_wav(&pcm, rate, 1);
    let stdout = io::stdout();
    let mut out = stdout.lock();
    out.write_all(&wav).map_err(|e| format!("write error: {e}"))?;
    out.flush().map_err(|e| format!("flush error: {e}"))
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    let result = match args.first().map(String::as_str) {
        Some("prep") => run_prep(&args[1..]),
        Some("wrap-wav") => run_wrap_wav(&args[1..]),
        _ => Err("usage: voice-engine <prep|wrap-wav> [flags]".to_string()),
    };
    if let Err(msg) = result {
        eprintln!("voice-engine error: {msg}");
        process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base64_rfc4648_vectors() {
        assert_eq!(b64_encode(b""), "");
        assert_eq!(b64_encode(b"f"), "Zg==");
        assert_eq!(b64_encode(b"fo"), "Zm8=");
        assert_eq!(b64_encode(b"foo"), "Zm9v");
        assert_eq!(b64_encode(b"foobar"), "Zm9vYmFy");
    }

    #[test]
    fn wav_roundtrip_and_stereo_downmix() {
        // 4 stereo frames at 48 kHz: L=+16384, R=-16384 => mono=0; then L=+16384, R=+16384 => mono=+0.5
        let mut pcm = Vec::new();
        for (l, r) in [(16384i16, -16384i16), (16384, 16384), (-16384, -16384), (0, 0)] {
            pcm.extend_from_slice(&l.to_le_bytes());
            pcm.extend_from_slice(&r.to_le_bytes());
        }
        let wav = build_wav(&pcm, 48_000, 2);
        let parsed = parse_wav(&wav).expect("valid wav");
        assert_eq!(parsed.sample_rate, 48_000);
        assert_eq!(parsed.channels, 2);
        assert_eq!(parsed.mono.len(), 4);
        assert!(parsed.mono[0].abs() < 1e-4);
        assert!((parsed.mono[1] - 0.5).abs() < 1e-3);
        assert!((parsed.mono[2] + 0.5).abs() < 1e-3);
    }

    #[test]
    fn wav_skips_extra_chunks_before_data() {
        let pcm = [0u8, 0u8, 0x00, 0x40]; // 2 mono samples
        let mut wav = Vec::new();
        wav.extend_from_slice(b"RIFF");
        wav.extend_from_slice(&0u32.to_le_bytes()); // size placeholder
        wav.extend_from_slice(b"WAVE");
        wav.extend_from_slice(b"JUNK");
        wav.extend_from_slice(&3u32.to_le_bytes()); // odd size tests word-alignment padding
        wav.extend_from_slice(&[1, 2, 3, 0]);
        wav.extend_from_slice(b"fmt ");
        wav.extend_from_slice(&16u32.to_le_bytes());
        wav.extend_from_slice(&1u16.to_le_bytes());
        wav.extend_from_slice(&1u16.to_le_bytes());
        wav.extend_from_slice(&16_000u32.to_le_bytes());
        wav.extend_from_slice(&32_000u32.to_le_bytes());
        wav.extend_from_slice(&2u16.to_le_bytes());
        wav.extend_from_slice(&16u16.to_le_bytes());
        wav.extend_from_slice(b"data");
        wav.extend_from_slice(&(pcm.len() as u32).to_le_bytes());
        wav.extend_from_slice(&pcm);

        let parsed = parse_wav(&wav).expect("wav with JUNK chunk");
        assert_eq!(parsed.sample_rate, 16_000);
        assert_eq!(parsed.mono.len(), 2);
        assert!((parsed.mono[1] - 0.5).abs() < 1e-3);
    }

    #[test]
    fn resample_16k_and_48k_to_24k() {
        let src_48k: Vec<f32> = (0..4_800).map(|i| (i as f32 * 0.05).sin()).collect();
        let out_from_48k = resample_linear(&src_48k, 48_000, TARGET_RATE);
        assert_eq!(out_from_48k.len(), 2_400);

        let src_16k: Vec<f32> = (0..1_600).map(|i| (i as f32 * 0.1).sin()).collect();
        let out_from_16k = resample_linear(&src_16k, 16_000, TARGET_RATE);
        assert_eq!(out_from_16k.len(), 2_400);
    }

    #[test]
    fn rejects_invalid_wav_format_tag() {
        let mut wav = build_wav(&[0u8; 8], 24_000, 1);
        wav[20] = 3; // IEEE float instead of PCM=1
        assert!(parse_wav(&wav).is_err());
    }

    #[test]
    fn frame_padding_is_exact_80ms() {
        let mut buf = Vec::new();
        f32_to_i16_bytes(&[0.5f32; 100], &mut buf);
        assert_eq!(buf.len(), FRAME_SAMPLES * 2);
        assert_eq!(&buf[200..], &[0u8; (FRAME_SAMPLES - 100) * 2]);
    }
}
