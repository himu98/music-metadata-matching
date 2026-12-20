"""A small logistic regression, trained with gradient descent in plain Python.

Small on purpose: nine features and a weight for each, so anyone reviewing a
match can see why it scored the way it did.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

from .features import FEATURES


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z)) if z > -35 else 0.0


class Model:
    def __init__(self, weights: list[float] | None = None, bias: float = 0.0):
        self.weights = weights or [0.0] * len(FEATURES)
        self.bias = bias

    def logit(self, x: list[float]) -> float:
        return self.bias + sum(w * v for w, v in zip(self.weights, x))

    def score(self, x: list[float]) -> float:
        return _sigmoid(self.logit(x))

    def fit(self, X: list[list[float]], y: list[int], epochs: int = 400, lr: float = 0.5,
            l2: float = 0.001, seed: int = 7) -> "Model":
        rng = random.Random(seed)
        idx = list(range(len(X)))
        pos = sum(y) or 1
        # positives are rarer than negatives in candidate pairs, so weight them up
        w_pos = (len(y) - pos) / pos
        for _ in range(epochs):
            rng.shuffle(idx)
            gw, gb = [0.0] * len(self.weights), 0.0
            for i in idx:
                err = (self.score(X[i]) - y[i]) * (w_pos if y[i] else 1.0)
                gb += err
                for j, v in enumerate(X[i]):
                    gw[j] += err * v
            n = len(idx)
            self.bias -= lr * gb / n
            self.weights = [w - lr * (g / n + l2 * w) for w, g in zip(self.weights, gw)]
        return self

    def explain(self, x: list[float]) -> list[tuple[str, float]]:
        """Each feature's push on the score, biggest first."""
        parts = [(name, round(w * v, 2)) for name, w, v in zip(FEATURES, self.weights, x) if w * v]
        return sorted(parts, key=lambda kv: -abs(kv[1]))

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps({"features": FEATURES, "weights": [round(w, 4) for w in self.weights],
                                          "bias": round(self.bias, 4)}, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Model":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if d["features"] != FEATURES:
            raise ValueError("model was trained on a different feature list; retrain it")
        return cls(d["weights"], d["bias"])
