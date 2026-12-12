"""Classifiers and leak-free walk-forward prediction."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MODELS = ("logreg", "gbm", "rf")


def make_model(name: str = "gbm", seed: int = 42):
    """Build an unfitted classifier by name."""
    if name == "logreg":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=1000))
    if name == "gbm":
        return HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=150, l2_regularization=1.0,
            min_samples_leaf=40, random_state=seed,
        )
    if name == "rf":
        return RandomForestClassifier(
            n_estimators=300, max_depth=5, min_samples_leaf=40, n_jobs=-1, random_state=seed,
        )
    raise ValueError(f"Unknown model {name!r}; choose from {MODELS}")


def walk_forward_predict(
    X: pd.DataFrame,
    y: pd.Series,
    model_name: str = "gbm",
    min_train: int = 504,
    retrain_every: int = 21,
    max_train: int | None = None,
) -> pd.Series:
    """Out-of-sample probability that tomorrow closes higher, for every row after
    the first `min_train`.

    The model is refit every `retrain_every` rows using only rows whose target is
    already known at that point (row i's target needs day i+1's close, so when
    predicting row t we train on rows < t). This mimics trading in real time.
    """
    if len(X) <= min_train:
        raise ValueError(f"Need more than {min_train} rows of data, got {len(X)}.")

    probs = pd.Series(np.nan, index=X.index, name="prob_up")
    Xv, yv = X.to_numpy(), y.to_numpy()

    for start in range(min_train, len(X), retrain_every):
        stop = min(start + retrain_every, len(X))
        lo = 0 if max_train is None else max(0, start - max_train)
        train_mask = ~np.isnan(yv[lo:start])
        X_train, y_train = Xv[lo:start][train_mask], yv[lo:start][train_mask]
        if len(np.unique(y_train)) < 2:
            probs.iloc[start:stop] = 0.5
            continue
        model = make_model(model_name)
        model.fit(X_train, y_train.astype(int))
        probs.iloc[start:stop] = model.predict_proba(Xv[start:stop])[:, 1]

    return probs


def fit_latest(X: pd.DataFrame, y: pd.Series, model_name: str = "gbm", max_train: int | None = None):
    """Fit on all rows with a known target; used for today's live prediction."""
    mask = y.notna()
    Xt, yt = X[mask], y[mask]
    if max_train is not None:
        Xt, yt = Xt.iloc[-max_train:], yt.iloc[-max_train:]
    model = make_model(model_name)
    model.fit(Xt.to_numpy(), yt.astype(int).to_numpy())
    return model


def classification_report(probs: pd.Series, y: pd.Series) -> dict:
    """Accuracy and AUC on rows that have both a prediction and a known target."""
    mask = probs.notna() & y.notna()
    p, t = probs[mask], y[mask].astype(int)
    if len(t) == 0 or t.nunique() < 2:
        return {"accuracy": float("nan"), "auc": float("nan"), "base_rate": float("nan"), "n": int(len(t))}
    return {
        "accuracy": float(accuracy_score(t, p > 0.5)),
        "auc": float(roc_auc_score(t, p)),
        "base_rate": float(t.mean()),  # accuracy of always guessing "up"
        "n": int(len(t)),
    }
