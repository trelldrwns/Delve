"""Stream sketches (MAIN_PROMPT §8.6): approximate topic counts and distinct members in fixed
memory, whatever the stream length. The path to scale: the exact counts in `topic_daily` need
one row per key; these need a fixed table.

CountMinSketch  depth d rows x width w counters. add(key) increments one counter per row;
                estimate(key) = the row minimum. Never under-counts; with w = ceil(e/ε) and
                d = ceil(ln 1/δ) the over-count is <= ε·N with probability >= 1 - δ
                (N = total added). Row hashes come from one keyed BLAKE2b digest split in two
                (Kirsch-Mitzenmacher double hashing), so runs are reproducible (Python's own
                `hash` is salted per process).
HyperLogLog     `datasketch.HyperLogLog` (2^p one-byte registers, ~1.04/√(2^p) relative error).
"""

import hashlib
import math

import numpy as np
from datasketch import HyperLogLog


class CountMinSketch:
    def __init__(self, width: int, depth: int, seed: int = 42):
        if width < 1 or depth < 1:
            raise ValueError("width and depth must be >= 1")
        self.width, self.depth = width, depth
        self.table = np.zeros((depth, width), dtype=np.int64)
        self.total = 0
        self._key = seed.to_bytes(8, "little")

    @classmethod
    def from_error(cls, eps: float, delta: float, seed: int = 42) -> "CountMinSketch":
        return cls(math.ceil(math.e / eps), math.ceil(math.log(1 / delta)), seed)

    def _cols(self, key: str) -> np.ndarray:
        h = hashlib.blake2b(key.encode(), digest_size=16, key=self._key).digest()
        h1, h2 = int.from_bytes(h[:8], "little"), int.from_bytes(h[8:], "little") | 1
        return np.array([(h1 + i * h2) % self.width for i in range(self.depth)])

    def add(self, key: str, n: int = 1) -> None:
        self.table[np.arange(self.depth), self._cols(key)] += n
        self.total += n

    def estimate(self, key: str) -> int:
        return int(self.table[np.arange(self.depth), self._cols(key)].min())

    @property
    def eps(self) -> float:
        return math.e / self.width

    @property
    def nbytes(self) -> int:
        return self.table.nbytes


def hll(p: int = 10) -> HyperLogLog:
    return HyperLogLog(p=p)


def hll_nbytes(h: HyperLogLog) -> int:
    return h.reg.nbytes
