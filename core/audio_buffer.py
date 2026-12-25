import numpy as np

class RingBuffer:
    def __init__(self, size=16000):
        self.buffer = np.zeros(size, dtype=np.int16)
        self.head = 0
        
    def add_chunk(self, chunk):
        samples = np.frombuffer(chunk, dtype=np.int16)
        available = len(self.buffer) - self.head
        # Wrap-around logic
        if len(samples) <= available:
            self.buffer[self.head:self.head + len(samples)] = samples
            self.head += len(samples)
        else:
            self.buffer[self.head:] = samples[:available]
            self.buffer[:len(samples) - available] = samples[available:]
            self.head = len(samples) - available
        self.head %= len(self.buffer)