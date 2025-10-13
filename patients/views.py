import os
import barcode
from barcode.writer import ImageWriter
from io import BytesIO
from datetime import datetime, time
from django.conf import settings
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse, HttpResponse
from django.core.files.base import ContentFile
from .models import Patient, VitalSigns, Triage, Assessment, TriageAssessment
from .forms import PatientForm, VisitingPatientForm, VitalSignsForm, TriageForm, AssessmentForm, PhysiotherapyAssessmentForm, NutritionAssessmentForm, TriageAssessmentForm
from appointments.models import Appointment, Service
from medical_records.decorators import medical_staff_required
from clinic_settings.models import ClinicSettings
from django.utils.decorators import method_decorator
from django.views.generic import ListView, CreateView, UpdateView, DetailView
from django.urls import reverse_lazy

def generate_barcode_base64(patient_id):
    """Generate a barcode image and return as base64"""
    try:
        code128 = barcode.get_barcode_class('code128')
        barcode_instance = code128(patient_id, writer=ImageWriter())
        buffer = BytesIO()
        barcode_instance.write(buffer, {
            'write_text': False,
            'quiet_zone': 2,
            'module_height': 6,
            'module_width': 0.2,
        })
        import base64
        return base64.b64encode(buffer.getvalue()).decode('utf-8')
    except Exception as e:
        print(f"Error generating barcode: {e}")
        return None

@login_required
def dashboard(request):
    # Get active tab from URL or default to 'overview'
    active_tab = request.GET.get('tab', 'overview')
    
    # Dashboard statistics
    total_patients = Patient.objects.filter(is_active=True).count()
    
    # Filter patients based on user role and department
    if request.user.role == 'nutritionist':
        # Nutritionists only see patients assigned to nutrition department
        recent_patients = Patient.objects.filter(
            is_active=True,
            triages__assigned_department='nutrition'
        ).distinct().order_by('-registration_date')[:10]
        pending_triage = Triage.objects.filter(
            priority_level__in=['1', '2'],
            assigned_department='nutrition'
        ).order_by('-triage_date')[:5]
    elif request.user.role == 'doctor':
        # Doctors see patients assigned to physiotherapy and general medicine
        recent_patients = Patient.objects.filter(
            is_active=True,
            triages__assigned_department__in=['physiotherapy', 'general']
        ).distinct().order_by('-registration_date')[:10]
        pending_triage = Triage.objects.filter(
            priority_level__in=['1', '2'],
            assigned_department__in=['physiotherapy', 'general']
        ).order_by('-triage_date')[:5]
    else:
        # Admin, nurses, receptionists see all patients
        recent_patients = Patient.objects.filter(is_active=True).order_by('-registration_date')[:10]
        pending_triage = Triage.objects.filter(priority_level__in=['1', '2']).order_by('-triage_date')[:5]
    
    # Add barcode data to recent patients
    for patient in recent_patients:
        patient.barcode_data = generate_barcode_base64(patient.patient_id)
    
    context = {
        'total_patients': total_patients,
        'recent_patients': recent_patients,
        'pending_triage': pending_triage,
        'user_role': request.user.role,
        'active_tab': active_tab,
    }
    return render(request, 'dashboard/dashboard.html', context)

@login_required
def patient_list(request):
    patients = Patient.objects.filter(is_active=True)
    
    # Filter patients based on user role and department
    if request.user.role == 'nutritionist':
        # Nutritionists only see patients assigned to nutrition department
        patients = patients.filter(
            triages__assigned_department='nutrition'
        ).distinct()
    elif request.user.role == 'doctor':
        # Doctors see patients assigned to physiotherapy and general medicine
        patients = patients.filter(
            triages__assigned_department__in=['physiotherapy', 'general']
        ).distinct()
    # Admin, nurses, receptionists see all patients (no additional filtering)
    
    # Search functionality
    search_query = request.GET.get('search')
    if search_query:
        patients = patients.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(patient_id__icontains=search_query) |
            Q(phone__icontains=search_query)
        )
    
    # Pagination
    paginator = Paginator(patients, 20)  # Show 20 patients per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'user_role': request.user.role,
    }
    return render(request, 'patients/patient_list.html', context)

