"""Run the full DACI engine: the seven-property suite + the brutal auditor + teeth.
Prints a verdict and a reproducible hash; exit 0 iff the third brother converges."""
import json, sys
from daci import suite, brutal


def main():
    print("=" * 66)
    print("DACI — the distributed substrate (the third brother)")
    print("=" * 66)

    s = suite.run(seed=0, fuzz=2000)
    print(f"\nSUITE  (seed {s['seed']}, {s['fuzz_cases']} fuzz substrates)")
    for k, v in s["fuzz_pass"].items():
        print(f"  {k}  {v}/{s['fuzz_cases']}")
    for k, v in s["curated"].items():
        print(f"  {k}  {'PASS' if v else 'FAIL'}  (curated)")
    print(f"  -> suite {'ALL PASS' if s['all_pass'] else 'FAIL'}   hash {s['hash']}")

    b = brutal.run(seed=0)
    print("\nBRUTAL AUDIT  (BSS — the dangerous, false-accept direction)")
    for k, v in b["bss"].items():
        print(f"  {k}  {'caught' if v else 'MISSED'}")
    print(f"  -> BSS {sum(b['bss'].values())}/{len(b['bss'])}")
    print("TEETH  (disable a guard, its probe must flip to failure)")
    for k, v in b["teeth"].items():
        print(f"  {k}  {'non-vacuous' if v else 'VACUOUS'}")
    print(f"  -> teeth {sum(b['teeth'].values())}/{len(b['teeth'])}  "
          f"({'non-vacuous' if b['non_vacuous'] else 'VACUOUS'})")

    ok = s["all_pass"] and b["ok"]
    print("\n" + "=" * 66)
    print(f"  DACI {'CONVERGES — STABLE' if ok else 'FAILED'}   "
          f"suite {s['hash']}")
    print("=" * 66)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
