from django.urls import path
from .views import platform_analytics_api, student_analytics_api, StudentDashboardView

urlpatterns = [
    path("overview/", platform_analytics_api, name="platform_analytics"),
    path("student/", student_analytics_api, name="student_analytics"),
    path("student-dashboard/", StudentDashboardView.as_view()),

]
