// =============================================================================
// GarageDesk - index use and query diagnosis with explain("executionStats")
// (IT7405, Task 2)
//
// Run with:   mongosh garagedesk_db mongo_scripts/explain_demo.js
//
// Both queries are ones the web application actually runs:
//   Query 1 - "Search a vehicle by plate number"      (Vehicles page / navbar)
//   Query 2 - "Job cards with status In Progress,
//              newest first"                           (Job cards page filter)
//
// Each query is explained BEFORE and AFTER creating a supporting index.
// The script can be re-run: it drops the indexes it is about to create.
// =============================================================================

db = db.getSiblingDB('garagedesk_db');

// --- helpers -----------------------------------------------------------------
function stageList(plan) {
  // Walks the winning plan tree and returns the stages, e.g. FETCH <- IXSCAN
  if (!plan) return [];
  if (plan.queryPlan) plan = plan.queryPlan;            // slot-based engine format
  let out = [plan.stage + (plan.indexName ? '(' + plan.indexName + ')' : '')];
  if (plan.inputStage) out = out.concat(stageList(plan.inputStage));
  if (plan.inputStages) plan.inputStages.forEach(s => { out = out.concat(stageList(s)); });
  return out;
}

function report(label, exp) {
  const s = exp.executionStats;
  print('\n--- ' + label + ' ---');
  print('winning plan        : ' + stageList(exp.queryPlanner.winningPlan).join(' <- '));
  print('nReturned           : ' + s.nReturned);
  print('totalKeysExamined   : ' + s.totalKeysExamined);
  print('totalDocsExamined   : ' + s.totalDocsExamined);
  print('executionTimeMillis : ' + s.executionTimeMillis);
  print('rejectedPlans       : ' + exp.queryPlanner.rejectedPlans.length);
  print('full winningPlan    :');
  printjson(exp.queryPlanner.winningPlan);
}

function explainWarm(makeCursor) {
  // Run the query once first so that timings are not distorted by a cold
  // cache or a freshly built index, then explain it.
  makeCursor().toArray();
  return makeCursor().explain('executionStats');
}

function dropIndexesOn(coll, keyPattern) {
  db[coll].getIndexes()
    .filter(ix => JSON.stringify(ix.key) === JSON.stringify(keyPattern))
    .forEach(ix => { print('dropping existing index ' + coll + '.' + ix.name); db[coll].dropIndex(ix.name); });
}

print('Collections: ' + db.getCollectionNames().filter(n => n.startsWith('workshop_')).join(', '));
print('Documents  : vehicles=' + db.workshop_vehicle.countDocuments() +
      ', job cards=' + db.workshop_jobcard.countDocuments());

// =============================================================================
// QUERY 1 - find a vehicle by plate number (equality match)
// =============================================================================
print('\n\n########## QUERY 1: db.workshop_vehicle.find({plate_number: ...}) ##########');
const plate = db.workshop_vehicle.find({}, { plate_number: 1 }).sort({ id: 1 }).skip(12).limit(1).next().plate_number;
print('plate searched: ' + plate);

// Django created a unique index on plate_number (unique=True on the model).
// Drop it so we can see how the query behaves WITHOUT an index.
dropIndexesOn('workshop_vehicle', { plate_number: 1 });

report('Query 1 BEFORE index',
  explainWarm(() => db.workshop_vehicle.find({ plate_number: plate })));

print('\ncreateIndex: ' +
  db.workshop_vehicle.createIndex({ plate_number: 1 }, { unique: true }));

report('Query 1 AFTER index',
  explainWarm(() => db.workshop_vehicle.find({ plate_number: plate })));

// =============================================================================
// QUERY 2 - job cards In Progress, newest first (equality + sort)
// =============================================================================
print('\n\n########## QUERY 2: db.workshop_jobcard.find({status: "In Progress"}).sort({opened_at: -1}) ##########');
dropIndexesOn('workshop_jobcard', { status: 1, opened_at: -1 });

report('Query 2 BEFORE index',
  explainWarm(() => db.workshop_jobcard.find({ status: 'In Progress' }).sort({ opened_at: -1 })));

print('\ncreateIndex: ' +
  db.workshop_jobcard.createIndex({ status: 1, opened_at: -1 }));

report('Query 2 AFTER index',
  explainWarm(() => db.workshop_jobcard.find({ status: 'In Progress' }).sort({ opened_at: -1 })));

print('\nIndexes now on workshop_vehicle:');
printjson(db.workshop_vehicle.getIndexes().map(i => ({ name: i.name, key: i.key, unique: !!i.unique })));
print('Indexes now on workshop_jobcard:');
printjson(db.workshop_jobcard.getIndexes().map(i => ({ name: i.name, key: i.key, unique: !!i.unique })));
