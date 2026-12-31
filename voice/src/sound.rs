//! Sound that does not come from the microphone, and how loud any of it is.

use std::io::Read;
use std::sync::mpsc::Sender;

use crate::Heard;

/// Samples in a second of all the sound here.
pub const RATE: usize = 16_000;

/// Any part of a sample left at the end of `bytes` stays in it.
pub fn take_samples(bytes: &mut Vec<u8>) -> Vec<f32> {
    let whole = bytes.len() / 2 * 2;
    let out = bytes[..whole].chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0).collect();
    bytes.drain(..whole);
    out
}

/// Sends what `from` gives, 16-bit mono at 16 kHz, until it ends. Returns whether anything came.
pub fn pump(mut from: impl Read, to: &Sender<Heard>) -> bool {
    let mut left = Vec::new();
    let mut part = [0u8; RATE / 10];
    let mut any = false;
    loop {
        match from.read(&mut part) {
            Ok(0) => return any,
            Ok(n) => {
                any = true;
                left.extend_from_slice(&part[..n]);
                if to.send(Heard::Sound(take_samples(&mut left))).is_err() {
                    return any;
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
            Err(_) => return any,
        }
    }
}

pub fn read_raw(to: Sender<Heard>) {
    std::thread::spawn(move || {
        pump(std::io::stdin().lock(), &to);
        let _ = to.send(Heard::End);
    });
}

/// The sound of a WAV file, as mono at 16 kHz. It takes 16-bit and float samples.
pub fn read_wav(b: &[u8]) -> Result<Vec<f32>, String> {
    let word = |at: usize| b.get(at..at + 4).map(|w| u32::from_le_bytes([w[0], w[1], w[2], w[3]]) as usize);
    let half = |at: usize| b.get(at..at + 2).map(|w| u16::from_le_bytes([w[0], w[1]]) as usize);
    if b.get(..4) != Some(b"RIFF") || b.get(8..12) != Some(b"WAVE") {
        return Err("it is not a WAV file".to_string());
    }
    let mut at = 12;
    let mut format = None;
    while let (Some(name), Some(size)) = (b.get(at..at + 4), word(at + 4)) {
        let from = at + 8;
        if name == b"fmt " {
            // The kind of a "extensible" file is further on.
            let kind = half(from).map(|k| if k == 0xFFFE { half(from + 24).unwrap_or(0) } else { k });
            format = kind.zip(half(from + 2)).zip(word(from + 4)).zip(half(from + 14));
        } else if name == b"data" {
            let Some((((kind, channels), rate), bits)) = format else { break };
            let data = &b[from.min(b.len())..from.saturating_add(size).min(b.len())];
            let samples: Vec<f32> = match (kind, bits) {
                (1, 16) => data.chunks_exact(2).map(|s| i16::from_le_bytes([s[0], s[1]]) as f32 / 32768.0).collect(),
                (3, 32) => data.chunks_exact(4).map(|s| f32::from_le_bytes([s[0], s[1], s[2], s[3]])).collect(),
                _ => return Err(format!("this WAV file has {bits}-bit samples of kind {kind}: only 16-bit and float ones can be read")),
            };
            if channels == 0 || !(1000..=768_000).contains(&rate) {
                break;
            }
            let mono: Vec<f32> = samples.chunks_exact(channels).map(|f| f.iter().sum::<f32>() / channels as f32).collect();
            return Ok(if rate == RATE { mono } else { tinyasr::lid::resample(&mono, rate as u32, RATE as u32) });
        }
        at = from.saturating_add(size).saturating_add(size % 2);
    }
    Err("this WAV file has no sound".to_string())
}

/// How loud the sound is, ten times a second.
#[derive(Default)]
pub struct Meter {
    part: Vec<f32>,
    /// Samples so far that are all exactly nothing, which no real microphone gives.
    nothing: usize,
    alive: bool,
    told: bool,
}

impl Meter {
    /// The levels of what is new, from 0 to 100.
    pub fn push(&mut self, sound: &[f32]) -> Vec<u32> {
        if !self.alive {
            self.alive = sound.iter().any(|s| *s != 0.0);
            self.nothing += sound.len();
        }
        self.part.extend_from_slice(sound);
        let whole = self.part.len() / (RATE / 10) * (RATE / 10);
        let out = self.part[..whole].chunks_exact(RATE / 10).map(level).collect();
        self.part.drain(..whole);
        out
    }

    /// Whether the first two seconds had no sound at all. Says so once.
    pub fn found_silent(&mut self) -> bool {
        let found = !self.alive && !self.told && self.nothing >= 2 * RATE;
        self.told |= found;
        found
    }
}

/// 0 is a quiet room and 100 is shouting.
fn level(part: &[f32]) -> u32 {
    let power = part.iter().map(|s| s * s).sum::<f32>() / part.len().max(1) as f32;
    let decibels = 10.0 * power.max(1e-10).log10();
    ((decibels + 55.0) * 2.0).clamp(0.0, 100.0) as u32
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wav(kind: u16, bits: u16, channels: u16, rate: u32, data: &[u8]) -> Vec<u8> {
        let mut b = b"RIFF\0\0\0\0WAVEJUNK\x03\0\0\0abc\0fmt \x10\0\0\0".to_vec();
        b.extend(kind.to_le_bytes());
        b.extend(channels.to_le_bytes());
        b.extend(rate.to_le_bytes());
        b.extend([0; 6]);
        b.extend(bits.to_le_bytes());
        b.extend(b"data");
        b.extend((data.len() as u32).to_le_bytes());
        b.extend(data);
        b
    }

    #[test]
    fn a_wav_file_is_read() {
        // Two channels become one.
        let stereo = wav(1, 16, 2, 16000, &[0, 0x40, 0, 0xC0, 0, 0x40, 0, 0x40]);
        assert_eq!(read_wav(&stereo).unwrap(), [0.0, 0.5]);
        let float = wav(3, 32, 1, 16000, &0.25f32.to_le_bytes());
        assert_eq!(read_wav(&float).unwrap(), [0.25]);
        // Another rate is brought to 16 kHz.
        let fast = read_wav(&wav(1, 16, 1, 48000, &[0; 9600])).unwrap();
        assert!((1500..=1700).contains(&fast.len()), "{}", fast.len());
    }

    #[test]
    fn a_broken_wav_file_is_an_error() {
        let good = wav(1, 16, 1, 16000, &[1, 2, 3, 4]);
        for cut in 0..good.len() - 4 {
            let _ = read_wav(&good[..cut]);
        }
        assert!(read_wav(b"hello").is_err() && read_wav(&good[..30]).is_err());
        assert!(read_wav(&wav(1, 24, 1, 16000, &[0; 6])).is_err());
        assert!(read_wav(&wav(1, 16, 0, 16000, &[0; 6])).is_err());
        assert!(read_wav(&wav(1, 16, 1, 0, &[0; 6])).is_err());
    }

    #[test]
    fn half_a_sample_waits_for_the_rest() {
        let mut bytes = vec![0, 0x40, 7];
        assert_eq!(take_samples(&mut bytes), [0.5]);
        assert_eq!(bytes, [7]);
    }

    #[test]
    fn the_level_follows_the_sound() {
        let mut m = Meter::default();
        assert_eq!(m.push(&[0.0; RATE / 10]), [0]);
        let quiet = m.push(&[0.01; RATE / 10])[0];
        let loud = m.push(&[0.3; RATE / 10])[0];
        assert!(quiet > 0 && quiet < loud && loud <= 100, "{quiet} {loud}");
        assert!(m.push(&[0.1; 10]).is_empty());
    }

    #[test]
    fn a_microphone_that_gives_nothing_is_noticed_once() {
        let mut m = Meter::default();
        m.push(&vec![0.0; RATE]);
        assert!(!m.found_silent());
        m.push(&vec![0.0; RATE]);
        assert!(m.found_silent() && !m.found_silent());
        // A quiet room still has some noise.
        let mut m = Meter::default();
        m.push(&vec![0.00003; 3 * RATE]);
        assert!(!m.found_silent());
    }
}
