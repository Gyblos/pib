//! The microphone. macOS gives it through Core Audio, which brings any device to mono at 16 kHz by
//! itself. Linux has a program for it with every sound system, so one of those does the recording.

#[cfg(target_os = "macos")]
pub use mac::{Mic, open};
#[cfg(not(target_os = "macos"))]
pub use program::{Mic, open};

#[cfg(target_os = "macos")]
mod mac {
    use std::ffi::c_void;
    use std::ptr::{null, null_mut};
    use std::sync::mpsc::Sender;

    use crate::Heard;
    use crate::sound::RATE;

    /// `AudioStreamBasicDescription`
    #[repr(C)]
    struct Format {
        rate: f64,
        id: u32,
        flags: u32,
        packet_bytes: u32,
        packet_frames: u32,
        frame_bytes: u32,
        channels: u32,
        bits: u32,
        reserved: u32,
    }

    /// `AudioQueueBuffer`, as far as it is used here.
    #[repr(C)]
    struct Buffer {
        capacity: u32,
        data: *const c_void,
        size: u32,
        user: *mut c_void,
    }

    type Queue = *mut c_void;
    type Callback = extern "C" fn(*mut c_void, Queue, *mut Buffer, *const c_void, u32, *const c_void);

    #[link(name = "AudioToolbox", kind = "framework")]
    unsafe extern "C" {
        fn AudioQueueNewInput(
            format: *const Format,
            call: Callback,
            user: *mut c_void,
            run_loop: *const c_void,
            mode: *const c_void,
            flags: u32,
            queue: *mut Queue,
        ) -> i32;
        fn AudioQueueAllocateBuffer(queue: Queue, size: u32, buffer: *mut *mut Buffer) -> i32;
        fn AudioQueueEnqueueBuffer(queue: Queue, buffer: *mut Buffer, packets: u32, descriptions: *const c_void) -> i32;
        fn AudioQueueStart(queue: Queue, when: *const c_void) -> i32;
        fn AudioQueueStop(queue: Queue, now: u8) -> i32;
        fn AudioQueueDispose(queue: Queue, now: u8) -> i32;
    }

    const LINEAR_PCM: u32 = u32::from_be_bytes(*b"lpcm");
    const FLOAT_PACKED: u32 = 1 | 8;
    /// Each buffer has a twentieth of a second.
    const BUFFER_BYTES: u32 = (RATE / 20 * 4) as u32;
    const BUFFERS: usize = 6;

    pub struct Mic {
        queue: Queue,
        /// What the callback writes to. It has to outlive the queue.
        to: *mut Sender<Heard>,
    }

    /// The samples of a buffer that has come back full.
    unsafe fn samples(buffer: &Buffer) -> &[f32] {
        if buffer.data.is_null() {
            return &[];
        }
        // SAFETY: the queue was asked for packed floats, and `size` says how many bytes of them it wrote.
        unsafe { std::slice::from_raw_parts(buffer.data.cast(), buffer.size as usize / 4) }
    }

    /// Core Audio calls this from a thread of its own.
    extern "C" fn take(user: *mut c_void, queue: Queue, buffer: *mut Buffer, _: *const c_void, _: u32, _: *const c_void) {
        // SAFETY: `user` is the sender that `open` made, which lives as long as the queue, and the
        // queue has handed over `buffer` until it is given back.
        unsafe {
            let to = &*user.cast::<Sender<Heard>>();
            let _ = to.send(Heard::Sound(samples(&*buffer).to_vec()));
            AudioQueueEnqueueBuffer(queue, buffer, 0, null());
        }
    }

    pub fn open(to: Sender<Heard>) -> Result<Mic, String> {
        let format = Format {
            rate: RATE as f64,
            id: LINEAR_PCM,
            flags: FLOAT_PACKED,
            packet_bytes: 4,
            packet_frames: 1,
            frame_bytes: 4,
            channels: 1,
            bits: 32,
            reserved: 0,
        };
        let mut mic = Mic { queue: null_mut(), to: Box::into_raw(Box::new(to)) };
        let check =
            |what: &str, code: i32| if code == 0 { Ok(()) } else { Err(format!("cannot open the microphone: {what} failed ({code})")) };
        // SAFETY: the calls get what their declarations in AudioQueue.h ask for. If one fails, `mic` is
        // dropped, which ends the queue before the sender.
        unsafe {
            check("AudioQueueNewInput", AudioQueueNewInput(&format, take, mic.to.cast(), null(), null(), 0, &mut mic.queue))?;
            for _ in 0..BUFFERS {
                let mut buffer = null_mut();
                check("AudioQueueAllocateBuffer", AudioQueueAllocateBuffer(mic.queue, BUFFER_BYTES, &mut buffer))?;
                check("AudioQueueEnqueueBuffer", AudioQueueEnqueueBuffer(mic.queue, buffer, 0, null()))?;
            }
            check("AudioQueueStart", AudioQueueStart(mic.queue, null()))?;
        }
        Ok(mic)
    }

