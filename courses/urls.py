# courses/urls.py
from rest_framework.routers import DefaultRouter
from .views import CourseViewSet, EnrollmentViewSet, QuizSubmitView, QuizDetailView
from django.urls import path

router = DefaultRouter()
router.register(r'courses', CourseViewSet, basename='course')
router.register(r'enrollments', EnrollmentViewSet, basename='enrollment')

urlpatterns = router.urls + [
    path('quizzes/<int:pk>/', QuizDetailView.as_view(), name='quiz-detail'),
    path('quizzes/<int:quiz_id>/submit/', QuizSubmitView.as_view(), name='quiz-submit'),
]

