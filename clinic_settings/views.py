from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import Http404
from .models import ClinicSettings
from .forms import ClinicSettingsForm


def is_admin_or_superuser(user):
    """Check if user is admin or superuser"""
    return user.is_superuser or (hasattr(user, 'role') and user.role == 'admin')


@login_required
@user_passes_test(is_admin_or_superuser)
def clinic_settings_view(request):
    """View and edit clinic settings"""
    settings = ClinicSettings.get_settings()
    
    if request.method == 'POST':
        form = ClinicSettingsForm(request.POST, request.FILES, instance=settings)
        if form.is_valid():
            form.save()
            messages.success(request, 'Clinic settings updated successfully!')
            return redirect('clinic_settings:settings')
    else:
        form = ClinicSettingsForm(instance=settings)
    
    context = {
        'form': form,
        'settings': settings,
    }
    return render(request, 'clinic_settings/settings.html', context)
