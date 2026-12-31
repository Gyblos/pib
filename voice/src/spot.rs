//! pib's own words are English. In a sentence of another language the recognizer often drops them, so the
//! same sound is heard once more as English, only to look for those words. The hint about them is so
//! strong that it also finds them where they were not said ("me acabo de..." as "megacook"), so what is
//! found only counts where the sentence has a gap: somebody spoke, and no word came of it.

use tinyasr::{DEFAULT_BEAM, Models, Transcription, Word};

/// How strong the hint about the words is here. In a session in English it is weaker, see `hear.rs`.
const HINT: f32 = 2.5;

/// What saying one of the phrases takes at least, in seconds. When it ends is not to be trusted.
const SHORTEST: f32 = 0.5;

pub struct Found {
    /// When it starts, in seconds.
    pub at: f32,
    pub phrase: String,
}

pub struct Spotter<'m> {
    pass: Transcription<'m>,
    phrases: Vec<String>,
    pub found: Vec<Found>,
}

/// The letters and digits of `text`, in lower case.
fn bare(text: &str) -> String {
    text.chars().filter(|c| c.is_alphanumeric()).flat_map(|c| c.to_lowercase()).collect()
}

/// The places in `words` where one of `phrases` was said.
fn find(words: &[Word], phrases: &[String]) -> Vec<Found> {
    let mut out = Vec::new();
    let mut at = 0;
    'words: while at < words.len() {
        for phrase in phrases {
            let mut said = String::new();
            for k in at..words.len().min(at + 3) {
                said.push_str(&bare(&words[k].text));
                if said == bare(phrase) {
                    out.push(Found { at: words[at].start, phrase: phrase.clone() });
                    at = k + 1;
                    continue 'words;
                }
            }
        }
        at += 1;
    }
    out
}

impl<'m> Spotter<'m> {
    pub fn new(models: &'m Models, phrases: &[String]) -> Option<Spotter<'m>> {
        if phrases.is_empty() {
            return None;
        }
        let mut pass = Transcription::new(models, "en", DEFAULT_BEAM).ok()?;
        pass.set_context_phrases(&phrases.iter().map(|p| p.as_str()).collect::<Vec<_>>(), HINT);
        Some(Spotter { pass, phrases: phrases.to_vec(), found: Vec::new() })
    }

    pub fn push(&mut self, sound: &[f32]) {
        self.pass.push(sound);
        self.look();
    }

    pub fn finish(&mut self) {
        self.pass.finish();
        self.look();
    }

    fn look(&mut self) {
        while let Some(words) = self.pass.next() {
            self.found.extend(find(&words, &self.phrases));
        }
    }
}

fn capital(text: &str) -> String {
    let mut c = text.chars();
    c.next().map_or(String::new(), |f| f.to_uppercase().chain(c).collect())
}

/// `words` with what was found in the gaps between them.
pub fn fill(words: &[Word], found: &[Found]) -> Vec<Word> {
    let mut out = words.to_vec();
    for f in found {
        if out.iter().any(|w| w.start < f.at + SHORTEST && w.end > f.at + 0.1) {
            continue;
        }
        let at = out.iter().position(|w| w.start > f.at).unwrap_or(out.len());
        let begins = at == 0 || out[at - 1].text.ends_with(['.', '?', '!', '…']);
        let text = if begins { capital(&f.phrase) } else { f.phrase.clone() };
        // The sentence no longer starts with the next word. A name keeps its capitals.
        if let Some(next) = out.get_mut(at).filter(|w| begins && w.text.chars().skip(1).all(|c| !c.is_uppercase())) {
            next.text = next.text.to_lowercase();
        }
        out.insert(at, Word { text, start: f.at, end: f.at + SHORTEST, join: false });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Words of half a second, one after another.
    fn said(text: &str) -> Vec<Word> {
        text.split(' ')
            .enumerate()
            .map(|(i, w)| Word { text: w.to_string(), start: i as f32 / 2.0, end: i as f32 / 2.0 + 0.4, join: false })
            .collect()
    }

    fn filled(text: &str, at: f32, phrase: &str) -> String {
        fill(&said(text), &[Found { at, phrase: phrase.to_string() }]).iter().map(|w| w.text.as_str()).collect::<Vec<_>>().join(" ")
    }

    #[test]
    fn phrases_are_found_however_they_are_split() {
        let phrases = ["swarm it".to_string(), "megacook".to_string()];
        let found =
            |text: &str| find(&said(text), &phrases).into_iter().map(|f| format!("{} {}", f.phrase, f.at)).collect::<Vec<_>>().join(", ");
        assert_eq!(found("Fix it, Swarm it. Do a mega Cook"), "swarm it 1, megacook 3");
        assert_eq!(found("swarmit megacook"), "swarm it 0, megacook 0.5");
        assert_eq!(found("the storm hit it, a swarm of bees, megacooked"), "");
    }

    #[test]
    fn what_was_dropped_goes_where_it_was_said() {
        assert_eq!(filled("Arregla los tests.", 2.0, "swarm it"), "Arregla los tests. Swarm it");
        assert_eq!(filled("Arregla los tests", 2.0, "swarm it"), "Arregla los tests swarm it");
        assert_eq!(filled("Con seis agentes.", -0.9, "swarm it"), "Swarm it con seis agentes.");
        assert_eq!(filled("GitHub no va", -0.9, "swarm it"), "Swarm it GitHub no va");
        assert_eq!(fill(&[], &[Found { at: 1.0, phrase: "swarm it".to_string() }])[0].text, "Swarm it");
    }

    #[test]
    fn what_was_heard_stays_as_it_is() {
        for at in [0.0, 0.2, 0.6, 1.0] {
            assert_eq!(filled("Me acabo de dar cuenta", at, "megacook"), "Me acabo de dar cuenta");
        }
        assert_eq!(filled("Arregla todo, Swarm it!", 1.0, "swarm it"), "Arregla todo, Swarm it!");
    }
}
