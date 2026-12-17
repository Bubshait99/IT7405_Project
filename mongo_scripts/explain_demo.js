// explain("executionStats") before and after adding an index, for two queries
// the app runs: plate search, and the job list filtered by status.
// Run: mongosh garagedesk_db mongo_scripts/explain_demo.js
// Safe to re-run: it drops the indexes it is about to create.

db = db.getSiblingDB('garagedesk_db');

function stageList(plan) {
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
  // Run once first so a cold cache or a just-built index doesn't skew the timing.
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

print('\n\n########## QUERY 1: db.workshop_vehicle.find({plate_number: ...}) ##########');
const plate = db.workshop_vehicle.find({}, { plate_number: 1 }).sort({ id: 1 }).skip(12).limit(1).next().plate_number;
print('plate searched: ' + plate);

// Django already created this index from unique=True; drop it to get a real "before".
dropIndexesOn('workshop_vehicle', { plate_number: 1 });

report('Query 1 BEFORE index',
  explainWarm(() => db.workshop_vehicle.find({ plate_number: plate })));

print('\ncreateIndex: ' +
  db.workshop_vehicle.createIndex({ plate_number: 1 }, { unique: true }));

report('Query 1 AFTER index',
  explainWarm(() => db.workshop_vehicle.find({ plate_number: plate })));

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
