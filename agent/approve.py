"""Approve or reject proposals from the command line.

  python -m agent.approve list
  python -m agent.approve approve <instance name>
  python -m agent.approve reject <instance name>
"""
import sys

from agent.proposals import decide, load_proposals


def main():
    args = sys.argv[1:]
    if not args or args[0] == "list":
        proposals = load_proposals()
        if not proposals:
            print("No proposals yet. Run: python -m agent.advisor")
            return
        for name, p in proposals.items():
            print(f"{name:28} {p['action']:13} {p['status']:9} {p['reason']}")
        return

    if len(args) != 2 or args[0] not in ("approve", "reject"):
        sys.exit("Usage: python -m agent.approve [list | approve NAME | reject NAME]")
    try:
        result = decide(args[1], args[0])
    except ValueError as e:
        sys.exit(str(e))
    print(f"{args[1]}: {result['status']}")


if __name__ == "__main__":
    main()