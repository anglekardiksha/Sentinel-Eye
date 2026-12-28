"""python -m research.eval_detector DATASET
DATASET/normal/*.mp4 and DATASET/violence/*.mp4. 5-fold cross-validation."""
import hashlib
import re
import sys
from pathlib import Path

import numpy as np
import tensorflow as tf
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from tensorflow.keras import layers

from detector import extract_frames  # same preprocessing as the live app


def group_of(path):
    """Clips cut from one source video must share a group, e.g. fight01_clip3 -> fight01.
    Check this rule against YOUR file names."""
    return re.sub(r"[_-](clip|part|seg)\d+$", "", path.stem, flags=re.I).lower()


def build():
    model = tf.keras.Sequential([
        layers.Input((16, 64, 64, 3)),
        layers.TimeDistributed(layers.Conv2D(32, 3, activation="relu")),
        layers.TimeDistributed(layers.MaxPooling2D()),
        layers.TimeDistributed(layers.Flatten()),
        layers.LSTM(64),
        layers.Dense(32, activation="relu"),
        layers.Dense(2, activation="softmax"),
    ])
    model.compile("adam", "sparse_categorical_crossentropy", metrics=["accuracy"])
    return model


X, y, groups, seen = [], [], [], set()
for label, name in enumerate(("normal", "violence")):
    for path in sorted(Path(sys.argv[1], name).iterdir()):
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        if digest in seen:
            print("skipped duplicate:", path.name)
            continue
        seen.add(digest)
        try:
            X.append(extract_frames(str(path)))
        except ValueError as e:
            print("skipped:", path.name, e)
            continue
        y.append(label)
        groups.append(group_of(path))
X, y, groups = np.array(X), np.array(y), np.array(groups)
print(f"{len(y)} videos, {y.sum()} violence, {len(set(groups))} groups")

pred = np.zeros_like(y)
scores = []
folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
for fold, (train, test) in enumerate(folds.split(X, y, groups), 1):
    tf.keras.utils.set_random_seed(42 + fold)
    # validation is used only for early stopping; it is split by group too
    tr, va = train_test_split(np.unique(groups[train]), test_size=0.15, random_state=fold)
    tr, va = train[np.isin(groups[train], tr)], train[np.isin(groups[train], va)]
    model = build()
    model.fit(X[tr], y[tr], validation_data=(X[va], y[va]), epochs=30, batch_size=8, verbose=0,
              callbacks=[tf.keras.callbacks.EarlyStopping(patience=5, restore_best_weights=True)])
    pred[test] = model.predict(X[test], verbose=0).argmax(1)
    p, r, f1, _ = precision_recall_fscore_support(y[test], pred[test], average="binary", zero_division=0)
    scores.append([(pred[test] == y[test]).mean(), p, r, f1])
    print(f"fold {fold}: acc {scores[-1][0]:.3f} precision {p:.3f} recall {r:.3f} f1 {f1:.3f}")

for name, mean, std in zip(("accuracy", "precision", "recall", "f1"), np.mean(scores, 0), np.std(scores, 0)):
    print(f"{name}: {mean:.3f} +/- {std:.3f}")
print("confusion matrix [[TN FP] [FN TP]]:\n", confusion_matrix(y, pred))
print(f"majority-class accuracy to beat: {max(y.mean(), 1 - y.mean()):.3f}")
