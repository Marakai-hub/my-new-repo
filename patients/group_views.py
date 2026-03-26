from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Q, Count
from accounts.permissions import admin_or_manager_required
from .models import Patient, PatientGroup
from billing.models import ServicePriceGroup, Invoice, GroupInvoice
from appointments.models import Service
from clinic_settings.models import ClinicSettings


@login_required
@admin_or_manager_required
def patient_group_list(request):
    """List all patient groups with patient counts"""
    groups = PatientGroup.objects.annotate(
        patient_count=Count('patients')
    ).order_by('-is_active', 'name')
    
    # Get all active patients for assignment modal
    all_patients = Patient.objects.filter(is_active=True).select_related('patient_group').order_by('first_name', 'last_name')
    
    context = {
        'groups': groups,
        'all_patients': all_patients,
        'group_categories': PatientGroup.CATEGORY_CHOICES,
    }
    return render(request, 'patients/patient_group_list.html', context)


@login_required
@admin_or_manager_required
def patient_group_create(request):
    """Create a new patient group via AJAX"""
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        is_active = request.POST.get('is_active') == 'on'
        category = request.POST.get('category', 'other')
        contact_name = request.POST.get('contact_name', '').strip()
        contact_email = request.POST.get('contact_email', '').strip()
        contact_phone = request.POST.get('contact_phone', '').strip()
        contact_address = request.POST.get('contact_address', '').strip()

        if not name:
            return JsonResponse({
                'success': False,
                'message': 'Group name is required.'
            }, status=400)

        if category not in dict(PatientGroup.CATEGORY_CHOICES):
            category = 'other'

        # Check if group with same name exists
        if PatientGroup.objects.filter(name__iexact=name).exists():
            return JsonResponse({
                'success': False,
                'message': f'A group with the name "{name}" already exists.'
            }, status=400)

        group = PatientGroup.objects.create(
            name=name,
            description=description,
            category=category,
            contact_name=contact_name,
            contact_email=contact_email,
            contact_phone=contact_phone,
            contact_address=contact_address,
            is_active=is_active
        )

        return JsonResponse({
            'success': True,
            'message': f'Patient group "{group.name}" created successfully!',
            'group': {
                'id': group.id,
                'name': group.name,
                'description': group.description,
                'is_active': group.is_active,
                'category': group.category,
                'contact_name': group.contact_name,
                'contact_email': group.contact_email,
                'contact_phone': group.contact_phone,
                'contact_address': group.contact_address,
            }
        })
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def patient_group_update(request, group_id):
    """Update an existing patient group via AJAX"""
    group = get_object_or_404(PatientGroup, pk=group_id)

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        is_active = request.POST.get('is_active') == 'on'
        category = request.POST.get('category', 'other')
        contact_name = request.POST.get('contact_name', '').strip()
        contact_email = request.POST.get('contact_email', '').strip()
        contact_phone = request.POST.get('contact_phone', '').strip()
        contact_address = request.POST.get('contact_address', '').strip()

        if not name:
            return JsonResponse({
                'success': False,
                'message': 'Group name is required.'
            }, status=400)

        if category not in dict(PatientGroup.CATEGORY_CHOICES):
            category = 'other'

        # Check if another group with same name exists
        if PatientGroup.objects.filter(name__iexact=name).exclude(pk=group_id).exists():
            return JsonResponse({
                'success': False,
                'message': f'A group with the name "{name}" already exists.'
            }, status=400)

        group.name = name
        group.description = description
        group.is_active = is_active
        group.category = category
        group.contact_name = contact_name
        group.contact_email = contact_email
        group.contact_phone = contact_phone
        group.contact_address = contact_address
        group.save()

        return JsonResponse({
            'success': True,
            'message': f'Patient group "{group.name}" updated successfully!',
            'group': {
                'id': group.id,
                'name': group.name,
                'description': group.description,
                'is_active': group.is_active,
                'category': group.category,
                'contact_name': group.contact_name,
                'contact_email': group.contact_email,
                'contact_phone': group.contact_phone,
                'contact_address': group.contact_address,
            }
        })
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def patient_group_delete(request, group_id):
    """Delete a patient group via AJAX"""
    group = get_object_or_404(PatientGroup, pk=group_id)
    
    if request.method == 'POST':
        # Check if group has patients
        patient_count = group.patients.count()
        if patient_count > 0:
            return JsonResponse({
                'success': False,
                'message': f'Cannot delete this group. It has {patient_count} patient(s) assigned. Please reassign or remove patients first.'
            }, status=400)
        
        group_name = group.name
        group.delete()
        
        return JsonResponse({
            'success': True,
            'message': f'Patient group "{group_name}" deleted successfully!'
        })
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def patient_group_get(request, group_id):
    """Get patient group details via AJAX"""
    group = get_object_or_404(PatientGroup, pk=group_id)

    return JsonResponse({
        'success': True,
        'group': {
            'id': group.id,
            'name': group.name,
            'description': group.description,
            'is_active': group.is_active,
            'category': group.category,
            'contact_name': group.contact_name,
            'contact_email': group.contact_email,
            'contact_phone': group.contact_phone,
            'contact_address': group.contact_address,
        }
    })


