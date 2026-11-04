// The shared display script: numbers written the same as the Python half, and one series order everywhere.
//   node --test tests/display.test.js
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "dif_devtools", "assets", "display", "dif-display.js"), "utf8");
const page = { addEventListener() {} };
const sandbox = { window: page, document: page };
vm.runInNewContext(source, sandbox);
const DIF = page.DIF;

test("numbers read the same in the charts as in the sentences", () => {
  const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "formats.json"), "utf8"));
  for (const c of cases) {
    DIF.currency(c.currency || "USD");
    assert.strictEqual(DIF[c.fn](...c.args), c.want, `${c.fn}(${JSON.stringify(c.args)}) in ${c.currency || "USD"}`);
  }
  DIF.currency("USD");
});

test("one order: largest in the focus period first, then Other, untagged and unowned", () => {
  const order = DIF.order([
    { name: "Unowned", kind: "unalloc", values: [9, 9] },
    { name: "web", values: [5, 1] },
    { name: "Other", kind: "other", values: [8, 8] },
    { name: "platform", values: [1, 3] },
    { name: "(no tag)", kind: "none", values: [7, 7] },
  ]);
  assert.deepStrictEqual(order.map((s) => s.name), ["platform", "web", "Unowned", "Other", "(no tag)"]);
  assert.deepStrictEqual(DIF.order([{ name: "web", values: [5, 1] }, { name: "platform", values: [1, 3] }], { focus: 0 }).map((s) => s.name), ["web", "platform"]);
});

test("colours follow that order, and clouds keep their own", () => {
  const order = DIF.order([{ name: "b", values: [1] }, { name: "a", values: [2] }]);
  assert.deepStrictEqual(order.map((s) => s.color), [DIF.palette[0], DIF.palette[1]]);
  const clouds = DIF.order([{ name: "GCP", values: [5] }, { name: "AWS", values: [1] }], { cloud: true });
  assert.deepStrictEqual(clouds.map((s) => s.color), ["#2A78D6", "#E07A5F"]);
});
