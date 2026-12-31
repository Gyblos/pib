//! `pib-ear` is what pib hears with. It takes sound, from the microphone or from a file, and writes
//! what is said as JSON lines. The sound stays in this process: nothing is saved and nothing is sent.
//!
//! | Line | Meaning |
//! |---|---|
//! | `{"type":"listening"}` | The sound is open |
//! | `{"type":"level","level":42}` | How loud it is, from 0 to 100 |
//! | `{"type":"text","text":"..."}` | All that was said so far. It may still change |
//! | `{"type":"silent"}` | The microphone gives nothing at all, as when the system does not allow it |
//! | `{"type":"final","text":"...","heard":"...","language":"es"}` | The end: all that was said, and the same without the `--words` that filled a gap |
//! | `{"type":"error","message":"..."}` | The end: it can't go on |
//!
//! The line `stop` in its input ends the recording and gives the final text. When its input closes, it
//! ends at once and says nothing, so the microphone is never left open behind a pib that is gone.

mod hear;
mod json;
mod mic;
mod sound;
mod spot;

use std::io::{BufRead, Write};
use std::path::PathBuf;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::Duration;

use hear::{Ear, load};
use json::quoted;

const USAGE: &str = "usage: pib-ear --models FOLDER [--language auto|CODE[,CODE...]] [--words WORDS] (--mic | --wav FILE | --raw) [--live]

  --language  the languages it may be, the likeliest first: en, es, it or pt
  --words     English words to listen for in any language, with commas between them
  --mic       the microphone
  --wav       a WAV file
  --raw       16-bit mono sound at 16 kHz from the standard input
  --live      take a file as slowly as a microphone would";

/// What reaches the one that recognizes.
pub enum Heard {
    /// Mono sound at 16 kHz.
    Sound(Vec<f32>),
    /// There is no more sound, or the user is done.
    End,
    /// Nobody waits for the text any more.
    Leave,
    Broken(String),
}

enum Source {
    Mic,
    Wav(PathBuf),
    Raw,
}

struct Options {
    models: PathBuf,
    languages: Vec<String>,
    words: Vec<String>,
    source: Source,
    live: bool,
}

fn options(mut args: impl Iterator<Item = String>) -> Result<Options, String> {
    let (mut models, mut languages, mut words, mut source, mut live) = (None, Vec::new(), Vec::new(), None, false);
    let list = |text: String| text.split(',').map(|l| l.trim().to_lowercase()).filter(|l| !l.is_empty()).collect::<Vec<_>>();
    while let Some(arg) = args.next() {
        let mut value = || args.next().ok_or(format!("{arg} needs a value"));
        match arg.as_str() {
            "--models" => models = Some(PathBuf::from(value()?)),
            "--language" => languages = list(value()?).into_iter().filter(|l| l != "auto").collect(),
            "--words" => words = list(value()?),
            "--mic" => source = Some(Source::Mic),
            "--wav" => source = Some(Source::Wav(PathBuf::from(value()?))),
            "--raw" => source = Some(Source::Raw),
            "--live" => live = true,
            _ => return Err(format!("unknown option {arg}\n\n{USAGE}")),
        }
    }
    match (models, source) {
        (Some(models), Some(source)) => Ok(Options { models, languages, words, source, live }),
        _ => Err(USAGE.to_string()),
    }
}

/// Writes one line. Once nobody reads them there is nothing left to do.
fn tell(line: &str) {
    let mut out = std::io::stdout().lock();
    if writeln!(out, "{line}").and_then(|_| out.flush()).is_err() {
        std::process::exit(0);
    }
}

