"""
Views (the "V" in Django's Model-View-Template pattern).

Each view reads/writes models (MongoDB documents through Djongo), then renders
a template from templates/workshop/. Every page extends templates/base.html.
Feedback is given with Django's messages framework (shown as Bootstrap alerts).
"""

from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import (CustomerForm, JobCardForm, LabourLineForm, PartLineForm,
                    StatusForm, VehicleForm, VehicleSearchForm)
from .models import Customer, JobCard, Vehicle

PAGE_SIZE = 15


def _page(request, queryset):
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))


# ===========================================================================
# Dashboard
# ===========================================================================
def dashboard(request):
    # One count per status for the Bootstrap cards.
    status_cards = []
    for value, label in JobCard.STATUS_CHOICES:
        status_cards.append({
            'status': value,
            'colour': JobCard.STATUS_COLOURS[value],
            'count': JobCard.objects.filter(status=value).count(),
        })

    # Native MongoDB queries on the embedded invoice document (dot notation).
    ready_to_close = JobCard.objects.mongo_count_documents(
        {'status': JobCard.COMPLETED, 'invoice': None})
    unpaid = list(JobCard.objects.mongo_aggregate([
        {'$match': {'invoice.paid': False}},
        {'$group': {'_id': None, 'count': {'$sum': 1}, 'amount': {'$sum': '$invoice.total'}}},
    ]))
    unpaid = unpaid[0] if unpaid else {'count': 0, 'amount': 0}

    recent_jobs = JobCard.objects.prefetch_related('vehicle', 'vehicle__customer')[:8]
    context = {
        'status_cards': status_cards,
        'total_jobs': sum(c['count'] for c in status_cards),
        'customer_count': Customer.objects.count(),
        'vehicle_count': Vehicle.objects.count(),
        'ready_to_close': ready_to_close,
        'unpaid_count': unpaid['count'],
        'unpaid_amount': unpaid['amount'],
        'recent_jobs': recent_jobs,
    }
    return render(request, 'workshop/dashboard.html', context)


# ===========================================================================
# Functionality 1: customers & vehicles
# ===========================================================================
def customer_list(request):
    q = request.GET.get('q', '').strip()
    customers = Customer.objects.all()
    if q:
        customers = customers.filter(Q(full_name__icontains=q) | Q(phone__icontains=q))
    return render(request, 'workshop/customer_list.html', {
        'page_obj': _page(request, customers), 'q': q,
    })


def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    vehicles = list(customer.vehicles.all())
    jobs = (JobCard.objects.filter(vehicle__in=[v.pk for v in vehicles])
            .prefetch_related('vehicle')[:10]) if vehicles else []
    return render(request, 'workshop/customer_detail.html', {
        'customer': customer, 'vehicles': vehicles, 'jobs': jobs,
    })


def customer_create(request):
    form = CustomerForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            customer = form.save()
            messages.success(request, f'Customer "{customer}" was added. You can now add a vehicle.')
            return redirect(customer)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/customer_form.html', {'form': form, 'title': 'Add customer'})


def customer_update(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, f'Customer "{customer}" was updated.')
            return redirect(customer)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/customer_form.html',
                  {'form': form, 'customer': customer, 'title': f'Edit {customer}'})


@require_POST
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    vehicle_ids = list(customer.vehicles.values_list('id', flat=True))
    if vehicle_ids and JobCard.objects.filter(vehicle__in=vehicle_ids, closed_at__isnull=False).exists():
        messages.error(request, f'"{customer}" has invoiced job cards and cannot be deleted '
                                f'(invoices must be kept for VAT records).')
        return redirect(customer)
    # Delete children first (explicit, so each step is a simple MongoDB delete).
    job_count = JobCard.objects.filter(vehicle__in=vehicle_ids).delete()[0] if vehicle_ids else 0
    Vehicle.objects.filter(id__in=vehicle_ids).delete()
    name = str(customer)
    customer.delete()
    messages.success(request, f'Customer "{name}" was deleted with {len(vehicle_ids)} vehicle(s) '
                              f'and {job_count} job card(s).')
    return redirect('workshop:customer_list')


def vehicle_list(request):
    """Search a vehicle by plate number (functionality 1)."""
    form = VehicleSearchForm(request.GET or None)
    q = ''
    vehicles = Vehicle.objects.prefetch_related('customer')
    if form.is_valid():
        q = ' '.join(form.cleaned_data['q'].upper().split())
    if q:
        exact = Vehicle.objects.filter(plate_number=q).first()
        if exact:
            messages.info(request, f'Plate {q} found.')
            return redirect(exact)
        vehicles = vehicles.filter(plate_number__icontains=q)
    return render(request, 'workshop/vehicle_list.html', {
        'form': form, 'q': q, 'page_obj': _page(request, vehicles),
    })


def vehicle_detail(request, pk):
    """Vehicle page with its full service history (all job cards)."""
    vehicle = get_object_or_404(Vehicle, pk=pk)
    history = list(vehicle.job_cards.all())
    lifetime = sum(j.invoice['total'] for j in history if j.invoice)
    return render(request, 'workshop/vehicle_detail.html', {
        'vehicle': vehicle, 'history': history, 'lifetime_total': lifetime,
    })


