"""Cost of a create-ocr batch in USD per 1000 bytes of wikitext written.

    cost_report.py <batch> [--session ID] [--since ISO] [--until ISO]

Tokens come from the Claude Code transcripts of the session (main loop, subagents and advisor
calls), bytes from out/ minus skel_ref/ for every article marked SAVED in edit_results.json.
The session defaults to $CLAUDE_CODE_SESSION_ID. Counting starts at the prompt before the first
mention of the batch directory, so earlier work in the same session is left out.

Prices are API list prices. Update PRICES when a model or a price changes: a model that is
missing there makes the script fail instead of reporting a total that is too low.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import sys

from common import fname, load_json

# USD per 1M tokens: input, output, cache read. Cache writes cost 1.25x input (5 min) / 2x (1 h).
# Source: Claude API price list, 2026-12-10.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-opus-5-6": (4.0, 20.0, 0.20),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
}


def parse_time(value: str) -> datetime.datetime:
    time = datetime.datetime.fromisoformat(value)
    return time if time.tzinfo else time.astimezone()


def usage_cost(model: str, usage: dict) -> float:
    price_in, price_out, price_read = PRICES[model]
    written = usage.get("cache_creation_input_tokens") or 0
    written_1h = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return ((usage.get("input_tokens") or 0) * price_in
            + (usage.get("output_tokens") or 0) * price_out
            + (usage.get("cache_read_input_tokens") or 0) * price_read
            + (written - written_1h) * price_in * 1.25
            + written_1h * price_in * 2) / 1e6


def is_prompt(entry: dict) -> bool:
    """True for a user turn that is not just the result of a tool call."""
    if entry.get("type") != "user":
        return False
    content = entry["message"]["content"]
    return isinstance(content, str) or all(part.get("type") != "tool_result" for part in content)


def batch_start(transcript: str, batch_name: str) -> datetime.datetime:
    """Time of the prompt that led to the first mention of the batch directory."""
    prompt_time = None
    with open(transcript, encoding="utf-8") as fh:
        for line in fh:
            entry = json.loads(line)
            if is_prompt(entry):
                prompt_time = entry["timestamp"]
            if batch_name in line and (prompt_time or entry.get("timestamp")):
                return parse_time(prompt_time or entry["timestamp"])
    sys.exit(f"{batch_name} is not mentioned in {transcript}: wrong --session?")


def read_usage(path: str, since, until) -> dict:
    """{message id: (model, usage)}. A message spans several lines; the fullest usage counts."""
    messages: dict = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            entry = json.loads(line)
            message = entry.get("message")
            if entry.get("type") != "assistant" or not isinstance(message, dict):
                continue
            usage = message.get("usage")
            if not usage or message.get("model") == "<synthetic>":
                continue
            time = parse_time(entry["timestamp"])
            if time < since or (until and time > until):
                continue
            known = messages.get(message["id"])
            if known is None or (usage.get("output_tokens") or 0) >= (known[1].get("output_tokens") or 0):
                messages[message["id"]] = (message["model"], usage)
    return messages


def written_bytes(batch: str) -> tuple[int, int]:
    """(saved articles, bytes added to their skeletons)."""
    results = load_json(os.path.join(batch, "edit_results.json"))
    saved = [lemma for lemma, status in results.items() if status == "SAVED"]
    added = 0
    for lemma in saved:
        name = f"{fname(lemma)}.wikitext"
        added += (os.path.getsize(os.path.join(batch, "out", name))
                  - os.path.getsize(os.path.join(batch, "skel_ref", name)))
    return len(saved), added


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("batch")
    parser.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    parser.add_argument("--since", type=parse_time, help="count from this time on, not from the batch start")
    parser.add_argument("--until", type=parse_time, help="ignore later messages (for a report made afterwards)")
    args = parser.parse_args()

    if not args.session:
        sys.exit("no session id: pass --session")
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    found = glob.glob(os.path.join(config, "projects", "*", f"{args.session}.jsonl"))
    if len(found) != 1:
        sys.exit(f"expected one transcript for session {args.session}, found {len(found)}")
    transcript = found[0]
    since = args.since or batch_start(transcript, os.path.basename(os.path.normpath(args.batch)))

    costs: collections.Counter = collections.Counter()
    unknown = set()

    def add(kind: str, model: str, usage: dict) -> None:
        if model in PRICES:
            costs[kind, model] += usage_cost(model, usage)
        else:
            unknown.add(model)

    subagents = glob.glob(os.path.join(transcript.removesuffix(".jsonl"), "subagents", "**", "*.jsonl"),
                          recursive=True)
    for kind, paths in (("main loop", [transcript]), ("subagents", sorted(subagents))):
        for path in paths:
            for model, usage in read_usage(path, since, args.until).values():
                add(kind, model, usage)
                # advisor calls are billed on top and are not part of the top-level token counts
                for part in usage.get("iterations") or []:
                    if part.get("type") == "advisor_message":
                        add("advisor", part["model"], part)
    if unknown:
        sys.exit(f"no price for {', '.join(sorted(unknown))}: add it to PRICES")

    articles, added = written_bytes(args.batch)
    if added <= 0:
        sys.exit("no bytes written: run this after apply_edits.py --save")
    total = sum(costs.values())
    for (kind, model), cost in costs.most_common():
        print(f"{kind:10} {model:20} {cost:8.2f} USD")
    print(f"total {total:.2f} USD for {articles} saved articles, {added} bytes added")
    print(f"COST PER 1000 BYTES: {total / added * 1000:.2f} USD (API list prices)")


if __name__ == "__main__":
    main()
