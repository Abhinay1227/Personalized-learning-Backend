from django.urls import path
from .views import students_count_api

urlpatterns = [
    path('students/', students_count_api, name='students_count'),  # Only 'students/', not 'analytics/students/'
]
