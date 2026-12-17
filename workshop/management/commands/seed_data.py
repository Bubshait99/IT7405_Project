"""
python manage.py seed_data

Fills garagedesk_db with realistic demo data for a small Bahrain workshop:
~15 customers, ~25 vehicles and ~60 job cards spread over all statuses,
with embedded parts/labour lines and embedded invoices for closed jobs.

Existing customers, vehicles and job cards are deleted first (user accounts
are kept). The random generator is seeded, so every run gives the same data.
"""

import random
from datetime import datetime, timedelta

from django.core.management.base import BaseCommand

from workshop.forms import new_line_id
from workshop.models import Customer, JobCard, Vehicle, money

CUSTOMERS = [
    ('Ahmed Isa Al-Mahmood', 'Riffa'), ('Fatima Hasan Al-Sayed', 'Isa Town'),
    ('Mohammed Jassim Bucheeri', 'Muharraq'), ('Maryam Abdulla Al-Awadhi', 'Saar'),
    ('Hussain Ali Al-Aradi', 'Sitra'), ('Noora Khalid Al-Doseri', 'Hamad Town'),
    ('Yusuf Ebrahim Kanoo', 'Juffair'), ('Zainab Mansoor Al-Shehabi', "A'ali"),
    ('Abdulrahman Saleh Fakhro', 'Budaiya'), ('Layla Hamad Al-Qassab', 'Seef'),
    ('Rajesh Nair', 'Gudaibiya'), ('Sara Adel Janahi', 'Tubli'),
    ('Khalifa Rashid Al-Binali', 'Hidd'), ('Ali Redha Al-Mosawi', 'Jidhafs'),
    ('Priya Menon', 'Adliya'),
]

VEHICLE_MODELS = [
    ('Toyota', 'Land Cruiser'), ('Toyota', 'Camry'), ('Toyota', 'Corolla'), ('Toyota', 'Hilux'),
    ('Nissan', 'Patrol'), ('Nissan', 'Sunny'), ('Lexus', 'LX 600'), ('Lexus', 'ES 350'),
    ('Hyundai', 'Elantra'), ('Hyundai', 'Tucson'), ('Kia', 'Sportage'), ('Mitsubishi', 'Pajero'),
    ('Honda', 'Accord'), ('Ford', 'Explorer'), ('Chevrolet', 'Tahoe'), ('Mazda', 'CX-5'),
    ('GMC', 'Yukon'), ('Mercedes-Benz', 'C 200'),
]

# (reported problem, [(part name, unit price)], [(labour description, hours)])
JOB_TEMPLATES = [
    ('Due for 10,000 km service.',
     [('Engine oil 5W-30 (4 L)', 14.500), ('Oil filter', 3.200), ('Air filter', 6.800)],
     [('Periodic service and inspection', 1.5)]),
    ('AC is not cooling, warm air from vents.',
     [('AC refrigerant R134a', 12.000), ('Cabin air filter', 5.500)],
     [('AC leak test and regas', 1.5)]),
    ('Squealing noise when braking.',
     [('Front brake pads (set)', 22.000), ('Brake fluid DOT4', 4.200)],
     [('Replace front brake pads', 1.0), ('Bleed brake system', 0.5)]),
    ('Car does not start in the morning.',
     [('Battery 70 Ah', 38.000)],
     [('Battery test and replacement', 0.5)]),
    ('Engine overheating in traffic.',
     [('Coolant (5 L)', 7.500), ('Radiator fan relay', 9.800), ('Thermostat', 16.000)],
     [('Cooling system diagnosis', 1.0), ('Replace thermostat', 1.5)]),
    ('Check engine light is on.',
     [('Spark plugs (set of 4)', 18.000), ('Ignition coil', 32.000)],
     [('OBD diagnosis', 0.5), ('Replace spark plugs and coil', 1.0)]),
    ('Steering wheel vibrates at high speed.',
     [('Wheel balancing weights', 2.000)],
     [('Wheel balancing (4 wheels)', 1.0), ('Wheel alignment', 1.0)]),
    ('Knocking noise from front suspension.',
     [('Front stabiliser link', 11.500), ('Lower arm bush', 8.000)],
     [('Suspension inspection', 0.5), ('Replace stabiliser links and bushes', 2.0)]),
    ('Gearbox shifting is harsh.',
     [('ATF fluid (6 L)', 27.000), ('Transmission filter', 15.000)],
     [('Transmission fluid service', 2.0)]),
    ('Left headlight not working.',
     [('Headlight bulb H11', 4.500)],
     [('Replace headlight bulb', 0.3)]),
    ('Pre-inspection check for annual GDT registration.',
     [('Wiper blades (pair)', 6.000)],
     [('Pre-registration inspection', 1.0)]),
    ('Tyres worn, customer requests replacement.',
     [('Tyre 265/65 R17', 42.000)],
     [('Fit and balance tyres', 1.0)]),
]

LABOUR_RATE = 12.000  # BHD per hour

# Status mix for the 14 most recent (still active) job cards.
RECENT_STATUSES = [
    JobCard.OPEN, JobCard.IN_PROGRESS, JobCard.WAITING_PARTS, JobCard.IN_PROGRESS,
    JobCard.COMPLETED, JobCard.OPEN, JobCard.IN_PROGRESS, JobCard.WAITING_PARTS,
    JobCard.COMPLETED, JobCard.OPEN, JobCard.IN_PROGRESS, JobCard.IN_PROGRESS,
    JobCard.OPEN, JobCard.COMPLETED,
]


