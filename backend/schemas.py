import re
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, HttpUrl, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from .reminder_time import ReminderTime

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
_EMAIL_EDGE = re.compile(r"^[\s\ufeff]+|[\s\ufeff]+$")
_EMAIL_ATOM = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+")
_DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def normalize_email(value):
    if not isinstance(value, str):
        return value  # let Pydantic reject a non-string without coercion
    value = _EMAIL_EDGE.sub("", value)
    local, separator, domain = value.rpartition("@")
    labels = domain.split(".")
    if (not separator or not 0 < len(local) <= 64 or len(value) > 254
            or not all(_EMAIL_ATOM.fullmatch(atom) for atom in local.split("."))
            or len(labels) < 2 or not all(_DNS_LABEL.fullmatch(label) for label in labels)):
        raise PydanticCustomError("email_format", "Enter a valid email address, such as name@example.com.")
    return value.lower()


Email = Annotated[str, BeforeValidator(normalize_email)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]
Code = Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
Category = Literal["profile", "labs", "medicines", "vitals", "fitness", "nutrition"]
MetricName = Literal["steps", "exercise", "sleep", "water", "weight", "systolic", "diastolic", "glucose", "pulse"]
Diet = Literal["vegetarian", "vegan", "omnivore"]
Activity = Literal["sedentary", "light", "moderate", "active"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Register(Input):
    name: Text
    email: Email
    password: Password
    role: Literal["patient", "doctor"] = "patient"
    registration: Text | None = None
    council: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    nexa_consent: Literal["public-wellness-v1"] | None = None


class Login(Input):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    code: str | None = Field(None, max_length=12)


class Forgot(Input):
    email: Email


class Reset(Input):
    token: str = Field(min_length=40, max_length=100)
    password: Password


class VerifyOtp(Input):
    email: Email
    otp: Code


class ResetPasswordOtp(Input):
    reset_token: str = Field(min_length=20, max_length=2048)
    new_password: Password


class TOTP(Input):
    code: Code


class Profile(Input):
    birth: date | None = None
    sex: Literal["female", "male", "undisclosed"] = "undisclosed"
    height: float | None = Field(None, ge=40, le=260)
    weight: float | None = Field(None, ge=2, le=500)
    lifestyle: Note = ""
    health_goals: Note = ""
    allergies: list[Text] = Field(default_factory=list, max_length=40)
    activity: Activity = "sedentary"
    diet: Diet = "omnivore"
    calories: int | None = Field(None, ge=800, le=8000)
    timezone: str = Field("Asia/Kolkata", max_length=64)
    goals: dict[Literal["steps", "exercise", "sleep", "water", "weight"], Annotated[float, Field(gt=0, le=100000)]] = Field(default_factory=dict)
    version: int | None = Field(None, ge=1)


class Metric(Input):
    metric: MetricName
    value: float = Field(gt=0, le=100000)
    day: date
    measured_at: datetime | None = None
    detail: Note = ""


class Medicine(Input):
    name: Text
    dose: Text
    frequency: Text
    start: date
    end: date
    times: list[ReminderTime] = Field(min_length=1, max_length=12)
    quantity: int | None = Field(None, ge=0, le=100000)
    threshold: int = Field(5, ge=0, le=10000)
    prescription: str | None = Field(None, max_length=32)
    dosage_quantity: float | None = Field(1.0, gt=0, le=100)
    dosage_unit: Text | None = "unit"
    status: Literal["active", "stopped"] = "active"
    stopped_at: int | None = None

    @model_validator(mode="after")
    def schedule(self):
        if self.end < self.start or (self.end - self.start).days > 730:
            raise ValueError("Choose an end date within two years of the start date.")
        if any(t.tzinfo or t.second or t.microsecond for t in self.times) or len(set(self.times)) != len(self.times):
            raise ValueError("Choose distinct local reminder times to the minute.")
        if self.quantity is not None and (self.dosage_quantity is None or self.dosage_unit is None):
            raise ValueError("Enter the stock units used per dose before tracking quantity.")
        return self


class MedicineUpdate(Input):
    dose: Text | None = None
    frequency: Text | None = None
    end: date | None = None
    times: list[ReminderTime] | None = Field(None, min_length=1, max_length=12)
    threshold: int | None = Field(None, ge=0, le=10000)
    dosage_quantity: float | None = Field(None, gt=0, le=100)
    dosage_unit: Text | None = None
    status: Literal["active", "stopped"] | None = None

    @model_validator(mode="after")
    def check_times(self):
        if self.times is not None:
            if any(t.tzinfo or t.second or t.microsecond for t in self.times) or len(set(self.times)) != len(self.times):
                raise ValueError("Choose distinct local reminder times to the minute.")
        return self


class Dose(Input):
    day: date
    time: time
    status: Literal["taken", "skipped", "missed"]


class Stock(Input):
    quantity: int = Field(ge=0, le=100000)
    dosage_quantity: float | None = Field(None, gt=0, le=100)
    dosage_unit: Text | None = None


class Mood(Input):
    day: date
    mood: int = Field(ge=1, le=5)
    stress: int = Field(ge=1, le=5)


class Journal(Input):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    tags: list[Text] = Field(default_factory=list, max_length=12)
    day: date


PortionUnit = Literal["serving", "piece", "slice", "cup", "biscuit", "tablespoon", "teaspoon"]


class FoodPortion(Input):
    amount: float = Field(gt=0, le=100, allow_inf_nan=False)
    unit: PortionUnit


class Food(Input):
    food: Text
    grams: float | None = Field(None, gt=0, le=5000, allow_inf_nan=False)
    portion: FoodPortion | None = None
    meal: Literal["Breakfast", "Lunch", "Dinner", "Snack"]
    day: date

    @model_validator(mode="after")
    def one_measure(self):
        if (self.grams is None) == (self.portion is None):
            raise ValueError("Enter grams or one catalog portion.")
        return self


class FoodBarcodeLookup(Input):
    barcode: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=14)]


