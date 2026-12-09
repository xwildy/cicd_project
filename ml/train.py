"""Цифровой двойник: прогноз длительности пайплайна (линейная регрессия).

Признаки: число этапов, число задач, изменённых строк (тыс.), доля кэш-хитов,
число тестов, тип раннера (0=docker, 1=k8s). Цель: длительность пайплайна, сек.
Запуск из корня проекта: python ml/train.py
"""
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ML_DIR = Path(__file__).resolve().parent

RNG = np.random.default_rng(42)
N = 1000

stages = RNG.integers(2, 8, N)
jobs = stages * RNG.integers(1, 5, N)
kloc = RNG.uniform(0.1, 20, N)        # тыс. изменённых строк
cache_hit = RNG.uniform(0, 1, N)      # доля кэш-хитов
tests = RNG.integers(10, 500, N)
runner = RNG.integers(0, 2, N)        # 0 docker, 1 k8s

# «Истинная» зависимость + шум (секунды)
duration = (30
            + 18 * stages
            + 6 * jobs
            + 4.5 * kloc
            - 40 * cache_hit
            + 0.15 * tests
            - 25 * runner
            + RNG.normal(0, 15, N))
duration = np.clip(duration, 10, None)

X = pd.DataFrame({"stages": stages, "jobs": jobs, "kloc": kloc,
                  "cache_hit": cache_hit, "tests": tests, "runner": runner})
y = duration
X.assign(duration=y).to_csv(ML_DIR / "dataset.csv", index=False)

X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)
model = LinearRegression().fit(X_tr, y_tr)
pred = model.predict(X_te)

r2 = r2_score(y_te, pred)
mae = mean_absolute_error(y_te, pred)
print(f"R2={r2:.3f} MAE={mae:.1f} сек")
print("Коэффициенты:")
for name, coef in zip(X.columns, model.coef_):
    print(f"  {name}: {coef:+.2f}")
print(f"  intercept: {model.intercept_:+.2f}")

joblib.dump(model, ML_DIR / "model.pkl")

# Визуализация: предсказано vs факт
plt.figure(figsize=(6, 5))
plt.scatter(y_te, pred, alpha=0.5, s=18, color="#2b57c4", edgecolor="none")
lims = [min(y_te.min(), pred.min()), max(y_te.max(), pred.max())]
plt.plot(lims, lims, "--", color="#c0392b", linewidth=1.5, label="идеал (y=x)")
plt.xlabel("Фактическая длительность, сек")
plt.ylabel("Прогноз, сек")
plt.title(f"Прогноз длительности пайплайна\nR²={r2:.3f}, MAE={mae:.1f} сек")
plt.legend(); plt.tight_layout()
plt.savefig(ML_DIR / "prediction.png", dpi=130)
print("saved ml/model.pkl, ml/prediction.png, ml/dataset.csv")
