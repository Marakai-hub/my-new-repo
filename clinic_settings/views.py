from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import Http404, JsonResponse, FileResponse, HttpResponse
from django.conf import settings as django_settings
from .models import ClinicSettings, EnabledModule
from .forms import ClinicSettingsForm, ThemeCustomizationForm
import os
import shutil
import sqlite3
import datetime
import tempfile
import subprocess
import sys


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


@login_required
@user_passes_test(is_admin_or_superuser)
def modules_management_view(request):
    """View for managing enabled/disabled modules"""
    # Initialize modules if they don't exist
    EnabledModule.initialize_modules()
    
    if request.method == 'POST':
        # Get all module checkboxes from form
        for module in EnabledModule.objects.all():
            is_enabled = request.POST.get(f'module_{module.module_name}') == 'on'
            if module.is_enabled != is_enabled:
                module.is_enabled = is_enabled
                module.save()
        
        messages.success(request, 'Module settings updated successfully!')
        return redirect('clinic_settings:modules')
    
    modules = EnabledModule.objects.all().order_by('order')
    
    context = {
        'modules': modules,
    }
    return render(request, 'clinic_settings/modules.html', context)


@login_required
@user_passes_test(is_admin_or_superuser)
def toggle_module_ajax(request):
    """AJAX endpoint to toggle a module on/off"""
    if request.method == 'POST':
        module_name = request.POST.get('module_name')
        is_enabled = request.POST.get('is_enabled') == 'true'
        
        try:
            module = EnabledModule.objects.get(module_name=module_name)
            module.is_enabled = is_enabled
            module.save()
            return JsonResponse({'success': True, 'is_enabled': module.is_enabled})
        except EnabledModule.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Module not found'}, status=404)
    
    return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)


@login_required
@user_passes_test(is_admin_or_superuser)
def database_management_view(request):
    """Landing page for database export / import actions."""
    db_path = django_settings.DATABASES['default']['NAME']
    db_size_bytes = os.path.getsize(db_path) if os.path.exists(db_path) else 0
    db_size_kb = round(db_size_bytes / 1024, 1)
    context = {
        'db_size_kb': db_size_kb,
        'db_path': str(db_path),
    }
    return render(request, 'clinic_settings/database_management.html', context)


