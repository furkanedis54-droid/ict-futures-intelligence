"""Run EXP-0038 blind event, entry-fact, and quality funnels across the cohort."""

from __future__ import annotations

from collections import Counter
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Iterable

try:
    from scripts.run_exp0038_blind_annotation import annotate, load_bars
    from scripts.run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        SEMANTICS_PATH,
        evaluate_funnel,
        opportunities,
        prepare_funnel_inputs,
    )
    from scripts.run_exp0038_quality_labels import QUALITY_PATH, annotate_quality
except ModuleNotFoundError:
    from run_exp0038_blind_annotation import annotate, load_bars
    from run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        SEMANTICS_PATH,
        evaluate_funnel,
        opportunities,
        prepare_funnel_inputs,
    )
    from run_exp0038_quality_labels import QUALITY_PATH, annotate_quality


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
COHORT_CONTRACT_PATH = EXPERIMENT / "minute_cohort_v1.json"
COHORT_MANIFEST_PATH = EXPERIMENT / "minute_cohort_manifest_v1.json"
DEFAULT_CHECKPOINT_DIR = ROOT / "artifacts/exp0038-multisymbol-blind-funnel"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _add(target: Counter[str], values: dict[str, int]) -> None:
    target.update(values)


def _analysis_key(symbol: str, dataset_sha256: str) -> str:
    digest = hashlib.sha256()
    digest.update(symbol.encode("utf-8"))
    digest.update(dataset_sha256.encode("ascii"))
    for path in (
        DEFINITIONS_PATH,
        SEMANTICS_PATH,
        QUALITY_PATH,
        Path(__file__),
        ROOT / "scripts/run_exp0038_blind_annotation.py",
        ROOT / "scripts/run_exp0038_entry_funnel.py",
        ROOT / "scripts/run_exp0038_quality_labels.py",
    ):
        digest.update(_sha256(path).encode("ascii"))
    return digest.hexdigest()


def _load_checkpoint(path: Path, analysis_key: str) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("analysis_key") != analysis_key:
        return None
    return payload.get("result")


