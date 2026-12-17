// =============================================================================
// GarageDesk - MongoDB CRUD demonstration (IT7405, Task 2)
//
// Run with:   mongosh garagedesk_db mongo_scripts/crud_demo.js
//
// Uses the real collections created by Django/Djongo:
//   workshop_customer, workshop_vehicle, workshop_jobcard
//
// Demo documents use ids >= 9000 so they never clash with the integer ids
// Django generates, and the last step deletes them all again, so the
// application data is left unchanged.
// =============================================================================

db = db.getSiblingDB('garagedesk_db');

function title(t) { print('\n==== ' + t + ' ' + '='.repeat(Math.max(0, 70 - t.length))); }

// Make the script safe to re-run: remove leftovers from a previous run.
db.workshop_customer.deleteMany({ id: { $gte: 9000 } });
db.workshop_vehicle.deleteMany({ id: { $gte: 9000 } });
db.workshop_jobcard.deleteMany({ id: { $gte: 9000 } });

// -----------------------------------------------------------------------------
// CREATE
// -----------------------------------------------------------------------------
title('CREATE: insertOne - a customer with an EMBEDDED address document');
// Data types: id (Int32), strings, address (embedded document), created_at (Date)
let r = db.workshop_customer.insertOne({
  id: NumberInt(9001),
  full_name: 'Demo Customer Hasan',
  phone: '3999 0001',
  email: 'hasan.demo@example.com',
  address: { area: 'Riffa', block: '901', road: '17' },   // one-to-one, embedded
  created_at: new Date()
});
printjson(r);

title('CREATE: insertMany - two vehicles REFERENCING the customer (one-to-many)');
r = db.workshop_vehicle.insertMany([
  { id: NumberInt(9001), customer_id: NumberInt(9001), plate_number: 'DEMO 1', make: 'Toyota',
    model: 'Prado', year: NumberInt(2019), mileage: NumberInt(84000) },
  { id: NumberInt(9002), customer_id: NumberInt(9001), plate_number: 'DEMO 2', make: 'Nissan',
    model: 'Sunny', year: NumberInt(2016), mileage: NumberInt(151000) }
]);
printjson(r);

title('CREATE: insertOne - a job card with EMBEDDED parts/labour arrays');
r = db.workshop_jobcard.insertOne({
  id: NumberInt(9001),
  job_number: 'JC-DEMO-0001',
  vehicle_id: NumberInt(9001),                 // reference -> workshop_vehicle.id
  mechanic: 'Ali Abdullah',
  reported_problem: 'AC not cooling',
  status: 'Open',
  opened_at: new Date(),
  closed_at: null,
  parts: [                                     // array of embedded documents
    { line_id: 'demo0001', name: 'AC refrigerant R134a', qty: NumberInt(1), unit_price: 12.0 }
  ],
  labour: [
    { line_id: 'demo0002', description: 'AC leak test and regas', hours: 1.5, rate: 12.0 }
  ],
  invoice: null                                // embedded document, null until closed
});
printjson(r);

// -----------------------------------------------------------------------------
// READ
// -----------------------------------------------------------------------------
title('READ: find with EQUALITY match - all Toyota vehicles');
db.workshop_vehicle.find({ make: 'Toyota' }).forEach(printjson);

title('READ: find with FIELD SELECTION (projection) - names/phones only');
// 1 = include the field, _id: 0 = hide the ObjectId
db.workshop_customer.find({}, { _id: 0, full_name: 1, phone: 1 }).limit(5).forEach(printjson);

title('READ: equality on an EMBEDDED field with dot notation - customers in Riffa');
db.workshop_customer.find({ 'address.area': 'Riffa' }, { _id: 0, full_name: 1, address: 1 }).forEach(printjson);

title('READ: query inside an EMBEDDED ARRAY - jobs that used an oil filter');
db.workshop_jobcard.find({ 'parts.name': 'Oil filter' }, { _id: 0, job_number: 1, status: 1 }).limit(5).forEach(printjson);

title('READ: comparison operators + sort - vehicles newer than 2022, newest first');
db.workshop_vehicle.find({ year: { $gt: 2022 } }, { _id: 0, plate_number: 1, make: 1, model: 1, year: 1 })
  .sort({ year: -1 }).forEach(printjson);

title('READ: following a REFERENCE - the vehicles of customer 9001');
const owner = db.workshop_customer.findOne({ id: 9001 });
db.workshop_vehicle.find({ customer_id: owner.id }, { _id: 0, plate_number: 1, make: 1 }).forEach(printjson);

title('READ: aggregation - unpaid invoice total (embedded invoice document)');
db.workshop_jobcard.aggregate([
  { $match: { 'invoice.paid': false } },
  { $group: { _id: null, invoices: { $sum: 1 }, outstanding_bhd: { $sum: '$invoice.total' } } }
]).forEach(printjson);

// -----------------------------------------------------------------------------
// UPDATE
// -----------------------------------------------------------------------------
title('UPDATE: updateOne - set new mileage on one vehicle');
r = db.workshop_vehicle.updateOne({ plate_number: 'DEMO 1' }, { $set: { mileage: NumberInt(86500) } });
printjson(r);

title('UPDATE: updateOne with $push - add a part line to the embedded array');
r = db.workshop_jobcard.updateOne(
  { job_number: 'JC-DEMO-0001' },
  { $push: { parts: { line_id: 'demo0003', name: 'Cabin air filter', qty: NumberInt(1), unit_price: 5.5 } },
    $set: { status: 'In Progress' } }
);
printjson(r);
printjson(db.workshop_jobcard.findOne({ job_number: 'JC-DEMO-0001' }, { _id: 0, status: 1, parts: 1 }));

title('UPDATE: updateMany - add 500 km to every vehicle of the demo customer');
r = db.workshop_vehicle.updateMany({ customer_id: 9001 }, { $inc: { mileage: 500 } });
printjson(r);
db.workshop_vehicle.find({ customer_id: 9001 }, { _id: 0, plate_number: 1, mileage: 1 }).forEach(printjson);

// -----------------------------------------------------------------------------
// REPLACE
// -----------------------------------------------------------------------------
title('REPLACE: replaceOne - replace the whole customer document');
// Every field except _id is replaced; fields not given are removed.
r = db.workshop_customer.replaceOne(
  { id: 9001 },
  { id: NumberInt(9001), full_name: 'Demo Customer Hasan Ali', phone: '3999 0002', email: '',
    address: { area: 'Isa Town', block: '806', road: '22' }, created_at: new Date() }
);
printjson(r);
printjson(db.workshop_customer.findOne({ id: 9001 }, { _id: 0 }));

// -----------------------------------------------------------------------------
// DELETE
// -----------------------------------------------------------------------------
title('DELETE: deleteOne - remove one vehicle');
r = db.workshop_vehicle.deleteOne({ plate_number: 'DEMO 2' });
printjson(r);

title('DELETE: deleteMany - remove all remaining demo documents (id >= 9000)');
printjson(db.workshop_jobcard.deleteMany({ id: { $gte: 9000 } }));
printjson(db.workshop_vehicle.deleteMany({ id: { $gte: 9000 } }));
printjson(db.workshop_customer.deleteMany({ id: { $gte: 9000 } }));

title('Done - application data unchanged');
print('customers: ' + db.workshop_customer.countDocuments() +
      ', vehicles: ' + db.workshop_vehicle.countDocuments() +
      ', job cards: ' + db.workshop_jobcard.countDocuments());
