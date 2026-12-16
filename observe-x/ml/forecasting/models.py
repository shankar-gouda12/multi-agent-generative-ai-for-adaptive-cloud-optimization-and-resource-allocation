import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Any
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor

def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Calculates MAE, RMSE, WAPE, and zero-safe damped sMAPE."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    
    if len(y_true) == 0:
        return {"mae": 0.0, "rmse": 0.0, "wape": 0.0, "smape": 0.0}
        
    diff = y_true - y_pred
    mae = float(np.mean(np.abs(diff)))
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    
    sum_true = float(np.sum(np.abs(y_true)))
    if sum_true > 1e-6:
        wape = float(min(100.0, np.sum(np.abs(diff)) / sum_true * 100.0))
    else:
        # When true series is all 0% idle, express error directly on 0-100 scale
        wape = float(min(100.0, mae))
        
    # Damped sMAPE prevents 0.0% idle points with 0.5% prediction from exploding to 200% error
    denom = np.abs(y_true) + np.abs(y_pred) + 10.0
    smape = float(min(100.0, np.mean(2.0 * np.abs(diff) / denom) * 100.0))
    
    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "wape": round(wape, 2),
        "smape": round(smape, 2)
    }

class WorkloadForecastingSuite:
    @staticmethod
    def _build_feature_row(window: List[float]) -> List[float]:
        """Rich lag + rolling statistical features from a recent window."""
        arr = np.asarray(window, dtype=float)
        mean_w = float(np.mean(arr))
        std_w = float(np.std(arr))
        momentum = float(arr[-1] - arr[-2]) if len(arr) >= 2 else 0.0
        ewm = float(arr[-1] * 0.5 + mean_w * 0.5)
        return list(arr) + [mean_w, std_w, momentum, ewm]

    @classmethod
    def create_features(cls, series: List[float], lookback: int = 4) -> Tuple[np.ndarray, np.ndarray]:
        """Creates lag + rolling features for supervised regression from time-series."""
        X, y = [], []
        for i in range(len(series) - lookback):
            X.append(cls._build_feature_row(series[i:i + lookback]))
            y.append(series[i + lookback])
        return np.array(X), np.array(y)

    @classmethod
    def evaluate_all_models(cls, historical_values: List[float], horizon_steps: int = 3) -> Dict[str, Any]:
        """
        Trains and validates all 4 models on the IDENTICAL chronological 80/20 test window:
        1. Persistence Baseline (1-step walk-forward)
        2. Moving Average (causal 4-point rolling mean)
        3. Linear Regression (Ridge-regularized with lag + rolling features)
        4. Random Forest Regression (ensemble with lag + rolling features)
        """
        vals = np.clip(np.array(historical_values, dtype=float), 0.0, 100.0)
        n = len(vals)
        if n < 10:
            last_val = float(vals[-1]) if n > 0 else 0.0
            mean_val = float(np.mean(vals)) if n > 0 else 0.0
            base_metrics = {"mae": 0.0, "rmse": 0.0, "wape": 0.0, "smape": 0.0}
            return {
                "best_model": "Persistence",
                "horizon_steps": horizon_steps,
                "test_window_size": 0,
                "models": {
                    "Persistence": {
                        "metrics": base_metrics,
                        "forecast": [round(last_val, 2)] * horizon_steps,
                        "description": "1-step baseline: future matches latest observation"
                    },
                    "MovingAverage": {
                        "metrics": base_metrics,
                        "forecast": [round(mean_val, 2)] * horizon_steps,
                        "description": "Causal rolling mean over recent observations"
                    },
                },
                "validation_split": "Insufficient history (<10 samples) — fallback baseline",
            }

        lookback = 4 if n >= 12 else 3
        split_idx = max(lookback + 2, int(n * 0.8))
        if split_idx >= n:
            split_idx = n - 1

        # Identical chronological test slice y_test = vals[split_idx:] across ALL 4 models
        y_test = vals[split_idx:]

        results = {}

        # 1. Persistence Baseline (1-step causal: predicts vals[t-1] for each t in test slice)
        test_pred_persist = np.array([vals[t - 1] for t in range(split_idx, n)], dtype=float)
        persist_metrics = calculate_metrics(y_test, test_pred_persist)
        persist_forecast = [round(float(vals[-1]), 2)] * horizon_steps
        results["Persistence"] = {
            "metrics": persist_metrics,
            "forecast": persist_forecast,
            "description": "1-step walk-forward baseline (y_hat[t] = y[t-1])"
        }

        # 2. Moving Average (causal 4-point rolling mean for each t in test slice)
        window = min(4, lookback)
        test_pred_ma = np.array([np.mean(vals[max(0, t - window):t]) for t in range(split_idx, n)], dtype=float)
        ma_metrics = calculate_metrics(y_test, test_pred_ma)
        recent_ma = float(np.mean(vals[-window:]))
        ma_forecast = [round(recent_ma, 2)] * horizon_steps
        results["MovingAverage"] = {
            "metrics": ma_metrics,
            "forecast": ma_forecast,
            "description": "Causal rolling mean over preceding 4 observation windows"
        }

        # Supervised features aligned strictly to t = split_idx .. n-1
        X_all, y_all = cls.create_features(vals.tolist(), lookback=lookback)
        feat_split = split_idx - lookback
        X_train, y_train = X_all[:feat_split], y_all[:feat_split]
        X_test, y_test_aligned = X_all[feat_split:], y_all[feat_split:]

        # 3. Regularized Linear Regression (Ridge fit_intercept=False preserves 0% idle baseline)
        lr = Ridge(alpha=5.0, fit_intercept=False)
        lr.fit(X_train, y_train)
        lr_test_preds = np.clip(lr.predict(X_test), 0.0, 100.0) if len(X_test) > 0 else test_pred_persist
        lr_metrics = calculate_metrics(y_test_aligned, lr_test_preds)

        current_window = list(vals[-lookback:])
        lr_forecast = []
        for _ in range(horizon_steps):
            inp = np.array(cls._build_feature_row(current_window[-lookback:])).reshape(1, -1)
            pred_bounded = float(np.clip(lr.predict(inp)[0], 0.0, 100.0))
            lr_forecast.append(round(pred_bounded, 2))
            current_window.append(pred_bounded)

        results["LinearRegression"] = {
            "metrics": lr_metrics,
            "forecast": lr_forecast,
            "description": "Ridge-regularized autoregressive regression with lag, volatility & momentum features"
        }

        # 4. Random Forest Regression (non-linear burst ensemble on identical window)
        rf = RandomForestRegressor(n_estimators=60, max_depth=5, min_samples_leaf=1, random_state=42)
        rf.fit(X_train, y_train)
        rf_test_preds = np.clip(rf.predict(X_test), 0.0, 100.0) if len(X_test) > 0 else test_pred_persist
        rf_metrics = calculate_metrics(y_test_aligned, rf_test_preds)

        current_window_rf = list(vals[-lookback:])
        rf_forecast = []
        for _ in range(horizon_steps):
            inp = np.array(cls._build_feature_row(current_window_rf[-lookback:])).reshape(1, -1)
            pred_bounded = float(np.clip(rf.predict(inp)[0], 0.0, 100.0))
            rf_forecast.append(round(pred_bounded, 2))
            current_window_rf.append(pred_bounded)

        results["RandomForest"] = {
            "metrics": rf_metrics,
            "forecast": rf_forecast,
            "description": "Ensemble decision forest capturing non-linear workload bursts"
        }

        # Pick best model based on lowest test RMSE (tie-break lowest MAE)
        best_model = min(results.keys(), key=lambda k: (results[k]["metrics"]["rmse"], results[k]["metrics"]["mae"]))

        return {
            "best_model": best_model,
            "horizon_steps": horizon_steps,
            "test_window_size": int(len(y_test)),
            "models": results,
            "validation_split": f"Identical 80/20 Chronological Walk-Forward ({len(y_test)} test samples)"
        }