def _write_checkpoint(path: Path, analysis_key: str, result: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps({"analysis_key": analysis_key, "result": result}, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _summarize(symbols: Iterable[str], per_symbol: dict[str, Any]) -> dict[str, Any]:
    selected = tuple(symbols)
    entry_counts: Counter[str] = Counter()
    excluded: Counter[str] = Counter()
    raid_classes: Counter[str] = Counter()
    quality: dict[str, dict[str, Any]] = {}
    base_opportunities = 0
    for symbol in selected:
        item = per_symbol[symbol]
        base_opportunities += item["base_opportunities"]
        _add(entry_counts, item["entry_funnel_counts"])
        _add(excluded, item["excluded_dates"])
        _add(raid_classes, item["raid_day_classes"])
        for stratum, labels in item["quality_strata"].items():
            target = quality.setdefault(stratum, {
                "opportunities_with_first_touch": 0,
                "freshness_age_bands": Counter(),
                "displacement_bands": Counter(),
                "prior_liquidity": Counter(),
                "dr_idr_relationship": {},
            })
            target["opportunities_with_first_touch"] += labels["opportunities_with_first_touch"]
            for dimension in ("freshness_age_bands", "displacement_bands", "prior_liquidity"):
                target[dimension].update(labels[dimension])
            for clock, counts in labels["dr_idr_relationship"].items():
                target["dr_idr_relationship"].setdefault(clock, Counter()).update(counts)
    quality_output = {
        stratum: {
            "opportunities_with_first_touch": values["opportunities_with_first_touch"],
            "freshness_age_bands": dict(sorted(values["freshness_age_bands"].items())),
            "displacement_bands": dict(sorted(values["displacement_bands"].items())),
            "prior_liquidity": dict(sorted(values["prior_liquidity"].items())),
            "dr_idr_relationship": {
                clock: dict(sorted(counts.items()))
                for clock, counts in sorted(values["dr_idr_relationship"].items())
            },
        }
        for stratum, values in sorted(quality.items())
    }
    any_entry = entry_counts["any_entry_fact"]
    rate = format(any_entry / base_opportunities, ".4f") if base_opportunities else None
    return {
        "symbols": list(selected),
        "symbol_count": len(selected),
        "base_opportunities": base_opportunities,
        "excluded_dates": dict(sorted(excluded.items())),
        "raid_day_classes": dict(sorted(raid_classes.items())),
        "entry_funnel_counts": dict(sorted(entry_counts.items())),
        "entry_fact_rate": rate,
        "quality_strata": quality_output,
    }


def build_report(*, checkpoint_dir: Path = DEFAULT_CHECKPOINT_DIR) -> dict[str, Any]:
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    contract = json.loads(COHORT_CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(COHORT_MANIFEST_PATH.read_text(encoding="utf-8"))
    symbols = tuple(contract["selection"]["symbols"])
    development = tuple(contract["selection"]["development_symbols"])
    held_out = tuple(contract["selection"]["held_out_symbols"])
    per_symbol: dict[str, Any] = {}
    for index, symbol in enumerate(symbols, start=1):
        dataset = manifest["datasets"][symbol]
        path = ROOT / dataset["path"]
        if _sha256(path) != dataset["sha256"]:
            raise RuntimeError(f"dataset hash mismatch: {symbol}")
        analysis_key = _analysis_key(symbol, dataset["sha256"])
        checkpoint_path = checkpoint_dir / f"{symbol.lower()}.json"
        checkpoint = _load_checkpoint(checkpoint_path, analysis_key)
        if checkpoint is not None:
            per_symbol[symbol] = checkpoint
            print(
                f"[{index:02d}/{len(symbols)}] {symbol}: resumed checkpoint",
                file=sys.stderr,
                flush=True,
            )
            continue
        bars = load_bars(path)
        prepared = prepare_funnel_inputs(bars, symbol=symbol)
        opportunity_bundle = opportunities(bars, definitions)
        base = annotate(
            bars, definitions, symbol=symbol, dataset_path=path.relative_to(ROOT)
        )
        funnel = evaluate_funnel(
            bars,
            definitions,
            symbol=symbol,
            dataset_path=path,
            prepared=prepared,
            opportunity_bundle=opportunity_bundle,
        )
        quality = annotate_quality(
            bars,
            definitions,
            symbol=symbol,
            dataset_path=path,
            prepared=prepared,
            opportunity_bundle=opportunity_bundle,
        )
        per_symbol[symbol] = {
            "partition": "DEVELOPMENT" if symbol in development else "HELD_OUT",
            "dataset_sha256": dataset["sha256"],
            "dataset_rows": len(bars),
            "complete_asia_ranges": base["asia_hypothesis"]["complete_ranges"],
            "raid_day_classes": base["asia_hypothesis"]["raid_day_classes"],
            "london_interpretations": base["london_interpretations"],
            "base_opportunities": funnel["base_opportunities"],
            "excluded_dates": funnel["excluded_dates"],
            "raw_observability": funnel["raw_observability"],
            "entry_funnel_counts": funnel["funnel"]["counts"],
            "location_family_attribution": funnel["funnel"]["location_family_attribution"],
            "entry_fact_rate": funnel["entry_fact_rate"],
            "quality_strata": quality["strata"],
        }
        _write_checkpoint(checkpoint_path, analysis_key, per_symbol[symbol])
        print(
            f"[{index:02d}/{len(symbols)}] {symbol}: {funnel['base_opportunities']} blind opportunities",
            file=sys.stderr,
            flush=True,
        )
        del quality, funnel, base, opportunity_bundle, prepared, bars
        gc.collect()
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "MULTI_SYMBOL_BLIND_FUNNEL_COMPLETE",
        "authority": "OFFLINE_OBSERVATION_ONLY",
        "input_hashes": {
            "cohort_contract_sha256": _sha256(COHORT_CONTRACT_PATH),
            "cohort_manifest_sha256": _sha256(COHORT_MANIFEST_PATH),
            "definitions_sha256": _sha256(DEFINITIONS_PATH),
            "entry_semantics_sha256": _sha256(SEMANTICS_PATH),
            "quality_contract_sha256": _sha256(QUALITY_PATH),
        },
        "cohort_id": contract["contract_id"],
        "window": contract["window"],
        "per_symbol": per_symbol,
        "partitions": {
            "DEVELOPMENT": _summarize(development, per_symbol),
            "HELD_OUT": _summarize(held_out, per_symbol),
            "ALL": _summarize(symbols, per_symbol),
        },
        "held_out_usage": "BLIND_OBSERVABILITY_ONLY_NO_OUTCOMES_NO_THRESHOLD_CHANGES",
        "hard_gate_applied": False,
        "composite_score_computed": False,
        "outcomes_computed": False,
        "trade_plans_computed": False,
        "variant_selected": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR)
    args = parser.parse_args()
    payload = json.dumps(
        build_report(checkpoint_dir=args.checkpoint_dir), indent=2, sort_keys=True
    ) + "\n"
    if args.output is None:
        print(payload, end="")
    else:
        args.output.write_text(payload, encoding="utf-8")
        print(f"wrote blind multi-symbol report to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
