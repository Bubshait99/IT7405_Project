"""
Django admin for GarageDesk.

Djongo's built-in admin widgets for EmbeddedField / ArrayField do not save
correctly in djongo 1.3.6 (they hand model instances to fields that expect
dicts, and render an ArrayField as a single embedded form). The admin forms
below replace them:

* Customer.address  -> three normal text fields (area, block, road)
* JobCard.parts / labour / invoice -> validated JSON text areas

Both are converted back to the dict/list-of-dicts structure Djongo stores.
"""

import json

from django import forms
from django.contrib import admin
from django.utils.html import format_html

from .forms import clean_part_lines, clean_labour_lines, clean_invoice
from .models import Customer, Vehicle, JobCard

def display(description, boolean=False):
    """Small stand-in for @admin.display, which only exists from Django 3.2."""
    def wrap(func):
        func.short_description = description
        if boolean:
            func.boolean = True
        return func
    return wrap


admin.site.site_header = 'GarageDesk administration'
admin.site.site_title = 'GarageDesk admin'
admin.site.index_title = 'Workshop data'


def _json_default(value):
    # datetimes inside the invoice -> ISO strings for the JSON text area
    return value.isoformat(timespec='seconds') if hasattr(value, 'isoformat') else str(value)


class PrettyJSONField(forms.JSONField):
    """JSON form field that shows indented JSON (with dates) in a textarea."""

    def prepare_value(self, value):
        if isinstance(value, forms.fields.InvalidJSONInput):
            return value
        return json.dumps(value, indent=2, default=_json_default, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------------
class CustomerAdminForm(forms.ModelForm):
    area = forms.CharField(max_length=60, required=False, help_text='Embedded address: area')
    block = forms.CharField(max_length=10, required=False, help_text='Embedded address: block')
    road = forms.CharField(max_length=10, required=False, help_text='Embedded address: road')

    class Meta:
        model = Customer
        exclude = ['address']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        address = self.instance.address or {}
        for key in ('area', 'block', 'road'):
            self.fields[key].initial = address.get(key, '')

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.address = {k: self.cleaned_data.get(k, '') or '' for k in ('area', 'block', 'road')}
        if commit:
            obj.save()
        return obj


class VehicleInline(admin.TabularInline):
    model = Vehicle
    extra = 0
    fields = ['plate_number', 'make', 'model', 'year', 'mileage']
    show_change_link = True


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    form = CustomerAdminForm
    list_display = ['full_name', 'phone', 'email', 'address_area', 'created_at']
    search_fields = ['full_name', 'phone', 'email']
    list_filter = ['created_at']
    fieldsets = [
        ('Customer', {'fields': ['full_name', 'phone', 'email', 'created_at']}),
        ('Address (embedded document)', {'fields': ['area', 'block', 'road']}),
    ]
    inlines = [VehicleInline]

    @display(description='Area')
    def address_area(self, obj):
        return (obj.address or {}).get('area', '')


# ---------------------------------------------------------------------------
# Vehicle
# ---------------------------------------------------------------------------
@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ['plate_number', 'make', 'model', 'year', 'mileage', 'owner']
    search_fields = ['plate_number', 'make', 'model']
    list_filter = ['make', 'year']

    @display(description='Customer')
    def owner(self, obj):
        # A method (not the FK name) avoids an automatic select_related JOIN.
        return obj.customer.full_name


# ---------------------------------------------------------------------------
# Job card
# ---------------------------------------------------------------------------
class JobCardAdminForm(forms.ModelForm):
    parts_json = PrettyJSONField(
        required=False, label='Parts (embedded array)',
        widget=forms.Textarea(attrs={'rows': 8, 'cols': 80, 'style': 'font-family:monospace'}),
        help_text='List of {"name", "qty", "unit_price"}. "line_id" is added automatically.')
    labour_json = PrettyJSONField(
        required=False, label='Labour (embedded array)',
        widget=forms.Textarea(attrs={'rows': 6, 'cols': 80, 'style': 'font-family:monospace'}),
        help_text='List of {"description", "hours", "rate"}.')
    invoice_json = PrettyJSONField(
        required=False, label='Invoice (embedded document)',
        widget=forms.Textarea(attrs={'rows': 12, 'cols': 80, 'style': 'font-family:monospace'}),
        help_text='null until the job is closed. Normally generated by the "Close job" button in the app.')

    class Meta:
        model = JobCard
        exclude = ['parts', 'labour', 'invoice']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['parts_json'].initial = self.instance.parts or []
        self.fields['labour_json'].initial = self.instance.labour or []
        self.fields['invoice_json'].initial = self.instance.invoice

    def clean_parts_json(self):
        return clean_part_lines(self.cleaned_data.get('parts_json'))

    def clean_labour_json(self):
        return clean_labour_lines(self.cleaned_data.get('labour_json'))

    def clean_invoice_json(self):
        return clean_invoice(self.cleaned_data.get('invoice_json'))

    def clean(self):
        cleaned = super().clean()
        invoice = cleaned.get('invoice_json')
        if invoice and cleaned.get('status') != JobCard.COMPLETED:
            self.add_error('invoice_json', 'Only a Completed job card can have an invoice.')
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.parts = self.cleaned_data['parts_json']
        obj.labour = self.cleaned_data['labour_json']
        obj.invoice = self.cleaned_data['invoice_json']
        if obj.invoice and not obj.closed_at:
            obj.closed_at = obj.invoice['issued_at']
        if commit:
            obj.save()
        return obj


@admin.register(JobCard)
class JobCardAdmin(admin.ModelAdmin):
    form = JobCardAdminForm
    list_display = ['job_number', 'plate', 'mechanic', 'status_badge', 'opened_at',
                    'line_count', 'invoice_total', 'paid']
    search_fields = ['job_number', 'mechanic', 'reported_problem']
    list_filter = ['status', 'mechanic', 'opened_at']
    readonly_fields = ['job_number']
    fieldsets = [
        ('Job', {'fields': ['job_number', 'vehicle', 'mechanic', 'reported_problem',
                            'status', 'opened_at', 'closed_at']}),
        ('Embedded data', {'fields': ['parts_json', 'labour_json', 'invoice_json']}),
    ]

    @display(description='Plate')
    def plate(self, obj):
        return obj.vehicle.plate_number

    @display(description='Status')
    def status_badge(self, obj):
        colours = {'primary': '#0d6efd', 'warning': '#ffc107', 'info': '#0dcaf0',
                   'success': '#198754', 'secondary': '#6c757d'}
        return format_html('<b style="color:{}">{}</b>', colours[obj.status_colour], obj.status)

    @display(description='Lines')
    def line_count(self, obj):
        return len(obj.parts or []) + len(obj.labour or [])

    @display(description='Invoice total (BHD)')
    def invoice_total(self, obj):
        return f"{obj.invoice['total']:.3f}" if obj.invoice else '-'

    @display(description='Paid', boolean=True)
    def paid(self, obj):
        return obj.invoice['paid'] if obj.invoice else None