class FoodBarcodeEntry(Input):
    preview_token: Annotated[str, StringConstraints(min_length=32, max_length=3000)]
    amount: float = Field(ge=0.001, le=5000, allow_inf_nan=False)
    unit: Literal["g", "ml"]
    portion_unit: PortionUnit | None = None
    meal: Literal["Breakfast", "Lunch", "Dinner", "Snack"]
    day: date


class FoodBatch(Input):
    items: list[Food] = Field(min_length=1, max_length=20)


class Condition(Input):
    name: Text
    diagnosed_date: date | None = None
    status: Literal["active", "resolved", "remission"] = "active"
    notes: Note = ""


class ConditionUpdate(Input):
    name: Text | None = None
    diagnosed_date: date | None = None
    status: Literal["active", "resolved", "remission"] | None = None
    notes: Note | None = None


class GroceryItem(Input):
    name: Text
    amount: Note = ""
    checked: bool = False


class GroceryList(Input):
    items: list[GroceryItem] = Field(default_factory=list, max_length=200)


class Lab(Input):
    name: Text
    value: float = Field(ge=-1e7, le=1e7)
    unit: Text
    low: float | None = None
    high: float | None = None
    day: date
    document: str | None = Field(None, max_length=32)

    @model_validator(mode="after")
    def bounds(self):
        if (self.low is None) != (self.high is None) or (self.low is not None and self.low >= self.high):
            raise ValueError("Enter both printed bounds, with the lower bound first.")
        return self


class Appointment(Input):
    doctor: str | None = Field(None, max_length=32)
    external: Text | None = None
    when: datetime
    reason: Note = ""
    simulation_acknowledged: bool = Field(False, strict=True)


class AvailabilitySlot(Input):
    when: datetime


class Decision(Input):
    status: Literal["approved", "declined", "completed", "cancelled"]


class Consent(Input):
    doctor: str = Field(min_length=32, max_length=32)
    categories: list[Category] = Field(min_length=1, max_length=6)
    days: int = Field(ge=1, le=90)


class ClinicalNote(Input):
    category: Category
    record: str = Field(min_length=32, max_length=32)
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Drug(Input):
    name: Text
    dose: Text
    frequency: Text
    duration: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class Prescription(Input):
    medicines: list[Drug] = Field(min_length=1, max_length=24)
    instructions: Note = ""
    document: str | None = Field(None, max_length=32)


class Reminder(Input):
    title: Text
    when: datetime
    category: Literal["checkup", "lab", "vaccination", "wellness", "appointment", "refill", "medicine", "food", "exercise"]
    repeat: Literal["once", "daily", "weekly"] = "once"
    timezone: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = None


class AppointmentReschedule(Input):
    when: datetime


class ReminderPreferences(Input):
    email_enabled: bool = Field(strict=True)


class ReminderAction(Input):
    action: Literal["snooze", "dismiss"]


class Question(Input):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    use_records: bool = False
    gemini_consent: Literal["public-wellness-v1"] | None = None
    thread_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None


class Knowledge(Input):
    title: Text
    publisher: Text
    url: HttpUrl
    license: Text
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=30, max_length=4000)]


class Role(Input):
    role: Literal["patient", "admin"]


class DeleteAccount(Input):
    confirmation: Literal["DELETE MY ACCOUNT"]
    password: Password


class FoodParse(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class DeviceRegister(Input):
    device_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=128)]
    device_name: Text
    platform: Literal["android", "ios", "web"] = "android"
    os_version: str = Field("", max_length=40)
    app_version: str = Field("1.0.0", max_length=40)


class FitnessSyncItem(Input):
    idempotency_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=128)]
    device_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=128)]
    source: Literal["health_connect"] = "health_connect"
    metric: Literal["steps", "distance", "active_calories", "active_minutes", "sleep", "weight"]
    value: float = Field(ge=0, le=200000)
    unit: str = Field("count", max_length=32)
    day: date
    interval_start: datetime | None = None
    interval_end: datetime | None = None
    timezone: str = Field("Asia/Kolkata", max_length=64)

    @model_validator(mode="after")
    def validate_metric_unit(self):
        # Web and Android totals are compared in canonical units; reject mislabeled
        # imports instead of displaying minutes as hours or pounds as kilograms.
        unit, lower, upper = {
            "steps": ("count", 0, 200000), "distance": ("km", 0, 200000),
            "active_calories": ("kcal", 0, 200000), "active_minutes": ("min", 0, 1440),
            "sleep": ("hr", 0, 24), "weight": ("kg", 2, 500),
        }[self.metric]
        if self.unit != unit or not lower <= self.value <= upper or (self.metric == "steps" and not self.value.is_integer()):
            raise ValueError(f"Use {unit} and a supported value for {self.metric}.")
        return self


class FitnessSyncBatch(Input):
    records: list[FitnessSyncItem] = Field(min_length=1, max_length=100)
