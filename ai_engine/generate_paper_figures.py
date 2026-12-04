import matplotlib.pyplot as plt
import numpy as np

# Set clean academic styling
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
})

# --- Figure 1: Model Comparison + Feature Importance (2-panel figure) ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.6), dpi=300)

models = ["Logistic\nRegression", "Gradient\nBoosting", "Random\nForest"]
accuracy = [70.73, 83.77, 84.01]
macro_f1 = [63.76, 82.41, 82.76]

x = np.arange(len(models))
width = 0.34

rects1 = ax1.bar(x - width/2, accuracy, width, label="Test Accuracy (%)", color="#2b5c8f")
rects2 = ax1.bar(x + width/2, macro_f1, width, label="Macro F1-Score (%)", color="#4ea8de")

ax1.set_ylabel("Score (%)")
ax1.set_title("(a) Classifier Benchmark on OULAD (N = 4,671)")
ax1.set_xticks(x)
ax1.set_xticklabels(models)
ax1.set_ylim(0, 100)
ax1.grid(axis="y", linestyle="--", alpha=0.4)
ax1.legend(loc="lower right", frameon=True)

for rect in rects1:
    h = rect.get_height()
    ax1.annotate(f"{h:.1f}%", xy=(rect.get_x() + rect.get_width()/2, h),
                 xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5)
for rect in rects2:
    h = rect.get_height()
    ax1.annotate(f"{h:.1f}%", xy=(rect.get_x() + rect.get_width()/2, h),
                 xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5)

features = ["Cumulative Mean\nScore (avg_score)", "Assessment Count\n(total_quizzes)", "Most Recent Score\n(latest_score)"]
importances = [48.01, 35.90, 16.09]
colors = ["#1d3557", "#457b9d", "#a8dadc"]

bars = ax2.barh(features[::-1], importances[::-1], color=colors[::-1], height=0.55)
ax2.set_xlabel("Gini Importance (%)")
ax2.set_title("(b) Random Forest Feature Importance")
ax2.set_xlim(0, 60)
ax2.grid(axis="x", linestyle="--", alpha=0.4)

for bar in bars:
    w = bar.get_width()
    ax2.annotate(f"{w:.2f}%", xy=(w, bar.get_y() + bar.get_height()/2),
                 xytext=(4, 0), textcoords="offset points", ha="left", va="center", fontsize=9)

plt.tight_layout()
plt.savefig("fig_model_comparison.png", dpi=300)
plt.close()

# --- Figure 2: Confusion Matrix for Random Forest ---
cm = np.array([
    [1803,    0,   23],
    [   0,  741,  129],
    [ 303,  292, 1380],
])
classes = ["Low Risk", "Medium Risk", "High Risk"]

fig, ax = plt.subplots(figsize=(4.6, 3.8), dpi=300)
im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

ax.set(
    xticks=np.arange(cm.shape[1]),
    yticks=np.arange(cm.shape[0]),
    xticklabels=classes,
    yticklabels=classes,
    title="Random Forest Confusion Matrix (Test Set)",
    ylabel="Ground Truth Risk Tier",
    xlabel="Predicted Risk Tier",
)

thresh = cm.max() / 2.0
for i in range(cm.shape[0]):
    for j in range(cm.shape[1]):
        row_pct = (cm[i, j] / cm[i].sum()) * 100
        ax.text(
            j, i, f"{cm[i, j]}\n({row_pct:.1f}%)",
            ha="center", va="center",
            color="white" if cm[i, j] > thresh else "black",
            fontsize=9,
        )

plt.tight_layout()
plt.savefig("fig_confusion_matrix.png", dpi=300)
plt.close()
print("Saved fig_model_comparison.png and fig_confusion_matrix.png successfully!")