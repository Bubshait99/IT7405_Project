"""Models for GarageDesk, stored in MongoDB through Djongo.

Embedding vs referencing:
- Address, parts, labour and the invoice belong to a single parent, are always
  read with it and never queried alone, so they are embedded. Adding a part or
  closing a job is then one atomic write on one document.
- Vehicles and job cards have their own lifecycle, are searched on their own
  (e.g. by plate) and keep growing over the years, so they reference their
  parent by id instead of being nested inside it.

Djongo stores embedded values as plain dicts and needs every key present when
saving. Money uses FloatField rounded to 3 places (fils), because Djongo can't
read Decimal128 back from inside embedded documents.
"""

from datetime import datetime

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.urls import reverse
from djongo import models


def money(value):
    return round(float(value or 0), 3)


class Address(models.Model):
    area = models.CharField(max_length=60, blank=True, default='')
    block = models.CharField(max_length=10, blank=True, default='')
    road = models.CharField(max_length=10, blank=True, default='')

    class Meta:
        abstract = True


class PartLine(models.Model):
    line_id = models.CharField(max_length=12)        # stable id used to remove a line
    name = models.CharField(max_length=120)
    qty = models.IntegerField()
    unit_price = models.FloatField()

    class Meta:
        abstract = True


class LabourLine(models.Model):
    line_id = models.CharField(max_length=12)
    description = models.CharField(max_length=160)
    hours = models.FloatField()
    rate = models.FloatField()

    class Meta:
        abstract = True


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=20)
    parts_total = models.FloatField()
    labour_total = models.FloatField()
    subtotal = models.FloatField()
    vat_rate = models.FloatField()
    vat_amount = models.FloatField()
    total = models.FloatField()
    paid = models.BooleanField()
    paid_at = models.DateTimeField(null=True, blank=True)
    issued_at = models.DateTimeField()

    class Meta:
        abstract = True


bahrain_phone = RegexValidator(
    regex=r'^(\+973)?\s?\d{4}\s?\d{4}$',
    message='Enter a Bahrain phone number, e.g. 3600 1234 or +973 3600 1234.',
)


class Customer(models.Model):
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, validators=[bahrain_phone])
    email = models.EmailField(blank=True, default='')
    address = models.EmbeddedField(model_container=Address, null=True, blank=True)
    created_at = models.DateTimeField(default=datetime.now)

    objects = models.DjongoManager()

    class Meta:
        ordering = ['full_name']

    def __str__(self):
        return self.full_name

    def get_absolute_url(self):
        return reverse('workshop:customer_detail', args=[self.pk])

    @property
    def address_display(self):
        a = self.address or {}
        parts = []
        if a.get('road'):
            parts.append('Road ' + a['road'])
        if a.get('block'):
            parts.append('Block ' + a['block'])
        if a.get('area'):
            parts.append(a['area'])
        return ', '.join(parts)


plate_validator = RegexValidator(
    regex=r'^[A-Z0-9 -]{2,12}$',
    message='Plate numbers may only contain capital letters, digits, spaces and dashes.',
)


class Vehicle(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='vehicles')
    plate_number = models.CharField(max_length=12, unique=True, validators=[plate_validator])
    make = models.CharField(max_length=40)
    model = models.CharField(max_length=40)
    year = models.IntegerField(validators=[MinValueValidator(1950), MaxValueValidator(2100)])
    mileage = models.IntegerField(validators=[MinValueValidator(0)], help_text='Odometer in km')

    objects = models.DjongoManager()

    class Meta:
        ordering = ['plate_number']

    def __str__(self):
        return f'{self.plate_number} – {self.year} {self.make} {self.model}'

    def get_absolute_url(self):
        return reverse('workshop:vehicle_detail', args=[self.pk])


