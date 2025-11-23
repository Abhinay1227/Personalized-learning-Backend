# views.py
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from rest_framework.permissions import AllowAny

@api_view(['GET'])
@authentication_classes([])  # disables authentication check; use only if public
@permission_classes([AllowAny])
def students_count_api(request):
    User = get_user_model()
    students_count = User.objects.count()  # Adjust this for actual student filtering
    return Response({'students': students_count})
