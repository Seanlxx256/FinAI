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
