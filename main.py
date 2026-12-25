from core.speech_processor import SpeechHandler
from core.sound_manager import SoundManager
from core.volume_controller import VolumeController
import yaml
from collections import deque

class AudioReactApp:
    def __init__(self):
        with open("config/sound_config.yaml") as f:
            self.config = yaml.safe_load(f)
        
        # Initialize components in correct order
        self.sound_manager = SoundManager("config/sound_config.yaml")
        self.volume_controller = VolumeController(self.config)
        self.speech_handler = SpeechHandler(self._on_phrase_detected)  # Add this line
        
        self.phrase_buffer = deque(maxlen=5)
        self.word_sequence = []  # For multi-word phrase detection

    def _on_phrase_detected(self, text: str):
        print(f"[DEBUG] Raw input: {text}")
        # Update buffers
        self.phrase_buffer.extend(text.split())
        self.word_sequence = list(self.phrase_buffer)
        
        # Check for immediate triggers in partial results
        for trigger in self.config['sound_triggers']:
            # Handle multi-word triggers
            trigger_words = trigger.split()
            if len(trigger_words) > 1:
                # Check for sequence match
                if any(
                    self.word_sequence[i:i+len(trigger_words)] == trigger_words
                    for i in range(len(self.word_sequence) - len(trigger_words) + 1)
                ):
                    self._play_matching_sound(trigger)
                    break
            else:  # Single-word trigger
                if trigger in self.phrase_buffer:
                    self._play_matching_sound(trigger)
                    break

    def _play_matching_sound(self, trigger: str):
        self.sound_manager.play_sound(trigger)
        self.phrase_buffer.clear()  # Reset after detection 

    def run(self):
        print("Starting real-time listener...")
        self.speech_handler.start_listening()
        
        try:
            # Keep main thread alive while processing
            while True:
                input("Press Enter to stop...\n")
                break
        except KeyboardInterrupt:
            pass
        finally:
            self.speech_handler.stop()
            print("\nStopped listening")

def test_trigger(app, phrase):
    app._on_phrase_detected(phrase)
        

if __name__ == "__main__":
    app = AudioReactApp()
    test_trigger(app, "sword clash")
    app.run()
