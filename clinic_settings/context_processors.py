from .models import ClinicSettings


def clinic_settings(request):
    """
    Context processor to make clinic settings available in all templates
    """
    try:
        settings = ClinicSettings.get_settings()
        return {
            'clinic_settings': settings
        }
    except Exception:
        # Return default values if settings don't exist yet
        return {
            'clinic_settings': {
                'clinic_name': 'Alafia Point Wellness Clinic',
                'logo': None,
            }
        }
