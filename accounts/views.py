from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, update_session_auth_hash, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.urls import reverse_lazy
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Count, Q, Sum, F
from django.utils import timezone
from datetime import timedelta
from .models import User
from .permissions import get_user_apps, has_app_access

class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True
    
    def get_success_url(self):
        """After login, send users to the main dashboard."""
        return reverse_lazy('dashboard')

def custom_logout_view(request):
    """Custom logout view that handles both GET and POST requests"""
    logout(request)
    messages.success(request, 'You have been successfully logged out.')
    return redirect('accounts:login')

class CustomPasswordChangeView(PasswordChangeView):
    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('accounts:profile')
    
    def form_valid(self, form):
        messages.success(self.request, 'Your password has been changed successfully!')
        return super().form_valid(form)

@login_required
def dashboard(request):
    """Main dashboard showing overview of all clinic modules."""
    from patients.models import Patient, PatientGroup
    from appointments.models import Appointment
    from clinic_settings.models import ClinicSettings, EnabledModule
    
    user = request.user
    today = timezone.now().date()
    
    # Get enabled modules
    enabled_modules = list(EnabledModule.objects.filter(is_enabled=True).values_list('module_name', flat=True))
    
    # Get clinic settings
    try:
        clinic_settings = ClinicSettings.objects.first()
    except:
        clinic_settings = None
    
    # Statistics
    total_patients = Patient.objects.count()
    new_patients_today = Patient.objects.filter(registration_date=today).count()
    
    # Appointments
    appointments_today = Appointment.objects.filter(appointment_date=today)
    pending_appointments = appointments_today.filter(status='scheduled').count()
    completed_appointments = appointments_today.filter(status='completed').count()
    
    # Recent patients (last 5)
    recent_patients = Patient.objects.order_by('-registration_date')[:5]
    
    # Lab stats (if enabled)
    lab_pending = 0
    lab_completed_today = 0
    if 'laboratory' in enabled_modules:
        try:
            from laboratory.models import LabTestRequest
            lab_pending = LabTestRequest.objects.filter(status__in=['requested', 'sample_collected', 'in_progress']).count()
            lab_completed_today = LabTestRequest.objects.filter(status='completed', updated_at__date=today).count()
        except:
            pass
    
    # Billing stats (if enabled)
    revenue_today = 0
    pending_invoices = 0
    if 'billing' in enabled_modules:
        try:
            from billing.models import Invoice, Payment
            from django.db.models import Sum
            revenue_today = Payment.objects.filter(payment_date__date=today).aggregate(total=Sum('amount'))['total'] or 0
            pending_invoices = Invoice.objects.filter(status='pending').count()
        except:
            pass
    
    # Pharmacy stats (if enabled)
    low_stock_items = 0
    if 'pharmacy' in enabled_modules:
        try:
            from pharmacy.models import Medication
            low_stock_items = Medication.objects.filter(quantity_in_stock__lte=F('reorder_level')).count()
        except:
            pass
    
    # Get patient groups for registration modal
    patient_groups = PatientGroup.objects.all()

    # Data for existing modals (all_modals.html)
    all_services = []
    all_providers = []
    all_patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')
    if 'appointments' in enabled_modules:
        try:
            from appointments.models import Service
            from django.contrib.auth import get_user_model
            User = get_user_model()
            all_services = Service.objects.filter(is_active=True)
            all_providers = User.objects.filter(role__in=['doctor', 'nutritionist', 'physiotherapist'], is_active=True)
        except:
            pass
    
    context = {
        'user': user,
        'clinic_settings': clinic_settings,
        'enabled_modules': enabled_modules,
        'total_patients': total_patients,
        'new_patients_today': new_patients_today,
        'appointments_today': appointments_today,
        'pending_appointments': pending_appointments,
        'completed_appointments': completed_appointments,
        'recent_patients': recent_patients,
        'lab_pending': lab_pending,
        'lab_completed_today': lab_completed_today,
        'revenue_today': revenue_today,
        'pending_invoices': pending_invoices,
        'low_stock_items': low_stock_items,
        'active_tab': 'overview',
        'pending_triage': [],  # Placeholder for triage data
        'patient_groups': patient_groups,
        'all_patients': all_patients,
        'all_services': all_services,
        'services': all_services,
        'all_providers': all_providers,
        'modal_active_patients': all_patients,
    }
    
    return render(request, 'dashboard/main_dashboard.html', context)

@login_required
def profile(request):
    return render(request, 'accounts/profile.html', {'user': request.user})