@login_required
@user_passes_test(is_admin_or_superuser)
def database_export_sqlite(request):
    """Stream a hot-backup of the SQLite database file."""
    db_path = str(django_settings.DATABASES['default']['NAME'])
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'clinic_db_backup_{timestamp}.sqlite3'

    tmp = tempfile.NamedTemporaryFile(suffix='.sqlite3', delete=False)
    tmp.close()
    try:
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(tmp.name)
        src.backup(dst)
        dst.close()
        src.close()

        response = FileResponse(
            open(tmp.name, 'rb'),
            content_type='application/octet-stream',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Content-Length'] = os.path.getsize(tmp.name)
        return response
    except Exception as exc:
        os.unlink(tmp.name)
        messages.error(request, f'Export failed: {exc}')
        return redirect('clinic_settings:database')


@login_required
@user_passes_test(is_admin_or_superuser)
def database_export_json(request):
    """Export all data as a Django JSON fixture."""
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'clinic_data_{timestamp}.json'

    try:
        result = subprocess.run(
            [sys.executable, 'manage.py', 'dumpdata',
             '--natural-foreign', '--natural-primary',
             '--exclude', 'contenttypes',
             '--exclude', 'auth.permission',
             '--exclude', 'sessions.session',
             '--indent', '2'],
            capture_output=True, text=True,
            cwd=str(django_settings.BASE_DIR),
        )
        if result.returncode != 0:
            messages.error(request, f'JSON export failed: {result.stderr[:300]}')
            return redirect('clinic_settings:database')

        response = HttpResponse(result.stdout, content_type='application/json')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
    except Exception as exc:
        messages.error(request, f'JSON export failed: {exc}')
        return redirect('clinic_settings:database')


@login_required
@user_passes_test(is_admin_or_superuser)
def database_import_sqlite(request):
    """Replace the current database with an uploaded SQLite file."""
    if request.method != 'POST':
        return redirect('clinic_settings:database')

    uploaded = request.FILES.get('db_file')
    if not uploaded:
        messages.error(request, 'No file was uploaded.')
        return redirect('clinic_settings:database')

    if not uploaded.name.endswith('.sqlite3'):
        messages.error(request, 'Only .sqlite3 files are accepted for this import type.')
        return redirect('clinic_settings:database')

    db_path = str(django_settings.DATABASES['default']['NAME'])
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_path = db_path + f'.backup_{timestamp}'

    try:
        # Write uploaded file to a temp location first and validate it
        tmp = tempfile.NamedTemporaryFile(suffix='.sqlite3', delete=False)
        for chunk in uploaded.chunks():
            tmp.write(chunk)
        tmp.close()

        # Validate: try to open as SQLite and read schema
        test_conn = sqlite3.connect(tmp.name)
        test_conn.execute('SELECT name FROM sqlite_master WHERE type="table"').fetchall()
        test_conn.close()

        # Back up current DB then replace
        shutil.copy2(db_path, backup_path)
        shutil.move(tmp.name, db_path)

        messages.success(
            request,
            f'Database restored successfully. Previous database backed up as {os.path.basename(backup_path)}.'
        )
    except sqlite3.DatabaseError:
        os.unlink(tmp.name)
        messages.error(request, 'The uploaded file is not a valid SQLite database.')
    except Exception as exc:
        messages.error(request, f'Import failed: {exc}')

    return redirect('clinic_settings:database')


@login_required
@user_passes_test(is_admin_or_superuser)
def database_import_json(request):
    """Load a Django JSON fixture into the database."""
    if request.method != 'POST':
        return redirect('clinic_settings:database')

    uploaded = request.FILES.get('json_file')
    if not uploaded:
        messages.error(request, 'No file was uploaded.')
        return redirect('clinic_settings:database')

    if not uploaded.name.endswith('.json'):
        messages.error(request, 'Only .json fixture files are accepted.')
        return redirect('clinic_settings:database')

    try:
        tmp = tempfile.NamedTemporaryFile(suffix='.json', delete=False, mode='wb')
        for chunk in uploaded.chunks():
            tmp.write(chunk)
        tmp.close()

        result = subprocess.run(
            [sys.executable, 'manage.py', 'loaddata', tmp.name],
            capture_output=True, text=True,
            cwd=str(django_settings.BASE_DIR),
        )
        os.unlink(tmp.name)

        if result.returncode != 0:
            messages.error(request, f'JSON import failed: {result.stderr[:400]}')
        else:
            messages.success(request, f'JSON fixture imported successfully. {result.stdout.strip()}')
    except Exception as exc:
        messages.error(request, f'JSON import failed: {exc}')

    return redirect('clinic_settings:database')


@login_required
@user_passes_test(is_admin_or_superuser)
def theme_customization_view(request):
    """View for customizing theme colors"""
    settings = ClinicSettings.get_settings()
    
    if request.method == 'POST':
        if 'reset_defaults' in request.POST:
            # Reset all colors to defaults
            default_colors = {
                # Primary Colors
                'primary_color': '#1B5E96',
                'primary_dark': '#154a7a',
                'primary_light': '#e6f1fa',
                # Success Colors
                'success_color': '#2E8B57',
                'success_dark': '#236b43',
                'success_light': '#e8f5f0',
                # Accent Colors
                'accent_color': '#00A86B',
                'accent_dark': '#008554',
                'accent_light': '#e6f9f3',
                # Warning Colors
                'warning_color': '#FF8C00',
                'warning_dark': '#e67e00',
                'warning_light': '#fff4e6',
                # Danger Colors
                'danger_color': '#dc2626',
                'danger_dark': '#b91c1c',
                'danger_light': '#fecaca',
                # Info Colors
                'info_color': '#0891b2',
                'info_dark': '#0e7490',
                'info_light': '#cffafe',
                # Secondary Colors
                'secondary_color': '#64748b',
                'secondary_dark': '#475569',
                'secondary_light': '#f1f5f9',
                # Base Colors
                'dark_color': '#1e293b',
                'light_color': '#f8fafc',
                'border_color': '#e2e8f0',
                # Text Colors
                'text_primary': '#1e293b',
                'text_secondary': '#64748b',
                'text_muted': '#94a3b8',
                # Background Colors
                'bg_primary': '#ffffff',
                'bg_secondary': '#f8fafc',
                'bg_tertiary': '#f1f5f9',
                # Chart Colors
                'chart_color_1': '#1B5E96',
                'chart_color_2': '#2E8B57',
                'chart_color_3': '#00A86B',
                'chart_color_4': '#FF8C00',
                'chart_color_5': '#0891b2',
                'chart_color_6': '#dc2626',
            }
            
            for field, value in default_colors.items():
                setattr(settings, field, value)
            settings.save()
            messages.success(request, 'Theme colors have been reset to default values!')
            return redirect('clinic_settings:theme_customization')
        else:
            form = ThemeCustomizationForm(request.POST, instance=settings)
            if form.is_valid():
                form.save()
                messages.success(request, 'Theme colors updated successfully!')
                return redirect('clinic_settings:theme_customization')
    else:
        form = ThemeCustomizationForm(instance=settings)
    
    context = {
        'form': form,
        'settings': settings,
    }
    return render(request, 'clinic_settings/theme_customization.html', context)
