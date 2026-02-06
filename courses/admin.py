# courses/admin.py
from django.contrib import admin
from .models import Course, Module, Lesson, Quiz, Question, Choice, Enrollment
@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('title','instructor','level','rating','created_at')

admin.site.register(Module)
admin.site.register(Lesson)
admin.site.register(Quiz)
admin.site.register(Question)
admin.site.register(Choice)
admin.site.register(Enrollment)
