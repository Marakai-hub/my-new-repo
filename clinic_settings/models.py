from django.db import models
from django.core.exceptions import ValidationError


class ClinicSettings(models.Model):
    """
    Singleton model to store clinic-wide settings like logo and name.
    Only one instance should exist.
    """
    clinic_name = models.CharField(
        max_length=200,
        default="Alafia Point Wellness Clinic",
        help_text="The name of your clinic"
    )
    logo = models.ImageField(
        upload_to='clinic_logos/',
        blank=True,
        null=True,
        help_text="Upload your clinic logo (recommended size: 200x80px)"
    )
    address = models.TextField(
        blank=True,
        help_text="Clinic address"
    )
    phone = models.CharField(
        max_length=20,
        blank=True,
        help_text="Clinic phone number"
    )
    email = models.EmailField(
        blank=True,
        help_text="Clinic email address"
    )
    website = models.URLField(
        blank=True,
        help_text="Clinic website URL"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Clinic Settings"
        verbose_name_plural = "Clinic Settings"

    def save(self, *args, **kwargs):
        # Ensure only one instance exists (singleton pattern)
        if not self.pk and ClinicSettings.objects.exists():
            raise ValidationError('Only one ClinicSettings instance is allowed.')
        super().save(*args, **kwargs)

    @classmethod
    def get_settings(cls):
        """Get or create the clinic settings instance"""
        settings, created = cls.objects.get_or_create(pk=1)
        return settings

    def __str__(self):
        return f"Settings for {self.clinic_name}"
