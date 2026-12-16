"""A trained random forest, run with numpy alone so the hourly job needs no learning library."""

from dataclasses import dataclass

import numpy as np

from ..files import replacing

LEAF = -1


@dataclass(frozen=True)
class Forest:
    """Every tree's nodes end to end. left and right are node numbers within the whole, LEAF at a leaf."""

    roots: np.ndarray
    left: np.ndarray
    right: np.ndarray
    feature: np.ndarray
    threshold: np.ndarray
    share: np.ndarray  # (nodes, classes) how the training rows in the node split between classes
    classes: np.ndarray
    names: tuple

    @classmethod
    def of(cls, trees, classes, names):
        """From (left, right, feature, threshold, share) arrays, one set per tree."""
        starts = np.cumsum([0, *(len(t[0]) for t in trees)])
        moved = [[np.where(t[k] == LEAF, LEAF, t[k] + at) for t, at in zip(trees, starts)] for k in (0, 1)]
        return cls(
            roots=starts[:-1],
            left=np.concatenate(moved[0]),
            right=np.concatenate(moved[1]),
            feature=np.concatenate([t[2] for t in trees]),
            threshold=np.concatenate([t[3] for t in trees]).astype(float),
            share=np.concatenate([t[4] for t in trees]).astype(float),
            classes=np.asarray(classes),
            names=tuple(names),
        )

    def shares(self, x):
        """The probability of each class for each row of x."""
        x = np.asarray(x)
        if x.ndim != 2 or x.shape[1] != len(self.names):
            raise ValueError(f"the model reads {len(self.names)} features, not an array of shape {x.shape}")
        gaps = ~np.isfinite(x).all(axis=0)
        if gaps.any():
            raise ValueError(f"no value for {', '.join(n for n, gap in zip(self.names, gaps) if gap)} in some rows")
        # the trees were grown on 32-bit values, so a value close to a threshold has to be rounded the same way
        x = x.astype(np.float32)
        node = np.repeat(self.roots[:, None], len(x), axis=1)
        rows = np.broadcast_to(np.arange(len(x)), node.shape)
        while (inner := self.left[node] != LEAF).any():
            at = node[inner]
            goes_left = x[rows[inner], self.feature[at]] <= self.threshold[at]
            node[inner] = np.where(goes_left, self.left[at], self.right[at])
        return self.share[node].mean(axis=0)

    def save(self, path):
        arrays = {k: getattr(self, k) for k in ("roots", "left", "right", "feature", "threshold", "share", "classes")}
        with replacing(path, "wb") as f:
            np.savez_compressed(f, names=np.array(self.names), **arrays)

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as f:
            arrays = {k: f[k] for k in f.files}
        return cls(**{**arrays, "names": tuple(arrays["names"].tolist())})
