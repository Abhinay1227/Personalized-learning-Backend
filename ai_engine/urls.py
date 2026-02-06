from django.urls import path
from .views import ai_insights_api, ai_recommendation_api

urlpatterns = [
    path("insights/", ai_insights_api, name="ai_insights"),
    path("recommend/", ai_recommendation_api, name="ai_recommend"),
]
