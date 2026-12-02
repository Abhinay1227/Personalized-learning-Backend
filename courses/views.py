import os
import joblib
import numpy as np
from django.db.models import Avg
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Choice, Course, Enrollment, Lesson, LessonProgress, Quiz, QuizAttempt
from .serializers import CourseSerializer, EnrollmentSerializer, QuizSerializer

_RISK_MODEL = None


def get_risk_model():
    global _RISK_MODEL
    if _RISK_MODEL is None:
        model_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "risk_model.pkl")
        _RISK_MODEL = joblib.load(model_path)
    return _RISK_MODEL


class CourseViewSet(viewsets.ModelViewSet):
    """
    Full CRUD for courses:
      - GET (list, retrieve) allowed for anyone
      - POST / PUT / PATCH / DELETE require authentication
    Custom actions:
      - POST /api/courses/{id}/enroll/
      - POST /api/courses/{id}/lessons/{lesson_id}/complete/
    """
    queryset = Course.objects.order_by("-created_at")
    serializer_class = CourseSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    lookup_field = "id"

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def enroll(self, request, pk=None, id=None):
        course = self.get_object()
        enrollment, created = Enrollment.objects.get_or_create(user=request.user, course=course)
        serializer = EnrollmentSerializer(enrollment)
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"lessons/(?P<lesson_id>[^/.]+)/complete",
        permission_classes=[IsAuthenticated],
    )
    def lesson_complete(self, request, pk=None, lesson_id=None, id=None):
        course = self.get_object()
        lesson = get_object_or_404(Lesson, id=lesson_id, module__course=course)
        progress_obj, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=lesson)

        if not progress_obj.completed:
            progress_obj.completed = True
            progress_obj.completed_at = timezone.now()
            progress_obj.save()

        total_lessons = Lesson.objects.filter(module__course=course).count()
        completed_count = LessonProgress.objects.filter(
            user=request.user, lesson__module__course=course, completed=True
        ).count()
        percent = int((completed_count / total_lessons) * 100) if total_lessons else 0

        return Response({"total_lessons": total_lessons, "completed": completed_count, "percent": percent})

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        qs = Enrollment.objects.select_related("course")
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        if user.is_staff and self.request.query_params.get("all") in ("1", "true", "yes"):
            return qs
        return qs.filter(user=user)

    def create(self, request, *args, **kwargs):
        user = request.user if request.user.is_authenticated else None
        if user is None:
            return Response({"detail": "Authentication required to enroll."}, status=status.HTTP_401_UNAUTHORIZED)
        course_id = request.data.get("course") or request.data.get("course_id")
        if not course_id:
            return Response({"detail": "course (or course_id) field is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            course = Course.objects.get(id=course_id)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found."}, status=status.HTTP_404_NOT_FOUND)
        enrollment, created = Enrollment.objects.get_or_create(user=user, course=course)
        serializer = self.get_serializer(enrollment)
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class QuizSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, quiz_id):
        data = request.data.get("answers", [])
        quiz = get_object_or_404(Quiz, id=quiz_id)
        total = quiz.questions.count()
        correct = 0

        for a in data:
            q_id = a.get("question")
            choice_id = a.get("choice")
            try:
                choice = Choice.objects.get(id=choice_id, question_id=q_id)
                if choice.is_correct:
                    correct += 1
            except Choice.DoesNotExist:
                pass

        score = (correct / total) * 100 if total else 0

        attempt = QuizAttempt.objects.create(
            user=request.user,
            quiz=quiz,
            score=score,
        )

        attempts = QuizAttempt.objects.filter(user=request.user)
        avg_score = attempts.aggregate(avg=Avg("score"))["avg"] or 0
        total_quizzes = attempts.count()
        latest_score = score

        model = get_risk_model()
        features = np.array([[float(avg_score), total_quizzes, float(latest_score)]])
        prediction = int(model.predict(features)[0])

        risk_map = {
            0: "Low Risk",
            1: "Medium Risk",
            2: "High Risk",
        }
        risk_level = risk_map[prediction]

        if risk_level == "Low Risk":
            recommendation = "Advanced Content"
        elif risk_level == "Medium Risk":
            recommendation = "Standard Content"
        else:
            recommendation = "Revision Content"

        attempt.risk_level = risk_level
        attempt.recommendation = recommendation
        attempt.save()

        return Response({
            "score": score,
            "correct": correct,
            "total": total,
            "average_score": avg_score,
            "total_quizzes": total_quizzes,
            "risk_level": risk_level,
            "recommendation": recommendation,
        })


class QuizDetailView(RetrieveAPIView):
    queryset = Quiz.objects.all()
    serializer_class = QuizSerializer
    permission_classes = []