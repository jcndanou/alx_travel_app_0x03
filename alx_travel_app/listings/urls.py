from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ListingViewSet, BookingViewSet

# Créez un routeur et enregistrez nos ViewSets avec lui
router = DefaultRouter()
router.register(r'listings', ListingViewSet)
router.register(r'bookings', BookingViewSet)

# Les URLs de l'API sont maintenant générées automatiquement par le routeur
urlpatterns = [
    path('', include(router.urls)),
]