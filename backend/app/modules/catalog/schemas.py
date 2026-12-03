from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MedicineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    manufacturer: str | None = Field(default=None, max_length=200)
    min_temp_c: float = Field(..., ge=-90.0, le=60.0)
    max_temp_c: float = Field(..., ge=-90.0, le=60.0)
    max_excursion_minutes: int = Field(default=60, ge=0)
    stability_notes: str | None = None

    @model_validator(mode="after")
    def validate_temp_range(self) -> "MedicineCreate":
        if self.min_temp_c >= self.max_temp_c:
            raise ValueError("min_temp_c must be strictly less than max_temp_c")
        return self


class MedicineUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    manufacturer: str | None = Field(default=None, max_length=200)
    min_temp_c: float | None = Field(default=None, ge=-90.0, le=60.0)
    max_temp_c: float | None = Field(default=None, ge=-90.0, le=60.0)
    max_excursion_minutes: int | None = Field(default=None, ge=0)
    stability_notes: str | None = None


class MedicineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    manufacturer: str | None
    min_temp_c: float
    max_temp_c: float
    max_excursion_minutes: int
    stability_notes: str | None
    created_at: datetime


class BatchCreate(BaseModel):
    batch_code: str = Field(..., min_length=1, max_length=100)
    medicine_id: int
    quantity: int = Field(default=0, ge=0)
    manufactured_on: date
    expires_on: date

    @model_validator(mode="after")
    def validate_dates(self) -> "BatchCreate":
        if self.expires_on <= self.manufactured_on:
            raise ValueError("expires_on must be after manufactured_on")
        return self


class BatchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int | None = Field(default=None, ge=0)
    manufactured_on: date | None = None
    expires_on: date | None = None


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_code: str
    medicine_id: int
    quantity: int
    manufactured_on: date
    expires_on: date
    created_at: datetime
