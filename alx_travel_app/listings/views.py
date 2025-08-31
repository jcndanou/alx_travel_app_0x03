import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from datetime import datetime
from .models import Payment, Booking
from rest_framework import viewsets
from .models import Listing, Booking
from .serializers import ListingSerializer, BookingSerializer
from .tasks import send_booking_confirmation_email, send_booking_notification_html
from rest_framework import viewsets, status
from rest_framework.response import Response


class ListingViewSet(viewsets.ModelViewSet):
    """
    Un ViewSet pour la visualisation et l'édition des annonces.
    """
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer

class BookingViewSet(viewsets.ModelViewSet):
    """
    Un ViewSet pour la visualisation et l'édition des réservations.
    """
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer


@csrf_exempt
def initiate_payment(request, booking_id):
    try:
        booking = Booking.objects.get(id=booking_id)

        # Préparer les données pour Chapa
        payload = {
            "amount": str(booking.total_price),
            "currency": "ETB",  # ou la devise appropriée
            "email": booking.user.email,
            "first_name": booking.user.first_name,
            "last_name": booking.user.last_name,
            "phone_number": booking.user.phone,  # si disponible
            "tx_ref": f"booking_{booking_id}_{datetime.now().timestamp()}",
            "callback_url": f"https://yourdomain.com/payment/verify/",
            "return_url": f"https://yourdomain.com/booking/{booking_id}/status/",
        }

        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
            "Content-Type": "application/json"
        }

        # Faire l'appel API à Chapa
        response = requests.post(
            f"{settings.CHAPA_BASE_URL}/v1/transaction/initialize",
            json=payload,
            headers=headers
        )

        if response.status_code == 200:
            data = response.json()
            # Créer l'enregistrement de paiement
            payment = Payment.objects.create(
                booking=booking,
                amount=booking.total_price,
                chapa_reference=data['data']['reference'],
                status='pending'
            )
            return JsonResponse({
                'success': True,
                'payment_url': data['data']['checkout_url']
            })
        else:
            return JsonResponse({
                'success': False,
                'error': 'Échec de l\'initiation du paiement'
            }, status=400)

    except Booking.DoesNotExist:
        return JsonResponse({'error': 'Réservation non trouvée'}, status=404)


@csrf_exempt
def verify_payment(request):
    transaction_id = request.GET.get('transaction_id')

    headers = {
        "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}"
    }

    response = requests.get(
        f"{settings.CHAPA_BASE_URL}/v1/transaction/verify/{transaction_id}",
        headers=headers
    )

    if response.status_code == 200:
        data = response.json()
        try:
            payment = Payment.objects.get(chapa_reference=transaction_id)
            if data['data']['status'] == 'success':
                payment.status = 'completed'
                payment.transaction_id = data['data']['id']
                payment.save()

                # Marquer la réservation comme confirmée
                booking = payment.booking
                booking.status = 'confirmed'
                booking.save()

                # Envoyer email de confirmation (avec Celery)
                #send_booking_confirmation.delay(booking.id)

                return JsonResponse({'status': 'success'})
            else:
                payment.status = 'failed'
                payment.save()
                return JsonResponse({'status': 'failed'})

        except Payment.DoesNotExist:
            return JsonResponse({'error': 'Paiement non trouvé'}, status=404)

    return JsonResponse({'error': 'Échec de la vérification'}, status=400)


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Sauvegarder la réservation
        booking = serializer.save()

        # Déclencher la tâche d'email en arrière-plan
        try:
            # Préparer les données pour l'email
            recipient_email = booking.customer.email
            subject = f"Confirmation de réservation #{booking.id}"
            message = f"""
            Bonjour {booking.customer.first_name},

            Votre réservation a été confirmée.

            Détails de la réservation:
            - ID: #{booking.id}
            - Date: {booking.check_in_date} au {booking.check_out_date}
            - Logement: {booking.listing.title}
            - Prix total: {booking.total_price} €

            Merci pour votre confiance !
            """

            # Appeler la tâche Celery
            send_booking_confirmation_email.delay(
                recipient_email=recipient_email,
                subject=subject,
                message=message,
                booking_id=booking.id
            )

            # Alternative avec template HTML
            context = {
                'customer_name': booking.customer.first_name,
                'booking_id': booking.id,
                'check_in_date': booking.check_in_date,
                'check_out_date': booking.check_out_date,
                'listing_title': booking.listing.title,
                'total_price': booking.total_price,
            }

            send_booking_notification_html.delay(
                recipient_email=recipient_email,
                subject=subject,
                template_name='emails/booking_confirmation.html',
                context=context
            )

        except Exception as e:
            # Logger l'erreur mais ne pas faire échouer la création de la réservation
            print(f"Erreur lors de l'envoi de l'email: {str(e)}")

        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)