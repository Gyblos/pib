//! From sound to text, with tinyasr: https://github.com/dkaraush/tinyasr

use std::path::Path;

use tinyasr::{Event, Models, Session, Word, lid};

use crate::sound::RATE;
use crate::spot::{Found, Spotter, fill};

/// The files that have to be in the folder of models.
pub const RECOGNIZER: &str = "en-es-it-pt.tzf";
pub const SPEECH: &str = "silero_vad.onnx";
pub const LANGUAGES: &str = "tinylid.bin";

/// The recognizer writes nothing for many short phrases that start or end right where the sound does,
/// so it gets some quiet on both sides. Of 110 short phrases, 25 were lost without it, and 1 with it.
const QUIET_BEFORE: usize = RATE;
const QUIET_AFTER: usize = RATE * 6 / 10;

/// The detector of languages is believed from this probability on: with 125 phrases it was never wrong
/// then, from 0.8 seconds of speech.
const SURE: f32 = 0.5;
/// After this much speech without being sure, the likeliest will have to do, if it is likely at all.
const ENOUGH: usize = 3 * RATE;
const LIKELY: f32 = 0.35;

/// Nobody dictates for this long: the microphone was forgotten.
const LONGEST: usize = 600 * RATE;
const LONGEST_QUIET: usize = 60 * RATE;

pub struct Voice {
    models: Models,
    /// Missing when there is only one language to choose from.
    detector: Option<lid::Model>,
    /// The languages it may be, the likeliest first.
    languages: Vec<String>,
    /// Words to listen for, which are always English.
    phrases: Vec<String>,
}

/// What was said in the end.
pub struct Said {
    pub text: String,
    /// The same without the words that were only heard as English.
    pub heard: String,
    pub language: String,
}

/// Loads the models in `folder`. `languages` are the ones it may be, or none for any.
pub fn load(folder: &Path, languages: &[String], phrases: &[String]) -> Result<Voice, String> {
    let read = |name: &str| std::fs::read(folder.join(name)).map_err(|e| format!("cannot read {}: {e}", folder.join(name).display()));
    let cores = std::thread::available_parallelism().map_or(1, |n| n.get());
    let threads = (cores / 2).clamp(1, 4);
    let mut models = Models::load_file(folder.join(RECOGNIZER), folder.join(SPEECH))
        .map_err(|e| format!("cannot use the models in {}: {e}", folder.display()))?;
    models.set_threads(threads);
    let known: Vec<String> = models.langs().iter().map(|l| l.to_string()).collect();
    if let Some(l) = languages.iter().find(|l| !known.contains(l)) {
        return Err(format!("it does not know the language \"{l}\", only {}", known.join(", ")));
    }
    let languages = if languages.is_empty() { known } else { languages.to_vec() };
    let detector = if languages.len() > 1 {
        let mut d = lid::Model::from_bytes(&read(LANGUAGES)?).map_err(|e| e.to_string())?;
        d.set_vad(&read(SPEECH)?).map_err(|e| e.to_string())?;
        d.set_threads(threads);
        Some(d)
    } else {
        None
    };
    Ok(Voice { models, detector, languages, phrases: phrases.to_vec() })
}

pub struct Ear<'v> {
    voice: &'v Voice,
    session: Session<'v>,
    /// Only where the words to listen for are foreign ones.
    spotter: Option<Spotter<'v>>,
    language: String,
    /// All the sound so far, while the language is not sure.
    undecided: Option<Vec<f32>>,
    /// How much of it there was when the detector last looked.
    looked: usize,
    done: Vec<Word>,
    open: Vec<Word>,
    heard: usize,
    /// How much had been heard when the text last changed.
    changed: usize,
}

/// How strong the hint about pib's words is in English. With more, "a storm at eight" is "a swarm it ate".
const HINT: f32 = 1.5;

/// What hears `language`, with some quiet already heard.
fn start<'v>(voice: &'v Voice, language: &str) -> Result<(Session<'v>, Option<Spotter<'v>>), String> {
    let quiet = vec![0.0; QUIET_BEFORE];
    let mut session = Session::new(&voice.models, language, Default::default())?;
    session.set_context_phrases(&voice.phrases.iter().map(|p| p.as_str()).collect::<Vec<_>>(), HINT);
    session.push(&quiet);
    let mut spotter = if language == "en" { None } else { Spotter::new(&voice.models, &voice.phrases) };
    if let Some(s) = &mut spotter {
        s.push(&quiet);
    }
    Ok((session, spotter))
}

