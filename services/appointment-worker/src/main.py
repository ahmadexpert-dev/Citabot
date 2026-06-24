import argparse
import asyncio
import json
import sys

from .worker import run_booking


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a single booking session against the configured target site.")
    parser.add_argument("applicant_json", help="Path to a JSON file with applicant data (must include 'phone' if OTP is used)")
    args = parser.parse_args()

    applicant = json.loads(open(args.applicant_json).read())
    result = asyncio.run(run_booking(applicant))
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
