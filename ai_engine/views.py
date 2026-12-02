from django.db.models import Avg
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from courses.models import Course, Enrollment, LessonProgress, QuizAttempt


def _determine_learner_tier(user):
    completed = LessonProgress.objects.filter(user=user, completed=True).count()
    attempts = QuizAttempt.objects.filter(user=user).order_by("submitted_at")
    avg_score = float(attempts.aggregate(avg=Avg("score"))["avg"] or 0.0)
    latest_risk = attempts.last().risk_level if attempts.exists() else "No Data"

    if latest_risk == "High Risk" or (attempts.exists() and avg_score < 50):
        level = "Beginner"
        insight = (
            f"Your quiz average is {avg_score:.1f}% (High Risk). "
            "Reinforcing core fundamentals will improve retention."
        )
        recommendation = "Review foundational modules and retake quizzes before advancing."
    elif completed >= 15 and avg_score >= 75 and latest_risk == "Low Risk":
        level = "Advanced"
        insight = f"Strong mastery ({avg_score:.1f}% avg across {completed} completed lessons)."
        recommendation = "You are ready for advanced specialization modules."
    elif completed >= 5 or avg_score >= 50:
        level = "Intermediate"
        insight = f"Steady progress ({completed} lessons completed, {avg_score:.1f}% quiz avg)."
        recommendation = "Bridge remaining topic gaps with intermediate courses and module quizzes."
    else:
        level = "Beginner"
        insight = "You are just getting started. Building a daily lesson habit is key."
        recommendation = "Complete introductory lessons and attempt your first module quiz."

    return level, insight, recommendation, completed, avg_score, latest_risk


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def ai_insights_api(request):
    user = request.user
    enrolled = Enrollment.objects.filter(user=user).count()
    level, insight, recommendation, completed, avg_score, latest_risk = _determine_learner_tier(user)

    return Response({
        "completed_lessons": completed,
        "enrolled_courses": enrolled,
        "average_quiz_score": round(avg_score, 2),
        "risk_level": latest_risk,
        "ai_level": level,
        "insight": insight,
        "recommendation": recommendation,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def ai_recommendation_api(request):
    user = request.user
    level, _, message, _, avg_score, latest_risk = _determine_learner_tier(user)

    enrolled_ids = Enrollment.objects.filter(user=user).values_list("course_id", flat=True)

    recommended_courses = (
        Course.objects.filter(level=level)
        .exclude(id__in=enrolled_ids)
        .order_by("-rating", "-created_at")[:3]
    )

    if not recommended_courses.exists():
        recommended_courses = (
            Course.objects.exclude(id__in=enrolled_ids)
            .order_by("-rating", "-created_at")[:3]
        )

    return Response({
        "level": level,
        "risk_level": latest_risk,
        "average_quiz_score": round(avg_score, 2),
        "message": message,
        "recommended_courses": [
            {
                "id": c.id,
                "title": c.title,
                "level": c.level,
                "rating": float(c.rating),
                "duration": c.duration_hours,
            }
            for c in recommended_courses
        ],
    })