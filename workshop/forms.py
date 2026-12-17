"""
Django forms for GarageDesk.

Why the embedded fields are handled by hand
-------------------------------------------
Djongo 1.3.6 generates form fields for EmbeddedField/ArrayField that return
model *instances*, while the same fields only save plain *dicts*. Left as-is
this raises "Value ... must be an instance of <class 'dict'>" when saving in
the admin or in a ModelForm. So every ModelForm here excludes the embedded
fields and exposes ordinary form fields instead (area/block/road for the
address, a small line form for parts/labour). The ``save()`` methods turn
those values back into the dicts Djongo stores.
"""

import uuid
from datetime import datetime

from django import forms
from django.core.exceptions import ValidationError

from .models import Customer, Vehicle, JobCard, money


def new_line_id():
    """Short random id used to identify (and remove) an embedded line."""
    return uuid.uuid4().hex[:8]


class BootstrapMixin:
    """Adds Bootstrap 5 classes to every widget so templates stay simple."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault('class', 'form-select')
            else:
                widget.attrs.setdefault('class', 'form-control')

    def full_clean(self):
        super().full_clean()
        # Mark invalid fields so Bootstrap shows them with a red border.
        for name in self.errors:
            if name in self.fields:
                widget = self.fields[name].widget
                widget.attrs['class'] = widget.attrs.get('class', '') + ' is-invalid'


# ---------------------------------------------------------------------------
# Embedded-data helpers (shared by the web forms and the admin)
# ---------------------------------------------------------------------------
def _require_number(row, key, cast, minimum, index, label):
    try:
        value = cast(row[key])
    except (KeyError, TypeError, ValueError):
        raise ValidationError(f'{label} line {index}: "{key}" must be a number.')
    if value < minimum:
        raise ValidationError(f'{label} line {index}: "{key}" must be at least {minimum}.')
    return value


def clean_part_lines(rows):
    """Validate a list of parts dicts and return complete, normalised dicts."""
    if rows in (None, ''):
        return []
    if not isinstance(rows, list):
        raise ValidationError('Parts must be a JSON list, e.g. [{"name": "Oil filter", "qty": 1, "unit_price": 3.5}].')
    cleaned = []
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValidationError(f'Parts line {i} must be an object.')
        name = str(row.get('name', '')).strip()
        if not name:
            raise ValidationError(f'Parts line {i}: "name" is required.')
        qty = _require_number(row, 'qty', int, 1, i, 'Parts')
        unit_price = _require_number(row, 'unit_price', float, 0, i, 'Parts')
        cleaned.append({
            'line_id': str(row.get('line_id') or new_line_id()),
            'name': name,
            'qty': qty,
            'unit_price': money(unit_price),
        })
    return cleaned


def clean_labour_lines(rows):
    """Validate a list of labour dicts and return complete, normalised dicts."""
    if rows in (None, ''):
        return []
    if not isinstance(rows, list):
        raise ValidationError('Labour must be a JSON list, e.g. [{"description": "Brake service", "hours": 1.5, "rate": 12}].')
    cleaned = []
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValidationError(f'Labour line {i} must be an object.')
        description = str(row.get('description', '')).strip()
        if not description:
            raise ValidationError(f'Labour line {i}: "description" is required.')
        hours = _require_number(row, 'hours', float, 0.1, i, 'Labour')
        rate = _require_number(row, 'rate', float, 0, i, 'Labour')
        cleaned.append({
            'line_id': str(row.get('line_id') or new_line_id()),
            'description': description,
            'hours': round(hours, 2),
            'rate': money(rate),
        })
    return cleaned


def _parse_dt(value, field):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        raise ValidationError(f'Invoice "{field}" must be a date-time like 2026-12-01T10:30:00.')


def clean_invoice(data):
    """Validate an invoice dict (admin JSON) and return a complete dict or None."""
    if data in (None, '', {}):
        return None
    if not isinstance(data, dict):
        raise ValidationError('Invoice must be a JSON object or null.')
    required = ['invoice_number', 'subtotal', 'vat_rate', 'vat_amount', 'total', 'issued_at']
    missing = [k for k in required if k not in data]
    if missing:
        raise ValidationError('Invoice is missing: ' + ', '.join(missing))
    try:
        subtotal = money(data['subtotal'])
        vat_rate = float(data['vat_rate'])
        vat_amount = money(data['vat_amount'])
        total = money(data['total'])
        parts_total = money(data.get('parts_total', 0))
        labour_total = money(data.get('labour_total', 0))
    except (TypeError, ValueError):
        raise ValidationError('Invoice amounts must be numbers.')
    if abs(money(subtotal + vat_amount) - total) > 0.001:
        raise ValidationError('Invoice total must equal subtotal + VAT amount.')
    paid = bool(data.get('paid', False))
    return {
        'invoice_number': str(data['invoice_number']),
        'parts_total': parts_total,
        'labour_total': labour_total,
        'subtotal': subtotal,
        'vat_rate': vat_rate,
        'vat_amount': vat_amount,
        'total': total,
        'paid': paid,
        'paid_at': _parse_dt(data.get('paid_at'), 'paid_at') if paid else None,
        'issued_at': _parse_dt(data['issued_at'], 'issued_at'),
    }


# ---------------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------------
class CustomerForm(BootstrapMixin, forms.ModelForm):
    # Fields of the EMBEDDED address document.
    area = forms.CharField(max_length=60, required=False, label='Area',
                           help_text='e.g. Riffa, Isa Town, Muharraq')
    block = forms.CharField(max_length=10, required=False, label='Block')
    road = forms.CharField(max_length=10, required=False, label='Road')

    class Meta:
        model = Customer
        fields = ['full_name', 'phone', 'email']
        labels = {'full_name': 'Full name'}
        widgets = {
            'phone': forms.TextInput(attrs={'placeholder': '3600 1234'}),
            'email': forms.EmailInput(attrs={'placeholder': 'name@example.com'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        address = (self.instance.address or {}) if self.instance and self.instance.pk else {}
        for key in ('area', 'block', 'road'):
            self.fields[key].initial = address.get(key, '')

    def clean_full_name(self):
        name = ' '.join(self.cleaned_data['full_name'].split())
        if len(name) < 3:
            raise ValidationError('Please enter the full name (at least 3 characters).')
        return name

    def clean_block(self):
        block = self.cleaned_data['block'].strip()
        if block and not block.isdigit():
            raise ValidationError('Block must be a number, e.g. 945.')
        return block

    def clean_road(self):
        road = self.cleaned_data['road'].strip()
        if road and not road.isdigit():
            raise ValidationError('Road must be a number, e.g. 4501.')
        return road

    def save(self, commit=True):
        customer = super().save(commit=False)
        # Build the complete embedded address document.
        customer.address = {
            'area': self.cleaned_data.get('area', '').strip(),
            'block': self.cleaned_data.get('block', ''),
            'road': self.cleaned_data.get('road', ''),
        }
        if commit:
            customer.save()
        return customer


# ---------------------------------------------------------------------------
# Vehicle
# ---------------------------------------------------------------------------
class VehicleForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ['customer', 'plate_number', 'make', 'model', 'year', 'mileage']
        labels = {'plate_number': 'Plate number', 'mileage': 'Mileage (km)'}

    def clean_plate_number(self):
        # Normalise so that "12345 " and "12345" are treated as the same plate.
        return ' '.join(self.cleaned_data['plate_number'].upper().split())

    def clean_year(self):
        year = self.cleaned_data['year']
        if year > datetime.now().year + 1:
            raise ValidationError('Year cannot be in the future.')
        return year


# ---------------------------------------------------------------------------
# Job card
# ---------------------------------------------------------------------------
class JobCardForm(BootstrapMixin, forms.ModelForm):
    """Open / edit a job card (header data only)."""

    class Meta:
        model = JobCard
        fields = ['vehicle', 'mechanic', 'reported_problem']
        labels = {'reported_problem': 'Reported problem'}
        widgets = {
            'reported_problem': forms.Textarea(attrs={'rows': 4,
                                                      'placeholder': 'What did the customer report?'}),
        }

    def clean_reported_problem(self):
        text = self.cleaned_data['reported_problem'].strip()
        if len(text) < 5:
            raise ValidationError('Please describe the problem (at least 5 characters).')
        return text


class StatusForm(forms.Form):
    """Change status, limited to the transitions allowed from the current one."""
    status = forms.ChoiceField(choices=[])

    def __init__(self, *args, job=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.job = job
        self.fields['status'].choices = [(s, s) for s in job.allowed_transitions]
        self.fields['status'].widget.attrs['class'] = 'form-select'

    def clean_status(self):
        new = self.cleaned_data['status']
        if new not in self.job.allowed_transitions:
            raise ValidationError(f'Cannot change status from "{self.job.status}" to "{new}".')
        if new == JobCard.COMPLETED and self.job.subtotal <= 0:
            raise ValidationError('Add at least one part or labour line before completing the job.')
        return new


class PartLineForm(BootstrapMixin, forms.Form):
    name = forms.CharField(max_length=120, label='Part name')
    qty = forms.IntegerField(min_value=1, max_value=999, initial=1, label='Qty')
    unit_price = forms.FloatField(min_value=0, label='Unit price (BHD)')

    def to_line(self):
        return clean_part_lines([self.cleaned_data])[0]


class LabourLineForm(BootstrapMixin, forms.Form):
    description = forms.CharField(max_length=160)
    hours = forms.FloatField(min_value=0.1, max_value=200, label='Hours')
    rate = forms.FloatField(min_value=0, label='Rate (BHD/h)', initial=12)

    def to_line(self):
        return clean_labour_lines([self.cleaned_data])[0]


class VehicleSearchForm(forms.Form):
    q = forms.CharField(max_length=20, required=False, label='Plate number',
                        widget=forms.TextInput(attrs={'class': 'form-control',
                                                      'placeholder': 'Search plate number…'}))
