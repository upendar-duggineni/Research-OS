import argparse
import json
from app.scientific_qa import ask

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--kb", default="cardiovascular_kb_001")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument('--memory', action='store_true')
    args = parser.parse_args()
    if args.baseline and args.memory:
        parser.error('--baseline and --memory are mutually exclusive')
    print(json.dumps(ask(args.question, args.kb, debug=args.debug, use_agent=not args.baseline, use_memory=args.memory), ensure_ascii=False, indent=2))
