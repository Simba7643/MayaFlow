from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..models import ContactSubmission
from ..schemas import ContactInput
from ..security import rate_limit

router = APIRouter(tags=["Public website"])


@router.post("/contact", status_code=201)
def contact(body: ContactInput, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "contact", 6, 3600)
    submission = ContactSubmission(**body.model_dump(mode="json"))
    db.add(submission)
    db.flush()
    if settings.support_email:
        from ..operations import queue_email

        queue_email(
            db,
            settings.support_email,
            f"MayaFlow contact: {body.name}",
            f"From: {body.name} <{body.email}>\nCompany: {body.company}\n\n{body.message}",
            f"contact-{submission.id}",
        )
    db.commit()
    return {"message": "Your message has been received.", "id": submission.id}
