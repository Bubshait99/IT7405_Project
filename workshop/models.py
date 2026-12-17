"""
GarageDesk data model (MongoDB through Djongo).

Collections created in the MongoDB database ``garagedesk_db``:

    workshop_customer   -> one document per customer
    workshop_vehicle    -> one document per vehicle   (references a customer)
    workshop_jobcard    -> one document per job card  (references a vehicle)

Data-modelling decisions (embedding vs referencing)
---------------------------------------------------
* EMBED when the data belongs to exactly one parent, is always read together
  with that parent, and is never queried on its own:
    - Customer.address           (one-to-one, embedded document)
    - JobCard.parts / .labour    (one-to-many, embedded arrays)
    - JobCard.invoice            (one-to-one, embedded document)
  One read of the parent document gives everything needed to show it, and
  an update of a job card (add a part, close the job) is a single-document,
  atomic write in MongoDB.

* REFERENCE when the child has its own lifecycle, is queried on its own, or
  would grow without limit inside the parent:
    - Vehicle.customer  (one customer -> many vehicles)
    - JobCard.vehicle   (one vehicle  -> many job cards)
  Vehicles are searched by plate number on their own, and a vehicle collects
  job cards for years. Embedding them would duplicate data and push documents
  towards MongoDB's 16 MB document limit, so they reference their parent by id.

Implementation notes
--------------------
* Djongo stores EmbeddedField / ArrayField values as Python dicts (and lists
  of dicts); every key of the container model must be present when saving.
  The helper functions below always build complete dicts.
* Money values use FloatField (BSON double) rounded to 3 decimal places,
  because the Bahraini dinar has 1000 fils. Djongo maps DecimalField to
  Decimal128, which it cannot read back inside embedded documents.
"""

from datetime import datetime

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.urls import reverse
from djongo import models


def money(value):
    """Round a number to 3 decimal places (fils) for BHD amounts."""
    return round(float(value or 0), 3)


# ---------------------------------------------------------------------------
# Embedded (abstract) models: these never become collections of their own.
# ---------------------------------------------------------------------------
class Address(models.Model):
    """Bahrain-style address, EMBEDDED inside a customer (one-to-one).

    An address only makes sense for its customer and is always displayed with
    the customer, so it is stored inside the customer document.
    """
    area = models.CharField(max_length=60, blank=True, default='')
    block = models.CharField(max_length=10, blank=True, default='')
    road = models.CharField(max_length=10, blank=True, default='')

    class Meta:
        abstract = True


class PartLine(models.Model):
    """A spare-part line, EMBEDDED in a job card's ``parts`` array (one-to-many).

    Parts lines are only ever read/edited as part of their job card, and a
    job card has a small, bounded number of lines.
    """
    line_id = models.CharField(max_length=12)        # stable id used to remove a line
    name = models.CharField(max_length=120)
    qty = models.IntegerField()
    unit_price = models.FloatField()

    class Meta:
        abstract = True


class LabourLine(models.Model):
    """A labour line, EMBEDDED in a job card's ``labour`` array (one-to-many)."""
    line_id = models.CharField(max_length=12)
    description = models.CharField(max_length=160)
    hours = models.FloatField()
    rate = models.FloatField()

    class Meta:
        abstract = True


class Invoice(models.Model):
    """The invoice, EMBEDDED in its job card (one-to-one, nullable).

    An invoice is generated once, when a completed job is closed, and is
    never shared with another job, so embedding keeps job + invoice in one
    atomic document.
    """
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


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------
bahrain_phone = RegexValidator(
    regex=r'^(\+973)?\s?\d{4}\s?\d{4}$',
    message='Enter a Bahrain phone number, e.g. 3600 1234 or +973 3600 1234.',
)


