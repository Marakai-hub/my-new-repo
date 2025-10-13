from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.reports_dashboard, name='reports_dashboard'),
    path('patients/', views.patient_reports, name='patient_reports'),
    path('financial/', views.financial_reports, name='financial_reports'),
    path('appointments/', views.appointment_report, name='appointment_report'),
    path('export/', views.export_report, name='export_report'),
    path('audit/', views.audit_log, name='audit_log'),
    path('performance/', views.report_performance, name='report_performance'),
]
