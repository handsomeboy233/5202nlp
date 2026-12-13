"""Exercise the release page and its event handlers in an isolated Chromium profile."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = """
<script>
const responses = FIXTURES;
const failures = [];
window.onerror = (message) => failures.push(message);
let reads = 0;
window.fetch = async (path) => {
  const rooms = new URL(path, location.href).searchParams.getAll("room").sort().join(",");
  const result = responses[rooms];
  reads++;
  return {ok: !!result, json: async () => result};
};
document.addEventListener("DOMContentLoaded", async () => {
  const wait = () => new Promise(resolve => setTimeout(resolve, 20));
  const q = selector => document.querySelector(selector);
  const count = selector => document.querySelectorAll(selector).length;
  await wait();
  if (q("#kpi-bookings").textContent != "4") failures.push("initial");
  if (q("#kpi-total")?.textContent !== "6.0 h" || q("#kpi-minutes").textContent !== "3.0 h")
    failures.push("full duration and working hours");
  const recent = Array.from(document.querySelectorAll("#cancelled-table tbody tr td:first-child"));
  if (recent.length !== 25 || recent.some((cell, i) => Number(cell.textContent) !== 30 - i))
    failures.push("recent cancellations");
  const ids = Array.from(document.querySelectorAll("#rooms input"), node => "#" + node.id);
  q(ids[0]).click();
  await wait();
  if (q("#kpi-bookings").textContent != "2") failures.push("single");
  if (count("#rooms input") !== 3 || !q(ids[1])) failures.push("missing room choices");
  else {
    q(ids[1]).click();
    await wait();
    if (q("#kpi-bookings").textContent != "3" || count("#rooms input:checked") !== 2)
      failures.push("multi");
  }
  q("#all-rooms").click();
  await wait();
  if (q("#kpi-bookings").textContent != "4" || count("#rooms input:checked")) failures.push("reset");
  const fetchLatest = window.fetch;
  let release;
  window.fetch = (path) => new Promise(resolve => { release = () => resolve(fetchLatest(path)); });
  q(ids[0]).click();
  window.fetch = fetchLatest;
  q("#all-rooms").click();
  await wait();
  release();
  await wait();
  if (q("#kpi-bookings").textContent != "4") failures.push("late filter response");
  document.body.dataset.result = failures.join(",") || "passed";
});
</script>
"""


def main():
    fixture = json.load(sys.stdin)
    encoded = json.dumps(fixture["responses"]).replace("<", "\\u003c")
    html = fixture["html"].replace("<script>", HARNESS.replace("FIXTURES", encoded) + "<script>", 1)
    with tempfile.TemporaryDirectory() as td:
        page = Path(td) / "regression.html"
        page.write_text(html)
        rendered = subprocess.run(
            [
                "chromium",
                "--headless=new",
                "--disable-background-networking",
                "--no-first-run",
                "--no-proxy-server",
                "--host-resolver-rules=MAP * 0.0.0.0",
                f"--user-data-dir={td}/profile",
                "--virtual-time-budget=1500",
                "--dump-dom",
                page.as_uri(),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout
        if 'data-result="passed"' not in rendered:
            raise AssertionError(rendered.partition("<body")[2].split(">")[0][:220])
    print("PASS Chromium room filters, reset, latest cancellations")


if __name__ == "__main__":
    main()