def vehicle_create(request):
    initial = {}
    customer_id = request.GET.get('customer')
    if customer_id and customer_id.isdigit():
        initial['customer'] = int(customer_id)
    form = VehicleForm(request.POST or None, initial=initial)
    if request.method == 'POST':
        if form.is_valid():
            vehicle = form.save()
            messages.success(request, f'Vehicle {vehicle.plate_number} was added for {vehicle.customer}.')
            return redirect(vehicle)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/vehicle_form.html', {'form': form, 'title': 'Add vehicle'})


def vehicle_update(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    form = VehicleForm(request.POST or None, instance=vehicle)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, f'Vehicle {vehicle.plate_number} was updated.')
            return redirect(vehicle)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/vehicle_form.html',
                  {'form': form, 'vehicle': vehicle, 'title': f'Edit {vehicle.plate_number}'})


@require_POST
def vehicle_delete(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    customer = vehicle.customer
    if vehicle.job_cards.filter(closed_at__isnull=False).exists():
        messages.error(request, f'{vehicle.plate_number} has invoiced job cards and cannot be deleted.')
        return redirect(vehicle)
    job_count = vehicle.job_cards.all().delete()[0]
    plate = vehicle.plate_number
    vehicle.delete()
    messages.success(request, f'Vehicle {plate} and {job_count} job card(s) were deleted.')
    return redirect(customer)


# ===========================================================================
# Functionality 2: job cards
# ===========================================================================
def job_list(request):
    status = request.GET.get('status', '')
    q = request.GET.get('q', '').strip()
    jobs = JobCard.objects.prefetch_related('vehicle', 'vehicle__customer')
    if status in dict(JobCard.STATUS_CHOICES):
        jobs = jobs.filter(status=status)
    if q:
        plate_ids = list(Vehicle.objects.filter(plate_number__icontains=q.upper())
                         .values_list('id', flat=True))
        cond = Q(job_number__icontains=q)
        if plate_ids:
            cond |= Q(vehicle__in=plate_ids)
        jobs = jobs.filter(cond)
    return render(request, 'workshop/job_list.html', {
        'page_obj': _page(request, jobs), 'status': status, 'q': q,
        'statuses': [s for s, _ in JobCard.STATUS_CHOICES],
    })


def job_create(request):
    initial = {}
    vehicle_id = request.GET.get('vehicle')
    if vehicle_id and vehicle_id.isdigit():
        initial['vehicle'] = int(vehicle_id)
    form = JobCardForm(request.POST or None, initial=initial)
    if request.method == 'POST':
        if form.is_valid():
            job = form.save()  # job_number is generated in JobCard.save()
            messages.success(request, f'Job card {job.job_number} was opened for {job.vehicle.plate_number}.')
            return redirect(job)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/job_form.html', {'form': form, 'title': 'Open job card'})


def job_detail(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    return render(request, 'workshop/job_detail.html', {
        'job': job,
        'part_form': PartLineForm(prefix='part'),
        'labour_form': LabourLineForm(prefix='labour'),
        'status_form': StatusForm(job=job) if job.allowed_transitions else None,
    })


def job_update(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_locked:
        messages.warning(request, f'{job.job_number} is {job.status} and can no longer be edited.')
        return redirect(job)
    form = JobCardForm(request.POST or None, instance=job)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, f'Job card {job.job_number} was updated.')
            return redirect(job)
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/job_form.html',
                  {'form': form, 'job': job, 'title': f'Edit {job.job_number}'})


@require_POST
def job_delete(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_closed:
        messages.error(request, f'{job.job_number} has an invoice and cannot be deleted.')
        return redirect(job)
    vehicle = job.vehicle
    number = job.job_number
    job.delete()
    messages.success(request, f'Job card {number} was deleted.')
    return redirect(vehicle)


def _render_job_with_errors(request, job, part_form=None, labour_form=None, status_form=None):
    messages.error(request, 'Please correct the errors below.')
    return render(request, 'workshop/job_detail.html', {
        'job': job,
        'part_form': part_form or PartLineForm(prefix='part'),
        'labour_form': labour_form or LabourLineForm(prefix='labour'),
        'status_form': status_form or (StatusForm(job=job) if job.allowed_transitions else None),
    })


def _push_line(job, array, line):
    """Atomically append a line to an embedded array with MongoDB $push.

    The filter includes the status, so the write is refused by MongoDB itself
    if the job became Completed/Cancelled in the meantime.
    """
    result = JobCard.objects.mongo_update_one(
        {'id': job.pk, 'status': {'$nin': [JobCard.COMPLETED, JobCard.CANCELLED]}},
        {'$push': {array: line}},
    )
    return result.modified_count == 1


@require_POST
def job_add_part(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_locked:
        messages.error(request, f'Parts cannot be added: {job.job_number} is {job.status}.')
        return redirect(job)
    form = PartLineForm(request.POST, prefix='part')
    if not form.is_valid():
        return _render_job_with_errors(request, job, part_form=form)
    line = form.to_line()
    if _push_line(job, 'parts', line):
        messages.success(request, f'Part "{line["name"]}" added.')
    else:
        messages.error(request, 'The part could not be added because the job is closed.')
    return redirect(job.get_absolute_url() + '#parts')


@require_POST
def job_add_labour(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_locked:
        messages.error(request, f'Labour cannot be added: {job.job_number} is {job.status}.')
        return redirect(job)
    form = LabourLineForm(request.POST, prefix='labour')
    if not form.is_valid():
        return _render_job_with_errors(request, job, labour_form=form)
    line = form.to_line()
    if _push_line(job, 'labour', line):
        messages.success(request, f'Labour "{line["description"]}" added.')
    else:
        messages.error(request, 'The labour line could not be added because the job is closed.')
    return redirect(job.get_absolute_url() + '#labour')


@require_POST
def job_remove_line(request, pk, array, line_id):
    if array not in ('parts', 'labour'):
        raise Http404
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_locked:
        messages.error(request, f'Lines cannot be removed: {job.job_number} is {job.status}.')
        return redirect(job)
    # $pull removes the matching element from the embedded array.
    result = JobCard.objects.mongo_update_one(
        {'id': job.pk, 'status': {'$nin': [JobCard.COMPLETED, JobCard.CANCELLED]}},
        {'$pull': {array: {'line_id': line_id}}},
    )
    if result.modified_count:
        messages.success(request, 'Line removed.')
    else:
        messages.warning(request, 'That line was not found (it may already have been removed).')
    return redirect(job.get_absolute_url() + '#' + array)


@require_POST
def job_change_status(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    form = StatusForm(request.POST, job=job)
    if not form.is_valid():
        return _render_job_with_errors(request, job, status_form=form)
    old = job.status
    job.status = form.cleaned_data['status']
    job.save()
    messages.success(request, f'{job.job_number}: status changed from {old} to {job.status}.')
    if job.status == JobCard.COMPLETED:
        messages.info(request, 'The job is completed. Close it to generate the invoice.')
    return redirect(job)


# ===========================================================================
# Functionality 3: invoicing & closure
# ===========================================================================
@require_POST
def job_close(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if job.is_closed:
        messages.warning(request, f'{job.job_number} is already closed.')
        return redirect(job)
    if job.status != JobCard.COMPLETED:
        messages.error(request, 'Only a Completed job card can be closed and invoiced.')
        return redirect(job)
    if job.subtotal <= 0:
        messages.error(request, 'The job has no chargeable lines, so no invoice can be generated.')
        return redirect(job)
    job.invoice = job.build_invoice()
    job.closed_at = job.invoice['issued_at']
    job.save()
    messages.success(request, f'{job.job_number} closed. Invoice {job.invoice["invoice_number"]} '
                              f'generated for BHD {job.invoice["total"]:.3f}.')
    return redirect('workshop:invoice_detail', pk=job.pk)


def invoice_list(request):
    paid = request.GET.get('paid', '')
    jobs = JobCard.objects.filter(closed_at__isnull=False).prefetch_related('vehicle', 'vehicle__customer')
    jobs = [j for j in jobs if j.invoice]
    if paid == 'yes':
        jobs = [j for j in jobs if j.invoice['paid']]
    elif paid == 'no':
        jobs = [j for j in jobs if not j.invoice['paid']]
    jobs.sort(key=lambda j: j.invoice['issued_at'], reverse=True)
    return render(request, 'workshop/invoice_list.html', {
        'page_obj': _page(request, jobs), 'paid': paid,
        'total_amount': sum(j.invoice['total'] for j in jobs),
    })


def invoice_detail(request, pk):
    """Printable invoice page."""
    job = get_object_or_404(JobCard, pk=pk)
    if not job.invoice:
        messages.warning(request, f'{job.job_number} has no invoice yet.')
        return redirect(job)
    return render(request, 'workshop/invoice_detail.html', {
        'job': job, 'invoice': job.invoice,
        'settings_workshop': {
            'name': settings.WORKSHOP_NAME, 'address': settings.WORKSHOP_ADDRESS,
            'phone': settings.WORKSHOP_PHONE, 'vat_no': settings.WORKSHOP_VAT_NO,
        },
    })


@require_POST
def invoice_toggle_paid(request, pk):
    job = get_object_or_404(JobCard, pk=pk)
    if not job.invoice:
        raise Http404('No invoice')
    invoice = dict(job.invoice)
    invoice['paid'] = not invoice['paid']
    invoice['paid_at'] = datetime.now() if invoice['paid'] else None
    job.invoice = invoice
    job.save()
    state = 'PAID' if invoice['paid'] else 'UNPAID'
    messages.success(request, f'Invoice {invoice["invoice_number"]} marked as {state}.')
    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('workshop:invoice_detail', pk=job.pk)
