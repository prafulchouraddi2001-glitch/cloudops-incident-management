from pydantic import BaseModel


class IncidentSummaryResponse(BaseModel):
    total_incidents: int
    by_severity: dict[str, int]
    by_status: dict[str, int]


class IncidentResolutionMetricsResponse(BaseModel):
    total_resolved_incidents: int
    average_resolution_time_seconds: float | None
    median_resolution_time_seconds: float | None
