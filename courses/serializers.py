# courses/serializers.py
from rest_framework import serializers
from .models import Course, Enrollment

class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = '__all__'

class CourseMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ['id', 'title', 'level', 'duration_hours', 'instructor']

class EnrollmentSerializer(serializers.ModelSerializer):
    # Nested course block for readable responses
    course = CourseMiniSerializer(read_only=True)
    # Also expose course_id for clients that prefer the raw id
    course_id = serializers.PrimaryKeyRelatedField(
        source='course', queryset=Course.objects.all(), write_only=True
    )

    class Meta:
        model = Enrollment
        fields = ['id', 'course', 'course_id', 'enrolled_at']
        read_only_fields = ['enrolled_at', 'course']