class Customer(models.Model):
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, validators=[bahrain_phone])
    email = models.EmailField(blank=True, default='')
    # EMBEDDED document (one-to-one) – see Address above.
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
    # REFERENCE (one customer -> many vehicles). Stored as customer_id.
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
    # Allowed status changes (the workflow). Completed/Cancelled are final.
    TRANSITIONS = {
        OPEN: [IN_PROGRESS, CANCELLED],
        IN_PROGRESS: [WAITING_PARTS, COMPLETED, CANCELLED],
        WAITING_PARTS: [IN_PROGRESS, COMPLETED, CANCELLED],
        COMPLETED: [],
        CANCELLED: [],
    }
    # Bootstrap colour per status (used for badges and dashboard cards).
    STATUS_COLOURS = {
        OPEN: 'primary',
        IN_PROGRESS: 'warning',
        WAITING_PARTS: 'info',
        COMPLETED: 'success',
        CANCELLED: 'secondary',
    }

    MECHANICS = [
        'Ahmed Al-Khalifa', 'Hussain Mansoor', 'Ali Abdulla', 'Rajesh Kumar',
        'Mohammed Saleh', 'Jose Santos',
    ]
    MECHANIC_CHOICES = [(m, m) for m in MECHANICS]

    job_number = models.CharField(max_length=20, unique=True, editable=False)
    # REFERENCE (one vehicle -> many job cards). Stored as vehicle_id.
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='job_cards')
    mechanic = models.CharField(max_length=60, choices=MECHANIC_CHOICES)
    reported_problem = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=OPEN)
    opened_at = models.DateTimeField(default=datetime.now)
    closed_at = models.DateTimeField(null=True, blank=True)
    # EMBEDDED arrays (one-to-many) – see PartLine / LabourLine above.
    parts = models.ArrayField(model_container=PartLine, blank=True, default=list)
    labour = models.ArrayField(model_container=LabourLine, blank=True, default=list)
    # EMBEDDED document (one-to-one, null until the job is closed).
    invoice = models.EmbeddedField(model_container=Invoice, null=True, blank=True)

    objects = models.DjongoManager()

    class Meta:
        ordering = ['-opened_at']

    def __str__(self):
        return self.job_number or 'New job card'

    def get_absolute_url(self):
        return reverse('workshop:job_detail', args=[self.pk])

    # ----- numbering ------------------------------------------------------
    @classmethod
    def next_job_number(cls, year=None):
        """Return the next number in the form JC-<year>-0001."""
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

    # ----- workflow helpers -----------------------------------------------
    @property
    def status_colour(self):
        return self.STATUS_COLOURS.get(self.status, 'secondary')

    @property
    def allowed_transitions(self):
        return self.TRANSITIONS.get(self.status, [])

    @property
    def is_locked(self):
        """Parts/labour can no longer be changed once Completed or Cancelled."""
        return self.status in (self.COMPLETED, self.CANCELLED)

    @property
    def is_closed(self):
        return self.invoice is not None

    @property
    def can_close(self):
        return self.status == self.COMPLETED and not self.is_closed and self.subtotal > 0

    # ----- totals -----------------------------------------------------------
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
        """Parts with a computed line total (for templates)."""
        return [dict(p, line_total=money(p['qty'] * p['unit_price'])) for p in (self.parts or [])]

    @property
    def labour_lines(self):
        return [dict(l, line_total=money(l['hours'] * l['rate'])) for l in (self.labour or [])]

    # ----- invoicing ---------------------------------------------------------
    @classmethod
    def next_invoice_number(cls, year):
        """INV-<year>-0001, counted from invoices of that year.

        Uses DjongoManager's ``mongo_find`` to run a native MongoDB query on
        the embedded field ``invoice.invoice_number`` (dot notation), which
        the SQL-translating ORM layer cannot express.
        """
        prefix = f'INV-{year}-'
        cursor = cls.objects.mongo_find(
            {'invoice.invoice_number': {'$regex': '^' + prefix}},
            {'invoice.invoice_number': 1, '_id': 0},
        )
        numbers = [d['invoice']['invoice_number'] for d in cursor]
        seq = max((int(n.rsplit('-', 1)[1]) for n in numbers), default=0) + 1
        return f'{prefix}{seq:04d}'

    def build_invoice(self, issued_at=None, paid=False):
        """Create the embedded invoice dict from the current lines."""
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
