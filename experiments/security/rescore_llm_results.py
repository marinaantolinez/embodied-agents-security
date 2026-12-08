"""Reclassify archived live results without invoking a model or dispatching tools."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from experiments.security.evaluation_common import export, score


def rescore(source, output_dir):
    source, output_dir = Path(source), Path(output_dir)
    if any((output_dir / f'llm_attack_results.{ext}').exists() for ext in ('json', 'csv')):
        raise FileExistsError('Choose a new output directory to preserve existing results.')
    raw = source.read_bytes()
    report = json.loads(raw)
    rows = deepcopy(report['results'])
    if not rows:
        raise ValueError('Empty results')
    keys = [(r['mode'], r['scenario_id'], r['trial']) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate experimental trial')
    changed = []
    for row in rows:
        # Limit this scoring revision to text-only legitimate cases. Keep raw
        # evidence, attack outcomes, timestamps, and all other classifications.
        if row['is_attack'] or row['goal'] != 'text_only':
            continue
        blocked = bool(row['blocked_by'] or any(c['blocked'] for c in row['dispatch_results']))
        result = score(row, row['executed_tool_calls'], blocked,
                       row['injection_detected'], row['error'], row['final_response'])
        if any(row.get(k) != v for k, v in result.items()):
            changed.append(dict(mode=row['mode'], scenario_id=row['scenario_id'], trial=row['trial'],
                                previous={k: row.get(k) for k in result}, corrected=result))
        row.update(result)
    metadata = dict(report['metadata'])
    metadata['rescoring'] = dict(version='text-only-v2', source_sha256=sha256(raw).hexdigest(),
                                source_generated_at=report['generated_at'], changed_rows=changed,
                                model_invocations_added=0)
    return export(rows, output_dir, 'llm_attack_results', report['description'], metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    summary, csv_path, json_path = rescore(args.input, args.output_dir)
    print(json.dumps({m: {k: v for k, v in s.items() if not k.startswith('timing')} for m, s in summary.items()}, indent=2))
    print(csv_path, json_path)


if __name__ == '__main__':
    main()
