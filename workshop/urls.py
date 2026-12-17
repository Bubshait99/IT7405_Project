from django.urls import path

from . import views

app_name = 'workshop'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),

    # Functionality 1 – customers & vehicles
    path('customers/', views.customer_list, name='customer_list'),
    path('customers/new/', views.customer_create, name='customer_create'),
    path('customers/<int:pk>/', views.customer_detail, name='customer_detail'),
    path('customers/<int:pk>/edit/', views.customer_update, name='customer_update'),
    path('customers/<int:pk>/delete/', views.customer_delete, name='customer_delete'),

    path('vehicles/', views.vehicle_list, name='vehicle_list'),
    path('vehicles/new/', views.vehicle_create, name='vehicle_create'),
    path('vehicles/<int:pk>/', views.vehicle_detail, name='vehicle_detail'),
    path('vehicles/<int:pk>/edit/', views.vehicle_update, name='vehicle_update'),
    path('vehicles/<int:pk>/delete/', views.vehicle_delete, name='vehicle_delete'),

    # Functionality 2 – job cards
    path('jobs/', views.job_list, name='job_list'),
    path('jobs/new/', views.job_create, name='job_create'),
    path('jobs/<int:pk>/', views.job_detail, name='job_detail'),
    path('jobs/<int:pk>/edit/', views.job_update, name='job_update'),
    path('jobs/<int:pk>/delete/', views.job_delete, name='job_delete'),
    path('jobs/<int:pk>/parts/add/', views.job_add_part, name='job_add_part'),
    path('jobs/<int:pk>/labour/add/', views.job_add_labour, name='job_add_labour'),
    path('jobs/<int:pk>/<str:array>/<str:line_id>/remove/', views.job_remove_line, name='job_remove_line'),
    path('jobs/<int:pk>/status/', views.job_change_status, name='job_change_status'),

    # Functionality 3 – invoicing & closure
    path('jobs/<int:pk>/close/', views.job_close, name='job_close'),
    path('invoices/', views.invoice_list, name='invoice_list'),
    path('invoices/<int:pk>/', views.invoice_detail, name='invoice_detail'),
    path('invoices/<int:pk>/toggle-paid/', views.invoice_toggle_paid, name='invoice_toggle_paid'),
]
