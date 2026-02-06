from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from courses.models import Course, Enrollment, LessonProgress

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_insights_api(request):
    user = request.user

    completed = LessonProgress.objects.filter(
        user=user, completed=True
    ).count()

    enrolled = Enrollment.objects.filter(user=user).count()

    if completed < 5:
        insight = "You are just getting started. Focus on one lesson daily."
        level = "Beginner"
        recommendation = "Complete basic lessons regularly to build consistency."
    elif completed < 15:
        insight = "Good progress! Try quizzes to strengthen understanding."
        level = "Intermediate"
        recommendation = "Attempt quizzes and revise weak topics."
    else:
        insight = "Excellent consistency. You are ready for advanced topics."
        level = "Advanced"
        recommendation = "Explore advanced modules and challenge yourself."

    return Response({
        "completed_lessons": completed,
        "enrolled_courses": enrolled,
        "ai_level": level,
        "insight": insight,
        "recommendation": recommendation  # ✅ ADD THIS
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_recommendation_api(request):
    user = request.user

    completed_lessons = LessonProgress.objects.filter(
        user=user, completed=True
    ).count()

    if completed_lessons < 5:
        level = "Beginner"
        message = "Focus on fundamentals before moving ahead."
    elif completed_lessons < 15:
        level = "Intermediate"
        message = "You are doing well. Time to increase difficulty."
    else:
        level = "Advanced"
        message = "Excellent progress. Ready for advanced challenges."

    recommended_courses = Course.objects.filter(level=level)[:3]

    return Response({
        "level": level,
        "message": message,
        "recommended_courses": [
            {
                "id": c.id,
                "title": c.title,
                "level": c.level,
                "duration": c.duration_hours,
            }
            for c in recommended_courses
        ],
    })
