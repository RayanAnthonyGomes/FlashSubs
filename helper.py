"""FlashSubs background helper: watches VLC and transcribes ahead of the playhead."""
import ctypes, hashlib, json, logging, os, socket, sys, time
from pathlib import Path

import av
import numpy as np
from faster_whisper import WhisperModel

APP = Path(os.environ["LOCALAPPDATA"]) / "FlashSubs"
LINK = Path(os.environ["APPDATA"]) / "vlc" / "flashsubs"   # shared with the Lua script
CACHE = APP / "cache"
MODELS = APP / "models"
RATE = 16000


def load_model(name, offline=True):
    return WhisperModel(name, device="cpu", compute_type="int8",
                        download_root=str(MODELS), local_files_only=offline)


def read_audio(path, start, length):
    """Return `length` seconds of 16 kHz mono audio beginning at `start`."""
    with av.open(path) as box:
        stream = box.streams.audio[0]
        base = (box.start_time or 0) / av.time_base
        box.seek(int((start + base) * av.time_base))
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        parts, first, total = [], None, 0
        for frame in box.decode(stream):
            if first is None:
                first = (frame.time or 0) - base
            for out in resampler.resample(frame):
                data = out.to_ndarray().reshape(-1)
                parts.append(data)
                total += len(data)
            if total >= (start - first + length) * RATE:
                break
        if not parts:
            return np.zeros(0, np.float32)
        if first > start:   # the file's audio starts after `start`: fill the gap with silence
            parts.insert(0, np.zeros(int((first - start) * RATE), np.int16))
        skip = max(0, int((start - first) * RATE))
        audio = np.concatenate(parts)[skip:skip + int(length * RATE)]
        return audio.astype(np.float32) / 32768


class Video:
    def __init__(self, path):
        self.path = path
        info = os.stat(path)
        with open(path, "rb") as raw:
            head = raw.read(1 << 16)
            raw.seek(-(1 << 16), os.SEEK_END)
            tail = raw.read(1 << 16)
        key = f"{path}|{info.st_size}|{info.st_mtime}|{hashlib.sha1(head + tail).hexdigest()}"
        self.cache = CACHE / (hashlib.sha1(key.encode()).hexdigest() + ".json")
        with av.open(path) as box:
            self.length = (box.duration or 0) / av.time_base
            embedded = len(box.streams.subtitles) > 0
            has_audio = len(box.streams.audio) > 0
        sidecar = any(Path(path).with_suffix(e).exists() for e in (".srt", ".ass", ".vtt"))
        self.silent = embedded or sidecar or not has_audio or not self.length
        self.lines, self.done = [], []
        if self.cache.exists():
            saved = json.loads(self.cache.read_text("utf-8"))
            self.lines, self.done = saved["lines"], saved["done"]

    def gap(self, position):
        """First uncovered time at or after `position`, else the first one anywhere."""
        for origin in (position, 0):
            t = origin
            for a, b in sorted(self.done):
                if a <= t < b:
                    t = b
            if t < self.length - 0.5:
                return t
        return None

    def transcribe(self, model, start, length):
        end = min(start + length, self.length)
        audio = read_audio(self.path, start, end - start)
        segments = []
        if len(audio):
            result, _ = model.transcribe(audio, language="en", vad_filter=True, beam_size=1,
                                         condition_on_previous_text=False)
            segments = [(start + s.start, start + s.end, s.text.strip()) for s in result]
        # A sentence touching the chunk edge is redone at the start of the next chunk.
        if segments and end < self.length and segments[-1][1] > end - 1 and segments[-1][0] > start + 2:
            end = segments.pop()[0]
        self.lines = sorted([l for l in self.lines if not start <= l[0] < end] + segments)
        self.done.append([start, end])
        self.cache.write_text(json.dumps({"lines": self.lines, "done": self.done}), "utf-8")

    def save_srt(self):
        def ts(s):
            ms = round(s * 1000)
            return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
        target = Path(self.path).with_suffix(".srt")
        if target.exists():
            return
        try:
            with open(target, "x", encoding="utf-8") as f:   # never overwrite
                for i, (a, b, text) in enumerate(self.lines, 1):
                    f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n\n")
        except OSError as error:
            logging.info("SRT not saved: %s", error)


def publish(path, lines, done):
    rows = [path] + [f"D\t{a:.2f}\t{b:.2f}" for a, b in done]
    rows += [f"L\t{a:.2f}\t{b:.2f}\t{' '.join(t.split())}" for a, b, t in lines]
    temp = LINK / "subs.tmp"
    temp.write_text("\n".join(rows) + "\n", "utf-8")
    try:
        os.replace(temp, LINK / "subs.tsv")
    except PermissionError:
        pass   # VLC is reading it; the next pass writes again


def playing():
    try:
        path, position = (LINK / "state.txt").read_text("utf-8").strip().split("\t")
        fresh = time.time() - (LINK / "state.txt").stat().st_mtime < 3
        return (path, float(position)) if fresh else None
    except (OSError, ValueError):
        return None


def main():
    for folder in (LINK, CACHE, MODELS):
        folder.mkdir(parents=True, exist_ok=True)
    if "--setup" in sys.argv:
        for name in ("tiny.en", "base.en"):
            load_model(name, offline=False)
        return
    logging.basicConfig(filename=APP / "helper.log", level=logging.INFO)
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47813))   # allow only one helper
    except OSError:
        return
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    name, model, video, failed = "base.en", None, None, None
    while True:
        time.sleep(0.1)
        now = playing()
        if not now or now[0] == failed:
            continue
        path, position = now
        try:
            if video is None or video.path != path:
                video = Video(path)
            if video.silent:
                publish(path, [], [[0, 1e9]])
                time.sleep(1)
                continue
            publish(path, video.lines, video.done)
            start = video.gap(position)
            if start is None:
                video.save_srt()
                time.sleep(1)
                continue
            model = model or load_model(name)
            urgent = 0 <= start - position < 5
            length = 10 if urgent else 30
            began = time.time()
            video.transcribe(model, start, length)
            publish(path, video.lines, video.done)
            # Weak PC: drop to the smaller model if a full chunk runs under 2x.
            if not urgent and name == "base.en" and time.time() - began > length / 2:
                name, model = "tiny.en", None
        except Exception:
            logging.exception("Failed on %s", path)
            failed = path


if __name__ == "__main__":
    main()
