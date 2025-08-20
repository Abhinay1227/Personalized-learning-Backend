from django.urls import path
from . import views

urlpatterns = [
    # user endpoints
    path('signup-api/', views.signup_api),
    path('login-api/', views.login_api),
    path('check-session/', views.check_session),

    # admin endpoints (prefixed under accounts/)
    path('admin/login-api/', views.admin_login_api),
    path('admin/check-session/', views.admin_check_session),
    path('admin/logout-api/', views.admin_logout_api),
    path("admin/login-api/", views.admin_login_api, name="admin_login_api"),
]
