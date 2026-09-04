from fastapi import APIRouter

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status")
def health_check():
    return {"status": "ok"}
