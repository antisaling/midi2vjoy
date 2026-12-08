"""Forward the Roland TD-1 to Melodics with an 8BitDo kick."""

from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
import time

import pygame.midi

from .kick_input import AccessoryInput, KICK_PULSE_SECONDS


PORT_NAME = "8BitDo Drums"
KICK_NOTE = 36
KICK_ON = 0x99
KICK_OFF = 0x89
KICK_VELOCITY = 110
KICK_DEBOUNCE_SECONDS = 0.010
PROGRAM_FILES_X86 = Path(os.environ.get("ProgramFiles(x86)", os.environ["ProgramFiles"]))

# Notes from the installed frEDrums Roland TD-1K preset.
DRUM_SAMPLES = {
    (36,): "Bass_drum_1",
    (38,): "Snare_drum_1",
    (40,): "Snare_drum_2",
    (48,): "High_tom_1",
    (45,): "Mid_tom_1",
    (43,): "Low_tom_1",
    (42, 22): "Closed_hi-hat",
    (46, 26): "Open_hi-hat",
    (44,): "Pedal_hi-hat",
    (51, 59): "Ride_cymbal_1",
    (49, 55): "Crash_cymbal_1",
    (57, 52): "Crash_cymbal_2",
}


def midi_port(name, direction):
    name = name.encode("ascii")
    for index in range(pygame.midi.get_count()):
        _, device_name, is_input, is_output, _ = pygame.midi.get_device_info(index)
        direction_matches = is_input if direction == "input" else is_output
        if direction_matches and device_name == name:
            return index


def loopmidi_output():
    output = midi_port(PORT_NAME, "output")
    if output is not None:
        return output

    loopmidi = PROGRAM_FILES_X86 / "Tobias Erichsen" / "loopMIDI" / "loopMIDI.exe"
    if not loopmidi.is_file():
        raise RuntimeError("loopMIDI is required to create the virtual MIDI port.")

    subprocess.Popen([str(loopmidi)], creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        time.sleep(0.2)
        # PortMidi snapshots the device list at initialization.
        pygame.midi.quit()
        pygame.midi.init()
        output = midi_port(PORT_NAME, "output")
        if output is not None:
            return output
    raise RuntimeError(f"Open loopMIDI and add a port named '{PORT_NAME}'.")


def load_drum_sounds():
    pygame.mixer.init(frequency=48000, buffer=256)
    pygame.mixer.set_num_channels(24)
    sample_dir = PROGRAM_FILES_X86 / "frEDrums"
    sounds = {}
    for notes, filename in DRUM_SAMPLES.items():
        sound = pygame.mixer.Sound(str(sample_dir / f"01_{filename}_Dry.wav"))
        sound.set_volume(0.65)
        for note in notes:
            sounds[note] = sound
    return sounds


def play_drum(sounds, status, note, value):
    note_on = status == KICK_ON and value > 0
    if (note_on and note in (22, 42, 44)) or (status == 0xB9 and note == 4 and value >= 64):
        sounds[46].stop()
    if note_on and note in sounds:
        channel = sounds[note].play()
        if channel is not None:
            channel.set_volume(value / 127)


def relay(drums, send, accessory):
    kick_release = None
    last_kick = float("-inf")
    try:
        while True:
            if kick_release is not None and time.monotonic() >= kick_release:
                send(KICK_OFF, KICK_NOTE, 0)
                kick_release = None

            for _ in accessory.kicks():
                now = time.monotonic()
                if now - last_kick < KICK_DEBOUNCE_SECONDS:
                    continue
                if kick_release is not None:
                    send(KICK_OFF, KICK_NOTE, 0)
                send(KICK_ON, KICK_NOTE, KICK_VELOCITY)
                last_kick = now
                kick_release = now + KICK_PULSE_SECONDS

            if drums.poll():
                for (status, note, value, _), _timestamp in drums.read(32):
                    if status in (KICK_ON, KICK_OFF) and note == KICK_NOTE:
                        continue
                    if 0x80 <= status <= 0xEF:
                        send(status, note, value)
            time.sleep(0.001)
    finally:
        if kick_release is not None:
            send(KICK_OFF, KICK_NOTE, 0)


def main():
    pygame.midi.init()
    try:
        output_id = loopmidi_output()
        drums_id = midi_port("TD-1", "input")
        if drums_id is None:
            raise RuntimeError("TD-1 MIDI input is unavailable. Check its USB cable and power.")
        try:
            drums = pygame.midi.Input(drums_id)
        except Exception as error:
            # PortMidi reports a generic host error when another app owns the TD-1.
            raise RuntimeError(
                "Could not open TD-1. Close Melodics and other MIDI apps, "
                "then start this launcher first."
            ) from error
        with (
            closing(drums),
            closing(pygame.midi.Output(output_id)) as output,
            AccessoryInput() as accessory,
        ):
            send = output.write_short
            try:
                sounds = load_drum_sounds()
            except (OSError, pygame.error) as error:
                print(f"Drum audio unavailable. MIDI still works. {error}", file=sys.stderr)
            else:
                def send(status, note, value):
                    output.write_short(status, note, value)
                    play_drum(sounds, status, note, value)

                print("Drum audio is on. Using the default Windows playback device.")

            print(f"Ready. MIDI port: {PORT_NAME}. Press Ctrl+C to stop.")
            relay(drums, send, accessory)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, pygame.midi.MidiException) as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        pygame.mixer.quit()
        pygame.midi.quit()


if __name__ == "__main__":
    sys.exit(main())
