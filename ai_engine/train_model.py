import os
import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MODEL_OUTPUT_PATH = os.path.join(BASE_DIR, "risk_model.pkl")


def load_and_prepare_oulad():
    assessments_path = os.path.join(DATA_DIR, "studentAssessment.csv")
    info_path = os.path.join(DATA_DIR, "studentInfo.csv")

    if not (os.path.exists(assessments_path) and os.path.exists(info_path)):
        raise FileNotFoundError(
            f"Place studentAssessment.csv and studentInfo.csv inside {DATA_DIR}"
        )

    sa = pd.read_csv(assessments_path)
    sa["score"] = pd.to_numeric(sa["score"], errors="coerce")
    sa["date_submitted"] = pd.to_numeric(sa["date_submitted"], errors="coerce")
    sa = sa.dropna(subset=["score"])

    si = pd.read_csv(info_path)[["id_student", "final_result"]].drop_duplicates("id_student")

    sa = sa.sort_values(["id_student", "date_submitted"])

    agg = sa.groupby("id_student").agg(
        avg_score=("score", "mean"),
        total_quizzes=("score", "count"),
        latest_score=("score", "last"),
    ).reset_index()

    df = pd.merge(agg, si, on="id_student", how="inner")

    def assign_risk(row):
        if row["final_result"] in ("Fail", "Withdrawn"):
            return 2  # High Risk
        elif row["avg_score"] > 75:
            return 0  # Low Risk
        else:
            return 1  # Medium Risk

    df["risk_label"] = df.apply(assign_risk, axis=1)
    X = df[["avg_score", "total_quizzes", "latest_score"]].values
    y = df["risk_label"].values
    return X, y


if __name__ == "__main__":
    X, y = load_and_prepare_oulad()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    models = {
        "Logistic Regression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=500, random_state=42))
        ]),
        "Random Forest": RandomForestClassifier(
            n_estimators=150, max_depth=10, random_state=42
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=120, learning_rate=0.1, random_state=42
        ),
    }

    best_name, best_model, best_f1 = None, None, -1.0

    print(f"Dataset size: {len(X)} real student records (Train: {len(X_train)}, Test: {len(X_test)})\n")
    for name, clf in models.items():
        clf.fit(X_train, y_train)
        preds = clf.predict(X_test)
        acc = accuracy_score(y_test, preds)
        macro_f1 = f1_score(y_test, preds, average="macro")
        print(f"=== {name} ===")
        print(f"Accuracy: {acc:.4f} | Macro F1-Score: {macro_f1:.4f}")
        print(classification_report(y_test, preds, target_names=["Low Risk", "Medium Risk", "High Risk"]))

        if macro_f1 > best_f1:
            best_f1 = macro_f1
            best_name = name
            best_model = clf

    joblib.dump(best_model, MODEL_OUTPUT_PATH)
    print(f"Saved best model ({best_name}, Macro F1={best_f1:.4f}) to {MODEL_OUTPUT_PATH}")