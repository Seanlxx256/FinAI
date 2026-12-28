const assert = require("node:assert/strict");
const project = require("../webapp/daily_calendar.js");
const snapshots = {};
function add(day, events, status = "COMPLETE") {
  snapshots[day] = {status, basket_id:"us", events};
}
function event(fields, ticker="ABC") {
  return {ticker, event_key:ticker+"|DIV|2026-01-01", action_type:"DIV", fields};
}
const original = event({ex_date:"2026-01-09", pay_date:"2026-05-10",payment_date:"2026-05-10"});
add("2026-01-01", [original, original, event({event_dates:{effective_date:"2026-03-15",announcement_date:"2026-01-01"}},"XYZ")]);
add("2026-01-05", []);
add("2026-01-06", [event({payment_date:"2026-01-08"})], "PARTIAL");
add("2026-01-10", [event({payment_date:"2026-04-08"})]);
add("2026-02-01", [event({status:"CANCELLED",payment_date:"2026-04-08"})]);
function dates(day) { return project(snapshots,day,"us").rows.map(r=>r.date); }
assert.deepEqual(dates("2025-12-31"), []);
assert.deepEqual(dates("2026-01-09"), ["2026-01-09","2026-03-15","2026-05-10"]);
assert.deepEqual(dates("2026-01-11"), ["2026-03-15","2026-04-08"]);
assert.deepEqual(dates("2026-02-01"), ["2026-03-15"]);
assert.deepEqual(dates("2026-03-16"), []);
assert.equal(project(snapshots,"2026-01-09","us").rows[0].days,0);
assert.equal(project(snapshots,"2026-01-09","other").rows.length,0);
add("2026-04-01", [event({ex_date:"2026-04-10"}),event({ex_date:"2026-04-15"})]);
assert.deepEqual(dates("2026-04-01"),["2026-04-10","2026-04-15"]);
console.log("Daily calendar assertions passed");

const history = {
  "2025-09-11":{status:"COMPLETE",events:[event({amount_per_share:"0.2",currency:"USD"})]},
  "2025-09-16":{status:"COMPLETE",events:[event({ex_date:"2025-09-17"})]},
  "2025-09-17":{status:"COMPLETE",events:[event({amount_per_share:"0.3"})]}
};
assert.equal(project(history,"2025-09-11").rows.length,0);
const next=project(history,"2025-09-16").records[0];
assert.equal(next.event.fields.currency,"USD");
assert.equal(next.event.carried.currency,"2025-09-11");
assert.equal(next.versions.length,2);
assert.deepEqual(project(history,"2025-09-17").records[0].event.changes,["amount_per_share"]);

// Imported archives must preserve historical cutoffs and pool coverage counts.
const archived = [
 {event_key:"old|A",ticker:"ABC",version:1,observed_session:"2026-01-01",fields:{payment_date:"2026-02-01"}},
 {event_key:"old|A",ticker:"ABC",version:2,observed_session:"2026-01-01",fields:{payment_date:"2026-02-02"}},
 {event_key:"old|A",ticker:"ABC",version:3,observed_session:"2026-01-05",fields:{payment_date:"2026-02-03"}}
];
assert.equal(project({}, "2025-12-31", null, archived).records.length, 0);
const historyView = project({}, "2026-01-03", null, archived);
assert.equal(historyView.records.length, 1);
assert.equal(historyView.rows[0].date, "2026-02-02");
assert.equal(historyView.sessions.length, 0);
assert.equal(project({}, "2026-01-06", null, archived).rows[0].date,"2026-02-03");

const pendingDay = {"2026-12-23":{status:"COMPLETE",events:[
 {...event({ex_date:"2027-01-04"}), calendar_excluded:true, publication_review_required:true}
]}};
assert.equal(project(pendingDay,"2026-12-23").rows.length,0);
assert.equal(project(pendingDay,"2026-12-23").sessions.length,1);

assert.equal(project(pendingDay,"2026-12-23",null,[],true).rows.length,1);
