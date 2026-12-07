"""Units and sensor semantics shared by the beginner blocks."""
import math
from threading import Lock

from runtime.context import native
from runtime.modules import ambiental, motor_de_passo, servomotor
from runtime.native.microphone import peak as last_peak
from runtime.vision import objects as vision_objects

HALF_STEPS_PER_TURN = 4096
SOUND_THRESHOLD = 3000
SERVO_PRESETS = {"left": 0, "center": 90, "right": 180}


class Heading:
    def __init__(self):
        self._lock = Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self._last = None
            self._travel = 0

    def mark(self, read):
        with self._lock:
            self._last = read()["heading_deg"]
            self._travel = 0

    def turned(self, read, side, angle):
        with self._lock:
            if self._last is None:
                raise ValueError("Use o bloco Marcar direção atual antes de medir a volta")
            heading = read()["heading_deg"]
            change = (heading - self._last + 180) % 360 - 180
            self._last = heading
            self._travel += change
            return self._travel * (1 if side == "right" else -1) >= float(angle)


def is_tilted(reading, side):
    axis, sign = {"forward": ("pitch_deg", 1), "backward": ("pitch_deg", -1),
                  "left": ("roll_deg", -1), "right": ("roll_deg", 1)}[side]
    return sign * reading[axis] >= 15


def is_turning(reading, side):
    return (1 if side == "left" else -1) * reading["gyroscope_deg_s"][2] >= 15


def steps_for_turn(degrees, sense, steps_per_turn=HALF_STEPS_PER_TURN):
    if type(degrees) not in (int, float) or not math.isfinite(degrees) or not -1800 <= degrees <= 1800:
        raise ValueError("Use um giro de -1800 a 1800 graus")
    return round(degrees * steps_per_turn / 360) * (1 if sense == "clockwise" else -1)


_preview_heading = Heading()


def reset_exported_heading():
    _preview_heading.reset()


def tilted(side):
    return is_tilted(native().imu.read(), side)


def turning(side):
    return is_turning(native().imu.read(), side)


def mark_heading():
    _preview_heading.mark(native().imu.read)


def turned(side, angle):
    return _preview_heading.turned(native().imu.read, side, angle)


def light(address, level, limit):
    measured = ambiental.get_light(address)
    return measured >= limit if level == "bright" else measured < limit


def temperature(address, compare, limit):
    measured = ambiental.get_temperature(address)
    return measured > limit if compare == "above" else measured < limit


def humidity(address, compare, limit):
    measured = ambiental.get_humidity(address)
    return measured > limit if compare == "above" else measured < limit


def stepper_turn(address, degrees, sense, steps_per_turn=HALF_STEPS_PER_TURN):
    return motor_de_passo.move_steps(address, steps_for_turn(float(degrees), sense, steps_per_turn))


def stepper_move(address, value, unit="steps", steps_per_turn=HALF_STEPS_PER_TURN):
    if unit == "steps":
        steps = int(value)
    elif unit in ("degrees", "turns"):
        steps = steps_for_turn(float(value) * (360 if unit == "turns" else 1), "clockwise", steps_per_turn)
    else:
        raise ValueError("Unidade do motor de passo inválida")
    return motor_de_passo.move_steps(address, steps)


def servo_position(address, side, angle=None):
    return servomotor.position_servo(address, SERVO_PRESETS[side] if angle is None else angle)


def sound(level):
    peak = last_peak()
    return peak >= SOUND_THRESHOLD if level == "loud" else peak < SOUND_THRESHOLD


def count_objects(label):
    detections = vision_objects.current_detections()
    return vision_objects.count(detections, label, min_confidence=50.0)


def camera_sees(label):
    return count_objects(label) > 0


NOTES = {"C": 262, "D": 294, "E": 330, "F": 349, "G": 392, "A": 440, "B": 494}


def play_note(note, seconds, cancel=None):
    import struct
    import tempfile
    import wave
    from pathlib import Path

    seconds = float(seconds)
    if not math.isfinite(seconds) or not 0 < seconds <= 10:
        raise ValueError("A nota deve durar mais de 0 e até 10 segundos")
    frequency = NOTES[note]
    rate = 48000
    frames = round(seconds * rate)
    with tempfile.TemporaryDirectory(prefix="robotvasf-note-") as directory:
        path = Path(directory) / "note.wav"
        with wave.open(str(path), "wb") as audio:
            audio.setparams((2, 2, rate, 0, "NONE", "not compressed"))
            for start in range(0, frames, 4096):
                if cancel is not None and cancel.is_set():
                    return
                samples = bytearray()
                for i in range(start, min(start + 4096, frames)):
                    envelope = min(1, i / 240, (frames - i) / 240)
                    amplitude = int(1800 * envelope * math.sin(2 * math.pi * frequency * i / rate))
                    samples.extend(struct.pack("<hh", amplitude, amplitude))
                audio.writeframesraw(samples)
        native().audio.play_file(path, cancel)


def play_note_block(note, seconds):
    from runtime.native.speaker import playback
    with playback() as cancel:
        play_note(note, seconds, cancel)


async def detection_events(address):
    from runtime import system
    from runtime.modules import infravermelho

    previous = False
    stable = 0
    while not system.cancellation().is_set():
        if address is None:
            sample = await system.invoke(native().audio.capture, .25, system.cancellation())
            current = sample["peak"] >= SOUND_THRESHOLD * (.8 if previous else 1)
        else:
            current = bool(await system.invoke(infravermelho.detected, address, 0))
        stable = stable + 1 if current != previous else 0
        if stable >= 2:
            previous, stable = current, 0
            if current:
                yield None
        await system.wait(.05)


async def condition_events(predicate):
    from runtime import system

    previous = False
    stable = 0
    while not system.cancellation().is_set():
        current = bool(await predicate())
        stable = stable + 1 if current != previous else 0
        if stable >= 2:
            previous, stable = current, 0
            if current:
                yield None
        await system.wait(.1)


def stop_sound():
    from runtime.native.speaker import stop_playback
    stop_playback()


def play_sound_mode(mode, note, seconds):
    if mode == "test":
        from runtime.native.speaker import play_test_tone
        return play_test_tone()
    return play_note_block(note, seconds)
