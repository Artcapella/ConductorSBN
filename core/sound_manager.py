from pygame import mixer
import threading
import os
import time
from typing import Dict, Any
import yaml

class SoundManager:
    def __init__(self, config_path: str):
        self.last_played = {}
        mixer.init()
        mixer.set_num_channels(8)
        with open(config_path) as f:
            config = yaml.safe_load(f)
        
        self.sound_triggers = config['sound_triggers']
        self.original_volumes = {
            trigger: params['volume'] 
            for trigger, params in self.sound_triggers.items()
        }
        self.global_volume = 1.0
        self.volume_step = config['volume_shift']['step']
        
        # Preload sounds properly
        self.sounds = {}
        self.original_volumes = {}
        for trigger, params in self.sound_triggers.items():
            sound_path = os.path.join("sounds", params['file'])
            sound = mixer.Sound(sound_path)
            self.original_volumes[trigger] = params['volume']
            sound.set_volume(params['volume'] * self.global_volume)
            self.sounds[trigger] = sound

    def play_sound(self, trigger: str):
        if trigger in self.sounds:
            sound = self.sounds[trigger]
            sound.set_volume(self.original_volumes[trigger] * self.global_volume)
            channel = mixer.find_channel()
            if channel:
                channel.play(sound)
    
    def increase_volume(self):
        self.global_volume = min(2.0, self.global_volume + self.volume_step)
        self._update_all_volumes()

    def decrease_volume(self):
        self.global_volume = max(0.0, self.global_volume - self.volume_step)
        self._update_all_volumes()

    def _update_all_volumes(self):
        for trigger, sound in self.sounds.items():
            base_volume = self.original_volumes[trigger]
            sound.set_volume(base_volume * self.global_volume)