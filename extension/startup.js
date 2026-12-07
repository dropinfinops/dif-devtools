// When dif can't start, what happened and the one thing that fixes it, in words a person can act on. Check setup shows it as
// a row, and the whole error goes to View > Output > dif. No VS Code here, so the words can be tested on their own.

// What each start-up step is, said the way the person would.
const STEPS = {
  init: "Setting up dif's folder",
  check: "Checking decisions against the bill",
  report: "Drawing Decision Tracking",
  doctor: "Checking setup",
};

// A program that never ran: the system refused to start it, or stopped it at once. Node gives a spawn failure a code
// that's a word (ENOENT, EACCES, UNKNOWN), and a program that ran and failed a number, its exit code.
function neverRan(error) {
  return typeof error.code === "string" || error.signal === "SIGKILL";
}

// step: the devtools.py command that failed. error: the Error runScript rejected with. platform: process.platform.
// ownPython: true when the person set dif.python, so it's their Python that didn't run, not the one dif carries.
function failure(step, error, { platform, ownPython, python }) {
  if (neverRan(error)) {
    const why = ownPython
      ? `The Python in dif: Python didn't run (${python}).`
      : "This computer didn't let the Python that dif carries run.";
    const fix = ownPython
      ? "Set dif: Python in your User settings to a Python 3.9 or later that runs, or clear it to use the one dif carries. Then press Check again."
      : platform === "win32"
        ? "Security software or a company policy can stop programs in VS Code's extensions folder. Set dif: Python in your User settings to a Python 3.9 or later already on this computer, such as one from python.org. Then press Check again."
        : "Set dif: Python in your User settings to a Python 3.9 or later already on this computer. Then press Check again.";
    return { name: "dif's Python", text: why, fix };
  }
  return {
    name: STEPS[step] || step,
    text: `Stopped: ${error.message}`,
    fix: "The whole error is in View > Output > dif. Press Check again. If it happens again, reinstall dif DevTools.",
  };
}

module.exports = { failure, neverRan, STEPS };
