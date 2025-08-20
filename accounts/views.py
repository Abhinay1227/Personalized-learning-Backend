from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.views.decorators.csrf import csrf_exempt
from functools import wraps
import json

# --------- helpers (reuse for user & admin) ----------
def login_required_json(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Not logged in'}, status=401)
        return view_func(request, *args, **kwargs)
    return wrapper

def admin_required_json(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Not logged in'}, status=401)
        if not (request.user.is_staff or request.user.is_superuser):
            return JsonResponse({'error': 'Admin only'}, status=403)
        return view_func(request, *args, **kwargs)
    return wrapper

# ----------------- USER endpoints (you already have) -----------------
@csrf_exempt
def signup_api(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        username = data.get('username')
        password = data.get('password')
        if User.objects.filter(username=username).exists():
            return JsonResponse({'error': 'Username already exists'}, status=400)
        User.objects.create_user(username=username, password=password)
        return JsonResponse({'message': 'User created successfully'})

@csrf_exempt
def login_api(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        username = data.get('username')
        password = data.get('password')
        user = authenticate(username=username, password=password)
        if user:
            login(request, user)
            return JsonResponse({'message': 'Login successful'})
        return JsonResponse({'error': 'Invalid credentials'}, status=400)

@login_required_json
def check_session(request):
    return JsonResponse({'message': 'User is logged in', 'username': request.user.username})


# ----------------- ADMIN endpoints (new) -----------------
@csrf_exempt
def admin_login_api(request):
    """Accepts {username, password}. Only logs in if user.is_staff or is_superuser."""
    if request.method == 'POST':
        data = json.loads(request.body)
        username = data.get('username')
        password = data.get('password')
        user = authenticate(username=username, password=password)
        if not user:
            return JsonResponse({'error': 'Invalid credentials'}, status=400)
        if not (user.is_staff or user.is_superuser):
            return JsonResponse({'error': 'Not an admin account'}, status=403)
        login(request, user)
        return JsonResponse({'message': 'Admin login successful'})

@admin_required_json
def admin_check_session(request):
    return JsonResponse({'message': 'Admin logged in', 'username': request.user.username})

@admin_required_json
def admin_logout_api(request):
    logout(request)
    return JsonResponse({'message': 'Admin logged out'})