fn fail(why: &str) -> ! {
    tell(&format!(r#"{{"type":"error","message":{}}}"#, quoted(why)));
    std::process::exit(1)
}

/// Waits for `stop`, or for whoever started this to go away.
fn follow_orders(to: Sender<Heard>) {
    std::thread::spawn(move || {
        for line in std::io::stdin().lock().lines() {
            match line {
                Ok(l) if l.trim() == "stop" => {
                    let _ = to.send(Heard::End);
                }
                Ok(_) => {}
                Err(_) => break,
            }
        }
        let _ = to.send(Heard::Leave);
    });
}

/// Sends the sound of a file, a twentieth of a second at a time.
fn play(sound: Vec<f32>, live: bool, to: Sender<Heard>) {
    std::thread::spawn(move || {
        for part in sound.chunks(sound::RATE / 20) {
            if live {
                std::thread::sleep(Duration::from_millis(50));
            }
            if to.send(Heard::Sound(part.to_vec())).is_err() {
                return;
            }
        }
        let _ = to.send(Heard::End);
    });
}

fn main() {
    let o = match options(std::env::args().skip(1)) {
        Ok(o) => o,
        Err(why) => {
            eprintln!("{why}");
            std::process::exit(2)
        }
    };
    let (to, from) = channel();
    // The sound first, so that what is said while the models load is not lost.
    let microphone = match o.source {
        Source::Mic => {
            follow_orders(to.clone());
            Some(mic::open(to).unwrap_or_else(|why| fail(&why)))
        }
        Source::Wav(path) => {
            follow_orders(to.clone());
            let bytes = std::fs::read(&path).unwrap_or_else(|e| fail(&format!("cannot read {}: {e}", path.display())));
            play(sound::read_wav(&bytes).unwrap_or_else(|why| fail(&why)), o.live, to);
            None
        }
        Source::Raw => {
            sound::read_raw(to);
            None
        }
    };
    tell(r#"{"type":"listening"}"#);
    let voice = load(&o.models, &o.languages, &o.words).unwrap_or_else(|why| fail(&why));
    let ear = Ear::new(&voice).unwrap_or_else(|why| fail(&why));
    listen(ear, from, microphone);
}

fn listen(mut ear: Ear, from: Receiver<Heard>, mut microphone: Option<mic::Mic>) {
    let mut meter = sound::Meter::default();
    let mut shown = String::new();
    loop {
        let Ok(first) = from.recv() else { break };
        let mut sound = Vec::new();
        let mut ended = false;
        // All there is at once: if this computer is slow, it catches up.
        for heard in std::iter::once(first).chain(from.try_iter()) {
            match heard {
                Heard::Sound(s) => sound.extend(s),
                Heard::End => {
                    ended = true;
                    break;
                }
                Heard::Leave => return,
                Heard::Broken(why) => fail(&why),
            }
        }
        for level in meter.push(&sound) {
            tell(&format!(r#"{{"type":"level","level":{level}}}"#));
        }
        if microphone.is_some() && meter.found_silent() {
            tell(r#"{"type":"silent"}"#);
        }
        ear.push(&sound);
        let text = ear.text();
        if text != shown {
            tell(&format!(r#"{{"type":"text","text":{}}}"#, quoted(&text)));
            shown = text;
        }
        if ended || ear.should_end() {
            break;
        }
    }
    // The microphone closes before anything else takes time.
    drop(microphone.take());
    let said = ear.finish();
    tell(&format!(
        r#"{{"type":"final","text":{},"heard":{},"language":{}}}"#,
        quoted(&said.text),
        quoted(&said.heard),
        quoted(&said.language)
    ));
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(args: &[&str]) -> Result<Options, String> {
        options(args.iter().map(|a| a.to_string()))
    }

    #[test]
    fn options_are_read() {
        let o = read(&["--models", "m", "--language", "ES, en", "--words", "swarm it,megacook", "--mic"]).unwrap();
        assert_eq!(
            (o.languages, o.words),
            (vec!["es".to_string(), "en".to_string()], vec!["swarm it".to_string(), "megacook".to_string()])
        );
        assert!(matches!(o.source, Source::Mic) && !o.live);
        assert!(read(&["--models", "m", "--language", "auto", "--raw"]).unwrap().languages.is_empty());
        assert!(read(&["--mic"]).is_err() && read(&["--models"]).is_err() && read(&["--what"]).is_err());
    }
}
