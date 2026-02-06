# learning_platform/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/accounts/', include('accounts.urls')),
    path('api/analytics/', include('analytics.urls')),
    # This mounts both /api/courses/ and /api/enrollments/ from courses/urls.py
    path('api/', include('courses.urls')),
    path('api/ai/', include('ai_engine.urls')),
    path('api/ai/', include('ai_engine.urls')),

]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
