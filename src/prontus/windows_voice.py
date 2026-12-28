"""Streaming single-utterance voice input. Decodes live while speaking so recognition finishes fast."""
from __future__ import annotations

import queue
import threading
import time
from collections import deque

from prontus import hinglish, voice
from prontus.mic import Down


def microphone(callback):
    import sounddevice as sd

    try:
        sd.check_input_settings(channels=1, samplerate=voice.RATE, dtype="float32")
        rate = voice.RATE
    except sd.PortAudioError:
        rate = int(sd.query_devices(kind="input")["default_samplerate"])
    convert = None if rate == voice.RATE else Down(rate)

    def feed(data, frames, when, status):
        audio = data[:, 0].copy()
        for piece in convert(audio) if convert else [audio]:
            callback(piece)

    return sd.InputStream(samplerate=rate, channels=1, dtype="float32", blocksize=rate // 25, callback=feed)


class Dictation:
    def __init__(self, cfg, names, events, owner=None):
        self.owner = owner
        self.cfg, self.names, self.events = cfg, names, events
        self.rec = voice.make_recognizer(cfg.home, cfg.language)
        self.cancel = threading.Event()
        self.cancel.set()
        self.lock = threading.Lock()

    @property
    def listening(self):
        return not self.cancel.is_set()

    def start(self, token):
        self.cancel = threading.Event()
        threading.Thread(target=self.run, args=(token, self.cancel), daemon=True).start()

    def stop(self):
        self.cancel.set()

    def _new_stream(self):
        stream = self.rec.create_stream()
        if self.cfg.language != "english":
            stream.set_option("language", voice.CODES[self.cfg.language])
        return stream

    def run(self, token, cancel):
        def post(kind, value):
            if not cancel.is_set():
                self.events.put((kind, value, token))

        try:
            with self.lock:
                if cancel.is_set():
                    return
                audio = queue.Queue(maxsize=1600)
                level = voice.Lift()
                before = deque(maxlen=8)
                pieces = []
                pause = 0.0
                stream = None
                text = ""
                need_owner = bool(self.owner and (self.owner.busy or (self.owner.on and self.owner.has_profile)))
                silence_limit = max(0.5, float(self.cfg.mic_silence))

                # PortAudio already runs the input callback on its own thread. Keep
                # all recognizer operations on this one worker, including finalization.
                def decode():
                    nonlocal text
                    while self.rec.is_ready(stream) and not cancel.is_set():
                        self.rec.decode_stream(stream)
                    now = self.rec.get_result(stream).strip()
                    if now and now != text:
                        post("partial", now)
                    text = now

                with microphone(audio.put_nowait):
                    post("ready", "")
                    end = time.monotonic() + 60
                    while not cancel.is_set() and time.monotonic() < end:
                        try:
                            piece = level(audio.get(timeout=0.25))
                        except queue.Empty:
                            continue
                        post("level", level.loud)
                        if not pieces:
                            before.append(piece)
                            if level.begins:
                                pieces.extend(before)
                                if not need_owner:
                                    stream = self._new_stream()
                                    for chunk in before:
                                        stream.accept_waveform(voice.RATE, chunk)
                                    decode()
                        else:
                            pieces.append(piece)
                            if stream is not None:
                                stream.accept_waveform(voice.RATE, piece)
                                decode()
                            pause = 0.0 if level.voice else pause + 0.04
                            if pause >= silence_limit:
                                if len(pieces) - len(before) - round(pause / 0.04) >= 3:
                                    break
                                pieces.clear()
                                before.clear()
                                pause = 0.0
                                text = ""
                                stream = None

                if cancel.is_set():
                    return
                if not pieces:
                    raise ValueError("No speech detected. Check the default input device.")

                post("decoding", "")
                if need_owner:
                    import numpy as np

                    sound = np.concatenate(pieces)
                    seconds = max(0, len(sound) / voice.RATE - pause - 0.3)
                    if self.owner.lessons is not None:
                        self.owner.fetch()
                        if not cancel.is_set():
                            post("lesson", self.owner.lesson(sound, seconds))
                        return
                    if not self.owner.known or self.owner.mine(sound, seconds, level.whisper) is not True:
                        raise ValueError("Voice not recognized. Try again or type your request.")
                    stream = self._new_stream()
                    for piece in pieces:
                        stream.accept_waveform(voice.RATE, piece)

                if cancel.is_set():
                    return
                stream.input_finished()
                decode()
                if self.cfg.language == "both":
                    text = hinglish.pick(text, "", self.names)
                if not text:
                    raise ValueError("No words recognized. Try speaking closer to the microphone.")
                post("heard", text)
        except Exception as exc:
            post("error", str(exc))
        finally:
            cancel.set()