def generate_barcode(patient_id):
    """Generate a barcode image for the patient ID"""
    # Create a Code128 barcode
    code128 = barcode.get_barcode_class('code128')
    
    # Generate the barcode
    barcode_instance = code128(patient_id, writer=ImageWriter())
    
    # Create a BytesIO buffer to save the image
    buffer = BytesIO()
    
    # Write the barcode to the buffer
    barcode_instance.write(buffer, {
        'write_text': False,  # Don't write the text below the barcode
        'quiet_zone': 2,      # Add some padding around the barcode
        'module_height': 6,   # Height of the barcode
        'module_width': 0.2,  # Width of the thinnest bar
    })
    
    # Convert to base64 for embedding in HTML
    import base64
    barcode_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    return f'data:image/png;base64,{barcode_base64}'

@login_required
def patient_detail(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id, is_active=True)
    
    # Get vital signs (last 10 records)
    vital_signs = VitalSigns.objects.filter(patient=patient).select_related('recorded_by').order_by('-recorded_date')[:10]
    
    # Get recent appointments (last 5 upcoming or recent)
    try:
        from appointments.models import Appointment
        appointments = Appointment.objects.filter(patient=patient).select_related('provider', 'service')\
            .order_by('-appointment_date', '-appointment_time')[:5]
    except ImportError:
        appointments = []
    
    # Get recent documents (last 5)
    try:
        from medical_records.models import Document
        documents = Document.objects.filter(patient=patient).order_by('-uploaded_at')[:5]
    except ImportError:
        documents = []
    
    # Get triage records (last 5)
    triages = Triage.objects.filter(patient=patient)\
        .select_related('triaged_by').order_by('-triage_date')[:5]
    
    # Get assessments (last 5)
    assessments = Assessment.objects.filter(patient=patient)\
        .select_related('assessed_by').order_by('-assessment_date')[:5]
    
    # Get billing information (invoices)
    try:
        from billing.models import Invoice
        invoices = Invoice.objects.filter(patient=patient).order_by('-issue_date')[:5]
        # Get draft invoices separately for easy access
        draft_invoices = Invoice.objects.filter(patient=patient, status='draft').order_by('-created_at')
    except ImportError:
        invoices = []
        draft_invoices = []
    
    # Generate barcode for the patient
    barcode_data = generate_barcode(patient.patient_id)
    
    # Laboratory Results for this patient
    from laboratory.models import LabTestResult
    lab_results = LabTestResult.objects.filter(request__patient=patient).select_related('request__test').order_by('-date_reported')

    # Assessment Prescriptions for this patient (assuming prescriptions are stored in Assessment model's treatment_plan or a related model)
    # If you have a separate Prescription model, replace this logic accordingly
    assessment_prescriptions = []
    for assessment in assessments:
        if hasattr(assessment, 'treatment_plan') and assessment.treatment_plan:
            assessment_prescriptions.append({
                'date': assessment.assessment_date,
                'prescribed_by': assessment.assessed_by,
                'text': assessment.treatment_plan,
            })

    context = {
        'patient': patient,
        'vital_signs': vital_signs,
        'triages': triages,
        'assessments': assessments,
        'appointments': appointments,
        'documents': documents,
        'invoices': invoices,
        'draft_invoices': draft_invoices,
        'barcode_data': barcode_data,
        'active_tab': 'overview',
        'lab_results': lab_results,
        'assessment_prescriptions': assessment_prescriptions,
    }
    return render(request, 'patients/patient_detail_new.html', context)

