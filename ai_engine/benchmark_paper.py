import os
import time
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MODEL_PATH = os.path.join(BASE_DIR, "risk_model.pkl")

# 1. Load model and measure model size
model = joblib.load(MODEL_PATH)
model_size_kb = os.path.getsize(MODEL_PATH) / 1024

# 2. Measure single-student real-time inference latency (1,000 runs)
sample = np.array([[72.5, 4, 68.0]])
latencies_ms = []
for _ in range(1000):
    t0 = time.perf_counter()
    _ = model.predict(sample)
    latencies_ms.append((time.perf_counter() - t0) * 1000)

# 3. Extract feature importances and test confusion matrix
sa = pd.read_csv(os.path.join(DATA_DIR, "studentAssessment.csv"))
sa["score"] = pd.to_numeric(sa["score"], errors="coerce")
sa["date_submitted"] = pd.to_numeric(sa["date_submitted"], errors="coerce")
sa = sa.dropna(subset=["score"]).sort_values(["id_student", "date_submitted"])

si = pd.read_csv(os.path.join(DATA_DIR, "studentInfo.csv"))[["id_student", "final_result"]].drop_duplicates("id_student")
agg = sa.groupby("id_student").agg(
    avg_score=("score", "mean"),
    total_quizzes=("score", "count"),
    latest_score=("score", "last"),
).reset_index()
df = pd.merge(agg, si, on="id_student", how="inner")
df["risk_label"] = df.apply(
    lambda r: 2 if r["final_result"] in ("Fail", "Withdrawn") else (0 if r["avg_score"] > 75 else 1),
    axis=1,
)

X = df[["avg_score", "total_quizzes", "latest_score"]].values
y = df["risk_label"].values
_, X_test, _, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
preds = model.predict(X_test)
cm = confusion_matrix(y_test, preds)

print(f"Model Disk Size: {model_size_kb:.2f} KB")
print(f"Mean Inference Latency: {np.mean(latencies_ms):.4f} ms | P95 Latency: {np.percentile(latencies_ms, 95):.4f} ms")
print(f"Feature Importances (avg_score, total_quizzes, latest_score): {np.round(model.feature_importances_, 4)}")
print("Confusion Matrix (Rows=True [Low, Med, High], Cols=Pred [Low, Med, High]):")
print(cm)