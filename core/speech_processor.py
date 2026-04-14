from typing import Callable

try:
    import speech_recognition as sr
    _SR_AVAILABLE = True
except ImportError:
    _SR_AVAILABLE = False

class SpeechHandler:
    def __init__(self, callback: Callable[[str], None]):
        if not _SR_AVAILABLE:
            raise ImportError(
                "speech_recognition is not installed. "
                "Run: pip install SpeechRecognition"
            )
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        self.callback = callback
        self._running = False

    def start_listening(self):
        self._running = True
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source)
        self._listen_loop()

    def _listen_loop(self):
        while self._running:
            try:
                with self.microphone as source:
                    audio = self.recognizer.listen(source, timeout=2)
                text = self.recognizer.recognize_google(audio).lower()
                self.callback(text)
            except sr.UnknownValueError:
                pass
            except Exception as e:
                print(f"Speech recognition error: {e}")

    def stop_listening(self):
        self._running = False