"""Conservative sector context without third-party company metadata.

The exchange universe master does not consistently expose a sector field for
both NSE and BSE securities. Until an official exchange sector master is
joined by ISIN, unknown sectors remain neutral rather than guessed.
"""
import pandas as pd


def apply_sector_context(candidates):
    out = candidates.copy()
    out["sector"] = "Unknown"
    out["sector_status"] = "Unknown"
    out["sector_bonus"] = 0
    out["sector_rank_score"] = pd.to_numeric(out.get("score", 0), errors="coerce").fillna(0).astype(int)
    return out
