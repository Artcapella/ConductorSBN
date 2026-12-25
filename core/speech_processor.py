import speech_recognition as sr
import vosk
import json
from webrtcvad import Vad
import queue
import threading
from typing import Callable

class SpeechHandler:
    def __init__(self, callback: Callable[[str], None]):
        self.callback = callback
        self._running = False
        
        # Vosk setup
        '''
        Invoke-WebRequest -Uri "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip" -OutFile "vosk-model.zip"

        # Create model directory
        New-Item -ItemType Directory -Path "model-en" -Force

        # Extract the zip file
        Expand-Archive -Path "vosk-model.zip" -DestinationPath "model-en"

        pip install vosk webrtcvad pygame pyyaml
        '''
        # model-en/vosk-model-small-en-us-0.15
        # vosk-model-en-us-0.42-gigaspeech
        self.model = vosk.Model("model-en/vosk-model-small-en-us-0.15")
        self.recognizer = vosk.KaldiRecognizer(self.model, 16000)
        
        # Audio setup
        self.mic = sr.Microphone(sample_rate=16000)
        self.vad = Vad(3)
        self.audio_queue = queue.Queue()

    def _capture_audio(self):
        with self.mic as source:
            while self._running:
                try:
                    audio_chunk = source.stream.read(320)  # 20ms chunks
                    self.audio_queue.put(audio_chunk)
                except OSError:
                    break

    # In SpeechHandler
    def _process_audio(self):
        while self._running:
            chunk = self.audio_queue.get()
            if self.vad.is_speech(chunk, 16000):
                
                if self.recognizer.AcceptWaveform(chunk):
                    result = json.loads(self.recognizer.Result())
                    if result['confidence'] > 0.7:  # Threshold
                        self.callback(result['text'])

    def start_listening(self):
        self._running = True
        self.capture_thread = threading.Thread(target=self._capture_audio)
        self.process_thread = threading.Thread(target=self._process_audio)
        self.capture_thread.start()
        self.process_thread.start()

    def stop(self):
        self._running = False
        self.capture_thread.join()
        self.process_thread.join()