@login_required
def patient_register(request):
    if request.method == 'POST':
        form = PatientForm(request.POST)
        if form.is_valid():
            patient = form.save(commit=False)
            patient.registered_by = request.user
            # Generate patient ID
            last_patient = Patient.objects.order_by('-id').first()
            if last_patient and '-' in last_patient.patient_id:
                try:
                    last_id = int(last_patient.patient_id.split('-')[1])
                    patient.patient_id = f"PT-{last_id + 1:06d}"
                except (ValueError, IndexError):
                    # If parsing fails, get the count and add 1
                    patient_count = Patient.objects.count()
                    patient.patient_id = f"PT-{patient_count + 1:06d}"
            else:
                patient.patient_id = "PT-000001"
            patient.save()
            messages.success(request, f'Patient {patient.get_full_name()} registered successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
    else:
        form = PatientForm()
    
    return render(request, 'patients/patient_register.html', {'form': form})

@login_required
def visiting_patient_register(request):
    if request.method == 'POST':
        form = VisitingPatientForm(request.POST)
        if form.is_valid():
            patient = form.save(commit=False)
            patient.registered_by = request.user
            patient.is_visiting_patient = True
            
            # Generate visiting patient ID with VP prefix
            last_visiting_patient = Patient.objects.filter(is_visiting_patient=True).order_by('-id').first()
            if last_visiting_patient and 'VP-' in last_visiting_patient.patient_id:
                try:
                    last_id = int(last_visiting_patient.patient_id.split('-')[1])
                    patient.patient_id = f"VP-{last_id + 1:06d}"
                except (ValueError, IndexError):
                    # If parsing fails, get the count and add 1
                    visiting_count = Patient.objects.filter(is_visiting_patient=True).count()
                    patient.patient_id = f"VP-{visiting_count + 1:06d}"
            else:
                patient.patient_id = "VP-000001"
            
            patient.save()
            messages.success(request, f'Visiting patient {patient.patient_id} registered successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
    else:
        form = VisitingPatientForm()
    
    return render(request, 'patients/visiting_patient_register.html', {'form': form})

@medical_staff_required
def record_vitals(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
    if request.method == 'POST':
        form = VitalSignsForm(request.POST)
        if form.is_valid():
            vital_signs = form.save(commit=False)
            vital_signs.patient = patient
            vital_signs.recorded_by = request.user
            vital_signs.save()
            messages.success(request, 'Vital signs recorded successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
    else:
        form = VitalSignsForm()
    
    context = {
        'form': form,
        'patient': patient,
    }
    return render(request, 'patients/record_vitals.html', context)

@medical_staff_required
def triage_patient(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
    if request.method == 'POST':
        form = TriageForm(request.POST)
        if form.is_valid():
            triage = form.save(commit=False)
            triage.patient = patient
            triage.triaged_by = request.user
            triage.save()
            messages.success(request, 'Patient triage completed successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
    else:
        form = TriageForm()
    
    # Get previous triage records for the template
    previous_triages = patient.triages.all()[:5]
    
    context = {
        'form': form,
        'patient': patient,
        'previous_triages': previous_triages,
    }
    return render(request, 'patients/triage.html', context)

@medical_staff_required
def assessment_create(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
    # Determine department from URL parameter or user role
    department = request.GET.get('department')
    if not department:
        # Default based on user role
        if request.user.role == 'doctor':
            department = 'physiotherapy'
        elif request.user.role == 'nutritionist':
            department = 'nutrition'
        else:
            department = 'general'
    
    # Select appropriate form based on department
    if department == 'physiotherapy':
        FormClass = PhysiotherapyAssessmentForm
        template_name = 'patients/physiotherapy_assessment.html'
    elif department == 'nutrition':
        FormClass = NutritionAssessmentForm
        template_name = 'patients/nutrition_assessment.html'
    else:
        FormClass = AssessmentForm
        template_name = 'patients/assessment.html'
    
    if request.method == 'POST':
        form = FormClass(request.POST)
        if form.is_valid():
            assessment = form.save(commit=False)
            assessment.patient = patient
            assessment.assessed_by = request.user
            assessment.department = department
            assessment.save()
            messages.success(request, f'{department.title()} assessment completed successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
        else:
            # Add error message for debugging
            messages.error(request, 'Please correct the errors below and try again.')
    else:
        form = FormClass()
        # Pre-populate department
        form.initial['department'] = department
        
        # Pre-populate related_triage if this is a first visit and there's a recent triage
        recent_triage = patient.triages.order_by('-triage_date').first()
        if recent_triage:
            form.initial['related_triage'] = recent_triage.id
            form.initial['chief_complaint'] = recent_triage.chief_complaint
            form.initial['assessment_type'] = 'first_visit'  # Set default assessment type
        else:
            form.initial['assessment_type'] = 'follow_up'  # Default for no triage
    
    # Get available triages for linking
    available_triages = patient.triages.order_by('-triage_date')[:10]
    
    # Get previous assessments for the template
    previous_assessments = patient.assessments.all()[:5]
    
    context = {
        'form': form,
        'patient': patient,
        'available_triages': available_triages,
        'previous_assessments': previous_assessments,
        'department': department,
    }
    return render(request, template_name, context)

@medical_staff_required
def physiotherapy_assessment(request, patient_id):
    """Dedicated physiotherapy assessment view"""
    # Simulate department parameter by modifying request
    request.GET = request.GET.copy()
    request.GET['department'] = 'physiotherapy'
    return assessment_create(request, patient_id)

@medical_staff_required
def nutrition_assessment(request, patient_id):
    """Dedicated nutrition assessment view"""
    # Simulate department parameter by modifying request
    request.GET = request.GET.copy()
    request.GET['department'] = 'nutrition'
    return assessment_create(request, patient_id)

# Legacy view - keep for backward compatibility
@medical_staff_required
def triage_assessment(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
    if request.method == 'POST':
        form = TriageAssessmentForm(request.POST)
        if form.is_valid():
            assessment = form.save(commit=False)
            assessment.patient = patient
            assessment.assessed_by = request.user
            assessment.save()
            messages.success(request, 'Triage assessment completed successfully!')
            return redirect('patients:patient_detail', patient_id=patient.patient_id)
    else:
        form = TriageAssessmentForm()
    
    # Get previous assessments for the template
    previous_assessments = patient.triage_assessments.all()[:5]
    
    context = {
        'form': form,
        'patient': patient,
        'previous_assessments': previous_assessments,
    }
    return render(request, 'patients/triage_assessment.html', context)

@login_required
def patient_details_print(request, patient_id):
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
    # Get clinic settings for header
    clinic_settings = ClinicSettings.get_settings()
    
    # Get recent vital signs and triage assessments
    vital_signs = patient.vital_signs.order_by('-recorded_date')[:5]
    triage_assessments = patient.triage_assessments.order_by('-assessment_date')[:3]
    
    context = {
        'patient': patient,
        'vital_signs': vital_signs,
        'triage_assessments': triage_assessments,
        'clinic_settings': clinic_settings,
    }
    return render(request, 'patients/patient_details_print.html', context)


class PatientUpdateView(UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = 'patients/patient_form.html'
    context_object_name = 'patient'
    
    def form_valid(self, form):
        response = super().form_valid(form)
        
        # Handle AJAX request
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'message': f'Patient {self.object.get_full_name()} updated successfully!',
                'redirect_url': self.get_success_url()
            })
        
        return response
    
    def form_invalid(self, form):
        # Handle AJAX request for errors
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'errors': form.errors
            })
        
        return super().form_invalid(form)
    
    def get_success_url(self):
        return reverse_lazy('patients:patient_detail', kwargs={'patient_id': self.object.patient_id})
    
    def get_queryset(self):
        return Patient.objects.all()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = f'Update {self.object.get_full_name()}\'s Profile'
        return context


@login_required
def patient_medical_records(request, patient_id):
    """View for displaying a patient's medical records."""
    patient = get_object_or_404(Patient, patient_id=patient_id)
    vital_signs = patient.vital_signs.order_by('-recorded_date').all()
    triages = patient.triages.order_by('-triage_date').all()
    assessments = patient.assessments.order_by('-assessment_date').all()
    # Keep legacy for backward compatibility
    triage_assessments = patient.triage_assessments.order_by('-assessment_date').all()
    
    context = {
        'patient': patient,
        'vital_signs': vital_signs,
        'triages': triages,
        'assessments': assessments,
        'triage_assessments': triage_assessments,  # Keep for backward compatibility
    }
    return render(request, 'patients/medical_records.html', context)


# AJAX-only assessment views
@medical_staff_required
def physiotherapy_assessment_ajax(request, patient_id):
    """AJAX-only physiotherapy assessment view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    patient = get_object_or_404(Patient, patient_id=patient_id, is_active=True)
    form = PhysiotherapyAssessmentForm(request.POST)
    
    if form.is_valid():
        assessment = form.save(commit=False)
        assessment.patient = patient
        assessment.assessed_by = request.user
        assessment.department = 'physiotherapy'
        assessment.save()
        
        # Handle follow-up appointment creation
        appointment_created = False
        follow_up_required = request.POST.get('follow_up_required') == 'on'
        follow_up_date = request.POST.get('follow_up_date')
        follow_up_notes = request.POST.get('follow_up_notes', '')
        
        if follow_up_required and follow_up_date:
            try:
                # Get or create a physiotherapy service
                service, created = Service.objects.get_or_create(
                    name='Physiotherapy Follow-up',
                    category='physiotherapy',
                    defaults={
                        'description': 'Follow-up physiotherapy session',
                        'duration_minutes': 60,
                        'base_price': 0.00
                    }
                )
                
                # Create the appointment
                appointment = Appointment.objects.create(
                    patient=patient,
                    service=service,
                    provider=request.user,
                    appointment_date=follow_up_date,
                    appointment_time=time(9, 0),  # Default to 9:00 AM
                    duration_minutes=service.duration_minutes,
                    status='scheduled',
                    notes=f"Follow-up from assessment: {follow_up_notes}" if follow_up_notes else "Follow-up appointment from physiotherapy assessment"
                )
                appointment_created = True
            except Exception as e:
                # Log the error but don't fail the assessment
                print(f"Error creating follow-up appointment: {e}")
        
        return JsonResponse({
            'success': True,
            'message': 'Physiotherapy assessment completed successfully!',
            'assessment_id': assessment.id,
            'appointment_created': appointment_created
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


@medical_staff_required
def nutrition_assessment_ajax(request, patient_id):
    """AJAX-only nutrition assessment view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    patient = get_object_or_404(Patient, patient_id=patient_id, is_active=True)
    form = NutritionAssessmentForm(request.POST)
    
    if form.is_valid():
        assessment = form.save(commit=False)
        assessment.patient = patient
        assessment.assessed_by = request.user
        assessment.department = 'nutrition'
        assessment.save()
        
        # Handle follow-up appointment creation
        appointment_created = False
        follow_up_required = request.POST.get('follow_up_required') == 'on'
        follow_up_date = request.POST.get('follow_up_date')
        follow_up_notes = request.POST.get('follow_up_notes', '')
        
        if follow_up_required and follow_up_date:
            try:
                # Get or create a nutrition service
                service, created = Service.objects.get_or_create(
                    name='Nutrition Follow-up',
                    category='nutrition',
                    defaults={
                        'description': 'Follow-up nutrition consultation',
                        'duration_minutes': 45,
                        'base_price': 0.00
                    }
                )
                
                # Create the appointment
                appointment = Appointment.objects.create(
                    patient=patient,
                    service=service,
                    provider=request.user,
                    appointment_date=follow_up_date,
                    appointment_time=time(9, 0),  # Default to 9:00 AM
                    duration_minutes=service.duration_minutes,
                    status='scheduled',
                    notes=f"Follow-up from assessment: {follow_up_notes}" if follow_up_notes else "Follow-up appointment from nutrition assessment"
                )
                appointment_created = True
            except Exception as e:
                # Log the error but don't fail the assessment
                print(f"Error creating follow-up appointment: {e}")
        
        return JsonResponse({
            'success': True,
            'message': 'Nutrition assessment completed successfully!',
            'assessment_id': assessment.id,
            'appointment_created': appointment_created
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


@medical_staff_required
def general_assessment_ajax(request, patient_id):
    """AJAX-only general assessment view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    patient = get_object_or_404(Patient, patient_id=patient_id, is_active=True)
    form = AssessmentForm(request.POST)
    
    if form.is_valid():
        assessment = form.save(commit=False)
        assessment.patient = patient
        assessment.assessed_by = request.user
        # Set department from form or default to general
        if not assessment.department:
            assessment.department = 'general'
        assessment.save()
        
        # Handle follow-up appointment creation
        appointment_created = False
        follow_up_required = request.POST.get('follow_up_required') == 'on'
        follow_up_date = request.POST.get('follow_up_date')
        follow_up_instructions = request.POST.get('follow_up_instructions', '')
        
        if follow_up_required and follow_up_date:
            try:
                # Get or create a general consultation service
                service, created = Service.objects.get_or_create(
                    name='General Follow-up Consultation',
                    category='consultation',
                    defaults={
                        'description': 'Follow-up general medical consultation',
                        'duration_minutes': 30,
                        'base_price': 0.00
                    }
                )
                
                # Create the appointment
                appointment = Appointment.objects.create(
                    patient=patient,
                    service=service,
                    provider=request.user,
                    appointment_date=follow_up_date,
                    appointment_time=time(9, 0),  # Default to 9:00 AM
                    duration_minutes=service.duration_minutes,
                    status='scheduled',
                    notes=f"Follow-up from assessment: {follow_up_instructions}" if follow_up_instructions else "Follow-up appointment from general assessment"
                )
                appointment_created = True
            except Exception as e:
                # Log the error but don't fail the assessment
                print(f"Error creating follow-up appointment: {e}")
        
        return JsonResponse({
            'success': True,
            'message': 'General assessment completed successfully!',
            'assessment_id': assessment.id,
            'appointment_created': appointment_created
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)