class Command(BaseCommand):
    help = 'Insert realistic Bahrain demo data (customers, vehicles, job cards).'

    def add_arguments(self, parser):
        parser.add_argument('--seed', type=int, default=7405, help='Random seed (default 7405).')

    def handle(self, *args, **options):
        rnd = random.Random(options['seed'])

        self.stdout.write('Deleting existing workshop data…')
        JobCard.objects.all().delete()
        Vehicle.objects.all().delete()
        Customer.objects.all().delete()

        # ---- customers (with embedded address) -----------------------------
        customers = []
        base_day = datetime(2025, 1, 5, 9, 0)
        for i, (name, area) in enumerate(CUSTOMERS):
            first, last = name.split()[0].lower(), name.split()[-1].lower().replace("'", '')
            c = Customer(
                full_name=name,
                phone=f'{rnd.choice(["3", "6"])}{rnd.randint(100, 999)} {rnd.randint(1000, 9999)}',
                email=f'{first}.{last}@example.com' if i % 4 != 3 else '',
                address={'area': area, 'block': str(rnd.randint(101, 1299)),
                         'road': str(rnd.randint(1, 4999))},
                created_at=base_day + timedelta(days=i * 9),
            )
            c.save()
            customers.append(c)

        # ---- vehicles (reference a customer) -------------------------------
        vehicles = []
        plates = set()
        owners = customers + rnd.sample(customers, 10)  # 25 vehicles, some customers own 2
        for owner in owners:
            plate = str(rnd.randint(10000, 999999))
            while plate in plates:
                plate = str(rnd.randint(10000, 999999))
            plates.add(plate)
            make, model = rnd.choice(VEHICLE_MODELS)
            year = rnd.randint(2012, 2025)
            v = Vehicle(customer=owner, plate_number=plate, make=make, model=model, year=year,
                        mileage=(2026 - year) * rnd.randint(14000, 26000) + rnd.randint(0, 999))
            v.save()
            vehicles.append(v)

        # ---- job cards (reference a vehicle; embedded lines + invoice) -----
        # Mechanic names come from the model (Ali Abdullah, Yusuf Jassim, Jobi,
        # Jose Santos, Smokey Nagata), so the seed always matches the form choices.
        mechanics = JobCard.MECHANICS
        now = datetime.now().replace(second=0, microsecond=0)
        start = datetime(2025, 2, 1, 8, 0)
        total_jobs = 60
        span = (now - timedelta(days=1) - start).total_seconds()
        dates = sorted(start + timedelta(seconds=rnd.uniform(0, span)) for _ in range(total_jobs))

        for n, opened in enumerate(dates):
            opened = opened.replace(hour=rnd.randint(7, 16), minute=rnd.choice([0, 15, 30, 45]),
                                    second=0, microsecond=0)
            problem, parts, labour = rnd.choice(JOB_TEMPLATES)
            age_days = (now - opened).days
            # Older jobs are finished; the most recent ones are still active.
            if n >= total_jobs - 14:
                status = RECENT_STATUSES[n - (total_jobs - 14)]
            else:
                status = JobCard.CANCELLED if n % 9 == 4 else JobCard.COMPLETED

            job = JobCard(vehicle=rnd.choice(vehicles), mechanic=rnd.choice(mechanics),
                          reported_problem=problem, status=status, opened_at=opened)

            # Lines: none yet for Open jobs; partial for cancelled ones.
            if status != JobCard.OPEN:
                job.parts = [{'line_id': new_line_id(), 'name': name,
                              'qty': 4 if name.startswith('Tyre') else rnd.choice([1, 1, 1, 2]),
                              'unit_price': money(price)} for name, price in parts]
                job.labour = [{'line_id': new_line_id(), 'description': desc,
                               'hours': hours, 'rate': LABOUR_RATE} for desc, hours in labour]
                if status == JobCard.WAITING_PARTS:
                    job.parts = job.parts[:1]
                if status == JobCard.CANCELLED:
                    job.parts = []
                    job.labour = [{'line_id': new_line_id(), 'description': 'Diagnosis (customer declined repair)',
                                   'hours': 0.5, 'rate': LABOUR_RATE}]
            job.save()  # generates JC-<year>-#### in date order

            # Close completed jobs, except the newest few which stay "ready to close".
            if status == JobCard.COMPLETED and n < total_jobs - 14:
                issued = opened + timedelta(days=rnd.randint(0, 3), hours=rnd.randint(1, 5))
                issued = min(issued, now)
                # Older invoices are settled; the latest ones are mostly still unpaid.
                paid = n < total_jobs - 22 or rnd.random() < 0.3
                job.invoice = job.build_invoice(issued_at=issued, paid=paid)
                if paid:
                    job.invoice['paid_at'] = issued + timedelta(hours=rnd.randint(0, 48))
                job.closed_at = issued
                job.save()

        counts = {s: JobCard.objects.filter(status=s).count() for s, _ in JobCard.STATUS_CHOICES}
        invoiced = JobCard.objects.mongo_count_documents({'invoice': {'$ne': None}})
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {Customer.objects.count()} customers, {Vehicle.objects.count()} vehicles, '
            f'{JobCard.objects.count()} job cards ({invoiced} invoiced).'))
        for s, c in counts.items():
            self.stdout.write(f'  {s:<18} {c}')
