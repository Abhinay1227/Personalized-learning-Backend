# Personalized Learning Experience Platform (PLEP) — Backend & AI Engine

A full-stack adaptive learning management system built with **Django REST Framework**, **JWT Authentication**, and **scikit-learn**. The platform tracks learner progress across modular courses and quizzes, classifies academic risk in real time using a `RandomForestClassifier` trained on the Open University Learning Analytics Dataset (OULAD), and dynamically adapts course and content recommendations.

## System Architecture
- **API Layer:** Django REST Framework with `djangorestframework-simplejwt` authentication and role-based permissions (`CourseViewSet`, `EnrollmentViewSet`, `QuizSubmitView`).
- **Database Schema:** Relational schema modeling `Course`, `Module`, `Lesson`, `Quiz`, `Question`, `Choice`, `Enrollment`, `LessonProgress`, and `QuizAttempt`.
- **AI Risk & Recommendation Engine (`ai_engine/`):**
  - Real-time quiz risk profiling (`Low Risk`, `Medium Risk`, `High Risk`) using a cached `RandomForestClassifier` (`risk_model.pkl`) evaluated on cumulative score averages, attempt counts, and recent quiz performance.
  - Multi-factor learner tiering (`Beginner`, `Intermediate`, `Advanced`) combining lesson completion milestones with quiz risk states to rank un-enrolled courses.
- **Analytics Engine (`analytics/`):** Platform-wide KPIs, student completion percentages, longitudinal score histories, and per-course risk breakdowns.

## ML Benchmark Results (OULAD Dataset)
Trained and evaluated on **23,351 real student records** (80/20 stratified split) extracted from `studentAssessment.csv` and `studentInfo.csv`:

| Model | Test Accuracy | Macro F1-Score | Low Risk F1 | Medium Risk F1 | High Risk F1 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Logistic Regression | 70.73% | 0.6376 | 0.83 | 0.39 | 0.69 |
| Gradient Boosting | 83.77% | 0.8241 | 0.92 | 0.77 | 0.79 |
| **Random Forest (Deployed)** | **84.01%** | **0.8276** | **0.92** | **0.78** | **0.79** |

## Local Setup

```bash
# 1. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install django djangorestframework djangorestframework-simplejwt django-cors-headers scikit-learn pandas joblib numpy

# 3. Run migrations and start server
python3 manage.py migrate
python3 manage.py runserver