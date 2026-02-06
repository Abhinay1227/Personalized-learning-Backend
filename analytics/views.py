from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.decorators import authentication_classes

from courses.models import Course, Enrollment, Lesson, LessonProgress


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


@api_view(['GET'])
@authentication_classes([JWTAuthentication])   # ✅ ADD THIS
@permission_classes([IsAuthenticated])
def student_analytics_api(request):
    user = request.user

    enrolled_courses = Enrollment.objects.filter(user=user).count()

    total_lessons = Lesson.objects.filter(
        module__course__enrollments__user=user
    ).distinct().count()

    completed_lessons = LessonProgress.objects.filter(
        user=user, completed=True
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
