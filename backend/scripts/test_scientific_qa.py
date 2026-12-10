import argparse
import json
from app.scientific_qa import ask

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--kb",default="cardiovascular_kb_001")
    args = parser.parse_args()
    print(json.dumps(ask(args.question,args.kb),ensure_ascii=False,indent=2))
