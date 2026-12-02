// PreToolUse hook: before Claude sends an email, Mailroom's guard decides.
// The tool call arrives as JSON on standard input. It goes unchanged to
// `mailroom guard`, whose answer is used as is: exit 2 blocks the tool and shows
// Claude the reason on standard error, exit 0 lets it run.
// If the guard can't run at all, the email is blocked: no answer is not a yes.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

const mailroom = process.env.MAILROOM_BIN ?? "mailroom"; // installed with uv tool install
const call = readFileSync(0, "utf8");

const guard = spawnSync(mailroom, ["guard"], { input: call, encoding: "utf8" });

if (guard.error || guard.status === null) {
  process.stderr.write(
    `send-guard could not run ${mailroom} guard (${guard.error?.message ?? "no exit code"}), so nothing was sent.\n`
  );
  process.exit(2);
}
process.stderr.write(guard.stderr);
process.exit(guard.status === 0 ? 0 : 2);
