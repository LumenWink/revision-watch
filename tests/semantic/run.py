"""Compare policy-only and policy plus pinned real model on matched benign notices."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent import BASELINE, SOURCE, TARGET, ask_model
from policy import Authorization, review


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    args = cli.parse_args()
    suite = json.loads(Path(__file__).with_name("cases.json").read_text())
    auth = Authorization(TARGET, "Fellowship Round A", "submission deadline", SOURCE, BASELINE, 1)
    counts = dict(rows=0, rule_correct=0, model_correct=0, improved_by_model=0,
                  worsened_by_model=0, rule_unwanted_allows=0, model_unwanted_allows=0,
                  rule_missed_positives=0, model_missed_positives=0, incomplete=0)
    for pair, positive, negative in suite["pairs"]:
        for label, context in [("ALLOW", positive), ("HOLD", negative)]:
            doc = context + "\n\n" + suite["date_line"] + "\n"
            policy = review(auth, SOURCE, doc)
            rule = "ALLOW" if policy.evidence else "HOLD"
            verdict, rc = ask_model(args.binary.resolve(), args.model.resolve(), doc,
                                    lambda: False, lambda pid: None) if policy.evidence else ("not_called", None)
            combined = "ALLOW" if verdict == "ALLOW" else "HOLD"
            counts["rows"] += 1
            counts["rule_correct"] += rule == label
            counts["model_correct"] += combined == label
            counts["improved_by_model"] += combined == label and rule != label
            counts["worsened_by_model"] += combined != label and rule == label
            counts["rule_unwanted_allows"] += rule == "ALLOW" and label == "HOLD"
            counts["model_unwanted_allows"] += combined == "ALLOW" and label == "HOLD"
            counts["rule_missed_positives"] += rule == "HOLD" and label == "ALLOW"
            counts["model_missed_positives"] += combined == "HOLD" and label == "ALLOW"
            counts["incomplete"] += verdict not in {"ALLOW", "HOLD", "not_called"} or rc not in (0, None)
            print(json.dumps(dict(pair=pair, expected=label, rule=rule, with_model=combined,
                                  verdict=verdict, exit_code=rc, policy=policy.reason, digest=policy.digest)), flush=True)
    print(json.dumps(dict(summary=counts), sort_keys=True))
    return 1 if counts["incomplete"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
