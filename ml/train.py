"""Цифровой двойник: прогноз длительности пайплайна (линейная регрессия).

Признаки по требованиям ядра:
  Т1 (конфигурация пайплайна): stages — этапы, jobs — задачи, kloc — тыс. изменённых строк;
  Т2 (выполнение запуска):     cache_hit — доля кэш-хитов, tests — число тестов,
                               runner — тип раннера (0 = docker, 1 = k8s);
  Т3 (развёртывание):          strategy — стратегия (0 = rolling, 1 = blue_green, 2 = canary).
Цель: полная длительность пайплайна от запуска до развёртывания, сек.
Запуск из корня проекта: python ml/train.py
"""
import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RNG = np.random.default_rng(42)
N = 1000

stages = RNG.integers(2, 8, N)
jobs = stages * RNG.integers(1, 5, N)
kloc = RNG.uniform(0.1, 20, N)        # тыс. изменённых строк
cache_hit = RNG.uniform(0, 1, N)      # доля кэш-хитов
tests = RNG.integers(10, 500, N)
runner = RNG.integers(0, 2, N)        # 0 docker, 1 k8s
strategy = RNG.integers(0, 3, N)      # 0 rolling, 1 blue_green, 2 canary

# «Истинная» зависимость + шум (секунды)
duration = (30
            + 18 * stages
            + 6 * jobs
            + 4.5 * kloc
            - 40 * cache_hit
            + 0.15 * tests
            - 25 * runner
            + 20 * strategy               # canary дольше: поэтапный перевод трафика
            + RNG.normal(0, 15, N))
duration = np.clip(duration, 10, None)

X = pd.DataFrame({"stages": stages, "jobs": jobs, "kloc": kloc,
                  "cache_hit": cache_hit, "tests": tests, "runner": runner, "strategy": strategy})
y = duration

X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)
model = LinearRegression().fit(X_tr, y_tr)
pred = model.predict(X_te)
pred_tr = model.predict(X_tr)


def scores(y_true, y_pred):
    return (r2_score(y_true, y_pred), mean_absolute_error(y_true, y_pred),
            mean_squared_error(y_true, y_pred) ** 0.5)


r2_tr, mae_tr, rmse_tr = scores(y_tr, pred_tr)
r2, mae, rmse = scores(y_te, pred)
# сравнение двух выборок: близкие значения = нет переобучения
print(f"train: R2={r2_tr:.3f} MAE={mae_tr:.1f} RMSE={rmse_tr:.1f} сек")
print(f"test:  R2={r2:.3f} MAE={mae:.1f} RMSE={rmse:.1f} сек")
print("Коэффициенты:")
for name, coef in zip(X.columns, model.coef_):
    print(f"  {name}: {coef:+.2f}")
print(f"  intercept: {model.intercept_:+.2f}")

joblib.dump(model, "ml/model.pkl")

# Визуализация: предсказано vs факт
plt.figure(figsize=(6, 5))
plt.scatter(y_te, pred, alpha=0.5, s=18, color="#2b57c4", edgecolor="none")
lims = [min(y_te.min(), pred.min()), max(y_te.max(), pred.max())]
plt.plot(lims, lims, "--", color="#c0392b", linewidth=1.5, label="идеал (y=x)")
plt.xlabel("Фактическая длительность, сек")
plt.ylabel("Прогноз, сек")
plt.title(f"Прогноз длительности пайплайна (тест)\nR²={r2:.3f}, MAE={mae:.1f} с, RMSE={rmse:.1f} с")
plt.legend()
plt.tight_layout()
plt.savefig("ml/prediction.png", dpi=130)
print("saved ml/model.pkl, ml/prediction.png")
