from rest_framework import serializers
from .models import (
    Course, Enrollment, Module, Lesson, Quiz,
    Question, Choice, LessonProgress, QuizAttempt
)

# ---------- Choice ----------
class ChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ('id', 'text')

# ---------- Question ----------
class QuestionSerializer(serializers.ModelSerializer):
    choices = ChoiceSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ('id', 'text', 'choices')

# ---------- Quiz ----------
class QuizSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = ('id', 'title', 'questions')

# ---------- Lesson ----------
class LessonSerializer(serializers.ModelSerializer):
    completed = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = (
            'id', 'title', 'content', 'content_url',
            'content_type', 'order', 'completed'
        )

    def get_completed(self, lesson):
        request = self.context.get('request')
        if not request or request.user.is_anonymous:
            return False
        return LessonProgress.objects.filter(
            user=request.user,
            lesson=lesson,
            completed=True
        ).exists()

# ---------- Module ----------
class ModuleSerializer(serializers.ModelSerializer):
    lessons = LessonSerializer(many=True, read_only=True)
    quiz = QuizSerializer(read_only=True)

    class Meta:
        model = Module
        fields = ('id', 'title', 'order', 'lessons', 'quiz')

# ---------- Course ----------
class CourseSerializer(serializers.ModelSerializer):
    modules = ModuleSerializer(many=True, read_only=True)
    is_enrolled = serializers.SerializerMethodField()
    progress_percent = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = (
            'id', 'title', 'description', 'instructor',
            'duration_hours', 'level', 'rating',
            'image', 'preview_media_type', 'preview_media_url',
            'modules', 'created_at', 'is_enrolled', 'progress_percent'
        )

    def get_is_enrolled(self, course):
        request = self.context.get('request')
        if not request or request.user.is_anonymous:
            return False
        return Enrollment.objects.filter(
            user=request.user,
            course=course
        ).exists()

    def get_progress_percent(self, course):
        request = self.context.get('request')
        if not request or request.user.is_anonymous:
            return 0

        total = Lesson.objects.filter(
            module__course=course
        ).count()

        if total == 0:
            return 0

        completed = LessonProgress.objects.filter(
            user=request.user,
            lesson__module__course=course,
            completed=True
        ).count()

        return int((completed / total) * 100)

# ---------- Enrollment ----------
class CourseMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ['id', 'title', 'level', 'duration_hours', 'instructor']

class EnrollmentSerializer(serializers.ModelSerializer):
    course = CourseMiniSerializer(read_only=True)
    course_id = serializers.PrimaryKeyRelatedField(
        source='course',
        queryset=Course.objects.all(),
        write_only=True
    )

    class Meta:
        model = Enrollment
        fields = ['id', 'course', 'course_id', 'enrolled_at']
