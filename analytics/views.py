from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.contrib.auth import get_user_model
from django.db.models import Avg

from courses.models import (
    Course,
    Enrollment,
    Lesson,
    LessonProgress,
    QuizAttempt
)


# ===============================
# PLATFORM LEVEL ANALYTICS (Public)
# ===============================
@api_view(['GET'])
@permission_classes([AllowAny])
def platform_analytics_api(request):
    User = get_user_model()

    total_students = User.objects.count()
    total_courses = Course.objects.count()
    total_enrollments = Enrollment.objects.count()

    total_lessons = Lesson.objects.count()
    completed_lessons = LessonProgress.objects.filter(completed=True).count()

    average_progress = (
        int((completed_lessons / total_lessons) * 100)
        if total_lessons > 0 else 0
    )

    return Response({
        "total_students": total_students,
        "total_courses": total_courses,
        "total_enrollments": total_enrollments,
        "average_progress": average_progress
    })


# ===============================
# BASIC STUDENT ANALYTICS
# ===============================
@api_view(['GET'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def student_analytics_api(request):
    user = request.user

    enrolled_courses = Enrollment.objects.filter(user=user).count()

    total_lessons = Lesson.objects.filter(
        module__course__enrollments__user=user
    ).distinct().count()

    completed_lessons = LessonProgress.objects.filter(
        user=user,
        completed=True
    ).count()

    progress = (
        int((completed_lessons / total_lessons) * 100)
        if total_lessons > 0 else 0
    )

    level = (
        "Beginner" if progress < 40
        else "Intermediate" if progress < 70
        else "Advanced"
    )

    return Response({
        "enrolled_courses": enrolled_courses,
        "completed_lessons": completed_lessons,
        "total_lessons": total_lessons,
        "progress": progress,
        "level": level
    })


# ===============================
# ADVANCED AI DASHBOARD ANALYTICS
# ===============================
from rest_framework.views import APIView


class StudentDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        attempts = QuizAttempt.objects.filter(
            user=user
        ).order_by("submitted_at")

        # If no attempts yet
        if not attempts.exists():
            return Response({
                "average_score": 0,
                "latest_score": 0,
                "total_quizzes": 0,
                "risk_level": "No Data",
                "recommendation": None,
                "score_history": [],
                "course_stats": []
            })

        # Overall analytics
        avg_score = attempts.aggregate(avg=Avg("score"))["avg"] or 0
        total_quizzes = attempts.count()
        latest_attempt = attempts.last()

        score_history = [
            {
                "score": float(a.score),
                "date": a.submitted_at.strftime("%Y-%m-%d %H:%M")
            }
            for a in attempts
        ]

        # ===============================
        # COURSE-WISE ANALYTICS
        # ===============================
        enrollments = Enrollment.objects.filter(
            user=user
        ).select_related("course")

        course_stats = []

        for enrollment in enrollments:
            course = enrollment.course

            course_attempts = attempts.filter(
                quiz__module__course=course
            )

            if course_attempts.exists():
                course_avg = (
                    course_attempts.aggregate(avg=Avg("score"))["avg"] or 0
                )
                course_risk = course_attempts.last().risk_level
            else:
                course_avg = 0
                course_risk = "No Data"

            course_stats.append({
                "course_id": course.id,
                "course_title": course.title,
                "average_score": float(course_avg),
                "risk_level": course_risk
            })

        return Response({
            "average_score": float(avg_score),
            "latest_score": float(latest_attempt.score),
            "total_quizzes": total_quizzes,
            "risk_level": latest_attempt.risk_level,
            "recommendation": latest_attempt.recommendation,
            "score_history": score_history,
            "course_stats": course_stats
        })