@login_required
@admin_or_manager_required
def service_price_group_list(request):
    """List all service price groups"""
    # Get all services with their group prices
    services = Service.objects.filter(is_active=True).prefetch_related('group_prices__patient_group').order_by('category', 'name')
    patient_groups = PatientGroup.objects.filter(is_active=True).order_by('name')
    
    # Search functionality
    search_query = request.GET.get('search', '')
    if search_query:
        services = services.filter(
            Q(name__icontains=search_query) |
            Q(category__icontains=search_query)
        )
    
    context = {
        'services': services,
        'patient_groups': patient_groups,
        'search_query': search_query,
    }
    return render(request, 'patients/service_price_group_list.html', context)


@login_required
@admin_or_manager_required
def service_price_group_set(request):
    """Set or update a service price for a specific group via AJAX"""
    if request.method == 'POST':
        service_id = request.POST.get('service_id')
        group_id = request.POST.get('group_id')
        price = request.POST.get('price')
        
        if not all([service_id, group_id, price]):
            return JsonResponse({
                'success': False,
                'message': 'Service, group, and price are required.'
            }, status=400)
        
        try:
            service = Service.objects.get(pk=service_id)
            group = PatientGroup.objects.get(pk=group_id)
            price = float(price)
            
            if price < 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Price cannot be negative.'
                }, status=400)
            
            # Create or update the price
            price_group, created = ServicePriceGroup.objects.update_or_create(
                service=service,
                patient_group=group,
                defaults={'price': price}
            )
            
            action = 'set' if created else 'updated'
            return JsonResponse({
                'success': True,
                'message': f'Price {action} successfully for {service.name} - {group.name}',
                'price_group': {
                    'id': price_group.id,
                    'service_id': service.id,
                    'group_id': group.id,
                    'price': float(price_group.price),
                }
            })
            
        except Service.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Service not found.'
            }, status=404)
        except PatientGroup.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Patient group not found.'
            }, status=404)
        except ValueError:
            return JsonResponse({
                'success': False,
                'message': 'Invalid price value.'
            }, status=400)
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def service_price_group_delete(request):
    """Delete a service price group via AJAX"""
    if request.method == 'POST':
        service_id = request.POST.get('service_id')
        group_id = request.POST.get('group_id')
        
        if not all([service_id, group_id]):
            return JsonResponse({
                'success': False,
                'message': 'Service and group are required.'
            }, status=400)
        
        try:
            price_group = ServicePriceGroup.objects.get(
                service_id=service_id,
                patient_group_id=group_id
            )
            service_name = price_group.service.name
            group_name = price_group.patient_group.name
            price_group.delete()
            
            return JsonResponse({
                'success': True,
                'message': f'Custom price removed for {service_name} - {group_name}. Default price will be used.'
            })
            
        except ServicePriceGroup.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Price group not found.'
            }, status=404)
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def assign_patient_to_group(request):
    """Assign or unassign a patient to/from a group via AJAX"""
    if request.method == 'POST':
        patient_id = request.POST.get('patient_id')
        group_id = request.POST.get('group_id')
        
        if not patient_id:
            return JsonResponse({
                'success': False,
                'message': 'Patient ID is required.'
            }, status=400)
        
        try:
            patient = Patient.objects.get(pk=patient_id)
            
            if group_id:
                # Assign to group
                group = PatientGroup.objects.get(pk=group_id)
                patient.patient_group = group
                patient.save()
                
                return JsonResponse({
                    'success': True,
                    'message': f'{patient.get_full_name()} assigned to {group.name} successfully!'
                })
            else:
                # Unassign from group
                patient.patient_group = None
                patient.save()
                
                return JsonResponse({
                    'success': True,
                    'message': f'{patient.get_full_name()} removed from group successfully!'
                })
                
        except Patient.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Patient not found.'
            }, status=404)
        except PatientGroup.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Patient group not found.'
            }, status=404)
    
    return JsonResponse({'success': False, 'message': 'Invalid request method.'}, status=405)