fn written<'w>(words: impl IntoIterator<Item = &'w Word>) -> String {
    let mut text = String::new();
    for w in words {
        if !text.is_empty() && !w.join {
            text.push(' ');
        }
        text.push_str(&w.text);
    }
    without_dots(&text).to_string()
}

/// The recognizer writes "..." when it thinks that a sentence was cut short.
fn without_dots(text: &str) -> &str {
    text.trim().trim_end_matches("...").trim_end_matches('…').trim_end()
}

impl<'v> Ear<'v> {
    pub fn new(voice: &'v Voice) -> Result<Ear<'v>, String> {
        let language = voice.languages[0].clone();
        let (session, spotter) = start(voice, &language)?;
        Ok(Ear {
            voice,
            session,
            spotter,
            language,
            undecided: voice.detector.as_ref().map(|_| Vec::new()),
            looked: 0,
            done: Vec::new(),
            open: Vec::new(),
            heard: 0,
            changed: 0,
        })
    }

    pub fn push(&mut self, sound: &[f32]) {
        self.heard += sound.len();
        let before = self.text();
        let mut again = false;
        if let Some(all) = &mut self.undecided {
            all.extend_from_slice(sound);
            if all.len() - self.looked >= RATE * 4 / 10 {
                self.looked = all.len();
                again = self.detect(false);
            }
        }
        if !again {
            self.hear(sound);
        }
        if self.text() != before {
            self.changed = self.heard;
        }
    }

    /// Looks at which language it is. If it is another, it starts again in that one with all the sound so
    /// far, and says so.
    fn detect(&mut self, last: bool) -> bool {
        let (Some(detector), Some(all)) = (&self.voice.detector, &self.undecided) else { return false };
        let speech = detector.speech(all).unwrap_or_default();
        if speech.len() < RATE * 8 / 10 && !last {
            return false;
        }
        let candidates: Vec<&str> = self.voice.languages.iter().map(|l| l.as_str()).collect();
        let found = detector.detect(&speech, &candidates);
        let enough = last || speech.len() >= ENOUGH;
        let Some((language, _)) = found.filter(|(_, p)| *p >= SURE || enough && *p >= LIKELY) else {
            if enough {
                self.undecided = None;
            }
            return false;
        };
        let all = self.undecided.take().unwrap_or_default();
        if language == self.language {
            return false;
        }
        let Ok((session, spotter)) = start(self.voice, &language) else { return false };
        self.session = session;
        self.spotter = spotter;
        self.language = language;
        self.done.clear();
        self.open.clear();
        self.hear(&all);
        true
    }

    fn hear(&mut self, sound: &[f32]) {
        let events = self.session.push(sound);
        self.take(events);
        if let Some(s) = &mut self.spotter {
            s.push(sound);
        }
    }

    fn take(&mut self, events: Vec<Event>) {
        for e in events {
            match e {
                Event::Commit(words) => {
                    self.done.extend(words);
                    self.open.clear();
                }
                Event::Replace(words) => self.done = words,
                Event::Partial { open, tail } => self.open = open.into_iter().chain(tail).collect(),
                Event::Eou { .. } => {}
            }
        }
    }

    /// All that was said so far.
    pub fn text(&self) -> String {
        written(self.done.iter().chain(&self.open))
    }

    /// Whether it has gone on for so long, or been quiet for so long, that nobody is there.
    pub fn should_end(&self) -> bool {
        self.heard >= LONGEST || self.heard - self.changed >= LONGEST_QUIET
    }

    pub fn finish(mut self) -> Said {
        self.detect(true);
        self.hear(&vec![0.0; QUIET_AFTER]);
        // The last pass may write nothing where the live one had some words.
        let live: Vec<Word> = self.done.iter().chain(&self.open).cloned().collect();
        let events = self.session.finish();
        self.take(events);
        let words = if self.done.is_empty() { live } else { self.done };
        let mut found: Vec<Found> = Vec::new();
        if let Some(mut s) = self.spotter {
            s.finish();
            found = s.found;
        }
        Said { text: written(&fill(&words, &found)), heard: written(&words), language: self.language }
    }
}
