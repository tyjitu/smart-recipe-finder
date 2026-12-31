// Run with node --test tests/storage.test.mjs. No installed packages needed.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { randomUUID } from "node:crypto";

const source = readFileSync(new URL("../storage.js", import.meta.url), "utf8");
const storageKey = "smart-recipe-finder.profile.v1";

function render(store, data) {
  const snapshots = [];
  const window = new EventTarget();
  const component = runInNewContext(source.replace("export default", "component ="), {
    window, localStorage: store, crypto: {randomUUID},
  });
  const detach = component({data, setStateValue: (_, s) => snapshots.push(s)});
  return {snapshots, window, detach};
}

test("saves load on a new mount and stay scoped to a single browser", () => {
  const data = new Map();
  const store = {getItem: key => data.get(key), setItem: (key, value) => data.set(key, value)};
  const profile = {recipes: ["Bhuna Khichuri"], videos: {}, preferences: {Cuisine: "Indian"}};
  render(store, {write: "1", profile});
  assert.equal(data.get(storageKey), JSON.stringify(profile));
  const {snapshots, window, detach} = render(store, {load: true});
  assert.equal(snapshots[0].profile.preferences.Cuisine, "Indian");
  const other = render({getItem: () => null}, {load: true});
  assert.deepEqual(Object.keys(other.snapshots[0].profile), []);
  data.clear();
  window.dispatchEvent(Object.assign(new Event("storage"), {key: storageKey}));
  assert.deepEqual(Object.keys(snapshots[1].profile), []);
  detach();
  window.dispatchEvent(Object.assign(new Event("storage"), {key: storageKey}));
  assert.equal(snapshots.length, 2);
});

test("blocked reads, failed writes and malformed data are recoverable", () => {
  const fail = () => {throw new Error("storage denied")};
  assert.equal(render({getItem: fail}, {load:true}).snapshots[0].failed, true);
  assert.equal(render({setItem: fail}, {write:"2", profile:{}}).snapshots[0].failed, true);
  assert.deepEqual(Object.keys(render({getItem: () => "{"}, {load:true}).snapshots[0].profile), []);
});
