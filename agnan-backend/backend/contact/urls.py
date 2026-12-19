from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("contact/", views.submit_contact, name="submit-contact"),
]
