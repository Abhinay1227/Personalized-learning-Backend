# courses/views.py
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticatedOrReadOnly, IsAuthenticated
from django.db.models import QuerySet
from .models import Course, Enrollment
from .serializers import CourseSerializer, EnrollmentSerializer

class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.order_by('-created_at')
    serializer_class = CourseSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self) -> QuerySet:
        qs = Enrollment.objects.select_related('course')
        # If read-only or not authenticated, don’t leak others' enrollments by default
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        # Allow admins/staff to see all with ?all=1
        if user.is_staff and self.request.query_params.get('all') in ('1', 'true', 'yes'):
            return qs
        # Default: only current user's enrollments
        return qs.filter(user=user)

    def create(self, request, *args, **kwargs):
        user = request.user if request.user.is_authenticated else None
        if user is None:
            return Response({'detail': 'Authentication required to enroll.'}, status=status.HTTP_401_UNAUTHORIZED)

        # Support both { "course": id } and { "course_id": id }
        course_id = request.data.get('course') or request.data.get('course_id')
        if not course_id:
            return Response({'detail': 'course (or course_id) field is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            course = Course.objects.get(id=course_id)
        except Course.DoesNotExist:
            return Response({'detail': 'Course not found.'}, status=status.HTTP_404_NOT_FOUND)

        enrollment, created = Enrollment.objects.get_or_create(user=user, course=course)
        serializer = self.get_serializer(enrollment)
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
