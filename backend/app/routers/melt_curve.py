import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.models import MeltCurveRequest, MeltCurveResponse
from app.services.melt_curve import analyzer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/melt", tags=["melt_curve"])


class DemoDataRequest(BaseModel):
    num_peaks: int = 1
    noise: float = 0.02
    temp_start: float = 55.0
    temp_end: float = 95.0
    step: float = 0.5


@router.post("/analyze", response_model=MeltCurveResponse)
async def analyze_melt_curve(request: MeltCurveRequest):
    try:
        result = analyzer.analyze(request)
        return result
    except Exception as e:
        logger.error("Melt curve analysis failed: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(e)}"
        )


@router.post("/demo", response_model=MeltCurveResponse)
async def generate_demo_data(req: DemoDataRequest):
    import math
    import random

    temps = []
    fluoro = []
    t = req.temp_start

    peak_temps = []
    if req.num_peaks >= 1:
        peak_temps.append(82.0)
    if req.num_peaks >= 2:
        peak_temps.append(76.0)
    if req.num_peaks >= 3:
        peak_temps.append(88.0)

    while t <= req.temp_end:
        temps.append(t)

        base = 1.0 - 0.001 * (t - 55)
        for tm in peak_temps:
            base -= 0.3 * math.exp(-((t - tm) ** 2) / 10)

        noise = random.gauss(0, req.noise)
        fluoro.append(max(0.1, base + noise))

        t += req.step

    analysis_req = MeltCurveRequest(
        temperatures=temps,
        fluorescence=fluoro,
        sample_name=f"Demo ({req.num_peaks} peak{'s' if req.num_peaks > 1 else ''})",
        smooth_window=3,
        prominence_threshold=0.1,
    )
    return analyzer.analyze(analysis_req)
