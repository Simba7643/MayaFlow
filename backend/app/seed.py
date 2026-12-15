"""Explicitly opt-in, clearly labelled development data. Never allowed in production."""

from datetime import date, timedelta
from decimal import Decimal
import secrets
from sqlalchemy import select
from .config import settings
from .database import SessionLocal
from .models import (
    User,
    Organization,
    Membership,
    Customer,
    Project,
    Task,
    Service,
    ServiceRequest,
    Milestone,
    Comment,
    Permission,
    utcnow,
)
from .models_commercial import (
    Invoice,
    InvoiceItem,
    Payment,
    Expense,
    InvoiceSequence,
    Quotation,
    Agent,
    Referral,
    Commission,
    Subscription,
    seed_plans,
)
from .models_operations import Notification, AutomationRule
from .security import hash_password
from .deps import ALL_PERMISSIONS
from .worker import tenant_scope


def seed_demo(password: str | None = None):
    if settings.production or not settings.enable_demo_seed:
        raise RuntimeError(
            "Demo seeding is available only in development with ENABLE_DEMO_SEED=true."
        )
    password = password or "Demo-" + secrets.token_urlsafe(18)
    if len(password) < 12:
        raise ValueError("DEMO_PASSWORD must contain at least 12 characters.")
    with SessionLocal() as db:
        if db.scalar(select(Organization).where(Organization.slug == "nile-digital-demo")):
            return {
                "created": False,
                "message": "Demo organizations already exist. Existing accounts and passwords were preserved.",
            }
        seed_plans(db)
        for permission in ALL_PERMISSIONS:
            if not db.get(Permission, permission):
                db.add(Permission(id=permission, description=permission.replace(".", " ")))
        encoded = hash_password(password)
        accounts = {}
        specs = [
            ("owner", "Selam Bekele"),
            ("manager", "Daniel Tesfaye"),
            ("employee", "Mikael Solomon"),
            ("finance", "Hana Alemu"),
            ("customer", "Liya Abebe"),
            ("agent", "Samuel Getachew"),
            ("owner2", "Jordan Taylor"),
            ("admin", "Development Administrator"),
        ]
        for role, name in specs:
            email = role + "@mayaflow.example.com"
            if db.scalar(select(User).where(User.email == email)):
                raise RuntimeError(
                    "A demo email already exists without the demo organization. Resolve the conflict before seeding."
                )
            user = User(
                name=name,
                email=email,
                password_hash=encoded,
                email_verified=True,
                account_type=role if role in {"customer", "agent"} else "organization",
                is_platform_admin=role == "admin",
            )
            db.add(user)
            accounts[role] = user
        db.flush()
        for index, (name, slug, currency) in enumerate(
            [
                ("Nile Digital Studio", "nile-digital-demo", "ETB"),
                ("Atlas Field Services", "atlas-services-demo", "USD"),
            ]
        ):
            org = Organization(
                name=name,
                slug=slug,
                industry="Digital agency" if index == 0 else "Maintenance and repair",
                currency=currency,
                country="ET" if index == 0 else "US",
                timezone="Africa/Addis_Ababa" if index == 0 else "America/New_York",
                is_demo=True,
                plan_slug="professional",
                subscription_status="trialing",
                trial_ends_at=utcnow() + timedelta(days=23),
                settings_json={
                    "departments": ["Leadership", "Delivery", "Finance", "Client success"],
                    "business_address": "Development example — replace before use",
                    "website": "https://example.com",
                },
            )
            db.add(org)
            db.flush()
            tenant_scope(db, org.id)
            owner = accounts["owner" if index == 0 else "owner2"]
            staff = [
                (owner, "owner"),
                (accounts["manager"], "manager"),
                (accounts["employee"], "employee"),
                (accounts["finance"], "finance"),
            ]
            if index == 0:
                staff += [(accounts["customer"], "customer"), (accounts["agent"], "agent")]
            for user, role in staff:
                db.add(
                    Membership(
                        organization_id=org.id,
                        user_id=user.id,
                        role=role,
                        department="Finance"
                        if role == "finance"
                        else "Delivery"
                        if role == "employee"
                        else "Leadership",
                    )
                )
            db.add(
                Subscription(
                    organization_id=org.id,
                    plan_slug="professional",
                    provider="manual",
                    status="trialing",
                    unit_amount=Decimal("39"),
                    currency="USD",
                    current_period_start=utcnow(),
                    current_period_end=org.trial_ends_at,
                )
            )
            db.flush()
            customers = []
            for i, company in enumerate(
                [
                    "Aster Consulting",
                    "Bluebird Hospitality",
                    "Kora Health Services",
                    "Summit Engineering",
                    "Lumen Retail",
                    "Terra Property Group",
                ]
            ):
                customer = Customer(
                    organization_id=org.id,
                    name=company,
                    company=company,
                    email=f"contact{i + 1}@example.com",
                    phone=f"+251 900 000 {i + 1:03d}",
                    kind="company",
                    category=["Growth", "Enterprise", "Retainer"][i % 3],
                    status="lead" if i == 5 else "active",
                    account_manager_id=owner.id,
                    portal_user_id=accounts["customer"].id if index == 0 and i == 0 else None,
                    notes="Fictional development record.",
                    created_at=utcnow() - timedelta(days=i * 17),
                )
                db.add(customer)
                customers.append(customer)
            db.flush()
            projects = []
            names = [
                "Aster brand & website",
                "Bluebird booking experience",
                "Kora service launch",
                "Summit operations portal",
                "Lumen growth campaign",
                "Terra maintenance program",
                "Client onboarding playbook",
                "Quarterly delivery review",
            ]
            for i, title in enumerate(names):
                project = Project(
                    organization_id=org.id,
                    name=title,
                    description="A coordinated delivery workflow with milestones, assigned tasks and client visibility.",
                    customer_id=customers[i % len(customers)].id,
                    owner_id=owner.id,
                    status=[
                        "in_progress",
                        "in_progress",
                        "review",
                        "planned",
                        "completed",
                        "on_hold",
                        "in_progress",
                        "planned",
                    ][i],
                    priority=["high", "medium", "high", "medium", "low", "medium", "medium", "low"][
                        i
                    ],
                    start_date=date.today() - timedelta(days=15 + i * 3),
                    due_date=date.today() + timedelta(days=3 + i * 4),
                    budget=Decimal(str(24000 + i * 6500))
                    if currency == "ETB"
                    else Decimal(str(1200 + i * 350)),
                    progress=[68, 42, 88, 0, 100, 25, 56, 10][i],
                )
                db.add(project)
                projects.append(project)
            db.flush()
            for i, project in enumerate(projects):
                db.add(
                    Milestone(
                        organization_id=org.id,
                        project_id=project.id,
                        title="Scope approved",
                        due_date=date.today() - timedelta(days=5),
                        is_completed=i != 3,
                    )
                )
                db.add(
                    Milestone(
                        organization_id=org.id,
                        project_id=project.id,
                        title="Client handoff",
                        due_date=project.due_date,
                    )
                )
                db.add(
                    Comment(
                        organization_id=org.id,
                        entity_type="project",
                        entity_id=project.id,
                        author_id=owner.id,
                        body="Welcome to the project. We will use this space for progress updates and decisions.",
                        portal_visible=True,
                    )
                )
            task_titles = [
                "Review the discovery notes",
                "Finalize homepage wireframes",
                "Prepare client handoff",
                "Confirm project scope",
                "QA the mobile experience",
                "Review service quotation",
                "Update content inventory",
                "Schedule stakeholder review",
                "Resolve accessibility checks",
                "Publish the delivery checklist",
                "Collect customer feedback",
                "Review reporting metrics",
                "Prepare monthly invoice",
                "Check integration settings",
                "Complete brand guidelines",
                "Document support process",
                "Approve design direction",
                "Review final milestones",
            ]
            for i, title in enumerate(task_titles):
                db.add(
                    Task(
                        organization_id=org.id,
                        title=title,
                        description="Development sample task. Update the description and assignment for your workflow.",
                        project_id=projects[i % len(projects)].id,
                        assignee_id=staff[i % 4][0].id,
                        due_date=date.today() + timedelta(days=i - 2),
                        status=["todo", "in_progress", "review", "done", "in_progress", "todo"][
                            i % 6
                        ],
                        priority=["high", "medium", "low"][i % 3],
                    )
                )
            services = []
            for i, (title, desc) in enumerate(
                [
                    (
                        "Website design & development",
                        "Discovery, design, development and launch support.",
                    ),
                    (
                        "Monthly technical support",
                        "Ongoing maintenance, troubleshooting and service care.",
                    ),
                    (
                        "Business process consulting",
                        "A practical review of how your team delivers services.",
                    ),
                    (
                        "Brand & content strategy",
                        "A consistent identity and content system for your organization.",
                    ),
                ]
            ):
                service = Service(
                    organization_id=org.id,
                    name=title,
                    description=desc,
                    price=Decimal(str(15000 + i * 4500))
                    if currency == "ETB"
                    else Decimal(str(750 + i * 150)),
                    currency=currency,
                    is_published=True,
                    is_available=True,
                )
                db.add(service)
                services.append(service)
            db.flush()
            for i in range(3):
                req = ServiceRequest(
                    organization_id=org.id,
                    customer_id=customers[i].id,
                    service_id=services[i].id,
                    assignee_id=accounts["employee"].id,
                    title=[
                        "New website consultation",
                        "Quarterly maintenance visit",
                        "Operations review",
                    ][i],
                    description="Please review the requirements and prepare the next steps.",
                    status=["submitted", "in_progress", "completed"][i],
                )
                db.add(req)
                db.flush()
                if i == 0:
                    db.add(
                        Quotation(
                            organization_id=org.id,
                            customer_id=customers[0].id,
                            service_request_id=req.id,
                            title="Website discovery & design",
                            description="Discovery workshop and initial design delivery.",
                            amount=services[0].price,
                            currency=currency,
                            status="sent",
                            valid_until=date.today() + timedelta(days=14),
                            terms="50% on approval; balance at handoff. Development example.",
                        )
                    )
            invoices = []
            for i in range(8):
                subtotal = (
                    Decimal(str(18000 + i * 2200))
                    if currency == "ETB"
                    else Decimal(str(800 + i * 150))
                )
                tax = (subtotal * Decimal("0.15")).quantize(Decimal("0.01"))
                total = subtotal + tax
                paid = (
                    total
                    if i < 6
                    else (total / 2).quantize(Decimal("0.01"))
                    if i == 6
                    else Decimal("0")
                )
                issued_at = utcnow() - timedelta(days=(5 - i) * 28 if i < 6 else 3)
                invoice = Invoice(
                    organization_id=org.id,
                    customer_id=customers[i % 6].id,
                    number=f"MF-{date.today().year}-{i + 1:05d}",
                    title="Service delivery " + str(i + 1),
                    currency=currency,
                    subtotal=subtotal,
                    tax=tax,
                    total=total,
                    paid_amount=paid,
                    status="paid" if paid == total else "partially_paid" if paid else "issued",
                    issued_at=issued_at,
                    due_date=date.today() + timedelta(days=10 if i == 7 else -3),
                    customer_name=customers[i % 6].name,
                    customer_email=customers[i % 6].email,
                    created_by=owner.id,
                    created_at=issued_at,
                )
                db.add(invoice)
                db.flush()
                db.add(
                    InvoiceItem(
                        organization_id=org.id,
                        invoice_id=invoice.id,
                        description="Professional services",
                        quantity=1,
                        unit_price=subtotal,
                        tax_rate=15,
                        subtotal=subtotal,
                        tax=tax,
                        total=total,
                    )
                )
                if paid:
                    db.add(
                        Payment(
                            organization_id=org.id,
                            invoice_id=invoice.id,
                            amount=paid,
                            currency=currency,
                            method="bank_transfer",
                            reference=f"DEMO-{slug}-{i + 1}",
                            recorded_by=accounts["finance"].id,
                            note="Fictional development payment record; no real funds moved.",
                            created_at=issued_at + timedelta(days=1),
                        )
                    )
                invoices.append(invoice)
            db.add(InvoiceSequence(organization_id=org.id, next_number=9))
            for i in range(6):
                db.add(
                    Expense(
                        organization_id=org.id,
                        title=["Software subscriptions", "Contractor services", "Workspace costs"][
                            i % 3
                        ],
                        category=["Software", "Delivery", "Operations"][i % 3],
                        amount=Decimal(str(4000 + i * 850))
                        if currency == "ETB"
                        else Decimal(str(180 + i * 30)),
                        currency=currency,
                        expense_date=date.today() - timedelta(days=i * 27),
                        vendor="Development example vendor",
                        recorded_by=accounts["finance"].id,
                    )
                )
            if index == 0:
                agent = Agent(
                    organization_id=org.id,
                    user_id=accounts["agent"].id,
                    name=accounts["agent"].name,
                    email=accounts["agent"].email,
                    status="active",
                    commission_rate=Decimal("10"),
                    bio="Development partner account.",
                )
                db.add(agent)
                db.flush()
                referral = Referral(
                    organization_id=org.id,
                    agent_id=agent.id,
                    name="Orchid Consulting",
                    email="orchid@example.com",
                    status="qualified",
                )
                db.add(referral)
                db.flush()
                db.add(
                    Commission(
                        organization_id=org.id,
                        agent_id=agent.id,
                        referral_id=referral.id,
                        amount=Decimal("1500"),
                        currency=currency,
                        status="pending",
                        rule_description="Sample 10% referral rule, pending review. No payout has been initiated.",
                    )
                )
            db.add(
                AutomationRule(
                    organization_id=org.id,
                    name="Upcoming task reminders",
                    trigger="task_due",
                    is_enabled=True,
                )
            )
            db.add(
                AutomationRule(
                    organization_id=org.id,
                    name="Overdue task follow-up",
                    trigger="task_overdue",
                    is_enabled=True,
                )
            )
            for i, (title, body, link) in enumerate(
                [
                    (
                        "Welcome to your development workspace",
                        "All records in this workspace are fictional sample data.",
                        "/workspace",
                    ),
                    (
                        "A customer requested a service",
                        "Aster Consulting submitted a consultation request.",
                        "/workspace/services",
                    ),
                    (
                        "Three milestones need a review",
                        "Open your projects to review upcoming delivery dates.",
                        "/workspace/projects",
                    ),
                ]
            ):
                db.add(
                    Notification(
                        organization_id=org.id,
                        user_id=owner.id,
                        title=title,
                        body=body,
                        link=link,
                        event_key=f"seed:{slug}:{i}",
                        is_read=i == 0,
                    )
                )
            db.commit()
        return {
            "created": True,
            "password": password,
            "accounts": {role: user.email for role, user in accounts.items()},
        }
