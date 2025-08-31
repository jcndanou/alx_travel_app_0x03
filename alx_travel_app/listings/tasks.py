from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.html import strip_tags
import logging

logger = logging.getLogger(__name__)


@shared_task
def send_booking_confirmation_email(recipient_email, subject, message, booking_id=None):
    """
    Tâche Celery pour envoyer un email de confirmation de réservation
    """
    try:
        # Envoyer l'email
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )

        logger.info(f"Email de confirmation envoyé à {recipient_email} pour la réservation {booking_id}")
        return f"Email envoyé avec succès à {recipient_email}"

    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de l'email à {recipient_email}: {str(e)}")
        raise e


@shared_task
def send_booking_notification_html(recipient_email, subject, template_name, context):
    """
    Tâche Celery pour envoyer un email HTML avec template
    """
    try:
        # Rendre le template HTML
        html_message = render_to_string(template_name, context)
        plain_message = strip_tags(html_message)

        # Envoyer l'email
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            html_message=html_message,
            fail_silently=False,
        )

        logger.info(f"Email HTML envoyé à {recipient_email}")
        return f"Email HTML envoyé avec succès à {recipient_email}"

    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de l'email HTML à {recipient_email}: {str(e)}")
        raise e