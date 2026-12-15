from datetime import date
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
    create_model,
    TypeAdapter,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PasswordModel(StrictModel):
    password: str = Field(min_length=12, max_length=128)


class RegisterInput(PasswordModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    account_type: Literal["individual", "organization", "customer", "agent"] = "individual"
    organization_name: str | None = Field(default=None, max_length=160)
    referral_code: str | None = Field(
        default=None, min_length=8, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"
    )
    referral_consent: bool = False

    @model_validator(mode="after")
    def require_name(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("Enter your name")
        if self.referral_code and not self.referral_consent:
            raise ValueError("Confirm sharing your name and email before using a referral code")
        if self.account_type == "organization" and not (self.organization_name or "").strip():
            raise ValueError("Organization name is required")
        return self


class LoginInput(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailInput(StrictModel):
    email: EmailStr


class TokenInput(StrictModel):
    token: str = Field(min_length=20, max_length=200)


class ResetPasswordInput(PasswordModel, TokenInput):
    pass


class OrganizationInput(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    industry: str = Field(default="Professional services", max_length=100)
    country: str = Field(default="ET", pattern=r"^[A-Z]{2}$")
    timezone: str = Field(default="Africa/Addis_Ababa", max_length=80)
    currency: str = Field(default="ETB", pattern=r"^[A-Z]{3}$")
    language: Literal["en", "am"] = "en"

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Enter a valid IANA timezone") from exc
        return value


class OrganizationPatch(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    timezone: str | None = Field(default=None, max_length=80)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    language: Literal["en", "am"] | None = None
    logo_document_id: str | None = None
    settings_json: dict | None = None

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        return OrganizationInput.valid_zone(value) if value is not None else value

    @field_validator("settings_json")
    @classmethod
    def settings_fields(cls, value):
        if value is None:
            return None
        if set(value) - {
            "departments",
            "business_address",
            "tax_id",
            "website",
            "phone",
            "industry_topics",
            "notification_preferences",
            "accept_agent_applications",
        }:
            raise ValueError("Unsupported organization setting")
        if "accept_agent_applications" in value and not isinstance(
            value["accept_agent_applications"], bool
        ):
            raise ValueError("Agent application preference must be a boolean")
        if len(str(value)) > 12000:
            raise ValueError("Settings are too large")
        return value


class CustomerInput(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=60)
    company: str = Field(default="", max_length=160)
    kind: Literal["individual", "company"] = "company"
    category: str = Field(default="", max_length=80)
    status: Literal["active", "lead", "inactive"] = "active"
    notes: str = Field(default="", max_length=20000)
    account_manager_id: str | None = None
    portal_user_id: str | None = None

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        return str(TypeAdapter(EmailStr).validate_python(value)).lower() if value else ""


class ProjectInput(StrictModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=20000)
    customer_id: str | None = None
    owner_id: str | None = None
    start_date: date | None = None
    due_date: date | None = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    budget: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)
    status: Literal["planned", "in_progress", "review", "completed", "on_hold"] = "planned"
    progress: int = Field(default=0, ge=0, le=100)


class TaskInput(StrictModel):
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(default="", max_length=20000)
    project_id: str | None = None
    assignee_id: str | None = None
    parent_id: str | None = None
    due_date: date | None = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    status: Literal["todo", "in_progress", "review", "done"] = "todo"


class ServiceInput(StrictModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=20000)
    price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="ETB", pattern=r"^[A-Z]{3}$")
    is_published: bool = False
    is_available: bool = True


class ServiceRequestInput(StrictModel):
    customer_id: str
    service_id: str | None = None
    assignee_id: str | None = None
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(default="", max_length=20000)
    status: Literal["submitted", "quoted", "approved", "in_progress", "completed", "cancelled"] = (
        "submitted"
    )


class InvitationInput(StrictModel):
    email: EmailStr
    role: str = Field(default="employee", min_length=2, max_length=80)
    department: str = Field(default="", max_length=120)
    customer_id: str | None = None


class MemberPatch(StrictModel):
    role: str | None = Field(default=None, min_length=2, max_length=80)
    department: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class RoleInput(StrictModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{2,59}$")
    description: str = Field(default="", max_length=300)
    permissions: list[str] = Field(default_factory=list, max_length=80)


class RolePatch(StrictModel):
    description: str | None = Field(default=None, max_length=300)
    permissions: list[str] | None = Field(default=None, max_length=80)


class CommentInput(StrictModel):
    entity_type: Literal["project", "task", "request", "customer", "invoice", "quotation"]
    entity_id: str
    body: str = Field(min_length=1, max_length=10000)
    portal_visible: bool = False


class MilestoneInput(StrictModel):
    title: str = Field(min_length=2, max_length=220)
    due_date: date | None = None
    is_completed: bool = False


class ContactInput(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    company: str = Field(default="", max_length=160)
    message: str = Field(min_length=10, max_length=10000)


def partial_model(name, schema):
    # Preserve each field's validation metadata while making omission legal.
    fields = {}
    for field_name, field in schema.model_fields.items():
        clone = field._copy()
        clone.default = None
        fields[field_name] = (field.annotation | None, clone)
    return create_model(name, __base__=schema, **fields)


CustomerPatch = partial_model("CustomerPatch", CustomerInput)
ProjectPatch = partial_model("ProjectPatch", ProjectInput)
TaskPatch = partial_model("TaskPatch", TaskInput)
ServicePatch = partial_model("ServicePatch", ServiceInput)
ServiceRequestPatch = partial_model("ServiceRequestPatch", ServiceRequestInput)
MilestonePatch = partial_model("MilestonePatch", MilestoneInput)
