from django.urls import path
from . import views

app_name = 'appointments'

urlpatterns = [
    path('', views.appointment_list, name='appointment_list'),
    path('calendar/', views.calendar_view, name='calendar_view'),
    path('calendar/<int:year>/<int:month>/<int:day>/', views.calendar_day_detail, name='calendar_day_detail'),
    path('create/', views.appointment_create, name='appointment_create'),
    path('<int:pk>/', views.appointment_detail, name='appointment_detail'),
    path('<int:pk>/update-status/', views.appointment_update_status, name='appointment_update_status'),
    path('<int:appointment_pk>/treatment/', views.treatment_session_create, name='treatment_session_create'),
    path('<int:appointment_pk>/treatment/update/', views.treatment_session_update, name='treatment_session_update'),
    path('<int:appointment_pk>/nutrition/', views.nutrition_consultation_create, name='nutrition_consultation_create'),
    path('<int:appointment_pk>/nutrition/update/', views.nutrition_consultation_update, name='nutrition_consultation_update'),
]
