"""Machine-learning challenger. One model answers: does this stock, on this side, make a clean move?"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SIZE = ["rvol", "range_forecast", "expansion", "atr_pct", "traded_value_cr", "adx", "bandwidth"]
SIGNED = ["opening_drive", "residual_strength", "alignment", "daily_trend", "gap_atr", "open_return_atr", "vwap_dist_atr",
          "macd_hist_atr", "cmf", "obv_slope", "rsi_c", "roc10"]


def design(p: pd.DataFrame) -> pd.DataFrame:
    p = p.assign(rsi_c=p["rsi"] - 50)
    x = p.groupby("date")[SIZE].rank(pct=True)
    return pd.concat([x, p[SIGNED].fillna(0).clip(-50, 50)], axis=1).fillna(0.5).astype("float32")


def make(name, seed, threads=8):
    if name == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(alpha=10.0, max_iter=500))
    return XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.7, colsample_bytree=0.7,
                         min_child_weight=200, reg_lambda=10, tree_method="hist", n_jobs=threads, random_state=seed)


def fit_score(name: str, train: pd.DataFrame, test: pd.DataFrame, seed: int):
    """Returns test rows with score and side, plus the fitted model."""
    train = train.dropna(subset=["clean_long"])
    a, b = design(train), design(test)
    flip = lambda x: x.assign(**{c: -x[c] for c in SIGNED})
    model = make(name, seed)
    model.fit(pd.concat([a, flip(a)]).to_numpy(), np.r_[train["clean_long"], train["clean_short"]])
    up, down = model.predict_proba(b.to_numpy())[:, 1], model.predict_proba(flip(b).to_numpy())[:, 1]
    return test.assign(score=100 * np.maximum(up, down), side=np.where(up >= down, 1, -1)), model