class JobCard(models.Model):
    OPEN = 'Open'
    IN_PROGRESS = 'In Progress'
    WAITING_PARTS = 'Waiting for Parts'
    COMPLETED = 'Completed'
    CANCELLED = 'Cancelled'
    STATUS_CHOICES = [
        (OPEN, OPEN),
        (IN_PROGRESS, IN_PROGRESS),
        (WAITING_PARTS, WAITING_PARTS),
        (COMPLETED, COMPLETED),
        (CANCELLED, CANCELLED),
    ]
    TRANSITIONS = {
        OPEN: [IN_PROGRESS, CANCELLED],
        IN_PROGRESS: [WAITING_PARTS, COMPLETED, CANCELLED],
        WAITING_PARTS: [IN_PROGRESS, COMPLETED, CANCELLED],
        COMPLETED: [],
        CANCELLED: [],
    }
    STATUS_COLOURS = {
        OPEN: 'primary',
        IN_PROGRESS: 'warning',
        WAITING_PARTS: 'info',
        COMPLETED: 'success',
        CANCELLED: 'secondary',
    }

    MECHANICS = [
        'Ali Abdullah', 'Yusuf Jassim', 'Jobi Mathew', 'Jose Santos', 'Smokey Nagata',
    ]
    MECHANIC_CHOICES = [(m, m) for m in MECHANICS]

    job_number = models.CharField(max_length=20, unique=True, editable=False)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='job_cards')
    mechanic = models.CharField(max_length=60, choices=MECHANIC_CHOICES)
    reported_problem = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=OPEN)
    opened_at = models.DateTimeField(default=datetime.now)
    closed_at = models.DateTimeField(null=True, blank=True)
    parts = models.ArrayField(model_container=PartLine, blank=True, default=list)
    labour = models.ArrayField(model_container=LabourLine, blank=True, default=list)
    # Stays null until the job is closed.
    invoice = models.EmbeddedField(model_container=Invoice, null=True, blank=True)

    objects = models.DjongoManager()

    class Meta:
        ordering = ['-opened_at']

    def __str__(self):
        return self.job_number or 'New job card'

    def get_absolute_url(self):
        return reverse('workshop:job_detail', args=[self.pk])

    @classmethod
    def next_job_number(cls, year=None):
        year = year or datetime.now().year
        prefix = f'JC-{year}-'
        last = (cls.objects.filter(job_number__startswith=prefix)
                .order_by('-job_number').values_list('job_number', flat=True).first())
        seq = int(last.rsplit('-', 1)[1]) + 1 if last else 1
        return f'{prefix}{seq:04d}'

    def save(self, *args, **kwargs):
        if not self.job_number:
            self.job_number = self.next_job_number(self.opened_at.year if self.opened_at else None)
        super().save(*args, **kwargs)

    @property
    def status_colour(self):
        return self.STATUS_COLOURS.get(self.status, 'secondary')

    @property
    def allowed_transitions(self):
        return self.TRANSITIONS.get(self.status, [])

    @property
    def is_locked(self):
        return self.status in (self.COMPLETED, self.CANCELLED)

    @property
    def is_closed(self):
        return self.invoice is not None

    @property
    def can_close(self):
        return self.status == self.COMPLETED and not self.is_closed and self.subtotal > 0

    @property
    def parts_total(self):
        return money(sum(p['qty'] * p['unit_price'] for p in (self.parts or [])))

    @property
    def labour_total(self):
        return money(sum(l['hours'] * l['rate'] for l in (self.labour or [])))

    @property
    def subtotal(self):
        return money(self.parts_total + self.labour_total)

    @property
    def parts_lines(self):
        return [dict(p, line_total=money(p['qty'] * p['unit_price'])) for p in (self.parts or [])]

    @property
    def labour_lines(self):
        return [dict(l, line_total=money(l['hours'] * l['rate'])) for l in (self.labour or [])]

    @classmethod
    def next_invoice_number(cls, year):
        # The ORM can't filter on a field inside an embedded document, so this
        # uses a raw Mongo query with dot notation.
        prefix = f'INV-{year}-'
        cursor = cls.objects.mongo_find(
            {'invoice.invoice_number': {'$regex': '^' + prefix}},
            {'invoice.invoice_number': 1, '_id': 0},
        )
        numbers = [d['invoice']['invoice_number'] for d in cursor]
        seq = max((int(n.rsplit('-', 1)[1]) for n in numbers), default=0) + 1
        return f'{prefix}{seq:04d}'

    def build_invoice(self, issued_at=None, paid=False):
        issued_at = issued_at or datetime.now()
        vat_rate = float(settings.VAT_RATE)
        subtotal = self.subtotal
        vat_amount = money(subtotal * vat_rate)
        return {
            'invoice_number': self.next_invoice_number(issued_at.year),
            'parts_total': self.parts_total,
            'labour_total': self.labour_total,
            'subtotal': subtotal,
            'vat_rate': vat_rate,
            'vat_amount': vat_amount,
            'total': money(subtotal + vat_amount),
            'paid': bool(paid),
            'paid_at': issued_at if paid else None,
            'issued_at': issued_at,
        }