    impl Drop for Mic {
        fn drop(&mut self) {
            // SAFETY: stopping and disposing "now" waits for the callback, so nobody has the sender then.
            unsafe {
                if !self.queue.is_null() {
                    AudioQueueStop(self.queue, 1);
                    AudioQueueDispose(self.queue, 1);
                }
                drop(Box::from_raw(self.to));
            }
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use std::mem::{offset_of, size_of};

        /// Sizes and places as a C program sees them with the headers of macOS.
        #[test]
        fn the_structs_are_those_of_core_audio() {
            assert_eq!(
                (size_of::<Format>(), offset_of!(Format, flags), offset_of!(Format, channels), offset_of!(Format, bits)),
                (40, 12, 28, 32)
            );
            assert_eq!((offset_of!(Buffer, data), offset_of!(Buffer, size), offset_of!(Buffer, user)), (8, 16, 24));
        }

        /// What Core Audio does with a full buffer, without a microphone. The queue is not a real one, so
        /// giving the buffer back fails, and that is ignored.
        #[test]
        fn a_full_buffer_is_heard() {
            let (to, from) = std::sync::mpsc::channel();
            let sound = [0.25f32, -0.5];
            let mut buffer = Buffer { capacity: 8, data: sound.as_ptr().cast(), size: 8, user: null_mut() };
            assert_eq!(unsafe { samples(&buffer) }, sound);
            let _ = to.send(Heard::Sound(unsafe { samples(&buffer) }.to_vec()));
            assert!(matches!(from.try_recv(), Ok(Heard::Sound(s)) if s == sound));
            buffer.data = std::ptr::null();
            assert!(unsafe { samples(&buffer) }.is_empty());
        }
    }
}

/// A program that records and writes the samples to its output.
#[cfg_attr(target_os = "macos", allow(dead_code))]
mod program {
    use std::io::{ErrorKind, Read};
    use std::process::{Child, Command, Stdio};
    use std::sync::mpsc::Sender;

    use crate::Heard;
    use crate::sound::pump;

    /// PulseAudio's, ALSA's and PipeWire's. The first two also work where PipeWire takes their place.
    const PROGRAMS: [&[&str]; 3] = [
        &["parecord", "--raw", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=50"],
        &["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"],
        &["pw-record", "--raw", "--format=s16", "--rate=16000", "--channels=1", "-"],
    ];

    pub struct Mic {
        child: Child,
    }

    pub fn open(to: Sender<Heard>) -> Result<Mic, String> {
        open_with(&PROGRAMS, to)
    }

    /// Records with the first of `programs` that is installed.
    fn open_with(programs: &[&[&str]], to: Sender<Heard>) -> Result<Mic, String> {
        for call in programs {
            let mut child =
                match Command::new(call[0]).args(&call[1..]).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn() {
                    Ok(child) => child,
                    Err(e) if e.kind() == ErrorKind::NotFound => continue,
                    Err(e) => return Err(format!("cannot run {}: {e}", call[0])),
                };
            let (sound, errors, name) = (child.stdout.take(), child.stderr.take(), call[0].to_string());
            std::thread::spawn(move || {
                let any = sound.is_some_and(|s| pump(s, &to));
                // It only ends by itself when something is wrong.
                let mut why = String::new();
                if let Some(e) = errors {
                    let _ = e.take(2000).read_to_string(&mut why);
                }
                let what = if any { "stopped recording" } else { "cannot record" };
                let _ = to.send(Heard::Broken(format!(
                    "{name} {what}: {}",
                    if why.trim().is_empty() { "it did not say why" } else { why.trim() }
                )));
            });
            return Ok(Mic { child });
        }
        let names: Vec<&str> = programs.iter().map(|c| c[0]).collect();
        Err(format!("there is no program to record with: install one of {}", names.join(", ")))
    }

    impl Drop for Mic {
        fn drop(&mut self) {
            let _ = self.child.kill();
            let _ = self.child.wait();
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use std::sync::mpsc::channel;

        #[test]
        fn the_first_program_that_there_is_records() {
            let (to, from) = channel();
            // Two samples, and then nothing for a long time, as a microphone that goes on.
            let mic = open_with(&[&["pib-no-such-recorder"], &["sh", "-c", "printf '\\000\\100\\000\\300'; exec sleep 60"]], to).unwrap();
            let mut heard = Vec::new();
            while heard.len() < 2 {
                let Ok(Heard::Sound(s)) = from.recv() else { panic!() };
                heard.extend(s);
            }
            assert_eq!(heard, [0.5, -0.5]);
            drop(mic);
            assert!(matches!(from.recv(), Ok(Heard::Broken(_))));
        }

        #[test]
        fn what_goes_wrong_is_told() {
            let (to, from) = channel();
            let _mic = open_with(&[&["sh", "-c", "echo no such device >&2; exit 1"]], to.clone()).unwrap();
            assert!(matches!(from.recv(), Ok(Heard::Broken(why)) if why == "sh cannot record: no such device"));
            assert!(open_with(&[&["pib-no-such-recorder"]], to).err().unwrap().contains("install one of pib-no-such-recorder"));
        }
    }
}