@login_required
@admin_or_manager_required
def group_patients_list(request, group_id):
    """Get list of patients in a specific group via AJAX"""
    group = get_object_or_404(PatientGroup, pk=group_id)
    
    patients = group.patients.filter(is_active=True).values(
        'id', 'first_name', 'last_name', 'patient_id', 'phone'
    )
    
    patients_list = []
    for patient in patients:
        patients_list.append({
            'id': patient['id'],
            'full_name': f"{patient['first_name']} {patient['last_name']}",
            'patient_id': patient['patient_id'],
            'phone': patient['phone'] or ''
        })
    
    return JsonResponse({
        'success': True,
        'patients': patients_list,
        'group': {
            'id': group.id,
            'name': group.name
        }
    })


@login_required
@admin_or_manager_required
def patient_group_detail(request, group_id):
    """Render a single patient group using the patient detail layout"""
    group = get_object_or_404(PatientGroup, pk=group_id)
    patients = group.patients.select_related('patient_group').order_by('first_name', 'last_name')
    clinic_settings = ClinicSettings.objects.first()

    total_patients = patients.count()
    active_patients = patients.filter(is_active=True).count()
    inactive_patients = total_patients - active_patients

    patient_groups = PatientGroup.objects.filter(is_active=True).order_by('name')

    # Get invoices for patients in this group
    invoices = Invoice.objects.filter(patient__in=patients).select_related('patient').order_by('-issue_date')

    # Get group invoices for this group
    group_invoices = GroupInvoice.objects.filter(patient_group=group).order_by('-issue_date')
    latest_group_invoice = group_invoices.first()

    group_contact = None
    if latest_group_invoice and (
        latest_group_invoice.billing_contact_name
        or latest_group_invoice.billing_contact_email
        or latest_group_invoice.billing_contact_phone
        or latest_group_invoice.billing_address
    ):
        group_contact = {
            'name': latest_group_invoice.billing_contact_name,
            'email': latest_group_invoice.billing_contact_email,
            'phone': latest_group_invoice.billing_contact_phone,
            'address': latest_group_invoice.billing_address,
        }
    elif clinic_settings:
        group_contact = {
            'name': clinic_settings.clinic_name,
            'email': getattr(clinic_settings, 'email', ''),
            'phone': getattr(clinic_settings, 'phone', ''),
            'address': getattr(clinic_settings, 'address', ''),
        }

    context = {
        'group': group,
        'patients': patients,
        'invoices': invoices,
        'group_invoices': group_invoices,
        'group_contact': group_contact,
        'total_patients': total_patients,
        'active_patients': active_patients,
        'inactive_patients': inactive_patients,
        'clinic_settings': clinic_settings,
        'patient_groups': patient_groups,
    }
    return render(request, 'patients/patient_group_detail.html', context)
