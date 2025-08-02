# api.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from database import init_db, add_wallet, remove_wallet, list_wallets, update_wallet_params, get_wallet_params, get_or_create_user
from webhook_manager import register_wallet_with_helius, unregister_wallet_from_helius
from config import SOAK_TIME_SECONDS, AMOUNT_TOLERANCE

router = APIRouter()

class WalletRequest(BaseModel):
    user_id: str
    wallet_address: str

class WalletParamsRequest(BaseModel):
    user_id: str
    wallet_address: str
    soak_time_seconds: int
    amount_tolerance: float

@router.post("/wallet/add")
async def add_wallet_api(request: WalletRequest):
    """Thêm ví qua API."""
    conn = init_db()
    try:
        user_id = get_or_create_user(conn, telegram_id=request.user_id)
        add_wallet(conn, user_id, request.wallet_address, SOAK_TIME_SECONDS, AMOUNT_TOLERANCE)
        register_wallet_with_helius(request.wallet_address)
        return {"status": "success", "message": f"Added wallet {request.wallet_address}"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/wallet/remove")
async def remove_wallet_api(request: WalletRequest):
    """Xóa ví qua API."""
    conn = init_db()
    try:
        user_id = get_or_create_user(conn, telegram_id=request.user_id)
        count = remove_wallet(conn, user_id, request.wallet_address)
        if count:
            unregister_wallet_from_helius(request.wallet_address)
            return {"status": "success", "message": f"Removed wallet {request.wallet_address}"}
        else:
            raise HTTPException(status_code=404, detail="Wallet not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/wallet/list/{user_id}")
async def list_wallets_api(user_id: str):
    """Liệt kê ví qua API."""
    conn = init_db()
    try:
        user_id_db = get_or_create_user(conn, telegram_id=user_id)
        wallets = list_wallets(conn, user_id_db)
        return {"status": "success", "wallets": [
            {"address": w[0], "soak_time": w[1], "amount_tolerance": w[2], "active": w[3]} for w in wallets
        ]}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/wallet/params")
async def update_params_api(request: WalletParamsRequest):
    """Cập nhật tham số ví qua API."""
    conn = init_db()
    try:
        user_id = get_or_create_user(conn, telegram_id=request.user_id)
        count = update_wallet_params(conn, user_id, request.wallet_address, request.soak_time_seconds, request.amount_tolerance)
        if count:
            return {"status": "success", "message": f"Updated params for wallet {request.wallet_address}"}
        else:
            raise HTTPException(status_code=404, detail="Wallet not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/wallet/params/{user_id}/{wallet_address}")
async def get_params_api(user_id: str, wallet_address: str):
    """Lấy tham số ví qua API."""
    conn = init_db()
    try:
        user_id_db = get_or_create_user(conn, telegram_id=user_id)
        params = get_wallet_params(conn, user_id_db, wallet_address)
        if params:
            return {"status": "success", "soak_time": params[0], "amount_tolerance": params[1]}
        else:
            raise HTTPException(status_code=404, detail="Wallet not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))