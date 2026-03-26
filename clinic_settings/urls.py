from django.urls import path
from . import views

app_name = 'clinic_settings'

urlpatterns = [
    path('', views.clinic_settings_view, name='settings'),
    path('theme/', views.theme_customization_view, name='theme_customization'),
    path('modules/', views.modules_management_view, name='modules'),
    path('modules/toggle/', views.toggle_module_ajax, name='toggle_module'),
    path('database/', views.database_management_view, name='database'),
    path('database/export/sqlite/', views.database_export_sqlite, name='db_export_sqlite'),
    path('database/export/json/', views.database_export_json, name='db_export_json'),
    path('database/import/sqlite/', views.database_import_sqlite, name='db_import_sqlite'),
    path('database/import/json/', views.database_import_json, name='db_import_json'),
]
